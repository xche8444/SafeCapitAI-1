"""
vader_model.py — Backup VADER implementation
"""
from .base import SentimentModelBase
from nltk.sentiment.vader import SentimentIntensityAnalyzer

class VaderModel(SentimentModelBase):
    def __init__(self):
        try:
            self.analyzer = SentimentIntensityAnalyzer()
        except LookupError:
            # vader_lexicon not present yet — fetch it once, then retry.
            # Without this the whole sentiment path (news/social/ensemble) breaks.
            import nltk
            nltk.download("vader_lexicon", quiet=True)
            self.analyzer = SentimentIntensityAnalyzer()

    def score_text(self, text: str) -> dict:
        """
        Use VADER model for sentiment analysis
        """
        if not text or not text.strip():
            return {
                "label": "neutral", 
                "score": 0.0, 
                "raw_probs": {"positive": 0.0, "negative": 0.0, "neutral": 1.0}
            }
            
        scores = self.analyzer.polarity_scores(text)
        
        pos = scores['pos']
        neg = scores['neg']
        neu = scores['neu']
        compound = scores['compound']
        
        if compound >= 0.05:
            label = "positive"
            conf = pos if pos > 0 else compound
        elif compound <= -0.05:
            label = "negative"
            conf = neg if neg > 0 else abs(compound)
        else:
            label = "neutral"
            conf = neu

        return {
            "label": label,
            "score": conf,
            "raw_probs": {
                "positive": pos,
                "negative": neg,
                "neutral": neu
            }
        }
