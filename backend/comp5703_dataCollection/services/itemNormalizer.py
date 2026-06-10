"""Item normalizer - item-name normalization"""

import re
from typing import Dict, List, Optional, Tuple

import pandas as pd

from comp5703_dataCollection.entities import FinancialStatement


# Exact override rules (from original script)
ITEM_NAME_EXACT_OVERRIDES = {
    "CashFlowsfromusedinOperatingActivitiesDirect": "cash_flows_from_used_in_operating_activities_direct",
    "ClassesofCashPayments": "classes_of_cash_payments",
    "ClassesofCashReceiptsfromOperatingActivities": "classes_of_cash_receipts_from_operating_activities",
    "FinancialAssetsDesignatedasFairValueThroughProfitorLossTotal": (
        "financial_assets_designated_as_fair_value_through_profit_or_loss_total"
    ),
    "InvestmentinFinancialAssets": "investment_in_financial_assets",
    "InvestmentsinAssociatesatCost": "investments_in_associates_at_cost",
    "InvestmentsinJointVenturesatCost": "investments_in_joint_ventures_at_cost",
    "InvestmentsinSubsidiariesatCost": "investments_in_subsidiaries_at_cost",
    "LiabilitiesHeldforSaleNonCurrent": "liabilities_held_for_sale_non_current",
    "OtherCashPaymentsfromOperatingActivities": "other_cash_payments_from_operating_activities",
    "OtherCashReceiptsfromOperatingActivities": "other_cash_receipts_from_operating_activities",
    "OtherGandA": "other_g_and_a",
    "OtherunderPreferredStockDividend": "other_under_preferred_stock_dividend",
    "PaymentsonBehalfofEmployees": "payments_on_behalf_of_employees",
    "PaymentstoSuppliersforGoodsandServices": "payments_to_suppliers_for_goods_and_services",
    "PensionandOtherPostRetirementBenefitPlansCurrent": (
        "pension_and_other_post_retirement_benefit_plans_current"
    ),
    "ProvisionandWriteOffofAssets": "provision_and_write_off_of_assets",
    "ReceiptsfromCustomers": "receipts_from_customers",
    "ReceiptsfromGovernmentGrants": "receipts_from_government_grants",
    "RestructuringAndMergernAcquisition": "restructuring_and_merger_and_acquisition",
    "TradeandOtherPayablesNonCurrent": "trade_and_other_payables_non_current",
}

# Token fix rules
ITEM_TOKEN_FIXES: List[Tuple[str, str]] = [
    ("Availto", "AvailTo"),
    ("Behalfof", "BehalfOf"),
    ("Classesof", "ClassesOf"),
    ("Designatedas", "DesignatedAs"),
    ("GandA", "GAndA"),
    ("Heldfor", "HeldFor"),
    ("Investmentin", "InvestmentIn"),
    ("Investmentsin", "InvestmentsIn"),
    ("Mergern", "MergerAnd"),
    ("Otherunder", "OtherUnder"),
    ("Paymentson", "PaymentsOn"),
    ("Paymentsto", "PaymentsTo"),
    ("Pensionand", "PensionAnd"),
    ("Profitor", "ProfitOr"),
    ("Provisionand", "ProvisionAnd"),
    ("Receiptsfrom", "ReceiptsFrom"),
    ("Tradeand", "TradeAnd"),
    ("WriteOffof", "WriteOffOf"),
    ("fromusedin", "FromUsedIn"),
]


class ItemNormalizer:
    """
    Item name normalizer
    
    Convert item names from CamelCase to snake_case
    Wraps part of the logic from original scripts collect_item_names.py + uniform_financial_transform.py
    """
    
    @staticmethod
    def camel_to_snake(text: str) -> str:
        """Convert CamelCase to snake_case"""
        text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", text)
        text = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", text)
        text = re.sub(r"_+", "_", text)
        return text.strip("_").lower()
    
    @staticmethod
    def canonicalize_item_name(item_name: str) -> Optional[str]:
        """
        Normalize item name
        
        Args:
            item_name: raw item name
            
        Returns:
            normalized item name (snake_case)
        """
        if not item_name or (isinstance(item_name, float) and pd.isna(item_name)):
            return None
        
        item_name = str(item_name).strip()
        
        # Check exact overrides
        if item_name in ITEM_NAME_EXACT_OVERRIDES:
            return ITEM_NAME_EXACT_OVERRIDES[item_name]
        
        # Apply token fixes
        fixed = item_name
        for src, dst in ITEM_TOKEN_FIXES:
            fixed = fixed.replace(src, dst)
        
        # Convert to snake_case
        return ItemNormalizer.camel_to_snake(fixed)
    
    def normalize_statement(self, statement: FinancialStatement) -> FinancialStatement:
        """
        Normalize all item names in one financial statement
        
        Args:
            statement: raw financial statement
            
        Returns:
            normalized financial statement
        """
        normalized_items = {}
        
        for item_name, value in statement.items.items():
            canonical_name = self.canonicalize_item_name(item_name)
            if canonical_name:
                # If multiple values map to the same normalized key, keep the first one (or optionally sum)
                if canonical_name not in normalized_items:
                    normalized_items[canonical_name] = value
        
        statement.items = normalized_items
        return statement
    
    def normalize_all(self, financials_list: List) -> List:
        """
        Normalize a batch of financial data
        
        Args:
            financials_list: list of Financial objects
            
        Returns:
            list of normalized Financial objects
        """
        for financial in financials_list:
            if financial.balance_sheet:
                financial.balance_sheet = self.normalize_statement(financial.balance_sheet)
            if financial.income_statement:
                financial.income_statement = self.normalize_statement(financial.income_statement)
            if financial.cashflow:
                financial.cashflow = self.normalize_statement(financial.cashflow)
        
        return financials_list
