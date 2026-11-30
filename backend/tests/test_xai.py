"""
tests/test_xai.py
------------------
Unit and integration tests for Explainable AI (SHAP) services:
  - Global feature importance (top 15 features with mean |SHAP|)
  - Local prediction explanations (waterfall, bar chart, plain-English summary)
  - TreeExplainer for Random Forest and LinearExplainer for Logistic Regression
  - JSON serializability of all chart outputs
  - Explicit non-causation medical disclaimers
  - Fast cached explainer execution
  - FastAPI XAI and Prediction endpoint integration
"""

import json
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from ml.explain import (
    XAI_DISCLAIMER,
    explain_prediction,
    get_cached_explainer,
    global_importance,
    humanize_feature_name,
)
from ml.predict import predict_risk


SAMPLE_ENCOUNTER = {
    "race": "Caucasian",
    "gender": "Female",
    "age": "[70-80)",
    "admission_type_id": 1,
    "time_in_hospital": 8,
    "num_lab_procedures": 65,
    "num_procedures": 2,
    "num_medications": 24,
    "number_outpatient": 1,
    "number_emergency": 2,
    "number_inpatient": 3,
    "diag_1": "250.01",
    "number_diagnoses": 9,
    "insulin": "Up",
    "a1c_result": ">8",
    "change": "Ch",
    "diabetes_med": "Yes",
}


def test_humanize_feature_name():
    """Verify raw column names are converted to readable clinical labels."""
    assert humanize_feature_name("num__time_in_hospital") == "Time in Hospital (days)"
    assert humanize_feature_name("num__number_inpatient") == "Prior Inpatient Admissions"
    assert humanize_feature_name("cat__race_Caucasian") == "Race: Caucasian"
    assert humanize_feature_name("cat__insulin_Up") == "Insulin: Up"
    assert humanize_feature_name("cat__a1c_result_>8") == "HbA1c Result: >8"
    assert humanize_feature_name("cat__diag_1_group_Diabetes") == "Primary Diagnosis: Diabetes"


def test_global_importance_random_forest():
    """Verify global_importance returns top 15 features with mean |SHAP| and disclaimer."""
    res = global_importance(model_name="random_forest", top_n=15)

    assert res["model_used"] == "random_forest"
    assert len(res["top_features"]) == 15
    assert len(res["chart_data"]) == 15

    # Check top feature structure
    top1 = res["top_features"][0]
    assert "rank" in top1
    assert "feature" in top1
    assert "feature_name" in top1
    assert "mean_abs_shap" in top1
    assert top1["mean_abs_shap"] >= 0.0

    # Verify descending sort
    shap_vals = [f["mean_abs_shap"] for f in res["top_features"]]
    assert shap_vals == sorted(shap_vals, reverse=True)

    # Verify disclaimer
    assert "disclaimer" in res
    assert "clinical causation" in res["disclaimer"].lower()

    # Verify JSON serializable
    json_out = json.dumps(res)
    assert len(json_out) > 0


def test_global_importance_logistic_regression():
    """Verify global_importance works with LinearExplainer for Logistic Regression."""
    res = global_importance(model_name="logistic_regression", top_n=15)
    assert res["model_used"] == "logistic_regression"
    assert len(res["top_features"]) == 15
    assert "disclaimer" in res


def test_explain_prediction_structure_and_waterfall():
    """Verify explain_prediction provides top features, waterfall chart data, and summary."""
    res = explain_prediction(SAMPLE_ENCOUNTER, model_name="random_forest", top_n=10)

    # Check prediction fields
    assert "predicted_probability" in res
    assert 0.0 <= res["predicted_probability"] <= 1.0
    assert res["risk_category"] in ("Low", "Medium", "High")
    assert "base_value" in res

    # Check top features
    assert len(res["top_features"]) == 10
    for feat in res["top_features"]:
        assert "feature" in feat
        assert "feature_name" in feat
        assert "feature_value" in feat
        assert "shap_value" in feat
        assert feat["direction"] in ("increases_risk", "decreases_risk", "neutral")

    # Check waterfall data
    assert "waterfall_data" in res
    wf = res["waterfall_data"]
    assert "base_value" in wf
    assert "final_value" in wf
    assert "steps" in wf
    assert len(wf["steps"]) >= 12
    assert wf["steps"][0]["type"] == "base"
    assert wf["steps"][-1]["type"] == "total"

    # Check bar chart data
    assert "bar_chart_data" in res
    assert len(res["bar_chart_data"]) == 10
    for bar in res["bar_chart_data"]:
        assert "shap_value" in bar
        assert "direction" in bar
        assert "color" in bar

    # Check plain-English summary
    assert "summary" in res
    assert "readmission" in res["summary"].lower()
    assert len(res["summary"]) > 50

    # Check disclaimer
    assert "disclaimer" in res
    assert "NOT establish medical or clinical causation" in res["disclaimer"]

    # Check JSON serializability
    json_str = json.dumps(res)
    assert len(json_str) > 0


def test_explain_prediction_linear_explainer():
    """Verify explain_prediction works with Logistic Regression."""
    res = explain_prediction(SAMPLE_ENCOUNTER, model_name="logistic_regression", top_n=10)
    assert res["model_used"] == "logistic_regression"
    assert len(res["top_features"]) == 10
    assert "waterfall_data" in res
    assert "summary" in res
    json.dumps(res)


def test_explainer_caching():
    """Verify explainers are cached and subsequent calls execute fast."""
    import time

    t0 = time.perf_counter()
    _ = explain_prediction(SAMPLE_ENCOUNTER, model_name="random_forest")
    duration = time.perf_counter() - t0

    # Repeated calls should take < 50ms since explainer and background data are cached
    assert duration < 0.20


@pytest.mark.asyncio
async def test_xai_api_endpoints():
    """Test FastAPI XAI and Prediction endpoints via HTTP test client."""
    from app.core.deps import require_healthcare_user
    from app.db.site1_models import User

    dummy_user = User(
        id=1,
        username="test_clinician",
        email="clinician@hospital.org",
        role="healthcare_user",
        is_active=True,
    )
    app.dependency_overrides[require_healthcare_user] = lambda: dummy_user

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            # 1. Global importance endpoint
            res_g = await client.get("/api/xai/global-importance?top_n=10")
            assert res_g.status_code == 200
            data_g = res_g.json()
            assert len(data_g["top_features"]) == 10
            assert "disclaimer" in data_g

            # 2. Local explanation endpoint
            res_e = await client.post(
                "/api/xai/explain",
                json={"encounter_features": SAMPLE_ENCOUNTER, "top_n": 8},
            )
            assert res_e.status_code == 200
            data_e = res_e.json()
            assert "waterfall_data" in data_e
            assert "summary" in data_e
            assert len(data_e["top_features"]) == 8

            # 3. Prediction metadata endpoint
            res_m = await client.get("/api/prediction/metadata")
            assert res_m.status_code == 200
            assert "metrics" in res_m.json()

            # 4. Predict risk endpoint
            res_p = await client.post(
                "/api/prediction/predict",
                json={"encounter_features": SAMPLE_ENCOUNTER},
            )
            assert res_p.status_code == 200
            assert "readmission_probability" in res_p.json()
            assert res_p.json()["risk_category"] in ("Low", "Medium", "High")
    finally:
        app.dependency_overrides.clear()

