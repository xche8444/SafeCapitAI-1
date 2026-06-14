"""SQLAlchemy ORM models for data collection — per-country tables"""

from datetime import datetime, timezone
from typing import Dict, Tuple, Type

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, mapped_column


class Base(DeclarativeBase):
    pass


COUNTRY_LIST = [
    "Australia",
    "Brazil",
    "Canada",
    "China",
    "France",
    "Germany",
    "Hong Kong",
    "India",
    "Italy",
    "Japan",
    "Mexico",
    "Netherlands",
    "Saudi Arabia",
    "Singapore",
    "South Africa",
    "South Korea",
    "Spain",
    "Switzerland",
    "Turkey",
    "United Arab Emirates",
    "United Kingdom",
    "United States",
]


def _country_to_prefix(country: str) -> str:
    return country.lower().replace(" ", "_")


def _make_country_models(country: str) -> Tuple[Type, Type]:
    """Generate (CompanyYear, LineItem) ORM classes for one country."""
    prefix = _country_to_prefix(country)
    cy_table = f"{prefix}_company_years"
    li_table = f"{prefix}_line_items"

    CompanyYear = type(
        f"{prefix}_CompanyYear",
        (Base,),
        {
            "__tablename__": cy_table,
            "__table_args__": (
                UniqueConstraint(
                    "stock_code", "fiscal_year", "financial_table",
                    name=f"uq_{prefix}_cy",
                ),
            ),
            "id": mapped_column(Integer, primary_key=True, autoincrement=True),
            "country": mapped_column(String(64), index=True),
            "stock_code": mapped_column(String(32), index=True),
            "stock_name": mapped_column(String(255)),
            "fiscal_year": mapped_column(Integer, index=True),
            "financial_table": mapped_column(String(32), index=True),
            "created_at": mapped_column(
                DateTime(timezone=True),
                default=lambda: datetime.now(timezone.utc),
            ),
        },
    )

    LineItem = type(
        f"{prefix}_LineItem",
        (Base,),
        {
            "__tablename__": li_table,
            "id": mapped_column(Integer, primary_key=True, autoincrement=True),
            "company_year_id": mapped_column(
                Integer, ForeignKey(f"{cy_table}.id"), index=True,
            ),
            "feature": mapped_column(String(255), index=True),
            "value": mapped_column(Float, nullable=True),
        },
    )

    return CompanyYear, LineItem


COUNTRY_MODELS: Dict[str, Tuple[Type, Type]] = {}
for _c in COUNTRY_LIST:
    COUNTRY_MODELS[_c] = _make_country_models(_c)


def get_models_for_country(country: str) -> Tuple[Type, Type]:
    """Return (CompanyYear, LineItem) ORM classes for a country."""
    country = country.replace("_", " ")
    if country not in COUNTRY_MODELS:
        raise ValueError(
            f"Country '{country}' not supported. "
            f"Available: {list(COUNTRY_MODELS.keys())}"
        )
    return COUNTRY_MODELS[country]


class MissingFinancialStatus(Base):
    """Track per-country/per-company/per-year missing statement status."""

    __tablename__ = "missing_financial_status"
    __table_args__ = (
        UniqueConstraint(
            "country", "fiscal_year", "stock_code",
            name="uq_missing_financial_status_country_year_stock",
        ),
    )

    id = mapped_column(Integer, primary_key=True, autoincrement=True)
    country = mapped_column(String(64), index=True)
    fiscal_year = mapped_column(Integer, index=True)
    stock_code = mapped_column(String(32), index=True)

    balance_sheet_missing = mapped_column(Boolean, default=False)
    income_statement_missing = mapped_column(Boolean, default=False)
    cash_flow_missing = mapped_column(Boolean, default=False)

    # Record-only status; current policy uses "missing" and does not drive skip logic.
    status = mapped_column(String(32), index=True)
    error_category = mapped_column(String(64), nullable=True)
    retry_after = mapped_column(DateTime(timezone=True), nullable=True, index=True)

    created_at = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
