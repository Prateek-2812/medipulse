import React from "react";
import { Link } from "react-router-dom";
import { FileQuestion, Home } from "lucide-react";

export default function NotFound() {
  return (
    <div className="min-h-screen flex flex-col items-center justify-center bg-slate-50 p-4 text-center">
      <div className="w-16 h-16 bg-slate-100 border border-slate-200 text-slate-500 rounded-2xl flex items-center justify-center mb-4">
        <FileQuestion className="w-8 h-8" />
      </div>
      <h1 className="text-3xl font-heading font-extrabold text-slate-900 mb-2">
        404 — Clinical Resource Not Found
      </h1>
      <p className="text-slate-600 text-sm max-w-md mb-6">
        The requested URL path does not correspond to an active portal view or distributed database partition.
      </p>
      <Link
        to="/dashboard"
        className="inline-flex items-center gap-2 px-5 py-2.5 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-sm font-semibold transition-colors"
      >
        <Home className="w-4 h-4" />
        <span>Return to Dashboard</span>
      </Link>
    </div>
  );
}
