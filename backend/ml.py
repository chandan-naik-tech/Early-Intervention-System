"""XGBoost model: attendance %, average test score, average assignment lateness -> predicted final exam score.
Evaluates the trained ensemble from model_xgb.json in pure Python so serverless Linux
environments (e.g. Vercel without libgomp.so.1) run with exact predictions and zero native dependencies.
If model_xgb.json is missing, falls back to training XGBRegressor on datasets/training_data.csv or synthetic data."""
import json
import os
import struct
import threading
from functools import lru_cache

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datasets", "training_data.csv")
MODEL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model_xgb.json")
COLUMNS = ["attendance", "avg_marks", "avg_late", "final_score"]
_model = None
_model_lock = threading.Lock()


def _f32(v):
    """Match XGBoost single-precision float32 split comparison cleanly without C dependencies."""
    return struct.unpack("f", struct.pack("f", float(v)))[0]


class _JSONXGBModel:
    """Thread-safe pure-Python evaluator for XGBoost JSON regression trees."""

    def __init__(self, json_path):
        with open(json_path, encoding="utf-8") as f:
            d = json.load(f)
        learner = d["learner"]
        bs_raw = str(learner["learner_model_param"]["base_score"]).strip().strip("[]")
        self.base_score = float(bs_raw)
        trees = learner["gradient_booster"]["model"]["trees"]
        self.trees = [
            (
                t["left_children"],
                t["right_children"],
                t["split_indices"],
                t["split_conditions"],
            )
            for t in trees
        ]
        gains = [0.0, 0.0, 0.0]
        cnts = [0, 0, 0]
        for t in trees:
            lc = t["left_children"]
            si = t["split_indices"]
            loss = t["loss_changes"]
            for i, lval in enumerate(lc):
                if lval != -1:
                    idx = si[i]
                    gains[idx] += loss[i]
                    cnts[idx] += 1
        avg_g = [gains[i] / cnts[i] if cnts[i] else 0.0 for i in range(3)]
        tot = sum(avg_g) or 1.0
        self.feature_importances_ = [g / tot for g in avg_g]

    def predict(self, X):
        out = []
        for row in X:
            x = [_f32(row[0]), _f32(row[1]), _f32(row[2])]
            s = self.base_score
            for lc, rc, si, sc in self.trees:
                n = 0
                while lc[n] != -1:
                    n = lc[n] if x[si[n]] < sc[n] else rc[n]
                s += sc[n]
            out.append(s)
        return out


class _FallbackModel:
    feature_importances_ = [0.12, 0.80, 0.08]

    def predict(self, X):
        return [max(0.0, min(100.0, 0.6 * r[1] + 0.3 * r[0] - 1.5 * r[2] + 5.0)) for r in X]


def synthetic(n=2000, seed=42):
    import numpy as np
    r = np.random.default_rng(seed)
    att, avg, late = r.uniform(40, 100, n), r.uniform(20, 100, n), r.uniform(-2, 8, n)
    y = np.clip(0.6 * avg + 0.3 * att - 1.5 * late + 5 + r.normal(0, 4, n), 0, 100)
    return np.column_stack([att, avg, late]), y


def _get():
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is not None:
            return _model
        if os.path.exists(MODEL_FILE):
            try:
                _model = _JSONXGBModel(MODEL_FILE)
                return _model
            except Exception:
                pass
        try:
            import numpy as np
            from xgboost import XGBRegressor
            if os.path.exists(DATA):
                d = np.genfromtxt(DATA, delimiter=",", skip_header=1)
                X, y = d[:, :3], d[:, 3]
            else:
                X, y = synthetic()
            m = XGBRegressor(n_estimators=150, max_depth=3, learning_rate=0.1)
            m.fit(X, y)
            try:
                m.save_model(MODEL_FILE)
            except Exception:
                pass
            _model = m
        except Exception:
            _model = _FallbackModel()
    return _model


@lru_cache(maxsize=2048)
def predict(att, avg, late):
    att_r = round(float(att), 1)
    avg_r = round(float(avg), 1)
    late_r = round(float(late), 1)
    return round(float(_get().predict([[att_r, avg_r, late_r]])[0]), 1)


def importance():
    return [round(float(x) * 100, 1) for x in _get().feature_importances_]


def explain(att, avg, late, ref):
    """Explainable AI: how much each factor moves this student's prediction compared with the class average (ref)."""
    base, out = predict(att, avg, late), []
    for i, name in enumerate(["Attendance", "Average marks", "Assignment lateness"]):
        x = [att, avg, late]
        x[i] = ref[i]
        out.append((name, round(base - predict(*x), 1)))
    return base, out
