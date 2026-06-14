"""Financial repository - per-country table persistence"""

import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Set

from sqlalchemy import distinct, func
from sqlalchemy.orm import Session

from comp5703_dataCollection.models import MissingFinancialStatus, get_models_for_country

logger = logging.getLogger(__name__)


class FinancialRepository:
    def __init__(self, db_session: Session):
        self.db = db_session

    # ------------------------------------------------------------------
    # Core: save one statement (one head row + N detail rows)
    # ------------------------------------------------------------------
    def _save_one_statement(self, CompanyYear, LineItem, financial, stmt, financial_table: str):
        """Upsert one head row and replace its detail rows."""
        existing = (
            self.db.query(CompanyYear)
            .filter(
                CompanyYear.stock_code == financial.stock_code,
                CompanyYear.fiscal_year == financial.fiscal_year,
                CompanyYear.financial_table == financial_table,
            )
            .first()
        )

        if existing:
            cy = existing
            cy.stock_name = financial.stock_name
            self.db.query(LineItem).filter(
                LineItem.company_year_id == cy.id,
            ).delete()
        else:
            cy = CompanyYear(
                country=financial.country,
                stock_code=financial.stock_code,
                stock_name=financial.stock_name,
                fiscal_year=financial.fiscal_year,
                financial_table=financial_table,
            )
            self.db.add(cy)
            self.db.flush()

        for feature, value in stmt.items.items():
            li = LineItem(
                company_year_id=cy.id,
                feature=str(feature),
                value=float(value) if value is not None else None,
            )
            self.db.add(li)

        return cy

    # ------------------------------------------------------------------
    # Public: batch save a list of Financial objects
    # ------------------------------------------------------------------
    def save_batch_filings(self, financials_list: List, batch_size: int = 500) -> List:
        """
        Batch persistence: commit every batch_size records to reduce memory pressure.

        Args:
            financials_list: list of Financial objects
            batch_size: records per commit batch, default 500
        """
        saved = []
        pending = 0
        model_cache = {}

        for financial in financials_list:
            country = financial.country.replace("_", " ")
            if country not in model_cache:
                model_cache[country] = get_models_for_country(country)
            CompanyYear, LineItem = model_cache[country]

            statements = [
                (financial.balance_sheet, "Balance Sheet"),
                (financial.income_statement, "income_statement"),
                (financial.cashflow, "Cash Flow"),
            ]

            for stmt, table_name in statements:
                if stmt and stmt.items:
                    cy = self._save_one_statement(
                        CompanyYear, LineItem, financial, stmt, table_name,
                    )
                    saved.append(cy)
                    pending += 1

            if pending >= batch_size:
                self.db.commit()
                logger.info("Committed batch of %d records (total so far: %d)", pending, len(saved))
                pending = 0

        if pending > 0:
            self.db.commit()
            logger.info("Committed final batch of %d records (total: %d)", pending, len(saved))

        return saved

    # ------------------------------------------------------------------
    # Read helpers
    # ------------------------------------------------------------------
    def get_company_years(self, country: str, stock_code: Optional[str] = None, fiscal_year: Optional[int] = None):
        CompanyYear, _ = get_models_for_country(country)
        q = self.db.query(CompanyYear)
        if stock_code:
            q = q.filter(CompanyYear.stock_code == stock_code)
        if fiscal_year:
            q = q.filter(CompanyYear.fiscal_year == fiscal_year)
        return q.all()

    def get_line_items(self, country: str, company_year_id: int):
        _, LineItem = get_models_for_country(country)
        return self.db.query(LineItem).filter(
            LineItem.company_year_id == company_year_id,
        ).all()

    def get_fully_synced_stock_codes(self, country: str, target_years: List[int]) -> Set[str]:
        """Return stock codes that have all 3 statements for all target years."""
        if not target_years:
            return set()

        CompanyYear, _ = get_models_for_country(country)
        normalized_years = sorted({int(y) for y in target_years})
        required_tables = {"Balance Sheet", "income_statement", "Cash Flow"}

        yearly_complete = (
            self.db.query(
                CompanyYear.stock_code.label("stock_code"),
                CompanyYear.fiscal_year.label("fiscal_year"),
            )
            .filter(CompanyYear.fiscal_year.in_(normalized_years))
            .group_by(CompanyYear.stock_code, CompanyYear.fiscal_year)
            .having(func.count(distinct(CompanyYear.financial_table)) >= len(required_tables))
            .subquery()
        )

        rows = (
            self.db.query(yearly_complete.c.stock_code)
            .group_by(yearly_complete.c.stock_code)
            .having(func.count(distinct(yearly_complete.c.fiscal_year)) >= len(normalized_years))
            .all()
        )

        return {stock_code for (stock_code,) in rows if stock_code}

    # ------------------------------------------------------------------
    # Missing status helpers
    # ------------------------------------------------------------------
    def clear_missing_status(self, country: str, fiscal_year: int, stock_code: str) -> None:
        """Clear missing status when this company-year is fully complete."""
        (
            self.db.query(MissingFinancialStatus)
            .filter(
                MissingFinancialStatus.country == country,
                MissingFinancialStatus.fiscal_year == int(fiscal_year),
                MissingFinancialStatus.stock_code == stock_code,
            )
            .delete()
        )

    def upsert_missing_status(
        self,
        *,
        country: str,
        fiscal_year: int,
        stock_code: str,
        balance_sheet_missing: bool,
        income_statement_missing: bool,
        cash_flow_missing: bool,
        status: str,
        error_category: Optional[str] = None,
        retry_after_hours: Optional[int] = None,
    ) -> MissingFinancialStatus:
        """Create or update missing status for one company-year."""
        rec = (
            self.db.query(MissingFinancialStatus)
            .filter(
                MissingFinancialStatus.country == country,
                MissingFinancialStatus.fiscal_year == int(fiscal_year),
                MissingFinancialStatus.stock_code == stock_code,
            )
            .first()
        )

        retry_after = None
        if retry_after_hours is not None and retry_after_hours > 0:
            retry_after = datetime.now(timezone.utc) + timedelta(hours=retry_after_hours)

        if rec is None:
            rec = MissingFinancialStatus(
                country=country,
                fiscal_year=int(fiscal_year),
                stock_code=stock_code,
                balance_sheet_missing=bool(balance_sheet_missing),
                income_statement_missing=bool(income_statement_missing),
                cash_flow_missing=bool(cash_flow_missing),
                status=status,
                error_category=error_category,
                retry_after=retry_after,
            )
            self.db.add(rec)
            self.db.flush()
            return rec

        rec.balance_sheet_missing = bool(balance_sheet_missing)
        rec.income_statement_missing = bool(income_statement_missing)
        rec.cash_flow_missing = bool(cash_flow_missing)
        rec.status = status
        rec.error_category = error_category
        rec.retry_after = retry_after
        self.db.flush()
        return rec

    def get_skip_missing_stock_codes(self, country: str, fiscal_year: int) -> Set[str]:
        """Return empty set: missing table is record-only, never used for skipping."""
        return set()
