#!/usr/bin/env python
"""Import mapped wide CSV directly into the current long-form DB schema.

This script skips data fetching and imports the existing mapped CSV in chunks.
It classifies each feature column into balance sheet / income statement / cashflow
using financial_mapping_rules.json, then persists through FinancialRepository.
"""

from __future__ import annotations

import argparse
import importlib
import json
import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import pandas as pd
from dotenv import load_dotenv


ID_COLUMNS = ("country", "stock_code", "stock_name", "fiscal_year")
RULE_STATEMENTS = {
    "balance_sheet": "balance_sheet",
    "income_statement": "income_statement",
    "cash_flow": "cashflow",
}


@dataclass
class StatementRules:
    coverage: Set[str]
    preferred_keys: Set[str]
    preferred_values: Set[str]
    targets: Set[str]
    dependencies: Set[str]


def _build_statement_rules(section: Dict) -> StatementRules:
    coverage = set(section.get("coverage", {}).keys())

    preferred_map = section.get("preferred_name_map", {})
    preferred_keys = set(preferred_map.keys())
    preferred_values = {
        value for value in preferred_map.values() if isinstance(value, str) and value
    }

    targets: Set[str] = set()
    dependencies: Set[str] = set()

    for rule in section.get("rule_list", []):
        target = rule.get("target")
        if isinstance(target, str) and target:
            targets.add(target)

        for option in (rule.get("options") or []):
            for dep in (option.get("dependencies") or []):
                if isinstance(dep, str) and dep:
                    dependencies.add(dep)

    return StatementRules(
        coverage=coverage,
        preferred_keys=preferred_keys,
        preferred_values=preferred_values,
        targets=targets,
        dependencies=dependencies,
    )


def _score_feature(feature: str, rules: StatementRules) -> int:
    score = 0
    if feature in rules.coverage:
        score += 8
    if feature in rules.preferred_keys:
        score += 6
    if feature in rules.preferred_values:
        score += 6
    if feature in rules.targets:
        score += 4
    if feature in rules.dependencies:
        score += 1
    return score


def build_feature_statement_map(
    header_columns: List[str],
    mapping_rules_path: Path,
) -> Tuple[Dict[str, str], List[str], List[str]]:
    """Build feature->statement map.

    Returns:
        feature_to_statement: feature -> one of balance_sheet/income_statement/cashflow
        unknown_features: features that cannot be mapped to any statement
        ambiguous_features: features that match multiple statements with same score
    """
    with mapping_rules_path.open("r", encoding="utf-8") as f:
        mapping_rules = json.load(f)

    statement_rules: Dict[str, StatementRules] = {
        statement_key: _build_statement_rules(mapping_rules.get(statement_key, {}))
        for statement_key in RULE_STATEMENTS
    }

    feature_to_statement: Dict[str, str] = {}
    unknown_features: List[str] = []
    ambiguous_features: List[str] = []

    for col in header_columns:
        if col in ID_COLUMNS:
            continue

        scores = []
        for rule_key, stmt_name in RULE_STATEMENTS.items():
            score = _score_feature(col, statement_rules[rule_key])
            if score > 0:
                scores.append((stmt_name, score))

        if not scores:
            unknown_features.append(col)
            continue

        scores.sort(key=lambda x: x[1], reverse=True)
        best_stmt, best_score = scores[0]
        tie_count = sum(1 for _, score in scores if score == best_score)

        if tie_count > 1:
            ambiguous_features.append(col)
            continue

        feature_to_statement[col] = best_stmt

    return feature_to_statement, unknown_features, ambiguous_features


def _to_float_or_none(value) -> Optional[float]:
    if value is None:
        return None
    if pd.isna(value):
        return None

    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return None
        value = stripped

    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_int_or_none(value) -> Optional[int]:
    if value is None or pd.isna(value):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _normalize_text(value) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def _parse_country_filter(raw: Optional[str]) -> Optional[Set[str]]:
    if not raw:
        return None

    parsed = {part.strip() for part in raw.split(",") if part.strip()}
    return parsed or None


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Import mapped wide CSV directly into current long-form DB tables.",
    )
    parser.add_argument(
        "--input",
        default=None,
        help="Path to mapped CSV file.",
    )
    parser.add_argument(
        "--mapping-rules",
        default=None,
        help="Path to financial_mapping_rules.json.",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=1000,
        help="CSV rows per chunk for streaming import.",
    )
    parser.add_argument(
        "--max-rows",
        type=int,
        default=None,
        help="Only process first N rows (for testing).",
    )
    parser.add_argument(
        "--max-companies",
        type=int,
        default=None,
        help="Only import first N unique companies (country + stock_code).",
    )
    parser.add_argument(
        "--countries",
        default=None,
        help="Comma-separated country list to import, e.g. 'United States,Japan'.",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Override DATABASE_URL from environment for this run.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse and transform only. Do not write to DB.",
    )
    parser.add_argument(
        "--truncate-first",
        action="store_true",
        help="Delete all existing long-form tables before importing.",
    )
    parser.add_argument(
        "--report-every",
        type=int,
        default=10,
        help="Log progress every N chunks.",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Log verbosity.",
    )
    return parser.parse_args()


def main() -> int:
    args = _parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s - %(levelname)s - %(message)s",
    )
    logger = logging.getLogger("mapped_import")

    script_dir = Path(__file__).resolve().parent
    data_collection_dir = script_dir.parent
    backend_path = data_collection_dir.parent.parent
    project_root = backend_path.parent

    default_input_path_script = script_dir / "collated_financials_mapped.csv"
    default_input_path_data_collection = (
        data_collection_dir / "collated_financials_mapped.csv"
    )
    default_mapping_rules_path = (
        data_collection_dir / "config" / "financial_mapping_rules.json"
    )

    load_dotenv(project_root / ".env")
    load_dotenv(backend_path / ".env")

    if args.database_url:
        os.environ["DATABASE_URL"] = args.database_url

    if str(backend_path) not in sys.path:
        sys.path.insert(0, str(backend_path))

    entities_module = importlib.import_module("app.dataCollection.entities.Financial")
    Financial = entities_module.Financial
    FinancialStatement = entities_module.FinancialStatement

    models_module = importlib.import_module("app.dataCollection.models")
    COUNTRY_MODELS = models_module.COUNTRY_MODELS

    repository_module = importlib.import_module(
        "app.dataCollection.repositories.financialRepository"
    )
    FinancialRepository = repository_module.FinancialRepository

    if args.input:
        input_path = Path(args.input).expanduser().resolve()
    elif default_input_path_script.exists():
        input_path = default_input_path_script.resolve()
    else:
        input_path = default_input_path_data_collection.resolve()

    mapping_rules_path = (
        Path(args.mapping_rules).expanduser().resolve()
        if args.mapping_rules
        else default_mapping_rules_path.resolve()
    )

    if not input_path.exists():
        logger.error("Input CSV not found: %s", input_path)
        return 1
    if not mapping_rules_path.exists():
        logger.error("Mapping rules not found: %s", mapping_rules_path)
        return 1

    header = list(pd.read_csv(input_path, nrows=0).columns)
    missing_ids = [c for c in ID_COLUMNS if c not in header]
    if missing_ids:
        logger.error("CSV missing required id columns: %s", missing_ids)
        return 1

    feature_map, unknown_features, ambiguous_features = build_feature_statement_map(
        header_columns=header,
        mapping_rules_path=mapping_rules_path,
    )

    logger.info("Input columns: %d", len(header))
    logger.info("Mapped feature columns: %d", len(feature_map))
    logger.info("Unknown feature columns: %d", len(unknown_features))
    logger.info("Ambiguous feature columns: %d", len(ambiguous_features))

    if unknown_features:
        logger.warning("Unknown feature examples: %s", unknown_features[:10])
    if ambiguous_features:
        logger.warning("Ambiguous feature examples: %s", ambiguous_features[:10])

    usecols = list(ID_COLUMNS) + sorted(feature_map.keys())

    selected_countries = _parse_country_filter(args.countries)
    supported_countries = set(COUNTRY_MODELS.keys())

    if args.max_companies is not None and args.max_companies <= 0:
        logger.error("--max-companies must be greater than 0 when provided.")
        return 1

    session = None
    repository = None
    if not args.dry_run:
        db_module = importlib.import_module("app.db.session")
        SessionLocal = db_module.SessionLocal
        init_db = db_module.init_db

        init_db()
        session = SessionLocal()
        repository = FinancialRepository(session)

        if args.truncate_first:
            logger.warning("--truncate-first enabled: clearing all country long-form tables.")
            dialect_name = (
                session.bind.dialect.name if session.bind is not None else "unknown"
            )
            total_existing_company_years = 0
            total_existing_line_items = 0
            all_table_names = []

            for country_name, (CompanyYear, LineItem) in COUNTRY_MODELS.items():
                existing_company_years = session.query(CompanyYear).count()
                existing_line_items = session.query(LineItem).count()
                total_existing_company_years += existing_company_years
                total_existing_line_items += existing_line_items
                all_table_names.append(CompanyYear.__tablename__)
                all_table_names.append(LineItem.__tablename__)
                logger.info(
                    "truncate %s: company_years=%d line_items=%d",
                    country_name,
                    existing_company_years,
                    existing_line_items,
                )

            if dialect_name == "postgresql":
                table_list_sql = ", ".join(all_table_names)
                session.connection().exec_driver_sql(
                    f"TRUNCATE TABLE {table_list_sql} RESTART IDENTITY CASCADE"
                )
                session.commit()
                logger.info(
                    "truncate summary: company_years=%d line_items=%d (identity restarted)",
                    total_existing_company_years,
                    total_existing_line_items,
                )
            else:
                for _, (CompanyYear, LineItem) in COUNTRY_MODELS.items():
                    session.query(LineItem).delete(synchronize_session=False)
                    session.query(CompanyYear).delete(synchronize_session=False)

                if dialect_name == "sqlite":
                    for table_name in all_table_names:
                        session.connection().exec_driver_sql(
                            "DELETE FROM sqlite_sequence WHERE name = ?",
                            (table_name,),
                        )

                session.commit()
                logger.info(
                    "truncate summary: company_years=%d line_items=%d (identity reset best-effort on %s)",
                    total_existing_company_years,
                    total_existing_line_items,
                    dialect_name,
                )
    elif args.truncate_first:
        logger.warning("--truncate-first ignored because --dry-run is enabled.")

    total_rows_seen = 0
    total_rows_processed = 0
    total_rows_skipped_bad = 0
    total_rows_skipped_country = 0
    total_rows_no_statements = 0
    total_rows_skipped_company_limit = 0
    total_financial_objects = 0
    total_saved_records = 0
    total_chunks = 0
    selected_companies = set()

    try:
        for chunk in pd.read_csv(
            input_path,
            usecols=usecols,
            chunksize=args.chunk_size,
            low_memory=False,
        ):
            if args.max_rows is not None and total_rows_seen >= args.max_rows:
                break

            total_chunks += 1
            chunk_rows = len(chunk)
            total_rows_seen += chunk_rows

            if args.max_rows is not None and total_rows_seen > args.max_rows:
                overflow = total_rows_seen - args.max_rows
                keep = chunk_rows - overflow
                chunk = chunk.head(keep)
                chunk_rows = len(chunk)
                total_rows_seen = args.max_rows

            if chunk_rows == 0:
                continue

            columns = list(chunk.columns)
            idx_map = {name: i for i, name in enumerate(columns)}

            financials_batch = []

            for values in chunk.itertuples(index=False, name=None):
                country = _normalize_text(values[idx_map["country"]]).replace("_", " ")
                stock_code = _normalize_text(values[idx_map["stock_code"]])
                stock_name = _normalize_text(values[idx_map["stock_name"]])
                fiscal_year = _to_int_or_none(values[idx_map["fiscal_year"]])

                if selected_countries and country not in selected_countries:
                    total_rows_skipped_country += 1
                    continue

                if country not in supported_countries:
                    total_rows_skipped_country += 1
                    continue

                if not country or not stock_code or not stock_name or fiscal_year is None:
                    total_rows_skipped_bad += 1
                    continue

                company_key = (country, stock_code)
                if args.max_companies is not None and company_key not in selected_companies:
                    if len(selected_companies) >= args.max_companies:
                        total_rows_skipped_company_limit += 1
                        continue
                    selected_companies.add(company_key)

                items_by_statement: Dict[str, Dict[str, float]] = {
                    "balance_sheet": {},
                    "income_statement": {},
                    "cashflow": {},
                }

                for feature, statement_name in feature_map.items():
                    raw_value = values[idx_map[feature]]
                    numeric_value = _to_float_or_none(raw_value)
                    if numeric_value is None:
                        continue
                    items_by_statement[statement_name][feature] = numeric_value

                report_date = f"{fiscal_year}-12-31"

                balance_stmt = None
                income_stmt = None
                cashflow_stmt = None

                if items_by_statement["balance_sheet"]:
                    balance_stmt = FinancialStatement(
                        statement_type="balance_sheet",
                        report_date=report_date,
                        fiscal_year=fiscal_year,
                        items=items_by_statement["balance_sheet"],
                    )

                if items_by_statement["income_statement"]:
                    income_stmt = FinancialStatement(
                        statement_type="income_statement",
                        report_date=report_date,
                        fiscal_year=fiscal_year,
                        items=items_by_statement["income_statement"],
                    )

                if items_by_statement["cashflow"]:
                    cashflow_stmt = FinancialStatement(
                        statement_type="cashflow",
                        report_date=report_date,
                        fiscal_year=fiscal_year,
                        items=items_by_statement["cashflow"],
                    )

                if not any([balance_stmt, income_stmt, cashflow_stmt]):
                    total_rows_no_statements += 1
                    continue

                financials_batch.append(
                    Financial(
                        stock_code=stock_code,
                        stock_name=stock_name,
                        country=country,
                        fiscal_year=fiscal_year,
                        balance_sheet=balance_stmt,
                        income_statement=income_stmt,
                        cashflow=cashflow_stmt,
                    )
                )

            total_rows_processed += chunk_rows
            total_financial_objects += len(financials_batch)

            if args.dry_run:
                if total_chunks % args.report_every == 0:
                    logger.info(
                        "[dry-run] chunks=%d rows_seen=%d rows_effective=%d financial_objects=%d",
                        total_chunks,
                        total_rows_seen,
                        total_rows_processed,
                        total_financial_objects,
                    )
                continue

            if repository is not None and financials_batch:
                saved = repository.save_batch_filings(financials_batch)
                total_saved_records += len(saved)

            if total_chunks % args.report_every == 0:
                logger.info(
                    "chunks=%d rows_seen=%d rows_effective=%d financial_objects=%d saved_records=%d",
                    total_chunks,
                    total_rows_seen,
                    total_rows_processed,
                    total_financial_objects,
                    total_saved_records,
                )

    except KeyboardInterrupt:
        logger.warning("Interrupted by user.")
        return 130
    finally:
        if session is not None:
            session.close()

    logger.info("Import finished.")
    logger.info("rows_seen=%d", total_rows_seen)
    logger.info("rows_effective=%d", total_rows_processed)
    logger.info("rows_skipped_bad=%d", total_rows_skipped_bad)
    logger.info("rows_skipped_country=%d", total_rows_skipped_country)
    logger.info("rows_skipped_company_limit=%d", total_rows_skipped_company_limit)
    logger.info("rows_no_statements=%d", total_rows_no_statements)
    logger.info("selected_companies=%d", len(selected_companies))
    logger.info("financial_objects=%d", total_financial_objects)
    logger.info("saved_records=%d", total_saved_records if not args.dry_run else 0)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
