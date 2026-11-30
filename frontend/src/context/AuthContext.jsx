/**
 * src/context/AuthContext.jsx
 * ----------------------------
 * React context for managing user authentication state, JWT storage,
 * and Role-Based Access Control (RBAC) helpers.
 */

import React, { createContext, useContext, useState, useEffect, useCallback } from "react";
import { authAPI } from "../services/api";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(() => localStorage.getItem("access_token"));
  const [role, setRole] = useState(() => localStorage.getItem("user_role"));
  const [loading, setLoading] = useState(true);

  // Load current user profile if token is present
  const loadUser = useCallback(async () => {
    const storedToken = localStorage.getItem("access_token");
    if (!storedToken) {
      setUser(null);
      setRole(null);
      setLoading(false);
      return;
    }

    try {
      const profile = await authAPI.getMe();
      setUser(profile);
      setRole(profile.role);
      localStorage.setItem("user_role", profile.role);
      localStorage.setItem("username", profile.username);
    } catch (err) {
      console.warn("Failed to restore authenticated session:", err);
      localStorage.removeItem("access_token");
      localStorage.removeItem("user_role");
      localStorage.removeItem("username");
      setUser(null);
      setRole(null);
      setToken(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUser();
  }, [loadUser]);

  // Login handler
  const login = async (username, password) => {
    const data = await authAPI.login(username, password);
    localStorage.setItem("access_token", data.access_token);
    localStorage.setItem("user_role", data.role);
    localStorage.setItem("username", data.username);
    setToken(data.access_token);
    setRole(data.role);

    // Fetch full user profile
    try {
      const profile = await authAPI.getMe();
      setUser(profile);
      return profile;
    } catch {
      const fallbackUser = { id: data.user_id, username: data.username, role: data.role };
      setUser(fallbackUser);
      return fallbackUser;
    }
  };

  // Logout handler
  const logout = () => {
    localStorage.removeItem("access_token");
    localStorage.removeItem("user_role");
    localStorage.removeItem("username");
    setToken(null);
    setUser(null);
    setRole(null);
    window.location.href = "/login";
  };

  const isAdmin = role === "admin";
  const isHealthcareUser = role === "healthcare_user" || role === "admin";

  const value = {
    user,
    token,
    role,
    isAuthenticated: !loading && !!token && !!user,
    isAdmin,
    isHealthcareUser,
    loading,
    login,
    logout,
    refreshUser: loadUser,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
