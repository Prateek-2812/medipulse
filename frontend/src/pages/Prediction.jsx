/**
 * src/pages/Prediction.jsx
 * ------------------------
 * Clinical 30-day readmission risk prediction interface.
 * Supports querying directly by encounter_id from the distributed database
 * or entering an interactive clinical feature set.
 */

import React, { useState, useEffect } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { predictionAPI, patientsAPI } from "../services/api";
import {
  Activity,
  Sparkles,
  Search,
  AlertTriangle,
  CheckCircle2,
  AlertCircle,
  HelpCircle,
  ArrowRight,
  Database,
  RotateCcw,
  Stethoscope,
  Info,
} from "lucide-react";

export default function Prediction() {
  const [searchParams] = useSearchParams();
  const queryEncounterId = searchParams.get("encounter_id") || "";

  // Mode: "db_encounter" or "custom_features"
  const [mode, setMode] = useState(queryEncounterId ? "db_encounter" : "db_encounter");
  const [encounterId, setEncounterId] = useState(queryEncounterId || "100000");
  const [selectedModel, setSelectedModel] = useState("best");

  // Custom Form Fields
  const [formData, setFormData] = useState({
    age: "[70-80)",
    admission_type_id: 1,
    time_in_hospital: 6,
    num_lab_procedures: 45,
    num_procedures: 1,
    num_medications: 18,
    number_inpatient: 2,
    number_emergency: 1,
    number_outpatient: 0,
    number_diagnoses: 9,
    a1c_result: ">8",
    max_glu_serum: "None",
    insulin: "Steady",
    change: "Ch",
    diabetes_med: "Yes",
    diag_1: "250.00",
  });

  // Prediction Result State
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // If encounter_id was in URL, predict automatically on load
  useEffect(() => {
    if (queryEncounterId) {
      handlePredictEncounter(queryEncounterId);
    }
  }, [queryEncounterId]);

  const handlePredictEncounter = async (encIdToRun) => {
    const id = parseInt(encIdToRun || encounterId, 10);
    if (!id || isNaN(id)) {
      setError("Please provide a valid numeric encounter ID.");
      return;
    }

    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const res = await predictionAPI.predict({
        encounter_id: id,
        model_name: selectedModel,
      });
      setResult(res);
    } catch (err) {
      console.error("Prediction failed:", err);
      const detail = err.response?.data?.detail || "Could not retrieve encounter or execute risk prediction model.";
      setError(detail);
    } finally {
      setLoading(false);
    }
  };

  const handlePredictCustom = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const payload = {
        encounter_features: {
          ...formData,
          admission_type_id: parseInt(formData.admission_type_id, 10),
          time_in_hospital: parseInt(formData.time_in_hospital, 10),
          num_lab_procedures: parseInt(formData.num_lab_procedures, 10),
          num_procedures: parseInt(formData.num_procedures, 10),
          num_medications: parseInt(formData.num_medications, 10),
          number_inpatient: parseInt(formData.number_inpatient, 10),
          number_emergency: parseInt(formData.number_emergency, 10),
          number_outpatient: parseInt(formData.number_outpatient, 10),
          number_diagnoses: parseInt(formData.number_diagnoses, 10),
        },
        model_name: selectedModel,
      };

      const res = await predictionAPI.predict(payload);
      setResult(res);
    } catch (err) {
      console.error("Custom prediction failed:", err);
      setError("Failed to run risk prediction model on custom feature payload.");
    } finally {
      setLoading(false);
    }
  };

  // Visual risk theme helpers
  const getRiskTheme = (category) => {
    switch (category) {
      case "High":
        return {
          text: "text-red-700",
          bg: "bg-red-50",
          border: "border-red-200",
          barColor: "#dc2626",
          badge: "bg-red-100 text-red-800 border-red-300",
        };
      case "Medium":
        return {
          text: "text-amber-700",
          bg: "bg-amber-50",
          border: "border-amber-200",
          barColor: "#d97706",
          badge: "bg-amber-100 text-amber-800 border-amber-300",
        };
      default:
        return {
          text: "text-emerald-700",
          bg: "bg-emerald-50",
          border: "border-emerald-200",
          barColor: "#16a34a",
          badge: "bg-emerald-100 text-emerald-800 border-emerald-300",
        };
    }
  };

  return (
    <div className="space-y-6">
      {/* ─── Header & Research Disclaimer ─────────────────────────────── */}
      <div>
        <h1 className="text-2xl lg:text-3xl font-extrabold text-slate-900">
          Clinical Readmission Risk Prediction
        </h1>
        <p className="text-slate-500 text-sm mt-0.5">
          Stratify diabetic inpatient encounters using trained Random Forest & Logistic Regression classifiers.
        </p>
      </div>

      {/* ─── Main Grid: Input Form vs Output Results ──────────────────── */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left Form: 7 cols */}
        <div className="lg:col-span-7 card-clinical p-6 space-y-6">
          {/* Mode Switcher Tabs */}
          <div className="flex border-b border-slate-200">
            <button
              onClick={() => {
                setMode("db_encounter");
                setError(null);
              }}
              className={`pb-3 text-xs font-bold uppercase tracking-wider transition-colors border-b-2 mr-6 ${
                mode === "db_encounter"
                  ? "border-teal-600 text-teal-800"
                  : "border-transparent text-slate-400 hover:text-slate-600"
              }`}
            >
              Option 1: By Distributed Encounter ID
            </button>
            <button
              onClick={() => {
                setMode("custom_features");
                setError(null);
              }}
              className={`pb-3 text-xs font-bold uppercase tracking-wider transition-colors border-b-2 ${
                mode === "custom_features"
                  ? "border-teal-600 text-teal-800"
                  : "border-transparent text-slate-400 hover:text-slate-600"
              }`}
            >
              Option 2: Interactive Clinical Fields
            </button>
          </div>

          {/* Model Selection Dropdown */}
          <div className="flex items-center justify-between p-3 bg-slate-50 border border-slate-200 rounded-xl">
            <div className="flex items-center gap-2">
              <Stethoscope className="w-4 h-4 text-teal-600" />
              <span className="text-xs font-semibold text-slate-800">Inference Classifier:</span>
            </div>
            <select
              value={selectedModel}
              onChange={(e) => setSelectedModel(e.target.value)}
              className="bg-white border border-slate-200 rounded-lg px-2.5 py-1 text-xs font-semibold text-slate-800 focus:outline-none focus:ring-1 focus:ring-teal-500"
            >
              <option value="best">Best Model (Random Forest)</option>
              <option value="random_forest">Random Forest Classifier</option>
              <option value="logistic_regression">Logistic Regression (L2)</option>
            </select>
          </div>

          {error && (
            <div className="p-3 bg-red-50 border border-red-200 rounded-xl text-xs text-red-700 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {/* Mode 1: Fetch From DB Encounter */}
          {mode === "db_encounter" ? (
            <div className="space-y-4">
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-slate-700 mb-1.5">
                  Distributed Encounter ID
                </label>
                <div className="flex gap-2">
                  <div className="relative flex-1">
                    <input
                      type="number"
                      placeholder="e.g. 100000, 100005, 100008"
                      value={encounterId}
                      onChange={(e) => setEncounterId(e.target.value)}
                      className="w-full px-3.5 py-2.5 bg-slate-50 border border-slate-300 rounded-xl text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500 font-mono"
                    />
                  </div>
                  <button
                    disabled={loading || !encounterId}
                    onClick={() => handlePredictEncounter()}
                    className="px-5 py-2.5 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-sm font-semibold shadow-sm transition-all disabled:opacity-50 flex items-center gap-2 shrink-0"
                  >
                    {loading ? (
                      <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                    ) : (
                      <Activity className="w-4 h-4" />
                    )}
                    <span>Run Prediction</span>
                  </button>
                </div>
                <p className="text-[11px] text-slate-500 mt-2">
                  Fetches fragments from Site 1 (admissions), Site 2 (diagnoses & medications), and Site 3 (labs), then applies the trained pipeline.
                </p>
              </div>

              {/* Sample Encounters Quick Click */}
              <div className="pt-4 border-t border-slate-100">
                <span className="block text-xs font-semibold text-slate-500 mb-2">
                  Verified Real DB Encounters:
                </span>
                <div className="flex flex-wrap gap-2">
                  {[
                    { id: 100010, label: "Low Risk (#100010)", badge: "bg-emerald-50 text-emerald-800 border-emerald-200" },
                    { id: 100005, label: "Medium Risk (#100005)", badge: "bg-amber-50 text-amber-800 border-amber-200" },
                    { id: 100008, label: "High Risk (#100008)", badge: "bg-red-50 text-red-800 border-red-200" },
                    { id: 100000, label: "Emergency (#100000)", badge: "bg-blue-50 text-blue-800 border-blue-200" },
                    { id: 100001, label: "Elective (#100001)", badge: "bg-purple-50 text-purple-800 border-purple-200" },
                  ].map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => {
                        setEncounterId(item.id);
                        handlePredictEncounter(item.id);
                      }}
                      className={`px-3 py-1.5 border rounded-lg text-xs font-mono font-medium transition-all hover:shadow-xs flex items-center gap-1.5 ${item.badge}`}
                    >
                      <span>{item.label}</span>
                    </button>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            /* Mode 2: Interactive Feature Form */
            <form onSubmit={handlePredictCustom} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                {/* Age */}
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Age Bracket</label>
                  <select
                    value={formData.age}
                    onChange={(e) => setFormData({ ...formData, age: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg"
                  >
                    <option value="[50-60)">[50-60)</option>
                    <option value="[60-70)">[60-70)</option>
                    <option value="[70-80)">[70-80)</option>
                    <option value="[80-90)">[80-90)</option>
                    <option value="[40-50)">[40-50)</option>
                  </select>
                </div>

                {/* Admission Type */}
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Admission Type</label>
                  <select
                    value={formData.admission_type_id}
                    onChange={(e) => setFormData({ ...formData, admission_type_id: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg"
                  >
                    <option value="1">1 - Emergency</option>
                    <option value="2">2 - Urgent</option>
                    <option value="3">3 - Elective</option>
                    <option value="4">4 - Newborn</option>
                    <option value="5">5 - Trauma / Other</option>
                  </select>
                </div>

                {/* Time in Hospital */}
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Time in Hospital (Days)</label>
                  <input
                    type="number"
                    min="1"
                    max="14"
                    value={formData.time_in_hospital}
                    onChange={(e) => setFormData({ ...formData, time_in_hospital: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg"
                  />
                </div>

                {/* Number of Diagnoses */}
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Total Diagnoses</label>
                  <input
                    type="number"
                    min="1"
                    max="16"
                    value={formData.number_diagnoses}
                    onChange={(e) => setFormData({ ...formData, number_diagnoses: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg"
                  />
                </div>

                {/* Prior Inpatient Visits */}
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Prior Inpatient Admissions</label>
                  <input
                    type="number"
                    min="0"
                    max="20"
                    value={formData.number_inpatient}
                    onChange={(e) => setFormData({ ...formData, number_inpatient: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg"
                  />
                </div>

                {/* Prior Emergency Visits */}
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Prior Emergency Visits</label>
                  <input
                    type="number"
                    min="0"
                    max="20"
                    value={formData.number_emergency}
                    onChange={(e) => setFormData({ ...formData, number_emergency: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg"
                  />
                </div>

                {/* Total Medications */}
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Number of Medications</label>
                  <input
                    type="number"
                    min="1"
                    max="80"
                    value={formData.num_medications}
                    onChange={(e) => setFormData({ ...formData, num_medications: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg"
                  />
                </div>

                {/* HbA1c Result */}
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">HbA1c Result</label>
                  <select
                    value={formData.a1c_result}
                    onChange={(e) => setFormData({ ...formData, a1c_result: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg"
                  >
                    <option value="None">None (Unmeasured)</option>
                    <option value="Norm">Norm (Normal)</option>
                    <option value=">7">&gt; 7%</option>
                    <option value=">8">&gt; 8% (Elevated)</option>
                  </select>
                </div>

                {/* Insulin Dosage */}
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Insulin Regimen</label>
                  <select
                    value={formData.insulin}
                    onChange={(e) => setFormData({ ...formData, insulin: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg"
                  >
                    <option value="No">No Insulin</option>
                    <option value="Steady">Steady Dose</option>
                    <option value="Up">Dose Increased (Up)</option>
                    <option value="Down">Dose Decreased (Down)</option>
                  </select>
                </div>

                {/* Diabetes Med Change */}
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Medication Changed during Encounter</label>
                  <select
                    value={formData.change}
                    onChange={(e) => setFormData({ ...formData, change: e.target.value })}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg"
                  >
                    <option value="Ch">Yes (Changed)</option>
                    <option value="No">No (Unchanged)</option>
                  </select>
                </div>
              </div>

              <button
                type="submit"
                disabled={loading}
                className="w-full py-2.5 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-sm font-semibold shadow-sm transition-all flex items-center justify-center gap-2 mt-4"
              >
                {loading ? (
                  <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                ) : (
                  <Activity className="w-4 h-4" />
                )}
                <span>Evaluate 30-Day Readmission Risk</span>
              </button>
            </form>
          )}
        </div>

        {/* Right Panel: Output Probability & Risk Gauge: 5 cols */}
        <div className="lg:col-span-5 space-y-6">
          <div className="card-clinical p-6">
            <h2 className="text-lg font-bold text-slate-900 mb-1">
              Readmission Probability
            </h2>
            <p className="text-slate-500 text-xs mb-6">
              Model score evaluated against empirical threshold boundaries.
            </p>

            {loading ? (
              <div className="py-16 flex flex-col items-center justify-center">
                <div className="w-10 h-10 border-3 border-teal-500/20 border-t-teal-600 rounded-full animate-spin mb-3" />
                <p className="text-xs text-slate-500 font-medium">Running feature preprocessor & estimator...</p>
              </div>
            ) : result ? (
              <div className="space-y-6 animate-in fade-in">
                {/* Circular / Progress visual gauge */}
                {(() => {
                  const theme = getRiskTheme(result.risk_category);
                  const pct = Math.round(result.readmission_probability * 100);

                  return (
                    <div className={`p-6 rounded-2xl border ${theme.border} ${theme.bg} text-center space-y-3`}>
                      <span className="text-xs font-bold uppercase tracking-wider text-slate-500 block">
                        Predicted 30-Day Readmission Risk
                      </span>

                      {/* Percentage Display */}
                      <div className="flex items-baseline justify-center gap-1">
                        <span className={`text-5xl font-black font-heading ${theme.text}`}>
                          {pct}%
                        </span>
                      </div>

                      {/* Risk Category Badge */}
                      <div className="inline-block">
                        <span className={`px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider border ${theme.badge}`}>
                          {result.risk_category} Risk Category
                        </span>
                      </div>

                      {/* Progress Bar */}
                      <div className="w-full bg-white/80 rounded-full h-3 overflow-hidden border border-slate-200 mt-2">
                        <div
                          className="h-full rounded-full transition-all duration-500"
                          style={{
                            width: `${pct}%`,
                            backgroundColor: theme.barColor,
                          }}
                        />
                      </div>

                      {/* Empirical Threshold note */}
                      <p className="text-[11px] text-slate-500 pt-1">
                        Empirical thresholds: Low &lt; 35% | Medium 35%-65% | High &gt; 65%
                      </p>
                    </div>
                  );
                })()}

                {/* Model inference metadata */}
                <div className="p-3.5 bg-slate-50 rounded-xl border border-slate-200 text-xs space-y-1.5">
                  <div className="flex items-center justify-between text-slate-600">
                    <span>Estimator:</span>
                    <strong className="text-slate-900 capitalize">{result.model_used || selectedModel}</strong>
                  </div>
                  {result.encounter_id && (
                    <div className="flex items-center justify-between text-slate-600">
                      <span>Source Encounter:</span>
                      <strong className="text-teal-700 font-mono">#{result.encounter_id}</strong>
                    </div>
                  )}
                  <div className="flex items-center justify-between text-slate-600">
                    <span>Clinical Decision:</span>
                    <strong className="text-slate-900">
                      {result.risk_category === "High" ? "Priority Discharge Review" : "Standard Outpatient Protocol"}
                    </strong>
                  </div>
                </div>

                {/* Action Button to Open XAI Report */}
                {result.encounter_id ? (
                  <Link
                    to={`/xai-report?encounter_id=${result.encounter_id}&model_name=${selectedModel}`}
                    className="w-full py-3 bg-purple-600 hover:bg-purple-700 text-white rounded-xl text-xs font-bold shadow-md shadow-purple-600/20 flex items-center justify-center gap-2 transition-all"
                  >
                    <Sparkles className="w-4 h-4" />
                    <span>Explain Prediction with SHAP Waterfall</span>
                  </Link>
                ) : (
                  <Link
                    to="/xai-report"
                    className="w-full py-3 bg-slate-900 hover:bg-slate-800 text-white rounded-xl text-xs font-bold flex items-center justify-center gap-2 transition-all"
                  >
                    <Sparkles className="w-4 h-4 text-purple-400" />
                    <span>View Global Feature Importance</span>
                  </Link>
                )}
              </div>
            ) : (
              <div className="py-16 text-center text-slate-400 space-y-2">
                <Activity className="w-10 h-10 mx-auto text-slate-300" />
                <p className="text-xs">No prediction run yet.</p>
                <p className="text-[11px] text-slate-400 max-w-xs mx-auto">
                  Select an encounter ID or adjust clinical fields and click "Run Prediction".
                </p>
              </div>
            )}
          </div>

          {/* Decision Support Disclaimer Card */}
          <div className="p-4 bg-amber-50/70 border border-amber-200/60 rounded-xl text-xs text-amber-900 space-y-2">
            <div className="flex items-center gap-2 font-bold">
              <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
              <span>Clinical Decision Support Disclaimer</span>
            </div>
            <p className="text-[11px] text-amber-800 leading-relaxed">
              This system is an investigational prototype intended exclusively to assist clinical research and risk triaging. Predictions reflect retrospective data patterns and must not override clinician judgement or hospital clinical pathways.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
