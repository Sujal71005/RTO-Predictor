from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.feature_engineering import (
    ALL_MODEL_FEATURES,
    CATEGORICAL_FEATURES,
    NUMERIC_FEATURES,
    OrderRecord,
    assign_order_value_band,
    build_point_in_time_training_dataframe,
    compute_order_value_bins,
)
from app.models.model_registry import ModelRegistry
from app.models.order import Order
from app.models.order_outcome import OrderOutcome
from app.models.seller import Seller, default_cost_assumptions


class PlattCalibratedPipeline:
    """
    Lightweight, version-safe Platt scaling (sigmoid calibration) wrapper around a
    fitted Scikit-learn Pipeline. Compatible across scikit-learn 1.4 through 1.10+.
    """

    def __init__(self, base_pipeline: Pipeline):
        self.base_pipeline = base_pipeline
        self.calibrator = LogisticRegression(C=1.0, solver="lbfgs")
        self.is_calibrated = False

    @staticmethod
    def _to_logit(probs: np.ndarray) -> np.ndarray:
        clipped = np.clip(probs, 1e-6, 1.0 - 1e-6)
        return np.log(clipped / (1.0 - clipped)).reshape(-1, 1)

    def fit_calibration(self, X_val: pd.DataFrame, y_val: np.ndarray) -> "PlattCalibratedPipeline":
        raw_probs = self.base_pipeline.predict_proba(X_val)[:, 1]
        if len(np.unique(y_val)) < 2 or len(y_val) < 10:
            self.is_calibrated = False
            return self
        self.calibrator.fit(self._to_logit(raw_probs), y_val)
        self.is_calibrated = True
        return self

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        raw = self.base_pipeline.predict_proba(X)
        if not self.is_calibrated:
            return raw
        cal_pos = self.calibrator.predict_proba(self._to_logit(raw[:, 1]))[:, 1]
        return np.column_stack([1.0 - cal_pos, cal_pos])

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


def _make_preprocessor() -> ColumnTransformer:
    numeric_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]
    )
    categorical_transformer = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        transformers=[
            ("num", numeric_transformer, NUMERIC_FEATURES),
            ("cat", categorical_transformer, CATEGORICAL_FEATURES),
        ]
    )


def _evaluate_predictions(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> Dict[str, Any]:
    y_pred = (y_prob >= threshold).astype(int)
    has_both_classes = len(np.unique(y_true)) == 2

    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = [int(x) for x in cm.ravel()]

    return {
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4) if has_both_classes else None,
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4) if has_both_classes else None,
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
        "confusion_matrix": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "threshold_used": threshold,
    }


def _calibration_summary(
    y_true: np.ndarray,
    uncalibrated_prob: np.ndarray,
    calibrated_prob: np.ndarray,
    calibration_applied: bool,
) -> Dict[str, Any]:
    raw_brier = round(float(brier_score_loss(y_true, uncalibrated_prob)), 4) if len(y_true) > 0 else None
    cal_brier = round(float(brier_score_loss(y_true, calibrated_prob)), 4) if len(y_true) > 0 else None
    active_prob = calibrated_prob if calibration_applied else uncalibrated_prob

    if len(y_true) < 10 or len(np.unique(y_true)) < 2:
        return {
            "method": "platt_sigmoid",
            "calibration_applied": calibration_applied,
            "uncalibrated_brier_score": raw_brier,
            "calibrated_brier_score": cal_brier,
            "brier_score": cal_brier if calibration_applied else raw_brier,
            "bins": [],
            "note": "Insufficient holdout samples for multi-bin calibration curve.",
        }

    n_bins = min(5, max(2, len(y_true) // 10))
    prob_true, prob_pred = calibration_curve(y_true, active_prob, n_bins=n_bins, strategy="quantile")
    bins = [
        {
            "mean_predicted_prob": round(float(p), 4),
            "observed_rto_rate": round(float(t), 4),
        }
        for t, p in zip(prob_true, prob_pred)
    ]
    return {
        "method": "platt_sigmoid",
        "calibration_applied": calibration_applied,
        "uncalibrated_brier_score": raw_brier,
        "calibrated_brier_score": cal_brier,
        "brier_score": cal_brier if calibration_applied else raw_brier,
        "bins": bins,
        "note": (
            "Platt sigmoid calibration improved (lowered) holdout Brier score and is active."
            if calibration_applied
            else "Uncalibrated probabilities had equal or lower holdout Brier score; raw model probabilities retained."
        ),
    }


def recommend_thresholds_from_costs(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    cost_assumptions: Dict[str, Any],
    is_synthetic_demo: bool,
) -> Dict[str, Any]:
    """
    Sweep candidate (low_threshold, high_threshold) pairs against holdout probabilities
    using the seller's real RTO cost and intervention cost assumptions to maximize
    expected net benefit while keeping flagged volume operationally practical.
    """
    per_rto_cost = (
        float(cost_assumptions.get("forward_shipping_cost", 75.0))
        + float(cost_assumptions.get("reverse_shipping_cost", 85.0))
        + float(cost_assumptions.get("packaging_cost", 25.0))
        + float(cost_assumptions.get("operational_handling_cost", 20.0))
    )
    med_cost = float(cost_assumptions.get("whatsapp_cost", 1.2))
    high_cost = float(cost_assumptions.get("manual_review_cost", 15.0))

    # Documented planning assumptions (must be validated in a real pilot)
    med_save_rate = 0.20
    high_save_rate = 0.45

    best_score = -1e18
    best_pair: Tuple[float, float] = (0.30, 0.60)
    best_stats: Dict[str, Any] = {}

    low_grid = [round(x, 2) for x in np.arange(0.15, 0.55, 0.05)]
    high_grid = [round(x, 2) for x in np.arange(0.35, 0.85, 0.05)]

    n = max(len(y_true), 1)
    for lo in low_grid:
        for hi in high_grid:
            if hi - lo < 0.15:
                continue
            med_mask = (y_prob >= lo) & (y_prob < hi)
            high_mask = y_prob >= hi

            # Keep operational review load bounded (avoid flagging >75% as HIGH)
            if high_mask.mean() > 0.75:
                continue

            med_tp = int(np.sum(med_mask & (y_true == 1)))
            high_tp = int(np.sum(high_mask & (y_true == 1)))
            med_total = int(np.sum(med_mask))
            high_total = int(np.sum(high_mask))

            expected_saved = (med_tp * med_save_rate + high_tp * high_save_rate) * per_rto_cost
            expected_cost = med_total * med_cost + high_total * high_cost
            net_benefit = expected_saved - expected_cost

            if net_benefit > best_score:
                best_score = net_benefit
                best_pair = (lo, hi)
                flagged = med_mask | high_mask
                best_stats = {
                    "high_risk_share_pct": round(float(high_mask.mean() * 100.0), 1),
                    "medium_risk_share_pct": round(float(med_mask.mean() * 100.0), 1),
                    "low_risk_share_pct": round(float((~flagged).mean() * 100.0), 1),
                    "flagged_precision": round(float(precision_score(y_true, flagged.astype(int), zero_division=0)), 4),
                    "flagged_recall": round(float(recall_score(y_true, flagged.astype(int), zero_division=0)), 4),
                    "holdout_expected_net_benefit_per_100_orders": round(float((net_benefit / n) * 100.0), 2),
                }

    return {
        "low_risk_threshold": best_pair[0],
        "high_risk_threshold": best_pair[1],
        "is_provisional": is_synthetic_demo,
        "holdout_operating_point": best_stats,
        "assumptions": {
            "per_rto_direct_cost": round(per_rto_cost, 2),
            "medium_tier_intervention_cost": round(med_cost, 2),
            "high_tier_intervention_cost": round(high_cost, 2),
            "assumed_medium_rto_prevention_rate": med_save_rate,
            "assumed_high_rto_prevention_rate": high_save_rate,
            "note": (
                "Thresholds tuned on synthetic DEMO holdout data—keep marked provisional until recalibrated on real seller orders."
                if is_synthetic_demo
                else "Thresholds tuned on seller holdout probabilities and cost assumptions."
            ),
        },
    }


def _fairness_audit(df_eval: pd.DataFrame, y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> Dict[str, Any]:
    y_pred = (y_prob >= threshold).astype(int)
    eval_frame = df_eval.copy()
    eval_frame["y_true"] = y_true
    eval_frame["y_pred"] = y_pred

    def _group_stats(col: str, min_n: int = 5) -> List[Dict[str, Any]]:
        rows = []
        for group_val, grp in eval_frame.groupby(col):
            n = len(grp)
            neg = grp[grp["y_true"] == 0]
            pos = grp[grp["y_true"] == 1]
            fpr = float((neg["y_pred"] == 1).mean()) if len(neg) > 0 else None
            tpr = float((pos["y_pred"] == 1).mean()) if len(pos) > 0 else None
            rows.append(
                {
                    "group": str(group_val),
                    "sample_count": int(n),
                    "positive_prediction_rate": round(float(grp["y_pred"].mean()), 4),
                    "false_positive_rate": round(fpr, 4) if fpr is not None else None,
                    "true_positive_rate": round(tpr, 4) if tpr is not None else None,
                    "reliable_sample": n >= min_n,
                }
            )
        return rows

    payment_groups = _group_stats("payment_method", min_n=5)
    pincode_source_groups = _group_stats("pincode_data_source", min_n=5)

    reliable_fprs = [
        g["false_positive_rate"]
        for g in pincode_source_groups
        if g["reliable_sample"] and g["false_positive_rate"] is not None
    ]
    fpr_gap = round(max(reliable_fprs) - min(reliable_fprs), 4) if len(reliable_fprs) >= 2 else None

    warnings: List[str] = []
    if fpr_gap is not None and fpr_gap > 0.20:
        warnings.append(
            f"False-positive rate gap across pincode history buckets is {fpr_gap:.2%}. Review thresholds and avoid geographic over-flagging."
        )
    if not reliable_fprs:
        warnings.append("Insufficient group samples in holdout split for statistically reliable fairness disparity checks.")

    return {
        "by_payment_method": payment_groups,
        "by_pincode_data_source": pincode_source_groups,
        "pincode_bucket_fpr_gap": fpr_gap,
        "safeguards_active": [
            "Minimum sample threshold applied before trusting seller pincode rates",
            "Empirical Bayes smoothing shrinks sparse pincodes toward global prior",
            "No automatic order rejection based on risk score or pincode",
        ],
        "warnings": warnings,
    }


def train_seller_model(
    db: Session,
    seller_id: int,
    min_pincode_samples: int = 5,
    notes: Optional[str] = None,
    activate_if_valid: bool = True,
) -> ModelRegistry:
    seller = db.query(Seller).filter(Seller.id == seller_id).first()
    cost_assumptions = (seller.cost_assumptions if seller and seller.cost_assumptions else default_cost_assumptions())

    rows_query = (
        db.query(Order, OrderOutcome)
        .join(OrderOutcome, Order.id == OrderOutcome.order_id)
        .filter(Order.seller_id == seller_id)
        .order_by(Order.order_date.asc(), Order.id.asc())
        .all()
    )

    records: List[OrderRecord] = []
    synthetic_count = 0
    for order, outcome in rows_query:
        if outcome.outcome_status in {"delivered", "rto"} and order.is_synthetic:
            synthetic_count += 1
        records.append(
            OrderRecord(
                order_id=order.id,
                external_customer_id=order.external_customer_id,
                order_date=order.order_date,
                pincode=order.pincode,
                order_value=float(order.order_value),
                payment_method=order.payment_method,
                product_category=order.product_category,
                outcome_status=outcome.outcome_status,
            )
        )

    df, global_prior = build_point_in_time_training_dataframe(
        records=records,
        min_pincode_samples=min_pincode_samples,
    )

    if len(df) < 30:
        raise ValueError(
            f"At least 30 eligible historical orders (delivered or rto) are required to train a model; found {len(df)}."
        )
    if df["target_rto"].nunique() < 2:
        raise ValueError("Training data must include both 'delivered' and 'rto' outcomes.")

    n = len(df)
    train_end = max(20, int(n * 0.70))
    val_end = max(train_end + 5, int(n * 0.85))
    if val_end >= n:
        val_end = n - max(3, n // 10)

    train_df = df.iloc[:train_end].copy()
    val_df = df.iloc[train_end:val_end].copy()
    test_df = df.iloc[val_end:].copy()

    if train_df["target_rto"].nunique() < 2 or val_df["target_rto"].nunique() < 2 or test_df["target_rto"].nunique() < 2:
        from sklearn.model_selection import train_test_split

        train_df, temp_df = train_test_split(df, test_size=0.30, stratify=df["target_rto"], random_state=42)
        val_df, test_df = train_test_split(temp_df, test_size=0.50, stratify=temp_df["target_rto"], random_state=42)
        split_strategy = "stratified_fallback_small_sample"
    else:
        split_strategy = "chronological_70_15_15"

    order_value_bins = compute_order_value_bins(train_df["order_value"])
    for part in (train_df, val_df, test_df):
        part["order_value_band"] = part["order_value"].apply(lambda v: assign_order_value_band(v, order_value_bins))

    X_train, y_train = train_df[ALL_MODEL_FEATURES], train_df["target_rto"].to_numpy()
    X_val, y_val = val_df[ALL_MODEL_FEATURES], val_df["target_rto"].to_numpy()
    X_test, y_test = test_df[ALL_MODEL_FEATURES], test_df["target_rto"].to_numpy()

    candidates = {
        "logistic_regression": LogisticRegression(
            max_iter=1000,
            class_weight="balanced",
            random_state=42,
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=150,
            max_depth=8,
            min_samples_leaf=4,
            class_weight="balanced",
            random_state=42,
        ),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            max_iter=120,
            max_depth=5,
            learning_rate=0.06,
            min_samples_leaf=8,
            class_weight="balanced",
            random_state=42,
        ),
    }

    candidate_results: Dict[str, Any] = {}
    trained_pipelines: Dict[str, Pipeline] = {}

    for name, estimator in candidates.items():
        pipe = Pipeline(
            steps=[
                ("preprocessor", _make_preprocessor()),
                ("classifier", estimator),
            ]
        )
        pipe.fit(X_train, y_train)
        val_prob = pipe.predict_proba(X_val)[:, 1]
        val_metrics = _evaluate_predictions(y_val, val_prob)
        candidate_results[name] = {"validation_metrics": val_metrics}
        trained_pipelines[name] = pipe

    def _selection_score(name: str) -> float:
        m = candidate_results[name]["validation_metrics"]
        pr = m["pr_auc"] if m["pr_auc"] is not None else 0.0
        roc = m["roc_auc"] if m["roc_auc"] is not None else 0.0
        brier = m["brier_score"] if m["brier_score"] is not None else 0.5
        return 0.5 * pr + 0.5 * roc - 0.25 * brier

    best_name = max(candidate_results.keys(), key=_selection_score)
    best_base_pipeline = trained_pipelines[best_name]

    # Fit Platt sigmoid calibration on validation set, evaluate on held-out test set
    calibrated_wrapper = PlattCalibratedPipeline(best_base_pipeline).fit_calibration(X_val, y_val)
    raw_test_prob = best_base_pipeline.predict_proba(X_test)[:, 1]
    cal_test_prob = calibrated_wrapper.predict_proba(X_test)[:, 1]

    raw_brier = float(brier_score_loss(y_test, raw_test_prob))
    cal_brier = float(brier_score_loss(y_test, cal_test_prob))
    use_calibrated = calibrated_wrapper.is_calibrated and (cal_brier < raw_brier)

    final_pipeline: Any = calibrated_wrapper if use_calibrated else best_base_pipeline
    final_test_prob = cal_test_prob if use_calibrated else raw_test_prob

    is_synthetic_demo = synthetic_count > 0

    test_metrics = _evaluate_predictions(y_test, final_test_prob)
    calibration_report = _calibration_summary(y_test, raw_test_prob, cal_test_prob, use_calibrated)
    calibration_report["recommended_thresholds"] = recommend_thresholds_from_costs(
        y_true=y_test,
        y_prob=final_test_prob,
        cost_assumptions=cost_assumptions,
        is_synthetic_demo=is_synthetic_demo,
    )
    fairness_report = _fairness_audit(test_df, y_test, final_test_prob)

    perm = permutation_importance(
        best_base_pipeline,
        X_test,
        y_test,
        n_repeats=5,
        random_state=42,
        scoring="roc_auc" if len(np.unique(y_test)) == 2 else "accuracy",
    )
    feature_importance = {
        feat: round(float(imp), 5)
        for feat, imp in sorted(
            zip(ALL_MODEL_FEATURES, perm.importances_mean),
            key=lambda x: abs(x[1]),
            reverse=True,
        )
    }

    feature_baselines: Dict[str, Any] = {
        "numeric_means": {col: round(float(train_df[col].mean()), 5) for col in NUMERIC_FEATURES},
        "numeric_stds": {col: round(float(train_df[col].std() or 1.0), 5) for col in NUMERIC_FEATURES},
        "categorical_modes": {col: str(train_df[col].mode().iloc[0]) for col in CATEGORICAL_FEATURES},
        "cod_share": round(float(train_df["is_cod"].mean()), 4),
        "avg_order_value": round(float(train_df["order_value"].mean()), 2),
    }

    existing_count = db.query(ModelRegistry).filter(ModelRegistry.seller_id == seller_id).count()
    version = f"v{existing_count + 1}.0-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
    settings = get_settings()
    artifact_file = settings.models_path / f"seller_{seller_id}_{version}.joblib"

    artifact_bundle = {
        "version": version,
        "algorithm": best_name,
        "calibrated": use_calibrated,
        "pipeline": final_pipeline,
        "order_value_bins": order_value_bins,
        "global_prior_rto": global_prior,
        "min_pincode_samples": min_pincode_samples,
        "feature_columns": ALL_MODEL_FEATURES,
        "feature_baselines": feature_baselines,
        "feature_importance": feature_importance,
        "is_synthetic_demo": is_synthetic_demo,
    }
    joblib.dump(artifact_bundle, artifact_file)

    if activate_if_valid:
        db.query(ModelRegistry).filter(
            ModelRegistry.seller_id == seller_id,
            ModelRegistry.is_active.is_(True),
        ).update({"is_active": False})

    model_record = ModelRegistry(
        seller_id=seller_id,
        version=version,
        algorithm=best_name,
        artifact_path=str(artifact_file),
        is_active=activate_if_valid,
        is_synthetic_demo=is_synthetic_demo,
        training_rows=len(train_df),
        validation_rows=len(val_df),
        test_rows=len(test_df),
        positive_rate=round(float(df["target_rto"].mean()), 4),
        metrics={
            "split_strategy": split_strategy,
            "calibration_applied": use_calibrated,
            "test": test_metrics,
            "validation": candidate_results[best_name]["validation_metrics"],
            "disclaimer": (
                "DEMO MODEL trained on synthetic demonstration data. Metrics do NOT represent real-world Indian merchant accuracy."
                if is_synthetic_demo
                else "Trained on seller-supplied historical data."
            ),
        },
        candidate_comparison=candidate_results,
        calibration_report=calibration_report,
        feature_importance=feature_importance,
        fairness_report=fairness_report,
        feature_metadata={
            "order_value_bins": [None if np.isinf(x) else x for x in order_value_bins],
            "global_prior_rto": round(global_prior, 4),
            "min_pincode_samples": min_pincode_samples,
            "feature_baselines": feature_baselines,
        },
        notes=notes,
    )
    db.add(model_record)
    db.commit()
    db.refresh(model_record)
    return model_record
