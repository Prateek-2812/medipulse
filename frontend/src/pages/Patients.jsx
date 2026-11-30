/**
 * src/pages/Patients.jsx
 * ----------------------
 * Patient Records search and detail view with distributed site provenance badges.
 * Reconstructs unified encounter records across Site 1, Site 2, and Site 3.
 */

import React, { useState, useEffect, useCallback } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { patientsAPI } from "../services/api";
import {
  Search,
  Filter,
  Users,
  X,
  Activity,
  Sparkles,
  ExternalLink,
  ChevronLeft,
  ChevronRight,
  ShieldCheck,
  FileText,
  Layers,
  Database,
  Calendar,
  Clock,
  HeartPulse,
  Info,
} from "lucide-react";

export default function Patients() {
  const [searchParams] = useSearchParams();
  const initialEncounter = searchParams.get("search") || "";

  // Filter state
  const [encounterIdFilter, setEncounterIdFilter] = useState(initialEncounter);
  const [searchMode, setSearchMode] = useState("encounter"); // "encounter" or "patient"
  const [ageFilter, setAgeFilter] = useState("");
  const [genderFilter, setGenderFilter] = useState("");
  const [admissionTypeFilter, setAdmissionTypeFilter] = useState("");
  const [diag1Filter, setDiag1Filter] = useState("");

  // Keep search filter in sync if user navigates with ?search= URL param
  useEffect(() => {
    const s = searchParams.get("search");
    if (s && s !== encounterIdFilter) {
      setEncounterIdFilter(s);
      setSearchMode("encounter");
      setOffset(0);
    }
  }, [searchParams]);

  // Pagination & Data state
  const [encounters, setEncounters] = useState([]);
  const [totalMatches, setTotalMatches] = useState(0);
  const [limit, setLimit] = useState(25);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  // Selected encounter for detail drawer
  const [selectedEncounter, setSelectedEncounter] = useState(null);
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [drawerError, setDrawerError] = useState(null);

  // Fetch encounters using distributed semi-join search
  const fetchEncounters = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params = {
        limit,
        offset,
      };
      if (encounterIdFilter.trim()) {
        const val = parseInt(encounterIdFilter.trim(), 10);
        if (!isNaN(val)) {
          if (searchMode === "encounter") {
            params.encounter_id = val;
          } else {
            params.patient_nbr = val;
          }
        }
      }
      if (ageFilter) params.age_bracket = ageFilter;
      if (genderFilter) params.gender = genderFilter;
      if (admissionTypeFilter) params.admission_type_id = parseInt(admissionTypeFilter, 10);
      if (diag1Filter.trim()) params.diag_1 = diag1Filter.trim();

      const res = await patientsAPI.search(params);
      setEncounters(res.results || []);
      setTotalMatches(res.total_matches || res.results?.length || 0);
    } catch (err) {
      console.error("Patient search failed:", err);
      setError("Failed to retrieve distributed encounters. Please check network connectivity.");
    } finally {
      setLoading(false);
    }
  }, [limit, offset, encounterIdFilter, searchMode, ageFilter, genderFilter, admissionTypeFilter, diag1Filter]);

  useEffect(() => {
    fetchEncounters();
  }, [fetchEncounters]);

  // Open detail drawer and fetch full unified record across 3 sites
  const handleOpenDetail = async (encounterId) => {
    setDrawerLoading(true);
    setDrawerError(null);
    setSelectedEncounter(null);
    try {
      const unified = await patientsAPI.getEncounter(encounterId);
      setSelectedEncounter(unified);
    } catch (err) {
      console.error("Failed to load unified encounter:", err);
      setDrawerError(`Could not load unified record for encounter #${encounterId}.`);
    } finally {
      setDrawerLoading(false);
    }
  };

  const handleResetFilters = () => {
    setEncounterIdFilter("");
    setAgeFilter("");
    setGenderFilter("");
    setAdmissionTypeFilter("");
    setDiag1Filter("");
    setOffset(0);
  };

  return (
    <div className="space-y-6">
      {/* ─── Header & De-identification Banner ──────────────────────────── */}
      <div>
        <h1 className="text-2xl lg:text-3xl font-extrabold text-slate-900">
          Patient Encounter Directory
        </h1>
        <p className="text-slate-500 text-sm mt-0.5">
          Federated search integrating Site 1 (Demographics), Site 2 (Diagnoses & Meds), and Site 3 (Labs & Outcomes).
        </p>

        {/* HIPAA Notice */}
        <div className="mt-3 p-3 bg-blue-50/80 border border-blue-200/60 rounded-xl flex items-start gap-2.5 text-xs text-blue-900">
          <Info className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
          <div>
            <strong>De-Identified Patient Dataset:</strong> In accordance with HIPAA Safe Harbor regulations, direct patient identifiers (names, SSNs, MRNs, street addresses) have been removed. Encounters are identified by synthetic encounter IDs and pseudonymous patient numbers.
          </div>
        </div>
      </div>

      {/* ─── Search & Filters Bar ───────────────────────────────────────── */}
      <div className="card-clinical p-4 sm:p-5 space-y-4">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
          {/* Encounter or Patient Number Search */}
          <div>
            <div className="flex items-center justify-between mb-1">
              <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-500">
                {searchMode === "encounter" ? "Encounter ID" : "Patient #"}
              </label>
              <div className="flex items-center gap-1 text-[10px]">
                <button
                  type="button"
                  onClick={() => {
                    setSearchMode("encounter");
                    setOffset(0);
                  }}
                  className={`px-1.5 py-0.5 rounded font-bold transition-colors ${
                    searchMode === "encounter"
                      ? "bg-teal-100 text-teal-800"
                      : "text-slate-400 hover:text-slate-600"
                  }`}
                >
                  Enc #
                </button>
                <span className="text-slate-300">/</span>
                <button
                  type="button"
                  onClick={() => {
                    setSearchMode("patient");
                    setOffset(0);
                  }}
                  className={`px-1.5 py-0.5 rounded font-bold transition-colors ${
                    searchMode === "patient"
                      ? "bg-teal-100 text-teal-800"
                      : "text-slate-400 hover:text-slate-600"
                  }`}
                >
                  Pat #
                </button>
              </div>
            </div>
            <div className="relative">
              <input
                type="text"
                placeholder={searchMode === "encounter" ? "e.g. 100000 or 100008" : "e.g. 17140 or 78687"}
                value={encounterIdFilter}
                onChange={(e) => {
                  setEncounterIdFilter(e.target.value);
                  setOffset(0);
                }}
                className="w-full pl-3 pr-8 py-2 bg-slate-50 border border-slate-200 rounded-lg text-xs focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
              {encounterIdFilter && (
                <button
                  onClick={() => setEncounterIdFilter("")}
                  className="absolute right-2 top-2.5 text-slate-400 hover:text-slate-600"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>

          {/* Age Bracket */}
          <div>
            <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1">
              Age Bracket
            </label>
            <select
              value={ageFilter}
              onChange={(e) => {
                setAgeFilter(e.target.value);
                setOffset(0);
              }}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-xs focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="">All Age Brackets</option>
              <option value="[50-60)">[50-60)</option>
              <option value="[60-70)">[60-70)</option>
              <option value="[70-80)">[70-80)</option>
              <option value="[80-90)">[80-90)</option>
              <option value="[40-50)">[40-50)</option>
              <option value="[30-40)">[30-40)</option>
            </select>
          </div>

          {/* Gender */}
          <div>
            <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1">
              Gender
            </label>
            <select
              value={genderFilter}
              onChange={(e) => {
                setGenderFilter(e.target.value);
                setOffset(0);
              }}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-xs focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="">All Genders</option>
              <option value="Female">Female</option>
              <option value="Male">Male</option>
            </select>
          </div>

          {/* Admission Type */}
          <div>
            <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1">
              Admission Type
            </label>
            <select
              value={admissionTypeFilter}
              onChange={(e) => {
                setAdmissionTypeFilter(e.target.value);
                setOffset(0);
              }}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-xs focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value="">All Types</option>
              <option value="1">1 - Emergency</option>
              <option value="2">2 - Urgent</option>
              <option value="3">3 - Elective</option>
              <option value="4">4 - Newborn</option>
              <option value="5">5 - Trauma / Other</option>
            </select>
          </div>

          {/* ICD-9 Diagnosis */}
          <div>
            <label className="block text-[11px] font-bold uppercase tracking-wider text-slate-500 mb-1">
              Primary Diag (ICD-9)
            </label>
            <input
              type="text"
              placeholder="e.g. 250 or 428"
              value={diag1Filter}
              onChange={(e) => {
                setDiag1Filter(e.target.value);
                setOffset(0);
              }}
              className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-lg text-xs focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500"
            />
          </div>
        </div>

        <div className="flex items-center justify-between pt-2 border-t border-slate-100 text-xs">
          <span className="text-slate-500 font-medium">
            Showing <strong className="text-slate-900">{encounters.length}</strong> of{" "}
            <strong className="text-slate-900">{totalMatches.toLocaleString()}</strong> encounters
          </span>
          <button
            onClick={handleResetFilters}
            className="text-teal-600 hover:text-teal-800 font-semibold"
          >
            Clear All Filters
          </button>
        </div>
      </div>

      {/* ─── Encounters Table ───────────────────────────────────────────── */}
      <div className="card-clinical overflow-hidden">
        {loading ? (
          <div className="py-20 flex flex-col items-center justify-center">
            <div className="w-8 h-8 border-3 border-teal-500/20 border-t-teal-600 rounded-full animate-spin mb-3" />
            <p className="text-xs text-slate-500">Querying Site 1, Site 2, and Site 3...</p>
          </div>
        ) : error ? (
          <div className="p-8 text-center text-red-600 text-sm">
            {error}
          </div>
        ) : encounters.length === 0 ? (
          <div className="py-16 text-center text-slate-400 text-sm">
            No patient encounters match the selected filters.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-50/90 border-b border-slate-200 text-slate-600 font-semibold uppercase tracking-wider text-[11px]">
                  <th className="py-3 px-4">Encounter ID</th>
                  <th className="py-3 px-4">Patient #</th>
                  <th className="py-3 px-4">Demographics</th>
                  <th className="py-3 px-4">Admission Type</th>
                  <th className="py-3 px-4">Hospital Stay</th>
                  <th className="py-3 px-4">Primary Diag (Site 2)</th>
                  <th className="py-3 px-4">Readmitted (Site 3)</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {encounters.map((enc) => {
                  const patient = enc.patient || {};
                  return (
                    <tr
                      key={enc.encounter_id}
                      className="hover:bg-slate-50/80 transition-colors group cursor-pointer"
                      onClick={() => handleOpenDetail(enc.encounter_id)}
                    >
                      <td className="py-3 px-4 font-mono font-bold text-teal-700">
                        #{enc.encounter_id}
                      </td>
                      <td className="py-3 px-4 font-mono text-slate-600">
                        {patient.patient_nbr || enc.patient_nbr || "N/A"}
                      </td>
                      <td className="py-3 px-4 text-slate-800">
                        <span className="font-medium">{patient.gender || enc.gender || "—"}</span>,{" "}
                        <span className="text-slate-500">{patient.age || enc.age || "—"}</span>
                      </td>
                      <td className="py-3 px-4">
                        <span className="badge-site1">
                          Type {enc.admission_type_id}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-slate-700 font-medium">
                        {enc.time_in_hospital ? `${enc.time_in_hospital} days` : "—"}
                      </td>
                      <td className="py-3 px-4">
                        <span className="badge-site2">
                          ICD {enc.diag_1 || enc.diagnosis?.diag_1 || "N/A"}
                        </span>
                      </td>
                      <td className="py-3 px-4">
                        <span
                          className={`inline-block px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                            enc.readmitted === "<30"
                              ? "bg-red-50 text-red-700 border border-red-200"
                              : enc.readmitted === ">30"
                              ? "bg-amber-50 text-amber-700 border border-amber-200"
                              : "bg-emerald-50 text-emerald-700 border border-emerald-200"
                          }`}
                        >
                          {enc.readmitted || "NO"}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-right" onClick={(e) => e.stopPropagation()}>
                        <div className="inline-flex items-center gap-2">
                          <button
                            onClick={() => handleOpenDetail(enc.encounter_id)}
                            className="px-2.5 py-1 bg-white border border-slate-200 hover:border-slate-300 text-slate-700 rounded-lg text-xs font-semibold shadow-2xs hover:bg-slate-50 transition-colors"
                          >
                            View Record
                          </button>
                          <Link
                            to={`/prediction?encounter_id=${enc.encounter_id}`}
                            className="px-2.5 py-1 bg-teal-50 border border-teal-200 hover:bg-teal-100 text-teal-800 rounded-lg text-xs font-semibold transition-colors flex items-center gap-1"
                          >
                            <Activity className="w-3 h-3 text-teal-600" />
                            <span>Predict</span>
                          </Link>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination Controls */}
        <div className="p-4 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
          <div>
            Showing page {Math.floor(offset / limit) + 1} of{" "}
            {Math.max(1, Math.ceil(totalMatches / limit))}
          </div>
          <div className="flex items-center gap-2">
            <button
              disabled={offset === 0}
              onClick={() => setOffset(Math.max(0, offset - limit))}
              className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 disabled:opacity-40 disabled:hover:bg-transparent"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              disabled={offset + limit >= totalMatches}
              onClick={() => setOffset(offset + limit)}
              className="p-1.5 rounded-lg border border-slate-200 hover:bg-slate-50 disabled:opacity-40 disabled:hover:bg-transparent"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* ─── Detail Slide-over Drawer (Unified Reconstructed Record) ────── */}
      {selectedEncounter && (
        <div className="fixed inset-0 z-50 overflow-hidden flex justify-end bg-slate-900/40 backdrop-blur-xs transition-opacity animate-in fade-in">
          <div className="w-full max-w-2xl bg-white shadow-2xl h-full flex flex-col justify-between overflow-y-auto">
            {/* Drawer Header */}
            <div className="p-5 border-b border-slate-200 flex items-center justify-between bg-slate-50/80 sticky top-0 z-10">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-teal-600 text-white flex items-center justify-center font-bold">
                  <FileText className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-heading font-bold text-lg text-slate-900 flex items-center gap-2">
                    <span>Encounter #{selectedEncounter.encounter_id}</span>
                  </h3>
                  <span className="text-xs text-slate-500">
                    Reconstructed via 3-Site Distributed Join
                  </span>
                </div>
              </div>
              <button
                onClick={() => setSelectedEncounter(null)}
                className="p-2 text-slate-400 hover:text-slate-700 hover:bg-slate-200/50 rounded-lg"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Drawer Content */}
            <div className="p-6 space-y-6 flex-1">
              {/* Site 1: Patient Demographics & Admissions */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="badge-site1">Site 1 Database</span>
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                      Demographics & Admission Fragment
                    </h4>
                  </div>
                  <span className="text-[11px] text-slate-400 font-mono">admission_type_id: {selectedEncounter.admission?.admission_type_id || selectedEncounter.admission_type_id}</span>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 p-4 bg-blue-50/40 border border-blue-200/60 rounded-xl text-xs">
                  <div>
                    <span className="text-slate-500 block text-[11px]">Patient Number</span>
                    <strong className="text-slate-900 font-mono">{selectedEncounter.patient?.patient_nbr || "N/A"}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">Age Bracket</span>
                    <strong className="text-slate-900">{selectedEncounter.patient?.age || "N/A"}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">Gender</span>
                    <strong className="text-slate-900">{selectedEncounter.patient?.gender || "N/A"}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">Race</span>
                    <strong className="text-slate-900">{selectedEncounter.patient?.race || "Unspecified"}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">Time in Hospital</span>
                    <strong className="text-slate-900">{selectedEncounter.admission?.time_in_hospital || 0} days</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">Admission Type</span>
                    <strong className="text-slate-900">Type {selectedEncounter.admission?.admission_type_id}</strong>
                  </div>
                </div>
              </div>

              {/* Site 2: Diagnoses & Antidiabetic Medications */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="badge-site2">Site 2 Database</span>
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                      Diagnoses & 23 Antidiabetic Medications
                    </h4>
                  </div>
                  <span className="text-[11px] text-slate-400 font-mono">Vertical Fragment</span>
                </div>

                <div className="p-4 bg-purple-50/40 border border-purple-200/60 rounded-xl space-y-3 text-xs">
                  {/* Diagnosis codes */}
                  <div className="grid grid-cols-3 gap-3">
                    <div>
                      <span className="text-slate-500 block text-[11px]">Primary (diag_1)</span>
                      <strong className="text-purple-900 font-mono">{selectedEncounter.diagnosis_medication?.diag_1 || selectedEncounter.diag_1 || "None"}</strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block text-[11px]">Secondary (diag_2)</span>
                      <strong className="text-purple-900 font-mono">{selectedEncounter.diagnosis_medication?.diag_2 || selectedEncounter.diag_2 || "None"}</strong>
                    </div>
                    <div>
                      <span className="text-slate-500 block text-[11px]">Tertiary (diag_3)</span>
                      <strong className="text-purple-900 font-mono">{selectedEncounter.diagnosis_medication?.diag_3 || selectedEncounter.diag_3 || "None"}</strong>
                    </div>
                  </div>

                  {/* Medication Status */}
                  <div className="pt-2 border-t border-purple-200/40 grid grid-cols-3 gap-2">
                    <div>
                      <span className="text-slate-500 block text-[11px]">Insulin</span>
                      <span className="font-semibold text-slate-800">{selectedEncounter.diagnosis_medication?.insulin || selectedEncounter.insulin || "No"}</span>
                    </div>
                    <div>
                      <span className="text-slate-500 block text-[11px]">Metformin</span>
                      <span className="font-semibold text-slate-800">{selectedEncounter.diagnosis_medication?.metformin || selectedEncounter.metformin || "No"}</span>
                    </div>
                    <div>
                      <span className="text-slate-500 block text-[11px]">Med Change</span>
                      <span className="font-semibold text-slate-800">{selectedEncounter.diagnosis_medication?.change || selectedEncounter.change || "No"}</span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Site 3: Labs, Procedures & Outcome */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="badge-site3">Site 3 Database</span>
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
                      Laboratory Tests & Clinical Readmission
                    </h4>
                  </div>
                  <span className="text-[11px] text-slate-400 font-mono">Range Partitioned</span>
                </div>

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 p-4 bg-emerald-50/40 border border-emerald-200/60 rounded-xl text-xs">
                  <div>
                    <span className="text-slate-500 block text-[11px]">Lab Procedures</span>
                    <strong className="text-slate-900">{selectedEncounter.lab_clinical?.num_lab_procedures ?? selectedEncounter.num_lab_procedures ?? 0} tests</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">Num Medications</span>
                    <strong className="text-slate-900">{selectedEncounter.lab_clinical?.num_medications ?? selectedEncounter.num_medications ?? 0} drugs</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">HbA1c Result</span>
                    <strong className="text-slate-900">{selectedEncounter.lab_clinical?.a1c_result || selectedEncounter.a1c_result || "None"}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">Max Glucose Serum</span>
                    <strong className="text-slate-900">{selectedEncounter.lab_clinical?.max_glu_serum || selectedEncounter.max_glu_serum || "None"}</strong>
                  </div>
                  <div>
                    <span className="text-slate-500 block text-[11px]">30-Day Readmission</span>
                    <strong className={selectedEncounter.readmitted === "<30" ? "text-red-700 font-bold" : "text-emerald-700 font-bold"}>
                      {selectedEncounter.readmitted || "NO"}
                    </strong>
                  </div>
                </div>
              </div>
            </div>

            {/* Drawer Footer Actions */}
            <div className="p-5 border-t border-slate-200 bg-slate-50 flex items-center justify-between sticky bottom-0">
              <Link
                to={`/xai-report?encounter_id=${selectedEncounter.encounter_id}`}
                className="px-4 py-2.5 bg-purple-50 text-purple-700 hover:bg-purple-100 rounded-xl text-xs font-semibold flex items-center gap-1.5 transition-colors"
              >
                <Sparkles className="w-4 h-4 text-purple-600" />
                <span>Explain Risk (SHAP)</span>
              </Link>
              <Link
                to={`/prediction?encounter_id=${selectedEncounter.encounter_id}`}
                className="px-5 py-2.5 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-semibold shadow-sm flex items-center gap-1.5 transition-colors"
              >
                <Activity className="w-4 h-4" />
                <span>Run Risk Prediction</span>
              </Link>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
