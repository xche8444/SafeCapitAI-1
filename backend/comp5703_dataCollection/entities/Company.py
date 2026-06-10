"""Company model"""

from dataclasses import dataclass
from typing import Optional


@dataclass
class Company:
    """
    Company data model
    
    Represents a company with its market information
    """
    symbol: str  # Yahoo ticker symbol
    company_name: str
    country: str
    region_code: str  # Yahoo region code (e.g., 'us', 'gb', 'jp')
    exchange: Optional[str] = None
    quote_type: Optional[str] = None
    currency: Optional[str] = None
    market: Optional[str] = None
    
    def to_dict(self) -> dict:
        """Convert to dictionary"""
        return self.__dict__
