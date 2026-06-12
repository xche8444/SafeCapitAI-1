"""Data Collection Service - main orchestration service"""

import logging
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from comp5703_app.orchestration.events import EventPublisher
from comp5703_dataCollection.entities import Financial
from comp5703_dataCollection.repositories.financialRepository import FinancialRepository
from comp5703_dataCollection.services.dataSourceConnector import DataSourceConnector
from comp5703_dataCollection.services.financialTransformer import FinancialTransformerService
from comp5703_dataCollection.services.itemNormalizer import ItemNormalizer
from comp5703_dataCollection.services.mappingEngine import MappingEngine
from comp5703_dataCollection.services.statementFetcher import StatementFetcher
from comp5703_dataCollection.utils.helpers import SyncProgress, log_error, log_step

logger = logging.getLogger(__name__)


def _country_slug(country: str) -> str:
    return country.strip().lower().replace(" ", "_")


def _error_category(error: Optional[str]) -> Optional[str]:
    if not error:
        return None
    head = str(error).split(":", 1)[0].strip().lower()
    return head or None


class DataCollectionService:
    """
    Main data collection service - orchestrates the end-to-end pipeline
    
    Flow:
    1. Fetch symbol lists by country (DataSourceConnector)
    2. Fetch financial statements concurrently (StatementFetcher)
    3. Normalize item name (ItemNormalizer)
    4. Transform and validate formats (FinancialTransformer)
    5. Apply mapping rules and formulas (MappingEngine)
    6. [Optional] Data validation (DataValidator - implemented by user)
    7. Persist to database (FinancialRepository)
    """
    
    def __init__(
        self,
        db_session: Session,
        mapping_rules_path: Optional[str] = None,
        max_workers: int = 6,
        years: int = 6,
        target_years: Optional[List[int]] = None,
        db_batch_size: int = 500,
    ):
        """
        Initialize data collection service
        
        Args:
            db_session: SQLAlchemy database session
            mapping_rules_path: Path to financial_mapping_rules.json (auto-discovered if None)
            max_workers: Maximum concurrent workers for fetching
            years: Number of recent years to keep (when target_years is not set)
            target_years: Explicit list of fiscal years to keep, e.g. [2020,2021,2022,2023,2024,2025]
                          When set, overrides years parameter
            db_batch_size: Number of records to commit per DB batch
        """
        self.db = db_session
        self.db_batch_size = db_batch_size
        self.progress = SyncProgress()
        
        # Initialize all services
        self.connector = DataSourceConnector()
        self.fetcher = StatementFetcher(max_workers=max_workers, years=years, target_years=target_years)
        self.normalizer = ItemNormalizer()
        self.transformer = FinancialTransformerService()
        self.mapping_engine = MappingEngine(mapping_rules_path)
        self.repository = FinancialRepository(db_session)

    def _persist_m4_artifacts(self, financials: List[Financial]) -> Dict[str, int]:
        """Build dashboard-ready M4 artifact rows from newly persisted source statements."""
        from comp5703_app.m4_analysis.artifact_store import M4ArtifactStore
        from comp5703_app.repositories import db_repository

        store = M4ArtifactStore()
        stats = {"created": 0, "updated": 0, "failed": 0}
        seen: set[tuple[str, str, int]] = set()

        for financial in financials:
            key = (_country_slug(financial.country), financial.stock_code, int(financial.fiscal_year))
            if key in seen:
                continue
            seen.add(key)

            try:
                result = store.persist_artifact(
                    company=financial.stock_code,
                    fiscal_year=int(financial.fiscal_year),
                    country=key[0],
                )
            except Exception as exc:
                stats["failed"] += 1
                logger.warning(
                    "Failed to persist M4 artifact for %s %s %s: %s",
                    financial.country,
                    financial.stock_code,
                    financial.fiscal_year,
                    exc,
                )
                continue

            if result.get("created"):
                stats["created"] += 1
            else:
                stats["updated"] += 1

        db_repository.clear_metadata_cache()
        return stats
    
    async def sync_all_data(self) -> Dict:
        """
        Main async flow for syncing all data
        
        Returns:
            Dict containing sync results and statistics
        """
        self.progress.start()
        
        try:
            # Step 1: Fetch country list and symbols
            log_step("STEP1", "Fetching country listings")
            combined_df = self.connector.fetch_all_countries()
            
            if combined_df.empty:
                raise ValueError("No data fetched from Yahoo Finance")
            
            countries = combined_df["country"].unique()
            self.progress.update("countries_processed", len(countries))
            log_step("STEP1", f"Fetched {len(countries)} countries, {len(combined_df)} total symbols")
            
            # Step 2: Fetch financial statements concurrently
            log_step("STEP2", "Fetching financial statements")
            all_financials = []
            
            for country in countries:
                country_symbols = combined_df[combined_df["country"] == country]
                symbols_list = [(row["symbol"], row["long_name"] or row["short_name"]) 
                               for _, row in country_symbols.iterrows()]
                symbol_to_name = {symbol: (name or symbol) for symbol, name in symbols_list}
                
                self.progress.update("companies_fetched", len(symbols_list))
                
                # Fetch statements for this country concurrently
                statements = self.fetcher.fetch_batch(symbols_list)
                
                for symbol, (bs_by_year, inc_by_year, cf_by_year, error) in statements.items():
                    if error and not any([bs_by_year, inc_by_year, cf_by_year]):
                        self.progress.update("companies_failed")
                        continue

                    company_name = symbol_to_name.get(symbol, symbol)

                    all_years = sorted(set(bs_by_year) | set(inc_by_year) | set(cf_by_year))
                    for year in all_years:
                        financial = Financial(
                            stock_code=symbol,
                            stock_name=company_name,
                            country=country,
                            fiscal_year=year,
                            balance_sheet=bs_by_year.get(year),
                            income_statement=inc_by_year.get(year),
                            cashflow=cf_by_year.get(year),
                        )
                        if financial.has_any_statement():
                            all_financials.append(financial)
                            self.progress.update("statements_processed")
            
            log_step("STEP2", f"Fetched statements for {len(all_financials)} companies")
            
            # Step 3: Normalize item name
            log_step("STEP3", "Normalizing item names")
            all_financials = self.normalizer.normalize_all(all_financials)
            self.progress.update("normalized_items", len(all_financials))
            log_step("STEP3", "Item names normalized")
            
            # Step 4: format transformation
            log_step("STEP4", "Transforming financial data")
            all_financials = self.transformer.transform_financials(all_financials)
            log_step("STEP4", f"{len(all_financials)} records validated and transformed")
            
            # Step 5: Apply mapping rules and formulas
            log_step("STEP5", "Applying mapping rules and formulas")
            all_financials, mapping_stats = self.mapping_engine.apply_all_to_batch(all_financials)
            self.progress.update("formulas_applied", mapping_stats["total_formulas_applied"])
            log_step("STEP5", f"Applied {mapping_stats['total_formulas_applied']} formulas")
            
            # Step 6: Data validation (optional - user implemented)
            # valid_financials, issues = await validator.validate_and_separate(all_financials)
            # self.progress.update("validation_issues", len(issues))
            
            # Step 7: Persist to database
            log_step("STEP7", "Saving to database")
            saved_filings = self.repository.save_batch_filings(all_financials, batch_size=self.db_batch_size)
            self.progress.update("data_saved", len(saved_filings))
            log_step("STEP7", f"Saved {len(saved_filings)} records to database")

            log_step("STEP8", "Building M4 dashboard artifacts")
            artifact_stats = self._persist_m4_artifacts(all_financials)
            log_step(
                "STEP8",
                "Artifacts created={created}, updated={updated}, failed={failed}".format(**artifact_stats),
            )
            
            self.progress.end()
            
            # Publish M2 update completion event to M3
            try:
                all_countries = list(combined_df["country"].unique())
                EventPublisher.publish_m2_batch_completed(
                    countries=all_countries,
                    metadata={
                        "companies_processed": self.progress.stats.get("companies_fetched", 0),
                        "statements_processed": self.progress.stats.get("statements_processed", 0),
                        "countries_count": len(all_countries),
                    },
                )
            except Exception as e:
                logger.warning(f"Failed to publish M2 batch completed event: {e}")
            
            return {
                "status": "success",
                "summary": {**self.progress.get_summary(), "artifact_stats": artifact_stats},
            }
        
        except Exception as e:
            self.progress.end()
            log_error("SYNC", str(e))
            return {
                "status": "error",
                "error": str(e),
                "summary": self.progress.get_summary(),
            }
    
    def sync_country(self, country: str, limit: Optional[int] = None) -> Dict:
        """
        Sync data for a specific country
        
        Args:
            country: country name
            limit: max companies to fetch (None means all)
            
        Returns:
            Sync result
        """
        self.progress.start()
        self.progress.stats["countries_processed"] = 1
        
        try:
            # Fetch symbol list for this country
            log_step(f"COUNTRY-{country}", "Fetching symbols")
            country_df, _ = self.connector.fetch_country_symbols(country)
            
            if country_df.empty:
                return {"status": "error", "error": f"No symbols found for {country}"}
            
            symbols_list = [(row["symbol"], row["long_name"] or row["short_name"])
                           for _, row in country_df.iterrows()]
            symbol_to_name = {symbol: (name or symbol) for symbol, name in symbols_list}
            total_symbols_discovered = len(symbols_list)
            skipped_existing = 0
            skipped_missing = 0
            single_target_year = None
            if self.fetcher.target_years and len(self.fetcher.target_years) == 1:
                single_target_year = int(self.fetcher.target_years[0])

            # Incremental sync: if target_years is provided, skip companies that already cover all target years in DB.
            if self.fetcher.target_years:
                existing_codes = self.repository.get_fully_synced_stock_codes(country, self.fetcher.target_years)
                if existing_codes:
                    before = len(symbols_list)
                    symbols_list = [(s, n) for s, n in symbols_list if s not in existing_codes]
                    skipped_existing = before - len(symbols_list)
                    if skipped_existing > 0:
                        log_step(
                            f"COUNTRY-{country}",
                            f"Incremental mode: skipped {skipped_existing} already-synced companies for years={sorted(self.fetcher.target_years)}",
                        )

            if single_target_year is not None:
                # Missing table is record-only; do not skip based on missing status.
                skipped_missing = 0
            
            if limit:
                symbols_list = symbols_list[:limit]
                log_step(
                    f"COUNTRY-{country}",
                    f"Limited to top {limit} companies by market cap (total available: {len(country_df)})",
                )

            companies_targeted = len(symbols_list)

            if not symbols_list:
                self.progress.end()
                return {
                    "status": "success",
                    "country": country,
                    "records_saved": 0,
                    "summary": self.progress.get_summary(),
                    "message": "No new companies to sync for selected years.",
                    "sync_metrics": {
                        "total_symbols_discovered": total_symbols_discovered,
                        "skipped_existing": skipped_existing,
                        "skipped_missing": skipped_missing,
                        "companies_targeted": 0,
                        "companies_with_data": 0,
                        "companies_no_data": 0,
                    },
                }
            
            # Fetch financial statements
            log_step(f"COUNTRY-{country}", "Fetching statements")
            statements = self.fetcher.fetch_batch(symbols_list)
            
            # Build, normalize, transform, and map
            all_financials = []
            companies_with_data = 0
            companies_no_data = 0
            
            for symbol, (bs_by_year, inc_by_year, cf_by_year, error) in statements.items():
                if single_target_year is not None:
                    has_bs = single_target_year in bs_by_year
                    has_inc = single_target_year in inc_by_year
                    has_cf = single_target_year in cf_by_year
                    has_any_for_target_year = has_bs or has_inc or has_cf
                else:
                    has_bs = has_inc = has_cf = False
                    has_any_for_target_year = any([bs_by_year, inc_by_year, cf_by_year])

                if not any([bs_by_year, inc_by_year, cf_by_year]):
                    if single_target_year is not None:
                        cat = _error_category(error)
                        self.repository.upsert_missing_status(
                            country=country,
                            fiscal_year=single_target_year,
                            stock_code=symbol,
                            balance_sheet_missing=True,
                            income_statement_missing=True,
                            cash_flow_missing=True,
                            status="missing",
                            error_category=cat,
                            retry_after_hours=None,
                        )

                    companies_no_data += 1
                    log_step(f"COUNTRY-{country}", f"  SKIP {symbol}: no data" + (f" ({error})" if error else ""))
                    continue

                if single_target_year is not None and has_any_for_target_year:
                    if has_bs and has_inc and has_cf:
                        self.repository.clear_missing_status(country, single_target_year, symbol)
                    else:
                        self.repository.upsert_missing_status(
                            country=country,
                            fiscal_year=single_target_year,
                            stock_code=symbol,
                            balance_sheet_missing=not has_bs,
                            income_statement_missing=not has_inc,
                            cash_flow_missing=not has_cf,
                            status="missing",
                            error_category="partial_missing",
                            retry_after_hours=None,
                        )

                companies_with_data += 1
                all_years = sorted(set(bs_by_year) | set(inc_by_year) | set(cf_by_year))
                log_step(f"COUNTRY-{country}", f"  OK   {symbol}: years={all_years}")

                company_name = symbol_to_name.get(symbol, symbol)

                for year in all_years:
                    financial = Financial(
                        stock_code=symbol,
                        stock_name=company_name,
                        country=country,
                        fiscal_year=year,
                        balance_sheet=bs_by_year.get(year),
                        income_statement=inc_by_year.get(year),
                        cashflow=cf_by_year.get(year),
                    )
                    if financial.has_any_statement():
                        all_financials.append(financial)
            
            # Apply processing pipeline
            all_financials = self.normalizer.normalize_all(all_financials)
            all_financials = self.transformer.transform_financials(all_financials)
            all_financials, _ = self.mapping_engine.apply_all_to_batch(all_financials)
            
            # Persist to database
            saved = self.repository.save_batch_filings(all_financials, batch_size=self.db_batch_size)
            # Persist missing-status updates when save_batch has no pending commits.
            self.db.commit()

            artifact_stats = self._persist_m4_artifacts(all_financials)
            
            self.progress.end()
            self.progress.update("data_saved", len(saved))
            
            # Publish single-country M2 update event to M3
            try:
                EventPublisher.publish_m2_update(
                    country=country,
                    metadata={
                        "records_saved": len(saved),
                        "companies_updated": len([s for s in statements.keys()]),
                    },
                )
            except Exception as e:
                logger.warning(f"Failed to publish M2 update event for {country}: {e}")
            
            return {
                "status": "success",
                "country": country,
                "records_saved": len(saved),
                "summary": {**self.progress.get_summary(), "artifact_stats": artifact_stats},
                "sync_metrics": {
                    "total_symbols_discovered": total_symbols_discovered,
                    "skipped_existing": skipped_existing,
                    "skipped_missing": skipped_missing,
                    "companies_targeted": companies_targeted,
                    "companies_with_data": companies_with_data,
                    "companies_no_data": companies_no_data,
                },
            }
        
        except Exception as e:
            self.progress.end()
            log_error(f"COUNTRY-{country}", str(e))
            return {
                "status": "error",
                "country": country,
                "error": str(e),
            }
