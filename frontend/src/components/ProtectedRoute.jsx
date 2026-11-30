/**
 * src/components/ProtectedRoute.jsx
 * ---------------------------------
 * Route guard that validates authentication state and role permissions.
 * Redirects unauthenticated visitors to /login and unauthorized users to /dashboard.
 */

import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { ShieldAlert } from "lucide-react";

export default function ProtectedRoute({ children, requiredRole = null }) {
  const { isAuthenticated, user, role, loading, isAdmin } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex flex-col items-center justify-center p-4">
        <div className="w-12 h-12 border-4 border-brand-500/20 border-t-brand-600 rounded-full animate-spin mb-4" />
        <p className="text-slate-500 font-medium text-sm">Verifying clinical credentials...</p>
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // Admin-only route guard
  if (requiredRole === "admin" && !isAdmin) {
    return (
      <div className="p-8 max-w-2xl mx-auto my-12 bg-white rounded-2xl border border-red-100 shadow-sm text-center">
        <div className="w-14 h-14 bg-red-50 text-red-600 rounded-2xl flex items-center justify-center mx-auto mb-4">
          <ShieldAlert className="w-7 h-7" />
        </div>
        <h2 className="text-xl font-bold text-slate-900 mb-2">Administrative Privileges Required</h2>
        <p className="text-slate-600 mb-6 text-sm">
          Your current account role is <span className="font-semibold text-slate-900">"{role}"</span>.
          Access to Distributed DBMS configuration, node monitoring, and system user management is restricted to system administrators.
        </p>
        <button
          onClick={() => window.history.back()}
          className="px-5 py-2.5 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-sm font-medium transition-colors"
        >
          Return to Previous Page
        </button>
      </div>
    );
  }

  return children;
}
