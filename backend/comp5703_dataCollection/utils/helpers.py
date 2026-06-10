"""Helper utilities for data collection"""

import logging
from datetime import datetime
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class SyncProgress:
    """
    Data sync progress tracking
    """
    
    def __init__(self):
        self.start_time: Optional[datetime] = None
        self.end_time: Optional[datetime] = None
        self.stats = {
            "countries_processed": 0,
            "companies_fetched": 0,
            "companies_failed": 0,
            "statements_processed": 0,
            "normalized_items": 0,
            "formulas_applied": 0,
            "data_saved": 0,
            "validation_issues": 0,
        }
    
    def start(self):
        """Start sync"""
        self.start_time = datetime.utcnow()
        logger.info(f"Data sync started at {self.start_time}")
    
    def end(self):
        """End sync"""
        self.end_time = datetime.utcnow()
        if self.start_time and self.end_time:
            duration = (self.end_time - self.start_time).total_seconds()
            logger.info(f"Data sync completed in {duration:.2f} seconds")
        else:
            logger.info("Data sync completed")
    
    def update(self, key: str, value: int = 1):
        """Update stats"""
        if key in self.stats:
            self.stats[key] += value
    
    def get_summary(self) -> Dict[str, Any]:
        """Get summary"""
        return {
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "duration_seconds": (self.end_time - self.start_time).total_seconds() if self.start_time and self.end_time else None,
            "stats": self.stats,
        }


def log_step(step_name: str, message: str = ""):
    """Record processing step"""
    msg = f"[{step_name}] {message}" if message else f"[{step_name}]"
    logger.info(msg)


def log_error(step_name: str, error: str):
    """Record error"""
    logger.error(f"[{step_name}] ERROR: {error}")
