/**
 * src/components/Layout.jsx
 * -------------------------
 * Application layout shell containing the clinical navigation sidebar,
 * top status banner, and content viewport.
 */

import React, { useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import {
  LayoutDashboard,
  Users,
  Activity,
  Sparkles,
  Database,
  BarChart2,
  ShieldCheck,
  LogOut,
  Menu,
  X,
  HeartPulse,
  Server,
  AlertTriangle,
} from "lucide-react";

export default function Layout({ children }) {
  const { user, role, isAdmin, logout } = useAuth();
  const location = useLocation();
  const [mobileOpen, setMobileOpen] = useState(false);

  const navItems = [
    {
      category: "Clinical Overview",
      items: [
        { label: "Dashboard", path: "/dashboard", icon: LayoutDashboard },
        { label: "Patient Records", path: "/patients", icon: Users },
        { label: "Risk Prediction", path: "/prediction", icon: Activity },
        { label: "Explainable AI", path: "/xai-report", icon: Sparkles },
        { label: "Model Evaluation", path: "/model-eval", icon: BarChart2 },
      ],
    },
    ...(isAdmin
      ? [
          {
            category: "Distributed Systems",
            items: [
              { label: "DDBMS Monitor", path: "/db-monitor", icon: Database },
              { label: "User Management", path: "/admin", icon: ShieldCheck },
            ],
          },
        ]
      : []),
  ];

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col md:flex-row">
      {/* ─── Mobile Header ──────────────────────────────────────────────────── */}
      <header className="md:hidden bg-white border-b border-slate-200 px-4 py-3 flex items-center justify-between sticky top-0 z-40">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-lg bg-teal-600 text-white flex items-center justify-center font-bold shadow-sm">
            <HeartPulse className="w-5 h-5" />
          </div>
          <span className="font-heading font-bold text-slate-900 text-base">MediPulse DDBMS</span>
        </div>
        <button
          onClick={() => setMobileOpen(!mobileOpen)}
          className="p-1.5 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-lg"
          aria-label="Toggle menu"
        >
          {mobileOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
        </button>
      </header>

      {/* ─── Sidebar Navigation ─────────────────────────────────────────────── */}
      {/* Mobile overlay backdrop */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/40 backdrop-blur-sm md:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <aside
        className={`fixed inset-y-0 left-0 z-50 w-64 bg-white border-r border-slate-200/80 flex flex-col transition-transform duration-300 ease-in-out md:relative md:translate-x-0 ${
          mobileOpen ? "translate-x-0 shadow-2xl" : "-translate-x-full"
        } md:flex md:shadow-none`}
      >
        {/* Brand Logo */}
        <div className="p-5 border-b border-slate-100 flex items-center justify-between">
          <Link to="/dashboard" className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-teal-700 to-teal-500 text-white flex items-center justify-center shadow-md shadow-teal-500/20">
              <HeartPulse className="w-6 h-6" />
            </div>
            <div>
              <span className="font-heading font-extrabold text-slate-900 text-lg tracking-tight block leading-tight">
                MediPulse
              </span>
              <span className="text-[11px] font-semibold tracking-wider uppercase text-teal-700 block">
                Distributed DBMS AI
              </span>
            </div>
          </Link>
          <button
            onClick={() => setMobileOpen(false)}
            className="md:hidden p-1 text-slate-400 hover:text-slate-600 rounded"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Navigation Categories */}
        <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-6">
          {navItems.map((group, idx) => (
            <div key={idx}>
              <h3 className="px-3 text-[11px] font-bold uppercase tracking-wider text-slate-600 mb-2">
                {group.category}
              </h3>
              <ul className="space-y-1">
                {group.items.map((item) => {
                  const Icon = item.icon;
                  const isActive = location.pathname === item.path;
                  return (
                    <li key={item.path}>
                      <Link
                        to={item.path}
                        onClick={() => setMobileOpen(false)}
                        className={`flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium transition-all ${
                          isActive
                            ? "bg-teal-50 text-teal-800 font-semibold shadow-xs border border-teal-200/60"
                            : "text-slate-600 hover:text-slate-900 hover:bg-slate-100/70"
                        }`}
                      >
                        <Icon
                          className={`w-4 h-4 transition-colors ${
                            isActive ? "text-teal-700" : "text-slate-600"
                          }`}
                        />
                        <span>{item.label}</span>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </nav>

        {/* System & DB Status Pill */}
        <div className="px-4 py-3 bg-slate-50 border-t border-slate-100">
          <div className="flex items-center justify-between text-xs mb-1.5">
            <span className="text-slate-500 font-medium flex items-center gap-1.5">
              <Server className="w-3.5 h-3.5 text-teal-600" />
              <span>DDBMS Topology</span>
            </span>
            <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
              <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
              3 Sites Live
            </span>
          </div>
          <div className="grid grid-cols-3 gap-1 text-[10px] text-center font-medium">
            <span className="bg-blue-50 text-blue-700 border border-blue-200/60 rounded px-1 py-0.5" title="Site 1: Patient & Admission">
              Site 1
            </span>
            <span className="bg-purple-50 text-purple-700 border border-purple-200/60 rounded px-1 py-0.5" title="Site 2: Diagnoses & Meds">
              Site 2
            </span>
            <span className="bg-emerald-50 text-emerald-700 border border-emerald-200/60 rounded px-1 py-0.5" title="Site 3: Lab & Outcomes">
              Site 3
            </span>
          </div>
        </div>

        {/* User Account & Logout */}
        <div className="p-4 border-t border-slate-200/80 bg-white flex items-center justify-between">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="w-9 h-9 rounded-full bg-slate-100 border border-slate-300 flex items-center justify-center font-bold text-slate-700 text-sm shrink-0">
              {user?.username?.charAt(0).toUpperCase() || "U"}
            </div>
            <div className="overflow-hidden">
              <p className="text-sm font-semibold text-slate-900 truncate">
                {user?.full_name || user?.username || "Clinician"}
              </p>
              <span
                className={`inline-block text-[10px] font-semibold px-2 py-0.2 rounded-full uppercase tracking-wider ${
                  isAdmin
                    ? "bg-purple-100 text-purple-800"
                    : "bg-teal-100 text-teal-800"
                }`}
              >
                {isAdmin ? "Admin" : "Healthcare"}
              </span>
            </div>
          </div>
          <button
            onClick={logout}
            title="Log out"
            className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </aside>

      {/* ─── Main Content Viewport ──────────────────────────────────────────── */}
      <div className="flex-1 flex flex-col min-w-0 overflow-y-auto">
        {/* Research Prototype Disclaimer Banner */}
        <div className="bg-amber-50/90 border-b border-amber-200/60 px-4 py-2 flex items-center justify-between text-xs text-amber-900">
          <div className="flex items-center gap-2 max-w-4xl">
            <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
            <span>
              <strong>Clinical Research & Decision Support Prototype:</strong> Readmission predictions and SHAP explanations reflect statistical associations on de-identified data and must not be used as unsupervised medical directives.
            </span>
          </div>
          <div className="hidden lg:flex items-center gap-2 font-mono text-[11px] text-amber-800">
            <span>Env: Dev</span>
            <span>•</span>
            <span>v1.0.0</span>
          </div>
        </div>

        {/* Page Content */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
