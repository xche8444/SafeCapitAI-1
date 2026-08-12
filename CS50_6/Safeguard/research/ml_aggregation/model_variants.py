"""Pre-registered model variants; no future-period hyperparameter tuning."""

from __future__ import annotations

from .contracts import ModelVariantSpec


def fixed_model_variants(random_state: int = 5703) -> tuple[ModelVariantSpec, ...]:
    return (
        ModelVariantSpec("ridge_alpha_0_1", "ridge", {"alpha": 0.1}),
        ModelVariantSpec("ridge_alpha_1", "ridge", {"alpha": 1.0}),
        ModelVariantSpec("ridge_alpha_10", "ridge", {"alpha": 10.0}),
        ModelVariantSpec(
            "elastic_net_sparse",
            "elastic_net",
            {"alpha": 0.001, "l1_ratio": 0.7, "max_iter": 5000, "random_state": random_state},
        ),
        ModelVariantSpec(
            "elastic_net_balanced",
            "elastic_net",
            {"alpha": 0.001, "l1_ratio": 0.3, "max_iter": 5000, "random_state": random_state},
        ),
        ModelVariantSpec(
            "lightgbm_shallow",
            "lightgbm",
            {
                "objective": "huber",
                "n_estimators": 200,
                "learning_rate": 0.03,
                "num_leaves": 7,
                "max_depth": 3,
                "min_child_samples": 100,
                "subsample": 0.8,
                "colsample_bytree": 0.8,
                "reg_alpha": 1.0,
                "reg_lambda": 5.0,
                "random_state": random_state,
                "verbosity": -1,
            },
        ),
        ModelVariantSpec(
            "lightgbm_balanced",
            "lightgbm",
            {
                "objective": "huber",
                "n_estimators": 300,
                "learning_rate": 0.03,
                "num_leaves": 15,
                "max_depth": 5,
                "min_child_samples": 75,
                "subsample": 0.8,
                "colsample_bytree": 0.75,
                "reg_alpha": 0.5,
                "reg_lambda": 3.0,
                "random_state": random_state,
                "verbosity": -1,
            },
        ),
        ModelVariantSpec(
            "lightgbm_interaction",
            "lightgbm",
            {
                "objective": "huber",
                "n_estimators": 300,
                "learning_rate": 0.02,
                "num_leaves": 31,
                "max_depth": 6,
                "min_child_samples": 100,
                "subsample": 0.7,
                "colsample_bytree": 0.7,
                "reg_alpha": 1.0,
                "reg_lambda": 5.0,
                "random_state": random_state,
                "verbosity": -1,
            },
        ),
    )
