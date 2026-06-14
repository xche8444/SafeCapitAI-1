"""Mapping engine - apply financial mapping rules and formula-based filling"""

import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from comp5703_dataCollection.entities import FinancialStatement


class MappingEngine:
    """
    Financial mapping engine
    
    Apply mapping rules (aliases, formulas) for data filling and normalization
    Wraps logic from original collate_financials_with_mapping.py
    """
    
    def __init__(self, mapping_rules_path: Optional[str] = None):
        """
        Initialize with mapping rules file
        
        Args:
            mapping_rules_path: path to mapping rules JSON; auto-discovered if None
        """
        if mapping_rules_path is None:
            mapping_rules_path = self._find_mapping_rules()
        self.mapping_rules = self._load_mapping_rules(mapping_rules_path)
    
    @staticmethod
    def _find_mapping_rules() -> str:
        """
        Auto-discover financial_mapping_rules.json
        Lookup priority: dataCollection/config > project root > backend directory
        """
        candidates = [
            Path(__file__).parent.parent / "config" / "financial_mapping_rules.json",
            Path(__file__).parent.parent.parent.parent / "financial_mapping_rules.json",
            Path(__file__).parent.parent.parent.parent.parent / "backend" / "financial_mapping_rules.json",
            Path.cwd() / "financial_mapping_rules.json",
        ]
        
        for path in candidates:
            if path.exists():
                return str(path.resolve())
        
        raise FileNotFoundError(
            "financial_mapping_rules.json not found. Please place it in one of these locations:\n"
            "  1. backend/app/dataCollection/config/financial_mapping_rules.json [recommended]\n"
            "  2. project root/financial_mapping_rules.json\n"
            "  3. backend/financial_mapping_rules.json\n"
            "  4. current working directory/financial_mapping_rules.json"
        )
    
    @staticmethod
    def _load_mapping_rules(path: str) -> Dict:
        """Load mapping rules JSON file"""
        path_obj = Path(path).expanduser().resolve()
        
        if not path_obj.exists():
            raise FileNotFoundError(f"Mapping rules file not found: {path}")
        
        with open(path_obj, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        return data
    
    def get_statement_rules(self, statement_type: str) -> Dict:
        """
        Get rules for a specific statement type
        
        Args:
            statement_type: "balance_sheet" | "income_statement" | "cashflow"
            
        Returns:
            rule dictionary for this statement type
        """
        # Mapping file may use "cash_flow" instead of "cashflow"
        key = statement_type if statement_type != "cashflow" else "cash_flow"
        
        if key not in self.mapping_rules:
            return {}
        
        return self.mapping_rules[key]
    
    def apply_formulas(
        self,
        statement: FinancialStatement,
    ) -> Tuple[FinancialStatement, List[dict]]:
        """
        Apply formulas to fill missing financial data
        
        Args:
            statement: financial statement
            
        Returns:
            Tuple[updated statement, applied rule list]
        """
        rules = self.get_statement_rules(statement.statement_type)
        rule_list = rules.get("rule_list", [])
        applied_rules = []
        
        for rule in rule_list:
            target = rule.get("target")
            if not target:
                continue
            
            # Skip if target field already exists
            if target in statement.items and statement.items[target] is not None:
                continue
            
            # Try formula calculation
            options = rule.get("options", [])
            for option in options:
                deps = option.get("dependencies", [])
                expr = option.get("python_expr")
                
                # Check whether all dependencies are available
                if not deps or not expr:
                    continue
                
                if not all(dep in statement.items and statement.items[dep] is not None for dep in deps):
                    continue
                
                # Try executing formula
                try:
                    result = self._eval_formula(expr, statement.items)
                    
                    if result is not None:
                        statement.items[target] = result
                        applied_rules.append({
                            "target": target,
                            "dependencies": deps,
                            "formula": expr,
                        })
                        break  # Stop at the first successful option
                
                except Exception as e:
                    # Formula execution failed; continue to next option
                    continue
        
        return statement, applied_rules
    
    @staticmethod
    def _eval_formula(expr: str, items: Dict[str, Optional[float]]) -> Optional[float]:
        """
        Safely execute financial formula
        
        Args:
            expr: Python expression using c[...] to access items
            items: item dictionary (may contain None values)
            
        Returns:
            calculation result
        """
        # Build a safe execution environment
        safe_globals = {
            "__builtins__": {},
            "ABS": abs,
            "abs": abs,
        }
        
        # c is a special variable representing current-row data
        safe_locals = {"c": items}
        
        try:
            code = compile(expr, "<formula>", "eval")
            result = eval(code, safe_globals, safe_locals)
            
            # Validate result is numeric
            if isinstance(result, (int, float)):
                return float(result)
            
            return None
        
        except Exception:
            return None
    
    def apply_all_rules(
        self,
        financial,
    ) -> Tuple[object, Dict[str, int]]:
        """
        Apply all mapping rules to one Financial object
        
        Args:
            financial: Financial object
            
        Returns:
            Tuple[updated Financial object, stats dictionary]
        """
        stats = {
            "formulas_applied": 0,
            "statements_processed": 0,
        }
        
        # Process balance sheet
        if financial.balance_sheet:
            financial.balance_sheet, rules = self.apply_formulas(financial.balance_sheet)
            stats["formulas_applied"] += len(rules)
            stats["statements_processed"] += 1
        
        # Process income statement
        if financial.income_statement:
            financial.income_statement, rules = self.apply_formulas(financial.income_statement)
            stats["formulas_applied"] += len(rules)
            stats["statements_processed"] += 1
        
        # Process cashflow statement
        if financial.cashflow:
            financial.cashflow, rules = self.apply_formulas(financial.cashflow)
            stats["formulas_applied"] += len(rules)
            stats["statements_processed"] += 1
        
        return financial, stats
    
    def apply_all_to_batch(
        self,
        financials_list: List,
    ) -> Tuple[List, Dict[str, int]]:
        """
        Apply rules in batch
        
        Args:
            financials_list: list of Financial objects
            
        Returns:
            Tuple[processed list, aggregate stats]
        """
        total_stats = {
            "total_processed": 0,
            "total_formulas_applied": 0,
            "statements_processed": 0,
        }
        
        for financial in financials_list:
            financial, stats = self.apply_all_rules(financial)
            total_stats["total_processed"] += 1
            total_stats["total_formulas_applied"] += stats["formulas_applied"]
            total_stats["statements_processed"] += stats["statements_processed"]
        
        return financials_list, total_stats
