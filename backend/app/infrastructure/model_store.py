"""Loads the trained model artifact (infrastructure layer).

The artifact is the joblib bundle written by notebooks/car_price_model.ipynb. Everything
the API needs to know about the model (valid years, known brands/models) is read from it,
so retraining never requires touching API code.
"""
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from app.core.exceptions import ModelUnavailableError

# Below this, the forest's own trees disagree with each other by more than half the point
# estimate — not a reliable-looking number, just where the RF pipeline's disagreement
# happens to average out. See PricePrediction.relative_spread.
HIGH_UNCERTAINTY_THRESHOLD = 0.5


@dataclass(frozen=True)
class PricePrediction:
    price_eur: float
    # Empirical range from the Random Forest's individual trees (10th/90th percentile of
    # their predictions), not the model's own algorithm-agnostic point estimate +/- a flat
    # percentage. None for a model type that doesn't expose per-tree predictions (e.g. if
    # this artifact was trained with HistGradientBoostingRegressor instead).
    low_eur: float | None
    high_eur: float | None
    relative_spread: float | None  # (high - low) / price_eur; a real confidence signal


@dataclass(frozen=True)
class PriceExplanation:
    """Exact Shapley attribution of the price over the car's attributes, in EUR.

    baseline_eur + sum(impacts_eur.values()) == the model's price for the car.
    """
    baseline_eur: float                 # what the model predicts when it knows none of the attributes
    impacts_eur: dict[str, float]       # attribute key -> EUR it adds to (or removes from) the baseline


# Model columns that together make up one user-facing attribute. brand and model are one
# attribute (a Golf's price is not separable from "Volkswagen"); the year/power columns
# differ between model files. Columns not listed here (e.g. the constant energy_label) are
# held at the car's own value and never get an impact.
_ATTRIBUTE_COLUMNS: dict[str, tuple[str, ...]] = {
    "brand_model": ("brand", "model"),
    "fuel": ("fuel",),
    "transmission": ("transmission",),
    "body": ("body",),
    "year": ("year", "car_age"),
    "mileage_km": ("mileage_km",),
    "num_options": ("num_options",),
    "power": ("power_kw", "power_pk"),
    "doors": ("doors",),
}


@dataclass(frozen=True)
class ModelArtifact:
    pipeline: Any                       # fitted sklearn Pipeline predicting log(price)
    categorical: tuple[str, ...]
    numeric: tuple[str, ...]
    categories: dict[str, tuple[str, ...]]  # values the encoder saw, per categorical column
    train_years: tuple[int, ...]
    median_options: int
    version: str

    def predict(self, features: pd.DataFrame) -> PricePrediction:
        """Predict in EUR (the model is trained on log(price)), plus an ensemble-based
        confidence range when the underlying model is a tree ensemble with individual
        estimators (Random Forest): the 400 trees rarely agree, and how much they disagree
        is a genuine measure of how little the model actually knows about this input — far
        more honest than a flat +/-10% band that looks the same whether the input is common
        or practically unseen in training. See notebooks/car_price_model.ipynb section 5 for
        where this came from: a nearly-new, low-mileage, manual-petrol BMW 3-Series (a rare
        combination in the training data) got a 400-tree spread from ~EUR 555 to EUR 161,000
        for the automatic variant — the point estimate alone looked confident; it wasn't.
        """
        X = features[[*self.categorical, *self.numeric]]
        price = float(np.exp(self.pipeline.predict(X)[0]))

        steps = list(getattr(self.pipeline, "named_steps", {}).values())
        pre, model = (steps[0], steps[-1]) if len(steps) > 1 else (None, None)
        estimators = getattr(model, "estimators_", None) if model is not None else None
        if not estimators or pre is None:
            return PricePrediction(price_eur=price, low_eur=None, high_eur=None, relative_spread=None)

        Xt = pre.transform(X)
        per_tree = np.array([np.exp(tree.predict(Xt))[0] for tree in estimators])
        low, high = (float(v) for v in np.percentile(per_tree, [10, 90]))
        relative_spread = (high - low) / price if price > 0 else None
        return PricePrediction(price_eur=price, low_eur=low, high_eur=high, relative_spread=relative_spread)

    def explain(self, features: pd.DataFrame) -> PriceExplanation | None:
        """Why this price? Exact Shapley values, computed from the model alone.

        Baseline = the car with every attribute blanked out (NaN). HistGradientBoosting handles
        missing values natively, so "attribute unknown" is a real input to it, and the baseline
        needs no training data stored in the artifact. For each of the ~9 attributes we average
        its marginal effect on the EUR price over every order in which attributes can be revealed,
        which needs only 2**9 = 512 predictions, done as one batch. The shap package is not used:
        its TreeExplainer doesn't support sklearn's HistGradientBoosting, and with this few
        attributes the exact computation is cheap.

        Returns None for model types where "attribute missing" isn't a meaningful input.
        """
        steps = getattr(self.pipeline, "named_steps", None)
        final = list(steps.values())[-1] if steps else None
        if final is None or not type(final).__name__.startswith("HistGradientBoosting"):
            return None

        columns = [*self.categorical, *self.numeric]
        X = features[columns].copy()
        X[list(self.numeric)] = X[list(self.numeric)].astype(float)  # so they can hold NaN

        groups = {
            name: [c for c in cols if c in columns]
            for name, cols in _ATTRIBUTE_COLUMNS.items()
        }
        groups = {name: cols for name, cols in groups.items() if cols}
        names = list(groups)
        g = len(names)

        coalitions = np.arange(1 << g)  # bit j set -> attribute j is "known"
        batch = pd.concat([X] * len(coalitions), ignore_index=True)
        for j, name in enumerate(names):
            unknown = ((coalitions >> j) & 1) == 0
            batch.loc[unknown, groups[name]] = np.nan
        price = np.exp(self.pipeline.predict(batch))

        factorial = [math.factorial(k) for k in range(g + 1)]
        impacts: dict[str, float] = {}
        for j, name in enumerate(names):
            without = coalitions[((coalitions >> j) & 1) == 0]
            size = np.array([bin(int(m)).count("1") for m in without])
            weight = np.array([factorial[k] * factorial[g - k - 1] / factorial[g] for k in size])
            impacts[name] = float(np.sum(weight * (price[without | (1 << j)] - price[without])))
        return PriceExplanation(baseline_eur=float(price[0]), impacts_eur=impacts)


def load_model_artifact(path: Path) -> ModelArtifact:
    if not path.is_file():
        raise ModelUnavailableError(f"Model file not found: {path}")
    bundle = joblib.load(path)
    pipeline = bundle["pipeline"]
    categorical = tuple(bundle["categorical"])
    # Step names differ per notebook (pre/cat for the forest and boosting models, prepare/text
    # for KNN), so go by position/type: the first step is the ColumnTransformer, and the
    # categorical encoder is the one with `categories_`.
    pre = next(iter(pipeline.named_steps.values()))
    encoder = next(
        t for t in pre.named_transformers_.values() if hasattr(t, "categories_")
    )
    return ModelArtifact(
        pipeline=pipeline,
        categorical=categorical,
        numeric=tuple(bundle["numeric"]),
        categories={
            col: tuple(str(v) for v in cats)
            for col, cats in zip(categorical, encoder.categories_, strict=True)
        },
        train_years=tuple(int(y) for y in bundle["train_years"]),
        median_options=int(bundle.get("median_options", 0)),
        version=path.stem,
    )
