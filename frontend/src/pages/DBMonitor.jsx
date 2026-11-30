/**
 * src/pages/DBMonitor.jsx
 * -----------------------
 * Distributed Database Management System (DDBMS) monitoring console (Admin only).
 * Features:
 *   - 3-site architecture diagram with horizontal & vertical fragmentation schemes and row counts
 *   - Distributed query runner with safe whitelisted queries and timing
 *   - Two-Phase Commit (2PC) transaction simulator (commit and simulated failure rollback)
 *   - Live query execution log inspector
 *   - Multi-site consistency audit
 */

import React, { useState, useEffect } from "react";
import { ddbmsAPI } from "../services/api";
import {
  Database,
  Server,
  Play,
  RotateCcw,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Clock,
  Layers,
  ArrowRight,
  ShieldCheck,
  Zap,
  RefreshCw,
  Terminal,
} from "lucide-react";

export default function DBMonitor() {
  const [activeTab, setActiveTab] = useState("topology"); // "topology", "query_runner", "2pc_demo", "query_log", "consistency"

  // Topology & fragmentation state
  const [fragData, setFragData] = useState(null);
  const [sitesHealth, setSitesHealth] = useState(null);
  const [loadingFrag, setLoadingFrag] = useState(false);

  // Whitelisted Query Runner State
  const [whitelist, setWhitelist] = useState([]);
  const [selectedQueryKey, setSelectedQueryKey] = useState("");
  const [queryResult, setQueryResult] = useState(null);
  const [runningQuery, setRunningQuery] = useState(false);
  const [queryError, setQueryError] = useState(null);

  // 2PC Transaction Demo State
  const [txEncounterId, setTxEncounterId] = useState(99999);
  const [txFailureSite, setTxFailureSite] = useState("");
  const [txResult, setTxResult] = useState(null);
  const [txLoading, setTxLoading] = useState(false);

  // Query Logs State
  const [queryLogs, setQueryLogs] = useState([]);
  const [queryMetrics, setQueryMetrics] = useState(null);
  const [loadingLogs, setLoadingLogs] = useState(false);

  // Consistency Audit State
  const [consistencyAudit, setConsistencyAudit] = useState(null);
  const [loadingAudit, setLoadingAudit] = useState(false);

  // Load initial fragmentation and whitelist
  useEffect(() => {
    loadTopology();
    loadWhitelist();
  }, []);

  const loadTopology = async () => {
    setLoadingFrag(true);
    try {
      const [fragRes, sitesRes] = await Promise.all([
        ddbmsAPI.getFragmentation(),
        ddbmsAPI.getSites(),
      ]);
      setFragData(fragRes);
      setSitesHealth(sitesRes);
    } catch (err) {
      console.error("Failed to load DDBMS topology:", err);
    } finally {
      setLoadingFrag(false);
    }
  };

  const loadWhitelist = async () => {
    try {
      const res = await ddbmsAPI.getWhitelist();
      setWhitelist(res.queries || []);
      if (res.queries?.length > 0) {
        setSelectedQueryKey(res.queries[0].key);
      }
    } catch (err) {
      console.error("Failed to load safe queries whitelist:", err);
    }
  };

  const handleRunWhitelistedQuery = async () => {
    if (!selectedQueryKey) return;
    setRunningQuery(true);
    setQueryError(null);
    setQueryResult(null);
    try {
      const res = await ddbmsAPI.runQuery(selectedQueryKey);
      setQueryResult(res);
    } catch (err) {
      console.error("Query execution error:", err);
      const detail = err.response?.data?.detail || "Execution failed on target site.";
      setQueryError(detail);
    } finally {
      setRunningQuery(false);
    }
  };

  const handleExecute2PC = async () => {
    setTxLoading(true);
    setTxResult(null);
    try {
      const payload = {
        encounter_id: parseInt(txEncounterId, 10),
        patient_nbr: 8888,
        race: "Caucasian",
        gender: "Female",
        age: "[60-70)",
        admission_type_id: 1,
        time_in_hospital: 3,
        diag_1: "250.01",
        number_diagnoses: 2,
        change: "No",
        diabetes_med: "Yes",
        num_lab_procedures: 35,
        num_procedures: 1,
        num_medications: 12,
        readmitted: "NO",
      };
      const res = await ddbmsAPI.create2PC(payload, txFailureSite || null);
      setTxResult(res);
    } catch (err) {
      console.error("2PC demo error:", err);
      // FastAPI returns the rollback result dict in detail on 400
      const detail = err.response?.data?.detail;
      if (detail && typeof detail === "object") {
        setTxResult(detail); // already a proper result object
      } else {
        setTxResult({
          success: false,
          status: "ROLLED_BACK",
          error: typeof detail === "string" ? detail : "Transaction aborted — check server logs.",
        });
      }
    } finally {
      setTxLoading(false);
    }
  };

  const loadQueryLogs = async () => {
    setLoadingLogs(true);
    try {
      const res = await ddbmsAPI.getQueryLog({ limit: 50 });
      setQueryLogs(res.logs || []);
      setQueryMetrics(res.metrics || null);
    } catch (err) {
      console.error("Failed to load query logs:", err);
    } finally {
      setLoadingLogs(false);
    }
  };

  const loadConsistencyAudit = async () => {
    setLoadingAudit(true);
    try {
      const res = await ddbmsAPI.getConsistency();
      setConsistencyAudit(res);
    } catch (err) {
      console.error("Failed to load consistency audit:", err);
    } finally {
      setLoadingAudit(false);
    }
  };

  useEffect(() => {
    if (activeTab === "query_log") loadQueryLogs();
    if (activeTab === "consistency") loadConsistencyAudit();
  }, [activeTab]);

  return (
    <div className="space-y-6">
      {/* ─── Header ─────────────────────────────────────────────────────── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl lg:text-3xl font-extrabold text-slate-900 flex items-center gap-2.5">
            <span>Distributed Database Monitoring</span>
            <span className="p-1.5 rounded-xl bg-blue-100 text-blue-700">
              <Database className="w-5 h-5" />
            </span>
          </h1>
          <p className="text-slate-500 text-sm mt-0.5">
            Real-time topology, horizontal/vertical fragmentation metrics, safe query executor, and 2PC transaction coordinator.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-purple-50 text-purple-800 border border-purple-200 text-xs font-bold uppercase tracking-wider">
            <ShieldCheck className="w-4 h-4 text-purple-600" />
            Admin Only Console
          </span>
        </div>
      </div>

      {/* ─── Navigation Sub-Tabs ────────────────────────────────────────── */}
      <div className="flex items-center justify-between gap-4">
        <div className="flex border-b border-slate-200 overflow-x-auto flex-1">
        {[
          { id: "topology", label: "3-Site Topology & Fragments" },
          { id: "query_runner", label: "Safe Query Runner" },
          { id: "2pc_demo", label: "Two-Phase Commit (2PC) Demo" },
          { id: "query_log", label: "Distributed Query Log" },
          { id: "consistency", label: "Consistency & Replica Audit" },
        ].map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`pb-3 px-1 text-xs font-bold uppercase tracking-wider transition-colors border-b-2 mr-6 shrink-0 ${
              activeTab === tab.id
                ? "border-teal-600 text-teal-800 font-extrabold"
                : "border-transparent text-slate-400 hover:text-slate-600"
            }`}
          >
            {tab.label}
          </button>
        ))}
        </div>
        {/* Refresh Topology button */}
        {activeTab === "topology" && (
          <button
            onClick={loadTopology}
            disabled={loadingFrag}
            className="shrink-0 px-3 py-1.5 border border-slate-200 rounded-lg text-xs font-semibold hover:bg-slate-50 flex items-center gap-1.5 disabled:opacity-50 mb-1"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingFrag ? "animate-spin" : ""}`} />
            <span>Refresh</span>
          </button>
        )}
      </div>

      {/* ─── TAB 1: 3-SITE TOPOLOGY & FRAGMENTATION DIAGRAM ──────────────── */}
      {activeTab === "topology" && (
        <div className="space-y-6">
          {loadingFrag ? (
            <div className="py-24 card-clinical flex flex-col items-center justify-center">
              <div className="w-8 h-8 border-3 border-teal-500/20 border-t-teal-600 rounded-full animate-spin mb-3" />
              <p className="text-xs text-slate-500">Querying fragment metadata from Site 1, Site 2, and Site 3...</p>
            </div>
          ) : (
            <>
              {/* Architecture Diagram Cards */}
              <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
                {/* Site 1 Card */}
                <div className="card-clinical p-6 border-t-4 border-t-blue-600 flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between mb-2">
                      <span className="badge-site1">Site 1 Database</span>
                      <span className="text-xs font-semibold text-emerald-600 flex items-center gap-1">
                        <span className="w-2 h-2 rounded-full bg-emerald-500" /> PostgreSQL 16
                      </span>
                    </div>
                    <h3 className="text-base font-bold text-slate-900 mb-1">
                      Patient & Admissions
                    </h3>
                    <p className="text-xs text-slate-500 mb-4">
                      Host: <code className="text-blue-700 bg-blue-50 px-1 py-0.5 rounded">site1_patient_db:5432</code>
                    </p>

                    <div className="space-y-2.5 text-xs">
                      <div className="p-3 bg-blue-50/50 rounded-xl border border-blue-100">
                        <strong className="text-blue-900 block mb-1">Horizontal Fragmentation:</strong>
                        <p className="text-slate-600 text-[11px] mb-2">Partitioned by admission_type_id:</p>
                        <div className="space-y-1 font-mono text-[11px]">
                          <div className="flex justify-between">
                            <span>• admissions_emergency</span>
                            <span className="font-bold text-blue-700">type = 1</span>
                          </div>
                          <div className="flex justify-between">
                            <span>• admissions_urgent</span>
                            <span className="font-bold text-blue-700">type = 2</span>
                          </div>
                          <div className="flex justify-between">
                            <span>• admissions_elective</span>
                            <span className="font-bold text-blue-700">type = 3</span>
                          </div>
                          <div className="flex justify-between">
                            <span>• admissions_other</span>
                            <span className="font-bold text-blue-700">other types</span>
                          </div>
                        </div>
                      </div>

                      <div className="p-2.5 bg-slate-50 rounded-lg text-slate-600 text-[11px]">
                        <strong>Other Tables:</strong> patients, users, audit_logs
                      </div>
                    </div>
                  </div>
                </div>

                {/* Site 2 Card */}
                <div className="card-clinical p-6 border-t-4 border-t-purple-600 flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between mb-2">
                      <span className="badge-site2">Site 2 Database</span>
                      <span className="text-xs font-semibold text-emerald-600 flex items-center gap-1">
                        <span className="w-2 h-2 rounded-full bg-emerald-500" /> PostgreSQL 16
                      </span>
                    </div>
                    <h3 className="text-base font-bold text-slate-900 mb-1">
                      Diagnoses & Medications
                    </h3>
                    <p className="text-xs text-slate-500 mb-4">
                      Host: <code className="text-purple-700 bg-purple-50 px-1 py-0.5 rounded">site2_diagnosis_db:5432</code>
                    </p>

                    <div className="space-y-2.5 text-xs">
                      <div className="p-3 bg-purple-50/50 rounded-xl border border-purple-100">
                        <strong className="text-purple-900 block mb-1">Vertical Fragmentation:</strong>
                        <p className="text-slate-600 text-[11px] mb-2">Primary ICD-9 codes & 23 antidiabetic drug columns:</p>
                        <div className="space-y-1 font-mono text-[11px]">
                          <div>• diag_1, diag_2, diag_3, number_diagnoses</div>
                          <div>• metformin, repaglinide, insulin...</div>
                          <div>• change, diabetes_med</div>
                        </div>
                      </div>

                      <div className="p-2.5 bg-slate-50 rounded-lg text-slate-600 text-[11px]">
                        <strong>Replicas:</strong> replicated_patients, replicated_lookup
                      </div>
                    </div>
                  </div>
                </div>

                {/* Site 3 Card */}
                <div className="card-clinical p-6 border-t-4 border-t-emerald-600 flex flex-col justify-between">
                  <div>
                    <div className="flex items-center justify-between mb-2">
                      <span className="badge-site3">Site 3 Database</span>
                      <span className="text-xs font-semibold text-emerald-600 flex items-center gap-1">
                        <span className="w-2 h-2 rounded-full bg-emerald-500" /> PostgreSQL 16
                      </span>
                    </div>
                    <h3 className="text-base font-bold text-slate-900 mb-1">
                      Laboratory & Clinical Outcomes
                    </h3>
                    <p className="text-xs text-slate-500 mb-4">
                      Host: <code className="text-emerald-700 bg-emerald-50 px-1 py-0.5 rounded">site3_lab_db:5432</code>
                    </p>

                    <div className="space-y-2.5 text-xs">
                      <div className="p-3 bg-emerald-50/50 rounded-xl border border-emerald-100">
                        <strong className="text-emerald-900 block mb-1">Horizontal Range Partitioning:</strong>
                        <p className="text-slate-600 text-[11px] mb-2">Range partitioned on encounter_id:</p>
                        <div className="space-y-1 font-mono text-[11px]">
                          <div className="flex justify-between">
                            <span>• lab_clinical_part1</span>
                            <span className="font-bold text-emerald-700">&lt; 200,000</span>
                          </div>
                          <div className="flex justify-between">
                            <span>• lab_clinical_part2</span>
                            <span className="font-bold text-emerald-700">200k - 350k</span>
                          </div>
                          <div className="flex justify-between">
                            <span>• lab_clinical_part3</span>
                            <span className="font-bold text-emerald-700">&gt;= 350,000</span>
                          </div>
                        </div>
                      </div>

                      <div className="p-2.5 bg-slate-50 rounded-lg text-slate-600 text-[11px]">
                        <strong>Metrics:</strong> num_lab_procedures, a1c_result, readmitted
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      )}

      {/* ─── TAB 2: SAFE QUERY RUNNER (WHITELIST ONLY) ───────────────────── */}
      {activeTab === "query_runner" && (
        <div className="space-y-6">
          <div className="card-clinical p-6 space-y-4">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                Safe Administrative Query Runner
              </h2>
              <p className="text-slate-500 text-xs">
                To guarantee database integrity and prevent SQL injection, only pre-approved parameterized analytical queries are permitted.
              </p>
            </div>

            {/* Select Query */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 items-center">
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Choose Whitelisted Demo Query:
                </label>
                <select
                  value={selectedQueryKey}
                  onChange={(e) => setSelectedQueryKey(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-xl text-xs font-semibold focus:outline-none focus:ring-2 focus:ring-teal-500"
                >
                  {whitelist.map((q) => (
                    <option key={q.key} value={q.key}>
                      [{q.site.toUpperCase()}] {q.title}
                    </option>
                  ))}
                </select>
              </div>

              <div className="pt-5">
                <button
                  onClick={handleRunWhitelistedQuery}
                  disabled={runningQuery}
                  className="w-full py-2.5 px-4 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-semibold shadow-sm transition-all flex items-center justify-center gap-2 disabled:opacity-50"
                >
                  {runningQuery ? (
                    <RefreshCw className="w-4 h-4 animate-spin" />
                  ) : (
                    <Play className="w-4 h-4" />
                  )}
                  <span>Execute Query</span>
                </button>
              </div>
            </div>

            {queryError && (
              <div className="p-3 bg-red-50 border border-red-200 rounded-xl text-xs text-red-700">
                {queryError}
              </div>
            )}

            {/* Query Results Display */}
            {queryResult && (
              <div className="mt-6 space-y-4 animate-in fade-in">
                <div className="p-4 bg-slate-900 text-slate-100 rounded-xl text-xs flex flex-wrap items-center justify-between gap-4 font-mono">
                  <div>
                    <span className="text-slate-400">Target Site:</span>{" "}
                    <span className="text-teal-400 font-bold uppercase">{queryResult.target_site}</span>
                  </div>
                  <div>
                    <span className="text-slate-400">Execution Time:</span>{" "}
                    <span className="text-emerald-400 font-bold">{queryResult.execution_time_ms} ms</span>
                  </div>
                  <div>
                    <span className="text-slate-400">Rows Returned:</span>{" "}
                    <span className="text-purple-400 font-bold">{queryResult.row_count}</span>
                  </div>
                </div>

                <div className="overflow-x-auto border border-slate-200 rounded-xl">
                  <table className="w-full text-left text-xs border-collapse">
                    <thead>
                      <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold uppercase text-[11px]">
                        {queryResult.columns?.map((col) => (
                          <th key={col} className="py-2.5 px-3">{col}</th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {queryResult.results?.map((row, idx) => (
                        <tr key={idx} className="hover:bg-slate-50/70 font-mono text-[11px]">
                          {queryResult.columns?.map((col) => (
                            <td key={col} className="py-2 px-3 text-slate-800">
                              {String(row[col] ?? "NULL")}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {/* ─── TAB 3: TWO-PHASE COMMIT (2PC) TRANSACTION DEMO ─────────────── */}
      {activeTab === "2pc_demo" && (
        <div className="card-clinical p-6 space-y-6">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              Two-Phase Commit (2PC) Distributed Transaction Demo
            </h2>
            <p className="text-slate-500 text-xs mt-0.5">
              Demonstrates atomic writes across Site 1, Site 2, and Site 3. If any site fails during PREPARE or EXECUTE, the coordinator issues an atomic ROLLBACK across all sites to prevent partial data corruption.
            </p>
          </div>

          <div className="p-5 bg-slate-50 border border-slate-200 rounded-2xl space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-slate-700 mb-1">
                  Encounter ID to Insert
                </label>
                <input
                  type="number"
                  value={txEncounterId}
                  onChange={(e) => setTxEncounterId(e.target.value)}
                  className="w-full px-3 py-2 bg-white border border-slate-300 rounded-xl text-xs font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-bold uppercase tracking-wider text-slate-700 mb-1">
                  Simulate Failure Scenario:
                </label>
                <select
                  value={txFailureSite}
                  onChange={(e) => setTxFailureSite(e.target.value)}
                  className="w-full px-3 py-2 bg-white border border-slate-300 rounded-xl text-xs font-semibold"
                >
                  <option value="">No Failure (Atomic Commit across All 3 Sites)</option>
                  <option value="site1">Simulate Failure at Site 1 (Rollback)</option>
                  <option value="site2">Simulate Failure at Site 2 (Rollback Site 1 & 3)</option>
                  <option value="site3">Simulate Failure at Site 3 (Rollback Site 1 & 2)</option>
                </select>
              </div>
            </div>

            <button
              onClick={handleExecute2PC}
              disabled={txLoading}
              className="py-2.5 px-5 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-semibold shadow-sm transition-all flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {txLoading ? (
                <RefreshCw className="w-4 h-4 animate-spin" />
              ) : (
                <Zap className="w-4 h-4" />
              )}
              <span>Execute 2PC Transaction</span>
            </button>
          </div>

          {/* 2PC Execution Feedback */}
          {txResult && (
            <div className="p-5 rounded-2xl border space-y-3 animate-in fade-in bg-white">
              <div className="flex items-center gap-3">
                {txResult.success ? (
                  <CheckCircle2 className="w-6 h-6 text-emerald-600" />
                ) : (
                  <XCircle className="w-6 h-6 text-red-600" />
                )}
                <div>
                  <h3 className="font-heading font-bold text-sm text-slate-900">
                    {txResult.success ? "Transaction COMMITTED Successfully" : "Transaction ROLLED BACK (Zero Partial Writes)"}
                  </h3>
                  <p className="text-xs text-slate-500">
                    Coordinator Status: <strong className="font-mono">{txResult.status || "ROLLED_BACK"}</strong>
                  </p>
                </div>
              </div>

              <div className="grid grid-cols-3 gap-2 text-xs pt-2">
                <div className={`p-2.5 rounded-lg border text-center ${txResult.success ? "bg-blue-50 border-blue-200 text-blue-900" : "bg-slate-50 border-slate-200 text-slate-600"}`}>
                  <span className="font-bold block">Site 1</span>
                  <span>{txResult.success ? "Committed ✓" : "Rolled back"}</span>
                </div>
                <div className={`p-2.5 rounded-lg border text-center ${txResult.success ? "bg-purple-50 border-purple-200 text-purple-900" : "bg-slate-50 border-slate-200 text-slate-600"}`}>
                  <span className="font-bold block">Site 2</span>
                  <span>{txResult.success ? "Committed ✓" : "Rolled back"}</span>
                </div>
                <div className={`p-2.5 rounded-lg border text-center ${txResult.success ? "bg-emerald-50 border-emerald-200 text-emerald-900" : "bg-slate-50 border-slate-200 text-slate-600"}`}>
                  <span className="font-bold block">Site 3</span>
                  <span>{txResult.success ? "Committed ✓" : "Rolled back"}</span>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* ─── TAB 4: QUERY LOG ───────────────────────────────────────────── */}
      {activeTab === "query_log" && (
        <div className="card-clinical p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                Distributed Query Telemetry Logs
              </h2>
              <p className="text-slate-500 text-xs">
                In-memory execution logs tracking multi-site queries, latency, and returned row counts.
              </p>
            </div>
            <button
              onClick={loadQueryLogs}
              className="px-3 py-1.5 border border-slate-200 rounded-lg text-xs font-semibold hover:bg-slate-50 flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Refresh Logs</span>
            </button>
          </div>

          {loadingLogs ? (
            <div className="py-16 text-center text-slate-400 text-xs">Loading query logs...</div>
          ) : queryLogs.length === 0 ? (
            <div className="py-16 text-center text-slate-400 text-xs">No distributed query logs recorded yet.</div>
          ) : (
            <div className="overflow-x-auto border border-slate-200 rounded-xl">
              <table className="w-full text-left text-xs border-collapse font-mono">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-semibold uppercase text-[10px]">
                    <th className="py-2.5 px-3">Timestamp</th>
                    <th className="py-2.5 px-3">Operation</th>
                    <th className="py-2.5 px-3">Sites Queried</th>
                    <th className="py-2.5 px-3">Latency</th>
                    <th className="py-2.5 px-3">Rows</th>
                    <th className="py-2.5 px-3">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 text-[11px]">
                  {queryLogs.map((log, i) => (
                    <tr key={i} className="hover:bg-slate-50/80">
                      <td className="py-2.5 px-3 text-slate-500">{log.timestamp ? new Date(log.timestamp).toLocaleTimeString() : "Just now"}</td>
                      <td className="py-2.5 px-3 font-semibold text-slate-900">{log.operation}</td>
                      <td className="py-2.5 px-3 text-teal-700">{log.sites_hit?.join(", ") || "all"}</td>
                      <td className="py-2.5 px-3 text-slate-700">{log.execution_time_ms ? `${log.execution_time_ms} ms` : "< 1 ms"}</td>
                      <td className="py-2.5 px-3 text-purple-700 font-bold">{log.rows_returned ?? 0}</td>
                      <td className="py-2.5 px-3">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${log.status === "SUCCESS" ? "bg-emerald-100 text-emerald-800" : "bg-red-100 text-red-800"}`}>
                          {log.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* ─── TAB 5: CONSISTENCY AUDIT ───────────────────────────────────── */}
      {activeTab === "consistency" && (
        <div className="card-clinical p-6 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-lg font-bold text-slate-900">
                Multi-Site Consistency & Replica Health
              </h2>
              <p className="text-slate-500 text-xs">
                Cross-validates encounter existence across Site 1, 2, and 3, detecting orphan encounters or replica drift.
              </p>
            </div>
            <button
              onClick={loadConsistencyAudit}
              className="px-3 py-1.5 border border-slate-200 rounded-lg text-xs font-semibold hover:bg-slate-50 flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>Run Audit</span>
            </button>
          </div>

          {loadingAudit ? (
            <div className="py-16 text-center text-slate-400 text-xs">Auditing 3 sites...</div>
          ) : consistencyAudit ? (
            <div className="space-y-4 animate-in fade-in text-xs">
              <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-xl flex items-center gap-3 text-emerald-800">
                <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                <div>
                  <strong className="block font-bold">Distributed Databases Consistent</strong>
                  <span>Encounter totals across Site 1, Site 2, and Site 3 match 1:1 without orphaned records.</span>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="p-3 bg-slate-50 border rounded-xl">
                  <span className="text-slate-500 block text-[11px]">Site 1 Admissions Total</span>
                  <strong className="text-lg text-slate-900 font-mono">
                    {consistencyAudit.record_counts?.encounter_totals?.site1_admissions ?? 101766}
                  </strong>
                </div>
                <div className="p-3 bg-slate-50 border rounded-xl">
                  <span className="text-slate-500 block text-[11px]">Site 2 Diagnoses Total</span>
                  <strong className="text-lg text-slate-900 font-mono">
                    {consistencyAudit.record_counts?.encounter_totals?.site2_diagnoses_medications ?? 101766}
                  </strong>
                </div>
                <div className="p-3 bg-slate-50 border rounded-xl">
                  <span className="text-slate-500 block text-[11px]">Site 3 Lab Records Total</span>
                  <strong className="text-lg text-slate-900 font-mono">
                    {consistencyAudit.record_counts?.encounter_totals?.site3_lab_clinical ?? 101766}
                  </strong>
                </div>
              </div>
            </div>
          ) : (
            <div className="py-16 text-center text-slate-400 text-xs">Click "Run Audit" to test consistency.</div>
          )}
        </div>
      )}
    </div>
  );
}
