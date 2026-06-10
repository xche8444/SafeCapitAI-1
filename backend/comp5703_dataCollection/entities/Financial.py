"""Financial statement models"""

from dataclasses import dataclass, field
from typing import Dict, Optional


@dataclass
class FinancialStatement:
    """
    Financial statement data model
    
    Represents a single financial statement (balance sheet, income statement, or cash flow)
    """
    statement_type: str  # "balance_sheet" | "income_statement" | "cashflow"
    report_date: str  # YYYY-MM-DD format
    fiscal_year: int
    items: Dict[str, Optional[float]] = field(default_factory=dict)  # canonical_item_name -> value


@dataclass
class Financial:
    """
    Complete financial data bundle
    
    Represents all financial statements for a company in a specific fiscal year
    """
    stock_code: str
    stock_name: str
    country: str
    fiscal_year: int
    balance_sheet: Optional[FinancialStatement] = None
    income_statement: Optional[FinancialStatement] = None
    cashflow: Optional[FinancialStatement] = None
    
    def has_any_statement(self) -> bool:
        """Check if at least one statement exists"""
        return any([self.balance_sheet, self.income_statement, self.cashflow])
    
    def to_dict(self) -> dict:
        """Convert to dictionary for serialization"""
        return {
            "stock_code": self.stock_code,
            "stock_name": self.stock_name,
            "country": self.country,
            "fiscal_year": self.fiscal_year,
            "balance_sheet": self.balance_sheet.__dict__ if self.balance_sheet else None,
            "income_statement": self.income_statement.__dict__ if self.income_statement else None,
            "cashflow": self.cashflow.__dict__ if self.cashflow else None,
        }
