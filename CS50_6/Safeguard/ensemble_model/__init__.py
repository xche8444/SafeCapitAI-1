"""
ensemble_model — lightweight stacking ensemble for Safeguard AI.

Reuses pre-trained Safeguard models as fixed sub-models:
  - context_predictor_{interval}.pkl  (technical context, already trained)
  - VADER / FinBERT sentiment scores  (rule-based, no retraining needed)
  - FundamentalsModel                 (trained here, 8 features)

Only the FundamentalsModel (OOF) and Meta-Learner need to be trained.

Public API
----------
from ensemble_model.predict import predict_for_ticker
from ensemble_model.train   import main as train
from ensemble_model.meta_learner import EnsembleMetaLearner
"""
