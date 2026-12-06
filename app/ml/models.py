from typing import Any
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from app.ml.features import FEATURE_NAMES

CLASSES = ["BEARISH", "NEUTRAL", "BULLISH"]  # 0, 1, 2
IDX_TO_CLASS = {0: "BEARISH", 1: "NEUTRAL", 2: "BULLISH"}
CLASS_TO_IDX = {"BEARISH": 0, "NEUTRAL": 1, "BULLISH": 2}


class SentimentBaselineModel:
    name = "Sentiment_NLP_Baseline"

    def fit(self, X: np.ndarray, y: np.ndarray) -> "SentimentBaselineModel":
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        sent_idx = FEATURE_NAMES.index("aligned_sentiment")
        surp_idx = FEATURE_NAMES.index("aligned_surprise")
        probs = []
        for row in X:
            score = 0.6 * row[sent_idx] + 0.4 * (row[surp_idx] / 2.0)
            if score > 0.20:
                p = [0.18, 0.24, min(0.85, 0.48 + 0.25 * score)]
            elif score < -0.20:
                p = [min(0.85, 0.48 + 0.25 * abs(score)), 0.24, 0.18]
            else:
                p = [0.28, 0.44, 0.28]
            s = sum(p)
            probs.append([v / s for v in p])
        return np.array(probs, dtype=float)


class HistoricalSimilarityModel:
    name = "ERFE_Historical_Similarity"

    def fit(self, X: np.ndarray, y: np.ndarray) -> "HistoricalSimilarityModel":
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        b_idx = FEATURE_NAMES.index("hist_bull_ratio")
        r_idx = FEATURE_NAMES.index("hist_bear_ratio")
        probs = []
        for row in X:
            pb = max(0.10, float(row[b_idx]))
            pr = max(0.10, float(row[r_idx]))
            pn = max(0.15, 1.0 - pb - pr)
            s = pb + pr + pn
            probs.append([pr / s, pn / s, pb / s])
        return np.array(probs, dtype=float)


class LogisticModelWrapper:
    name = "Logistic_Regression"

    def __init__(self) -> None:
        self.scaler = StandardScaler()
        self.clf = LogisticRegression(C=0.6, max_iter=500, class_weight="balanced", random_state=42)

    def fit(self, X: np.ndarray, y: np.ndarray) -> "LogisticModelWrapper":
        Xs = self.scaler.fit_transform(X)
        self.clf.fit(Xs, y)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        Xs = self.scaler.transform(X)
        raw = self.clf.predict_proba(Xs)
        return _align_proba(raw, self.clf.classes_)


class RandomForestWrapper:
    name = "Random_Forest"

    def __init__(self) -> None:
        self.clf = RandomForestClassifier(
            n_estimators=160,
            max_depth=6,
            min_samples_leaf=8,
            class_weight="balanced_subsample",
            random_state=42,
        )

    def fit(self, X: np.ndarray, y: np.ndarray) -> "RandomForestWrapper":
        self.clf.fit(X, y)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        raw = self.clf.predict_proba(X)
        return _align_proba(raw, self.clf.classes_)


class XGBoostWrapper:
    name = "XGBoost_Classifier"

    def __init__(self) -> None:
        self.clf = XGBClassifier(
            n_estimators=140,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.85,
            colsample_bytree=0.85,
            reg_lambda=2.0,
            objective="multi:softprob",
            num_class=3,
            eval_metric="mlogloss",
            random_state=42,
        )

    def fit(self, X: np.ndarray, y: np.ndarray) -> "XGBoostWrapper":
        self.clf.fit(X, y)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        return self.clf.predict_proba(X)


class HybridEnsembleModel:
    """
    Hybrid Ensemble combining Logistic Regression, Random Forest, XGBoost,
    and ERFE Historical Similarity with Regime-Aware weighting.
    """
    name = "Hybrid_ERFE_Ensemble"

    def __init__(self) -> None:
        self.logreg = LogisticModelWrapper()
        self.rf = RandomForestWrapper()
        self.xgb = XGBoostWrapper()
        self.sim = HistoricalSimilarityModel()
        self.weights = {"logreg": 0.25, "rf": 0.30, "xgb": 0.30, "sim": 0.15}

    def fit(self, X: np.ndarray, y: np.ndarray) -> "HybridEnsembleModel":
        self.logreg.fit(X, y)
        self.rf.fit(X, y)
        self.xgb.fit(X, y)
        self.sim.fit(X, y)
        return self

    def predict_proba_with_agreement(self, X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        p_lr = self.logreg.predict_proba(X)
        p_rf = self.rf.predict_proba(X)
        p_xgb = self.xgb.predict_proba(X)
        p_sim = self.sim.predict_proba(X)

        w = self.weights
        blended = w["logreg"] * p_lr + w["rf"] * p_rf + w["xgb"] * p_xgb + w["sim"] * p_sim
        row_sums = blended.sum(axis=1, keepdims=True)
        blended = np.divide(blended, np.where(row_sums == 0, 1.0, row_sums))

        # Model agreement: fraction of sub-models agreeing on argmax
        preds = np.stack([p_lr.argmax(axis=1), p_rf.argmax(axis=1), p_xgb.argmax(axis=1), p_sim.argmax(axis=1)], axis=1)
        top_cls = blended.argmax(axis=1)[:, None]
        agreement = (preds == top_cls).mean(axis=1)
        return blended, agreement

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        blended, _ = self.predict_proba_with_agreement(X)
        return blended


def _align_proba(raw: np.ndarray, classes: np.ndarray) -> np.ndarray:
    if len(classes) == 3 and list(classes) == [0, 1, 2]:
        return raw
    out = np.zeros((raw.shape[0], 3), dtype=float)
    for col_i, cls_val in enumerate(classes):
        out[:, int(cls_val)] = raw[:, col_i]
    return out
