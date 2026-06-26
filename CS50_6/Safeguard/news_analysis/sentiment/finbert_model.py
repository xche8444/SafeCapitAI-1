"""
finbert_model.py — FinBERT implementation
"""
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from .base import SentimentModelBase

class FinBertModel(SentimentModelBase):
    def __init__(self):
        # The most commonly used financial fine-tuned BERT: ProsusAI/finbert
        model_name = "ProsusAI/finbert"
        self.tokenizer = AutoTokenizer.from_pretrained(model_name)
        self.model = AutoModelForSequenceClassification.from_pretrained(model_name)
        
        # Support Mac M-series chips (mps) or GPU acceleration
        self.device = torch.device('mps' if torch.backends.mps.is_available() else 'cuda' if torch.cuda.is_available() else 'cpu')
        self.model.to(self.device)

    def score_text(self, text: str) -> dict:
        """
        Use FinBERT model for sentiment analysis, outputs 3 classes + confidence
        """
        if not text or not text.strip():
            return {
                "label": "neutral", 
                "score": 0.0, 
                "raw_probs": {"positive": 0, "negative": 0, "neutral": 1}
            }
            
        # Truncate overly long text to the model's limit of 512
        inputs = self.tokenizer(text, return_tensors="pt", truncation=True, max_length=512)
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        
        with torch.no_grad():
            outputs = self.model(**inputs)
            # Use Softmax to calculate normalized probabilities
            probs = torch.nn.functional.softmax(outputs.logits, dim=-1)
            
        # ProsusAI/finbert output mapping: 0: positive, 1: negative, 2: neutral
        confidence, label_idx = torch.max(probs, dim=1)
        
        labels_map = {0: "positive", 1: "negative", 2: "neutral"}
        label = labels_map[label_idx.item()]
        
        return {
            "label": label,                    # e.g., 'positive'
            "score": confidence.item(),        # e.g., 0.9234
            "raw_probs": {
                "positive": probs[0][0].item(),
                "negative": probs[0][1].item(),
                "neutral":  probs[0][2].item()
            }
        }
