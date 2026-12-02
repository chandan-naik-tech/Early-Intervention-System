"""XGBoost model: attendance %, average test score, average assignment lateness -> predicted final exam score.
It trains on datasets/training_data.csv (columns: attendance, avg_marks, avg_late, final_score).
If that file is missing, synthetic data is generated instead. Replace the CSV with real records to retrain."""
import os
import numpy as np
DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datasets", "training_data.csv")
MODEL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model_xgb.json")
COLUMNS = ["attendance", "avg_marks", "avg_late", "final_score"]
_model = None

def synthetic(n=2000, seed=42):
    r = np.random.default_rng(seed)
    att, avg, late = r.uniform(40, 100, n), r.uniform(20, 100, n), r.uniform(-2, 8, n)
    y = np.clip(0.6 * avg + 0.3 * att - 1.5 * late + 5 + r.normal(0, 4, n), 0, 100)
    return np.column_stack([att, avg, late]), y

def _get():
    global _model
    if _model is None:
        from xgboost import XGBRegressor
        _model = XGBRegressor()
        if os.path.exists(MODEL_FILE):
            try:
                _model.load_model(MODEL_FILE)
                return _model
            except Exception:
                pass
        if os.path.exists(DATA):
            d = np.genfromtxt(DATA, delimiter=",", skip_header=1); X, y = d[:, :3], d[:, 3]
        else:
            X, y = synthetic()
        _model = XGBRegressor(n_estimators=150, max_depth=3, learning_rate=0.1)
        _model.fit(X, y)
        try:
            _model.save_model(MODEL_FILE)
        except Exception:
            pass
    return _model

from functools import lru_cache

@lru_cache(maxsize=2048)
def predict(att, avg, late):
    att_r = round(float(att), 1)
    avg_r = round(float(avg), 1)
    late_r = round(float(late), 1)
    return round(float(_get().predict(np.array([[att_r, avg_r, late_r]]))[0]), 1)

def importance():
    return [round(float(x) * 100, 1) for x in _get().feature_importances_]

def explain(att, avg, late, ref):
    """Explainable AI: how much each factor moves this student's prediction compared with the class average (ref)."""
    base, out = predict(att, avg, late), []
    for i, name in enumerate(["Attendance", "Average marks", "Assignment lateness"]):
        x = [att, avg, late]; x[i] = ref[i]; out.append((name, round(base - predict(*x), 1)))
    return base, out
