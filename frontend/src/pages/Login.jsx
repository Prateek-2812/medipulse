/**
 * src/pages/Login.jsx
 * -------------------
 * Clinical Portal Login page with role-based sign-in and quick-fill demo buttons.
 */

import React, { useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import {
  HeartPulse,
  Lock,
  User,
  ShieldCheck,
  Stethoscope,
  Database,
  BrainCircuit,
  ArrowRight,
  AlertCircle,
} from "lucide-react";

export default function Login() {
  const { login, isAuthenticated, loading: authLoading } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const from = location.state?.from?.pathname || "/dashboard";

  React.useEffect(() => {
    if (!authLoading && isAuthenticated) {
      navigate(from, { replace: true });
    }
  }, [authLoading, isAuthenticated, navigate, from]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);

    try {
      await login(username, password);
      navigate(from, { replace: true });
    } catch (err) {
      console.error("Login failure:", err);
      const detail = err.response?.data?.detail || "Invalid username or password. Please verify credentials.";
      setError(detail);
    } finally {
      setLoading(false);
    }
  };

  const handleDemoFill = (demoUser, demoPass) => {
    setUsername(demoUser);
    setPassword(demoPass);
    setError("");
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-100 via-teal-50/40 to-slate-100 flex items-center justify-center p-4">
      <div className="max-w-4xl w-full grid grid-cols-1 md:grid-cols-2 bg-white rounded-3xl shadow-xl shadow-slate-200/60 border border-slate-200/80 overflow-hidden">
        {/* Left Side: Brand & Feature Highlights */}
        <div className="p-8 lg:p-10 bg-gradient-to-br from-teal-800 via-teal-900 to-slate-900 text-white flex flex-col justify-between relative overflow-hidden">
          <div className="absolute top-0 right-0 -mr-16 -mt-16 w-64 h-64 bg-teal-500/10 rounded-full blur-3xl pointer-events-none" />
          <div className="absolute bottom-0 left-0 -ml-16 -mb-16 w-64 h-64 bg-blue-500/10 rounded-full blur-3xl pointer-events-none" />

          <div>
            <div className="flex items-center gap-3 mb-6">
              <div className="w-11 h-11 rounded-2xl bg-teal-500/20 border border-teal-400/30 flex items-center justify-center text-teal-300">
                <HeartPulse className="w-6 h-6" />
              </div>
              <div>
                <span className="font-heading font-extrabold text-xl tracking-tight block">
                  MediPulse
                </span>
                <span className="text-xs uppercase tracking-widest text-teal-300 font-semibold">
                  Distributed DBMS & AI
                </span>
              </div>
            </div>

            <h1 className="text-2xl lg:text-3xl font-heading font-bold text-white mb-4 leading-snug">
              Clinical Readmission Risk & Distributed Systems Platform
            </h1>
            <p className="text-teal-100/80 text-sm leading-relaxed mb-8">
              Seamlessly integrates patient demographics, diagnostic ICD-9 codes, antidiabetic medications, and lab clinical metrics partitioned across three independent database sites.
            </p>

            {/* Feature Bullets */}
            <div className="space-y-4 text-xs text-teal-100/90">
              <div className="flex items-start gap-3">
                <div className="w-6 h-6 rounded-lg bg-teal-500/20 flex items-center justify-center text-teal-300 shrink-0 mt-0.5">
                  <Database className="w-3.5 h-3.5" />
                </div>
                <div>
                  <strong className="text-white block font-semibold">3-Site Distributed Architecture</strong>
                  Horizontal admission fragments, vertical medication columns & range partitions.
                </div>
              </div>

              <div className="flex items-start gap-3">
                <div className="w-6 h-6 rounded-lg bg-teal-500/20 flex items-center justify-center text-teal-300 shrink-0 mt-0.5">
                  <BrainCircuit className="w-3.5 h-3.5" />
                </div>
                <div>
                  <strong className="text-white block font-semibold">AI Risk Stratification & SHAP XAI</strong>
                  Ensemble models trained with class-imbalance weighting and local waterfall explanations.
                </div>
              </div>

              <div className="flex items-start gap-3">
                <div className="w-6 h-6 rounded-lg bg-teal-500/20 flex items-center justify-center text-teal-300 shrink-0 mt-0.5">
                  <ShieldCheck className="w-3.5 h-3.5" />
                </div>
                <div>
                  <strong className="text-white block font-semibold">Strict Role-Based Access Control</strong>
                  Isolated administrator monitoring and clinical decision-support workflows.
                </div>
              </div>
            </div>
          </div>

          <div className="pt-8 mt-8 border-t border-teal-700/40 text-[11px] text-teal-300/70 flex items-center justify-between">
            <span>Hospital Research Prototype</span>
            <span>HIPAA De-Identified Data</span>
          </div>
        </div>

        {/* Right Side: Login Form */}
        <div className="p-8 lg:p-10 flex flex-col justify-center">
          <div className="mb-6">
            <h2 className="text-2xl font-heading font-bold text-slate-900 mb-1">
              Sign In to MediPulse
            </h2>
            <p className="text-slate-500 text-sm">
              Enter your clinical credentials or select a demo account below.
            </p>
          </div>

          {error && (
            <div className="mb-5 p-3.5 bg-red-50 border border-red-200 rounded-xl flex items-center gap-2.5 text-sm text-red-700">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700 mb-1.5">
                Username
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                  <User className="w-4 h-4" />
                </div>
                <input
                  type="text"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="e.g. doctor or admin"
                  className="w-full pl-10 pr-4 py-2.5 bg-slate-50 border border-slate-300 rounded-xl text-slate-900 text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-transparent transition-all"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wider text-slate-700 mb-1.5">
                Password
              </label>
              <div className="relative">
                <div className="absolute inset-y-0 left-0 pl-3.5 flex items-center pointer-events-none text-slate-400">
                  <Lock className="w-4 h-4" />
                </div>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="w-full pl-10 pr-4 py-2.5 bg-slate-50 border border-slate-300 rounded-xl text-slate-900 text-sm focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500 focus:border-transparent transition-all"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3 px-4 bg-teal-600 hover:bg-teal-700 active:bg-teal-800 text-white rounded-xl font-semibold text-sm shadow-md shadow-teal-600/20 flex items-center justify-center gap-2 transition-all disabled:opacity-50"
            >
              {loading ? (
                <>
                  <div className="w-4 h-4 border-2 border-white/30 border-t-white rounded-full animate-spin" />
                  <span>Verifying Credentials...</span>
                </>
              ) : (
                <>
                  <span>Sign In</span>
                  <ArrowRight className="w-4 h-4" />
                </>
              )}
            </button>
          </form>

          {/* Quick Demo Fill Buttons */}
          <div className="mt-8 pt-6 border-t border-slate-100">
            <span className="block text-xs font-semibold uppercase tracking-wider text-slate-400 text-center mb-3">
              Quick Demo Accounts
            </span>
            <div className="grid grid-cols-2 gap-2.5">
              <button
                type="button"
                onClick={() => handleDemoFill("doctor", "DoctorPass123!")}
                className="flex items-center gap-2 p-2.5 rounded-xl border border-teal-200 bg-teal-50/60 hover:bg-teal-50 text-teal-800 text-left transition-all group"
              >
                <div className="w-8 h-8 rounded-lg bg-teal-100 text-teal-700 flex items-center justify-center shrink-0">
                  <Stethoscope className="w-4 h-4" />
                </div>
                <div className="overflow-hidden">
                  <span className="block text-xs font-bold leading-tight">Healthcare</span>
                  <span className="block text-[11px] text-teal-600 truncate">doctor / DoctorPass123!</span>
                </div>
              </button>

              <button
                type="button"
                onClick={() => handleDemoFill("admin", "AdminPass123!")}
                className="flex items-center gap-2 p-2.5 rounded-xl border border-purple-200 bg-purple-50/60 hover:bg-purple-50 text-purple-800 text-left transition-all group"
              >
                <div className="w-8 h-8 rounded-lg bg-purple-100 text-purple-700 flex items-center justify-center shrink-0">
                  <ShieldCheck className="w-4 h-4" />
                </div>
                <div className="overflow-hidden">
                  <span className="block text-xs font-bold leading-tight">Administrator</span>
                  <span className="block text-[11px] text-purple-600 truncate">admin / AdminPass123!</span>
                </div>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
