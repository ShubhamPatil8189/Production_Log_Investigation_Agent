import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import LabelEncoder, StandardScaler
from typing import Tuple, List, Dict
import logging

logger = logging.getLogger(__name__)


def build_feature_matrix(df: pd.DataFrame) -> Tuple[np.ndarray, List[str]]:
    """
    Extract numerical features for Isolation Forest from a log DataFrame.

    Features per log entry:
    - Level severity score (0–4)
    - Message length
    - Has exception/error keywords
    - Has stack trace indicator
    - Time delta from previous log (seconds)
    - Hour of day
    - Service frequency rank
    """
    features = pd.DataFrame()
    feature_names = []

    # 1. Log level severity
    level_map = {"DEBUG": 0, "INFO": 1, "UNKNOWN": 1, "WARNING": 2, "ERROR": 3, "CRITICAL": 4}
    features["level_score"] = df["level"].map(level_map).fillna(1).astype(float)
    feature_names.append("level_score")

    # 2. Message length
    features["msg_length"] = df["message"].str.len().fillna(0).astype(float)
    feature_names.append("msg_length")

    # 3. Exception / error keyword presence
    error_kws = r'exception|error|fail(?:ed|ure)?|crash|traceback|oom|killed|timeout|refused|unavailable'
    features["has_error_kw"] = df["message"].str.contains(
        error_kws, case=False, na=False, regex=True
    ).astype(float)
    feature_names.append("has_error_kw")

    # 4. Stack trace indicator
    stack_kws = r'at\s+[\w\.]+\(|File\s+"[^"]+",\s+line|Traceback\s+\(most recent'
    features["has_stacktrace"] = df["message"].str.contains(
        stack_kws, case=False, na=False, regex=True
    ).astype(float)
    feature_names.append("has_stacktrace")

    # 5. Time delta (seconds since previous log)
    if "timestamp" in df.columns and df["timestamp"].notna().sum() > 1:
        ts = pd.to_datetime(df["timestamp"], errors="coerce")
        deltas = ts.diff().dt.total_seconds().fillna(0).abs()
        deltas = deltas.clip(upper=3600)  # cap at 1 hour
        features["time_delta"] = deltas
        feature_names.append("time_delta")

    # 6. Hour of day (cyclic encoding)
    if "timestamp" in df.columns and df["timestamp"].notna().sum() > 0:
        ts = pd.to_datetime(df["timestamp"], errors="coerce")
        hour = ts.dt.hour.fillna(12).astype(float)
        features["hour_sin"] = np.sin(2 * np.pi * hour / 24)
        features["hour_cos"] = np.cos(2 * np.pi * hour / 24)
        feature_names += ["hour_sin", "hour_cos"]

    # 7. Service rarity (rare services → higher score)
    svc_counts = df["service"].value_counts()
    svc_rank = df["service"].map(svc_counts).fillna(1).astype(float)
    features["service_rarity"] = 1.0 / (svc_rank + 1)
    feature_names.append("service_rarity")

    # Fill any remaining NaN
    features = features.fillna(0)

    # Scale
    scaler = StandardScaler()
    X = scaler.fit_transform(features.values)

    return X, feature_names


def detect_anomalies(
    df: pd.DataFrame,
    contamination: float = 0.05
) -> Tuple[pd.DataFrame, np.ndarray]:
    """
    Run Isolation Forest on log features.
    Returns the DataFrame with `is_anomaly` and `anomaly_score` columns filled.
    Also returns the raw anomaly scores array.
    """
    if df.empty:
        return df, np.array([])

    X, feature_names = build_feature_matrix(df)
    logger.info(f"Running IsolationForest on {len(X)} samples with {len(feature_names)} features")

    # Adaptive contamination if dataset is small
    eff_contamination = min(contamination, max(0.01, len(df[df["level"].isin(["ERROR", "CRITICAL"])]) / max(len(df), 1)))
    eff_contamination = max(eff_contamination, 0.01)

    model = IsolationForest(
        n_estimators=200,
        contamination=eff_contamination,
        random_state=42,
        n_jobs=-1
    )
    model.fit(X)

    # -1 = anomaly, 1 = normal → map to bool
    preds = model.predict(X)
    scores = model.score_samples(X)  # more negative = more anomalous

    # Normalize scores to [0, 1] where 1 = most anomalous
    min_s, max_s = scores.min(), scores.max()
    if max_s > min_s:
        normalized_scores = 1.0 - (scores - min_s) / (max_s - min_s)
    else:
        normalized_scores = np.zeros_like(scores)

    df = df.copy()
    df["is_anomaly"] = preds == -1
    df["anomaly_score"] = normalized_scores

    anomaly_count = (preds == -1).sum()
    logger.info(f"Anomaly detection: {anomaly_count}/{len(df)} entries flagged ({anomaly_count/len(df)*100:.1f}%)")

    return df, normalized_scores
