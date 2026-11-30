/**
 * src/App.jsx
 * -----------
 * Main application routing with AuthProvider, ProtectedRoute guards,
 * and clinical Layout shell wrapper.
 */

import React from "react";
import { Routes, Route, Navigate } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import ProtectedRoute from "./components/ProtectedRoute";
import Layout from "./components/Layout";

// Application Pages
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Patients from "./pages/Patients";
import Prediction from "./pages/Prediction";
import XAIReport from "./pages/XAIReport";
import DBMonitor from "./pages/DBMonitor";
import ModelEval from "./pages/ModelEval";
import Admin from "./pages/Admin";
import NotFound from "./pages/NotFound";

function App() {
  return (
    <AuthProvider>
      <Routes>
        {/* Public Login Route */}
        <Route path="/login" element={<Login />} />

        {/* Default Redirect to Dashboard */}
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <Navigate to="/dashboard" replace />
            </ProtectedRoute>
          }
        />

        {/* Healthcare & Admin Routes */}
        <Route
          path="/dashboard"
          element={
            <ProtectedRoute>
              <Layout>
                <Dashboard />
              </Layout>
            </ProtectedRoute>
          }
        />

        <Route
          path="/patients"
          element={
            <ProtectedRoute>
              <Layout>
                <Patients />
              </Layout>
            </ProtectedRoute>
          }
        />

        <Route
          path="/prediction"
          element={
            <ProtectedRoute>
              <Layout>
                <Prediction />
              </Layout>
            </ProtectedRoute>
          }
        />

        <Route
          path="/xai-report"
          element={
            <ProtectedRoute>
              <Layout>
                <XAIReport />
              </Layout>
            </ProtectedRoute>
          }
        />

        <Route
          path="/model-eval"
          element={
            <ProtectedRoute>
              <Layout>
                <ModelEval />
              </Layout>
            </ProtectedRoute>
          }
        />

        {/* Admin Only Routes */}
        <Route
          path="/db-monitor"
          element={
            <ProtectedRoute requiredRole="admin">
              <Layout>
                <DBMonitor />
              </Layout>
            </ProtectedRoute>
          }
        />

        <Route
          path="/admin"
          element={
            <ProtectedRoute requiredRole="admin">
              <Layout>
                <Admin />
              </Layout>
            </ProtectedRoute>
          }
        />

        {/* 404 Catch-All */}
        <Route path="*" element={<NotFound />} />
      </Routes>
    </AuthProvider>
  );
}

export default App;
