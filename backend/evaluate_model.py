"""
Evaluates the XGBoost model on backend/datasets/training_data.csv.
Computes:
  - R2 Score (Regression variance explained)
  - MAE (Mean Absolute Error in marks)
  - RMSE (Root Mean Squared Error)
  - F1 Score (Classification: Student At-Risk / Score < 40)

Run from terminal:
    python evaluate_model.py
"""

import os
import numpy as np
import pandas as pd
from xgboost import XGBRegressor
from sklearn.model_selection import train_test_split, KFold
from sklearn.metrics import (
    r2_score,
    mean_absolute_error,
    mean_squared_error,
    f1_score,
    classification_report,
    confusion_matrix
)

# 1. Load Data
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_PATH = os.path.join(BASE_DIR, "datasets", "training_data.csv")

if not os.path.exists(DATA_PATH):
    print(f"Error: {DATA_PATH} not found.")
    exit(1)

df = pd.read_csv(DATA_PATH)
X = df[["attendance", "avg_marks", "avg_late"]].values
y = df["final_score"].values

print("=" * 60)
print(f"Loaded dataset: {len(df)} rows from {os.path.basename(DATA_PATH)}")
print("=" * 60)

# 2. 80/20 Train-Test Split Evaluation
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)

model = XGBRegressor(n_estimators=150, max_depth=3, learning_rate=0.1, random_state=42)
model.fit(X_train, y_train)
y_pred = model.predict(X_test)

# Regression Metrics
r2 = r2_score(y_test, y_pred)
mae = mean_absolute_error(y_test, y_pred)
rmse = np.sqrt(mean_squared_error(y_test, y_pred))

# Classification Metrics (Risk: score < 40)
y_test_risk = (y_test < 40).astype(int)
y_pred_risk = (y_pred < 40).astype(int)
f1_risk = f1_score(y_test_risk, y_pred_risk)
f1_weighted = f1_score(y_test_risk, y_pred_risk, average="weighted")

print("\n--- 80/20 TRAIN-TEST SPLIT METRICS ---")
print(f"R2 Score (Coefficient of Determination) : {r2:.4f}  (~{r2*100:.2f}% accuracy)")
print(f"MAE (Mean Absolute Error)               : {mae:.4f} marks")
print(f"RMSE (Root Mean Squared Error)          : {rmse:.4f} marks")
print(f"F1 Score (At-Risk / Fail detection)     : {f1_risk:.4f}")
print(f"F1 Score (Weighted average)             : {f1_weighted:.4f}")

print("\nClassification Report (At-Risk vs Safe):")
print(classification_report(y_test_risk, y_pred_risk, target_names=["Safe (>=40)", "At-Risk (<40)"]))

# 3. 5-Fold Cross Validation
kf = KFold(n_splits=5, shuffle=True, random_state=42)
cv_r2, cv_mae, cv_f1 = [], [], []

for train_idx, test_idx in kf.split(X):
    m = XGBRegressor(n_estimators=150, max_depth=3, learning_rate=0.1, random_state=42)
    m.fit(X[train_idx], y[train_idx])
    preds = m.predict(X[test_idx])
    
    cv_r2.append(r2_score(y[test_idx], preds))
    cv_mae.append(mean_absolute_error(y[test_idx], preds))
    cv_f1.append(f1_score((y[test_idx] < 40).astype(int), (preds < 40).astype(int)))

print("--- 5-FOLD CROSS-VALIDATION (ROBUST AVERAGE) ---")
print(f"Mean R2 Score : {np.mean(cv_r2):.4f} +/- {np.std(cv_r2):.4f}")
print(f"Mean MAE      : {np.mean(cv_mae):.4f} +/- {np.std(cv_mae):.4f} marks")
print(f"Mean F1 Score : {np.mean(cv_f1):.4f} +/- {np.std(cv_f1):.4f}")
print("=" * 60)
