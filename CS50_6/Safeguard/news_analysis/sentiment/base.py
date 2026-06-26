"""
base.py — Abstract interface for score_text()
"""
from abc import ABC, abstractmethod

class SentimentModelBase(ABC):
    @abstractmethod
    def score_text(self, text: str) -> dict:
        """
        Input text, returns sentiment score information.
        """
        pass
