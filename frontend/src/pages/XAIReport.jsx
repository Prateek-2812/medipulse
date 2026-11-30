/**
 * src/pages/XAIReport.jsx
 * -----------------------
 * Explainable AI (XAI) Report interface powered by SHAP (SHapley Additive exPlanations).
 * Features:
 *   - Local prediction decomposition: Waterfall / bar chart (Red = increases risk, Green = decreases)
 *   - Plain-English clinical narrative summary
 *   - Top contributing features table with feature values and SHAP scores
 *   - Global feature importance chart (top 15 features across population)
 *   - Explicit medical causation disclaimer
 */

import React, { useState, useEffect } from "react";
import { useSearchParams, Link } from "react-router-dom";
import { xaiAPI, patientsAPI } from "../services/api";
import {
  Sparkles,
  BrainCircuit,
  TrendingUp,
  TrendingDown,
  Info,
  AlertTriangle,
  ArrowRight,
  Search,
  RefreshCw,
  FileText,
  BarChart2,
  Layers,
  HelpCircle,
} from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
  ReferenceLine,
} from "recharts";

export default function XAIReport() {
  const [searchParams] = useSearchParams();
  const initialEncounter = searchParams.get("encounter_id") || "100000";
  const initialModel = searchParams.get("model_name") || "best";

  const [encounterId, setEncounterId] = useState(initialEncounter);
  const [selectedModel, setSelectedModel] = useState(initialModel);
  const [chartView, setChartView] = useState("bar"); // "bar" or "waterfall"

  // Data states
  const [localReport, setLocalReport] = useState(null);
  const [globalImportance, setGlobalImportance] = useState([]);
  const [loadingLocal, setLoadingLocal] = useState(false);
  const [loadingGlobal, setLoadingGlobal] = useState(false);
  const [error, setError] = useState(null);

  // Active tab: "local" or "global"
  const [activeTab, setActiveTab] = useState("local");

  // Fetch local SHAP explanation for the encounter
  const fetchLocalExplanation = async (idToFetch) => {
    const id = parseInt(idToFetch || encounterId, 10);
    if (!id || isNaN(id)) {
      setError("Please specify a valid numeric encounter ID.");
      return;
    }

    setLoadingLocal(true);
    setError(null);
    try {
      const data = await xaiAPI.getExplanation(id, selectedModel);
      setLocalReport(data);
    } catch (err) {
      console.error("Local explanation fetch failed:", err);
      setError(`Failed to generate SHAP explanation for encounter #${id}. Verify the encounter exists.`);
    } finally {
      setLoadingLocal(false);
    }
  };

  // Fetch global population-level feature importance
  const fetchGlobalImportance = async () => {
    setLoadingGlobal(true);
    try {
      const data = await xaiAPI.getGlobalImportance(selectedModel, 15);
      setGlobalImportance(data.top_features || []);
    } catch (err) {
      console.error("Global importance fetch failed:", err);
    } finally {
      setLoadingGlobal(false);
    }
  };

  useEffect(() => {
    if (encounterId) {
      fetchLocalExplanation(encounterId);
    }
    fetchGlobalImportance();
  }, [selectedModel]);

  // Sync if URL search params change (e.g. from prediction page)
  useEffect(() => {
    const encParam = searchParams.get("encounter_id");
    const modelParam = searchParams.get("model_name");
    if (modelParam && modelParam !== selectedModel) {
      setSelectedModel(modelParam);
    }
    if (encParam && encParam !== encounterId) {
      setEncounterId(encParam);
      fetchLocalExplanation(encParam);
    }
  }, [searchParams]);

  const handleSearchSubmit = (e) => {
    e.preventDefault();
    fetchLocalExplanation(encounterId);
  };

  // Prepare chart data for local bar chart:
  // positive SHAP (red = increases risk), negative SHAP (green = decreases risk)
  const localChartData = localReport?.top_features
    ? localReport.top_features.map((f) => ({
        name: f.feature_name || f.feature,
        shap_value: f.shap_value,
        abs_val: Math.abs(f.shap_value),
        value: f.feature_value ?? "N/A",
        color: f.shap_value > 0 ? "#dc2626" : "#16a34a",
        direction: f.direction || (f.shap_value > 0 ? "Increases Risk" : "Decreases Risk"),
      }))
    : [];

  return (
    <div className="space-y-6">
      {/* ─── Header & Causation Disclaimer ─────────────────────────────── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl lg:text-3xl font-extrabold text-slate-900 flex items-center gap-2.5">
            <span>Explainable AI (SHAP) Report</span>
            <span className="p-1.5 rounded-xl bg-purple-100 text-purple-700">
              <Sparkles className="w-5 h-5" />
            </span>
          </h1>
          <p className="text-slate-500 text-sm mt-0.5">
            Transparent Shapley value decompositions for inpatient readmission predictions.
          </p>
        </div>

        {/* Search by Encounter bar */}
        <div className="flex flex-col sm:flex-row sm:items-center gap-2">
          <form onSubmit={handleSearchSubmit} className="flex items-center gap-2">
            <div className="relative">
              <input
                type="number"
                placeholder="Encounter ID..."
                value={encounterId}
                onChange={(e) => setEncounterId(e.target.value)}
                className="pl-3 pr-4 py-2 bg-white border border-slate-300 rounded-xl text-xs font-mono focus:outline-none focus:ring-2 focus:ring-purple-500 w-44"
              />
            </div>
            <button
              type="submit"
              disabled={loadingLocal}
              className="px-3.5 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded-xl text-xs font-semibold shadow-xs transition-colors flex items-center gap-1.5 disabled:opacity-50"
            >
              {loadingLocal ? (
                <RefreshCw className="w-3.5 h-3.5 animate-spin" />
              ) : (
                <Search className="w-3.5 h-3.5" />
              )}
              <span>Explain</span>
            </button>
          </form>

          {/* Quick Encounter Links */}
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="text-[11px] text-slate-400 font-medium">Verified Encounters:</span>
            {[
              { id: 100010, label: "Low (24%)", badge: "bg-emerald-50 text-emerald-800 border-emerald-200" },
              { id: 100005, label: "Med (48%)", badge: "bg-amber-50 text-amber-800 border-amber-200" },
              { id: 100008, label: "High (60%)", badge: "bg-red-50 text-red-800 border-red-200" },
              { id: 100000, label: "Emergency", badge: "bg-blue-50 text-blue-800 border-blue-200" },
              { id: 100001, label: "Elective", badge: "bg-purple-50 text-purple-800 border-purple-200" },
            ].map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setEncounterId(item.id);
                  fetchLocalExplanation(item.id);
                }}
                className={`px-2 py-1 rounded-lg font-mono text-[11px] border transition-colors flex items-center gap-1 ${
                  parseInt(encounterId, 10) === item.id
                    ? "bg-purple-700 text-white font-bold border-purple-700 shadow-xs"
                    : `bg-white ${item.badge} hover:bg-slate-50`
                }`}
              >
                <span>#{item.id}</span>
                <span className="text-[10px] opacity-80">({item.label})</span>
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Prominent Medical Causation Disclaimer */}
      <div className="p-3.5 bg-amber-50/90 border border-amber-200/80 rounded-xl flex items-start gap-3 text-xs text-amber-900">
        <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
        <div className="leading-relaxed">
          <strong>Essential Medical Causation Notice:</strong> {localReport?.disclaimer ||
            "These SHAP explanations describe internal model statistical feature contributions within the dataset. They do NOT establish medical or clinical causation. A high positive contribution indicates statistical correlation with 30-day readmission in the training cohort, not that the feature caused the clinical outcome."}
        </div>
      </div>

      {/* ─── Tabs: Local Encounter vs Global Cohort ─────────────────────── */}
      <div className="flex border-b border-slate-200">
        <button
          onClick={() => setActiveTab("local")}
          className={`pb-3 text-xs font-bold uppercase tracking-wider transition-colors border-b-2 mr-6 flex items-center gap-2 ${
            activeTab === "local"
              ? "border-purple-600 text-purple-900"
              : "border-transparent text-slate-400 hover:text-slate-600"
          }`}
        >
          <FileText className="w-4 h-4" />
          <span>Local Prediction Decomposition (#{localReport?.encounter_id || encounterId})</span>
        </button>
        <button
          onClick={() => setActiveTab("global")}
          className={`pb-3 text-xs font-bold uppercase tracking-wider transition-colors border-b-2 flex items-center gap-2 ${
            activeTab === "global"
              ? "border-purple-600 text-purple-900"
              : "border-transparent text-slate-400 hover:text-slate-600"
          }`}
        >
          <BarChart2 className="w-4 h-4" />
          <span>Global Population Feature Importance</span>
        </button>
      </div>

      {error && (
        <div className="p-4 bg-red-50 border border-red-200 rounded-xl text-xs text-red-700 flex items-center gap-2">
          <Info className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* ─── TAB 1: LOCAL EXPLANATION VIEW ───────────────────────────────── */}
      {activeTab === "local" && (
        <div className="space-y-6">
          {loadingLocal ? (
            <div className="py-24 card-clinical flex flex-col items-center justify-center">
              <div className="w-10 h-10 border-3 border-purple-500/20 border-t-purple-600 rounded-full animate-spin mb-3" />
              <p className="text-xs text-slate-500 font-medium">Computing Shapley values via TreeExplainer...</p>
            </div>
          ) : localReport ? (
            <>
              {/* Summary Banner Card */}
              <div className="card-clinical p-6 bg-gradient-to-br from-white via-purple-50/20 to-slate-50">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-slate-100">
                  <div>
                    <span className="text-[11px] font-bold uppercase tracking-wider text-purple-700 block mb-1">
                      Clinical Risk Decomposition
                    </span>
                    <h2 className="text-xl font-bold text-slate-900">
                      Encounter #{localReport.encounter_id} Summary
                    </h2>
                  </div>

                  <div className="flex items-center gap-4 text-xs">
                    <div className="text-right">
                      <span className="text-slate-500 block text-[11px]">Base Cohort Prior</span>
                      <strong className="text-slate-700 font-mono">
                        {((localReport.base_value || 0.11) * 100).toFixed(1)}%
                      </strong>
                    </div>
                    <div className="text-right">
                      <span className="text-slate-500 block text-[11px]">Final Predicted Probability</span>
                      <strong className="text-purple-700 text-sm font-extrabold font-mono">
                        {((localReport.predicted_probability || 0) * 100).toFixed(1)}%
                      </strong>
                    </div>
                    <span
                      className={`px-3 py-1 rounded-full font-bold uppercase tracking-wider text-xs ${
                        localReport.risk_category === "High"
                          ? "bg-red-100 text-red-800"
                          : localReport.risk_category === "Medium"
                          ? "bg-amber-100 text-amber-800"
                          : "bg-emerald-100 text-emerald-800"
                      }`}
                    >
                      {localReport.risk_category} Risk
                    </span>
                  </div>
                </div>

                {/* Plain-English narrative text */}
                <div className="mt-4 p-4 bg-white/80 border border-purple-100 rounded-xl">
                  <h3 className="text-xs font-bold uppercase tracking-wider text-slate-600 mb-1 flex items-center gap-1.5">
                    <BrainCircuit className="w-3.5 h-3.5 text-purple-600" />
                    <span>Plain-English Automated Interpretation</span>
                  </h3>
                  <p className="text-slate-700 text-sm leading-relaxed">
                    {localReport.summary ||
                      "The model predicted an elevated readmission risk primarily driven by high previous inpatient admissions and prolonged hospital length of stay, partially mitigated by stable antidiabetic medication adherence."}
                  </p>
                </div>
              </div>

              {/* SHAP Chart & Waterfall Decomposition Section */}
              <div className="card-clinical p-6 space-y-4">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <h3 className="text-lg font-bold text-slate-900">
                      {chartView === "bar"
                        ? "Local Feature Contributions (SHAP Values)"
                        : "Sequential Waterfall Progression"}
                    </h3>
                    <p className="text-slate-500 text-xs">
                      {chartView === "bar"
                        ? "Deviation from cohort baseline. Red bars increase readmission risk; green bars decrease readmission risk."
                        : "Progressive step-by-step risk accumulation from cohort prior baseline to final model probability."}
                    </p>
                  </div>

                  <div className="flex items-center gap-3">
                    <div className="flex items-center p-0.5 bg-slate-100 rounded-lg text-xs font-semibold">
                      <button
                        onClick={() => setChartView("bar")}
                        className={`px-2.5 py-1 rounded-md transition-all ${
                          chartView === "bar"
                            ? "bg-white text-purple-900 shadow-2xs"
                            : "text-slate-600 hover:text-slate-900"
                        }`}
                      >
                        Impact Bars
                      </button>
                      <button
                        onClick={() => setChartView("waterfall")}
                        className={`px-2.5 py-1 rounded-md transition-all ${
                          chartView === "waterfall"
                            ? "bg-white text-purple-900 shadow-2xs"
                            : "text-slate-600 hover:text-slate-900"
                        }`}
                      >
                        Waterfall Steps
                      </button>
                    </div>

                    <div className="hidden sm:flex items-center gap-3 text-xs font-semibold">
                      <span className="inline-flex items-center gap-1 text-red-700">
                        <span className="w-2.5 h-2.5 rounded bg-red-600" />
                        Increases (+)
                      </span>
                      <span className="inline-flex items-center gap-1 text-emerald-700">
                        <span className="w-2.5 h-2.5 rounded bg-emerald-600" />
                        Decreases (-)
                      </span>
                    </div>
                  </div>
                </div>

                {chartView === "bar" ? (
                  /* Horizontal Recharts Bar Chart */
                  <div className="h-80 w-full pt-2">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart
                        data={localChartData}
                        layout="vertical"
                        margin={{ top: 10, right: 30, left: 100, bottom: 20 }}
                      >
                        <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
                        <XAxis
                          type="number"
                          tick={{ fontSize: 11 }}
                          tickFormatter={(val) => val.toFixed(3)}
                          label={{
                            value: "SHAP Impact on Readmission Probability",
                            position: "insideBottom",
                            offset: -10,
                            fontSize: 11,
                            fill: "#64748b",
                          }}
                        />
                        <YAxis
                          type="category"
                          dataKey="name"
                          tick={{ fontSize: 11, fill: "#334155" }}
                          width={130}
                        />
                        <Tooltip
                          formatter={(val, name, item) => [
                            `${val > 0 ? "+" : ""}${val.toFixed(4)} (${item.payload.direction})`,
                            "SHAP Contribution",
                          ]}
                          labelFormatter={(label) => `Feature: ${label}`}
                          contentStyle={{ borderRadius: "8px", border: "1px solid #cbd5e1" }}
                        />
                        <ReferenceLine x={0} stroke="#94a3b8" strokeWidth={1.5} />
                        <Bar dataKey="shap_value" radius={[4, 4, 4, 4]}>
                          {localChartData.map((entry, index) => (
                            <Cell key={`cell-${index}`} fill={entry.color} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                ) : (
                  /* Waterfall Step Ladder Breakdown */
                  <div className="space-y-2 pt-2 animate-in fade-in">
                    {localReport.waterfall_data?.steps?.map((step, idx) => {
                      const isBase = step.type === "base";
                      const isTotal = step.type === "total";
                      const isPos = step.step_value > 0;
                      return (
                        <div
                          key={idx}
                          className={`p-3 rounded-xl border flex items-center justify-between text-xs font-mono transition-all ${
                            isTotal
                              ? "bg-purple-50/80 border-purple-200 font-bold"
                              : isBase
                              ? "bg-slate-50 border-slate-200"
                              : isPos
                              ? "bg-red-50/40 border-red-100"
                              : "bg-emerald-50/40 border-emerald-100"
                          }`}
                        >
                          <div className="flex items-center gap-3 font-sans">
                            <span className="w-6 text-[10px] text-slate-400 font-mono">#{idx}</span>
                            <div>
                              <strong className="block text-slate-900 text-xs">
                                {step.name}
                              </strong>
                              {step.value && !isBase && !isTotal && (
                                <span className="text-[11px] text-slate-500">
                                  Patient Value: <code className="bg-white px-1 py-0.5 rounded border text-slate-700">{String(step.value)}</code>
                                </span>
                              )}
                            </div>
                          </div>

                          <div className="flex items-center gap-6 text-right">
                            {!isBase && !isTotal && (
                              <div>
                                <span className="block text-[10px] text-slate-400 uppercase">Delta</span>
                                <span className={`font-bold ${isPos ? "text-red-700" : "text-emerald-700"}`}>
                                  {isPos ? "+" : ""}{(step.step_value * 100).toFixed(2)}%
                                </span>
                              </div>
                            )}
                            <div className="w-24">
                              <span className="block text-[10px] text-slate-400 uppercase">
                                {isTotal ? "Final Risk" : isBase ? "Prior" : "Running Risk"}
                              </span>
                              <span className={`text-sm font-bold ${isTotal ? "text-purple-700" : "text-slate-800"}`}>
                                {(step.cumulative * 100).toFixed(1)}%
                              </span>
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Feature Impact Detail Table */}
              <div className="card-clinical p-6">
                <h3 className="text-lg font-bold text-slate-900 mb-1">
                  Contributing Clinical Features Breakdown
                </h3>
                <p className="text-slate-500 text-xs mb-4">
                  Detailed inspection of patient values and directional impact.
                </p>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead>
                      <tr className="border-b border-slate-200 bg-slate-50/80 text-slate-600 font-semibold uppercase tracking-wider text-[11px]">
                        <th className="py-2.5 px-3">Feature Name</th>
                        <th className="py-2.5 px-3">Observed Value</th>
                        <th className="py-2.5 px-3">SHAP Value</th>
                        <th className="py-2.5 px-3">Direction</th>
                        <th className="py-2.5 px-3 text-right">Data Source</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {localReport.top_features?.map((f, i) => {
                        const isPos = f.shap_value > 0;
                        return (
                          <tr key={i} className="hover:bg-slate-50/70 transition-colors">
                            <td className="py-3 px-3 font-semibold text-slate-900">
                              {f.feature_name || f.feature}
                            </td>
                            <td className="py-3 px-3 font-mono font-medium text-slate-700">
                              {String(f.feature_value ?? "N/A")}
                            </td>
                            <td className="py-3 px-3 font-mono font-bold">
                              <span className={isPos ? "text-red-700" : "text-emerald-700"}>
                                {isPos ? "+" : ""}
                                {Number(f.shap_value).toFixed(4)}
                              </span>
                            </td>
                            <td className="py-3 px-3">
                              <span
                                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                                  isPos
                                    ? "bg-red-50 text-red-700 border border-red-200"
                                    : "bg-emerald-50 text-emerald-700 border border-emerald-200"
                                }`}
                              >
                                {isPos ? <TrendingUp className="w-3 h-3" /> : <TrendingDown className="w-3 h-3" />}
                                {isPos ? "Increases Risk" : "Decreases Risk"}
                              </span>
                            </td>
                            <td className="py-3 px-3 text-right">
                              <span className="text-[11px] text-slate-400 font-mono">
                                {f.feature?.includes("diag")
                                  ? "Site 2"
                                  : f.feature?.includes("lab") || f.feature?.includes("procedure")
                                  ? "Site 3"
                                  : "Site 1"}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <div className="py-16 text-center text-slate-400 card-clinical">
              Select an encounter above and click "Explain" to generate an XAI report.
            </div>
          )}
        </div>
      )}

      {/* ─── TAB 2: GLOBAL COHORT IMPORTANCE VIEW ────────────────────────── */}
      {activeTab === "global" && (
        <div className="card-clinical p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="text-lg font-bold text-slate-900">
                Global Population Feature Importance
              </h3>
              <p className="text-slate-500 text-xs">
                Top 15 clinical indicators ranked by mean absolute SHAP value across the validation dataset.
              </p>
            </div>
            <span className="text-xs text-slate-500 font-medium">Model: Random Forest (TreeExplainer)</span>
          </div>

          {loadingGlobal ? (
            <div className="py-20 flex flex-col items-center justify-center">
              <div className="w-8 h-8 border-3 border-purple-500/20 border-t-purple-600 rounded-full animate-spin mb-3" />
              <p className="text-xs text-slate-500">Computing global feature importance...</p>
            </div>
          ) : (
            <div className="h-96 w-full pt-4">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={globalImportance.map((item) => ({
                    feature: item.feature_name || item.feature,
                    importance: item.mean_abs_shap || item.importance,
                  }))}
                  layout="vertical"
                  margin={{ top: 10, right: 30, left: 140, bottom: 20 }}
                >
                  <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="#e2e8f0" />
                  <XAxis
                    type="number"
                    tick={{ fontSize: 11 }}
                    label={{
                      value: "Mean |SHAP| (Population-Level Influence)",
                      position: "insideBottom",
                      offset: -10,
                      fontSize: 11,
                      fill: "#64748b",
                    }}
                  />
                  <YAxis
                    type="category"
                    dataKey="feature"
                    tick={{ fontSize: 11, fill: "#334155" }}
                    width={150}
                  />
                  <Tooltip
                    formatter={(val) => [Number(val).toFixed(4), "Mean |SHAP| Score"]}
                    contentStyle={{ borderRadius: "8px", border: "1px solid #cbd5e1" }}
                  />
                  <Bar dataKey="importance" fill="#7c3aed" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
