"""Financial transformer - format normalization"""

from typing import Dict, List, Optional

from comp5703_dataCollection.entities import FinancialStatement


class FinancialTransformer:
    """
    Financial data format transformer
    
    Primarily used for data validation/prep to ensure consistent input format
    Wraps part of the original uniform_financial_transform.py logic
    """
    
    @staticmethod
    def validate_statement(statement: FinancialStatement) -> bool:
        """
        Validate basic integrity of a financial statement
        
        Args:
            statement: financial statement
            
        Returns:
            whether valid
        """
        if not statement:
            return False
        
        if not statement.report_date or not statement.statement_type:
            return False
        
        if not statement.items or len(statement.items) == 0:
            return False
        
        return True
    
    @staticmethod
    def fill_missing_values(items: Dict[str, Optional[float]]) -> Dict[str, Optional[float]]:
        """
        Handle missing values (keep as None)
        
        Args:
            items: item dictionary
            
        Returns:
            Processed item dictionary
        """
        # Current stage only validates and does not fill values
        # Value filling is handled by mappingEngine
        return {k: v for k, v in items.items() if v is not None}
    
    @staticmethod
    def prepare_for_db(statement: FinancialStatement) -> Dict:
        """
        Prepare data for persistence
        
        Args:
            statement: financial statement
            
        Returns:
            Dictionary format ready for direct persistence
        """
        return {
            "statement_type": statement.statement_type,
            "report_date": statement.report_date,
            "fiscal_year": statement.fiscal_year,
            "items": statement.items,  # stored as JSON
        }


class FinancialTransformerService:
    """
    Financial transformation service
    
    Responsible for the full data transformation flow
    """
    
    def __init__(self):
        self.transformer = FinancialTransformer()
    
    def transform_financials(self, financials_list: List) -> List:
        """
        Transform a list of financial data
        
        Args:
            financials_list: list of Financial objects
            
        Returns:
            list of transformed Financial objects
        """
        valid_financials = []
        
        for financial in financials_list:
            if self._is_valid_financial(financial):
                valid_financials.append(financial)
        
        return valid_financials
    
    def _is_valid_financial(self, financial) -> bool:
        """Check validity of Financial object"""
        if not financial.has_any_statement():
            return False
        
        if not financial.stock_code or not financial.stock_name or not financial.country:
            return False
        
        if financial.fiscal_year <= 0:
            return False
        
        return True
    
    def prepare_for_mapping(self, financial) -> Dict:
        """
        Prepare data for mapping engine
        
        Args:
            financial: Financial object
            
        Returns:
            prepared data dictionary
        """
        return {
            "stock_code": financial.stock_code,
            "stock_name": financial.stock_name,
            "country": financial.country,
            "fiscal_year": financial.fiscal_year,
            "balance_sheet": self.transformer.prepare_for_db(financial.balance_sheet) if financial.balance_sheet else None,
            "income_statement": self.transformer.prepare_for_db(financial.income_statement) if financial.income_statement else None,
            "cashflow": self.transformer.prepare_for_db(financial.cashflow) if financial.cashflow else None,
        }
