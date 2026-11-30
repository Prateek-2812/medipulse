/**
 * src/services/api.js
 * -------------------
 * Centralized Axios client and API methods for all backend services:
 * Authentication, Dashboard, Patients, Predictions, XAI, DDBMS, and Admin.
 */

import axios from "axios";

const api = axios.create({
  baseURL: "/api",
  headers: { "Content-Type": "application/json" },
  timeout: 20000,
});

// Request interceptor: attach JWT token from localStorage
api.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem("access_token");
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

// Response interceptor: on 401, clear stored credentials and redirect to /login
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && !window.location.pathname.includes("/login")) {
      localStorage.removeItem("access_token");
      localStorage.removeItem("user_role");
      localStorage.removeItem("username");
      window.location.href = "/login";
    }
    return Promise.reject(error);
  }
);

// ─── Service API Calls ───────────────────────────────────────────────────────

export const authAPI = {
  login: async (username, password) => {
    const res = await api.post("/auth/login", { username, password });
    return res.data;
  },
  getMe: async () => {
    const res = await api.get("/auth/me");
    return res.data;
  },
};

export const dashboardAPI = {
  getSummary: async () => {
    const res = await api.get("/dashboard/summary");
    return res.data;
  },
};

export const patientsAPI = {
  search: async (params = {}) => {
    const res = await api.get("/patients", { params });
    return res.data;
  },
  getEncounter: async (encounterId) => {
    const res = await api.get(`/patients/${encounterId}`);
    return res.data;
  },
};

export const predictionAPI = {
  predict: async (payload) => {
    const res = await api.post("/predict", payload);
    return res.data;
  },
  getEvaluation: async () => {
    const res = await api.get("/models/evaluation");
    return res.data;
  },
};

export const xaiAPI = {
  getExplanation: async (encounterId, modelName = "best") => {
    const res = await api.get(`/explain/${encounterId}`, { params: { model_name: modelName } });
    return res.data;
  },
  explainPayload: async (payload) => {
    const res = await api.post("/xai/explain", payload);
    return res.data;
  },
  getGlobalImportance: async (modelName = "best", topN = 15) => {
    const res = await api.get("/xai/global-importance", { params: { model_name: modelName, top_n: topN } });
    return res.data;
  },
};

export const ddbmsAPI = {
  getSites: async () => {
    const res = await api.get("/ddbms/sites");
    return res.data;
  },
  getFragmentation: async () => {
    const res = await api.get("/ddbms/fragmentation");
    return res.data;
  },
  getQueryLog: async (params = {}) => {
    const res = await api.get("/ddbms/query-log", { params });
    return res.data;
  },
  getConsistency: async () => {
    const res = await api.get("/ddbms/consistency");
    return res.data;
  },
  getWhitelist: async () => {
    const res = await api.get("/ddbms/run-query/whitelist");
    return res.data;
  },
  runQuery: async (queryKey, params = {}) => {
    const res = await api.post("/ddbms/run-query", { query_key: queryKey, params });
    return res.data;
  },
  // 2PC transaction demo
  create2PC: async (data, simulateFailureAtSite = null) => {
    const payload = { ...data, simulate_failure_at_site: simulateFailureAtSite };
    const res = await api.post("/distributed/transaction/create", payload);
    return res.data;
  },
};

export const adminAPI = {
  listUsers: async (params = {}) => {
    const res = await api.get("/admin/users", { params });
    return res.data;
  },
  createUser: async (userData) => {
    const res = await api.post("/admin/users", userData);
    return res.data;
  },
  updateUser: async (userId, updateData) => {
    const res = await api.put(`/admin/users/${userId}`, updateData);
    return res.data;
  },
  deleteUser: async (userId) => {
    const res = await api.delete(`/admin/users/${userId}`);
    return res.data;
  },
  getAuditLogs: async (params = {}) => {
    const res = await api.get("/admin/audit-logs", { params });
    return res.data;
  },
};

export default api;
