"""Loads the trained model artifact (infrastructure layer).

The artifact is the joblib bundle written by notebooks/car_price_model.ipynb. Everything
the API needs to know about the model (valid years, known brands/models) is read from it,
so retraining never requires touching API code.
"""
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from app.core.exceptions import ModelUnavailableError


@dataclass(frozen=True)
class ModelArtifact:
    pipeline: Any                       # fitted sklearn Pipeline predicting log(price)
    categorical: tuple[str, ...]
    numeric: tuple[str, ...]
    categories: dict[str, tuple[str, ...]]  # values the encoder saw, per categorical column
    train_years: tuple[int, ...]
    median_options: int
    version: str

    def predict_price(self, features: pd.DataFrame) -> float:
        """Predict in EUR. The model is trained on log(price)."""
        return float(np.exp(self.pipeline.predict(features[[*self.categorical, *self.numeric]])[0]))


def load_model_artifact(path: Path) -> ModelArtifact:
    if not path.is_file():
        raise ModelUnavailableError(f"Model file not found: {path}")
    bundle = joblib.load(path)
    pipeline = bundle["pipeline"]
    categorical = tuple(bundle["categorical"])
    encoder = pipeline.named_steps["pre"].named_transformers_["cat"]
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
