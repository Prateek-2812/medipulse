/**
 * src/pages/Admin.jsx
 * -------------------
 * Administrative user management console & HIPAA audit log inspector (Admin only).
 * Allows managing user credentials, roles, and auditing patient record accesses.
 */

import React, { useState, useEffect } from "react";
import { adminAPI } from "../services/api";
import { useAuth } from "../context/AuthContext";
import {
  ShieldCheck,
  UserPlus,
  Trash2,
  Edit,
  Clock,
  Search,
  CheckCircle2,
  XCircle,
  AlertCircle,
  FileText,
  User,
  RefreshCw,
  X,
} from "lucide-react";

export default function Admin() {
  const { user: currentUser } = useAuth();

  const [activeTab, setActiveTab] = useState("users"); // "users" or "audit"
  const [users, setUsers] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);

  // Create User Modal State
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [newUsername, setNewUsername] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [newFullName, setNewFullName] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState("healthcare_user");
  const [modalLoading, setModalLoading] = useState(false);
  const [modalError, setModalError] = useState("");

  const loadUsers = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await adminAPI.listUsers({ limit: 100 });
      setUsers(data);
    } catch (err) {
      console.error("Failed to load users:", err);
      setError("Failed to fetch user accounts from Site 1 database.");
    } finally {
      setLoading(false);
    }
  };

  const loadAuditLogs = async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await adminAPI.getAuditLogs({ limit: 100 });
      setAuditLogs(data);
    } catch (err) {
      console.error("Failed to load audit logs:", err);
      setError("Failed to fetch audit log trail.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (activeTab === "users") loadUsers();
    if (activeTab === "audit") loadAuditLogs();
  }, [activeTab]);

  const handleCreateUser = async (e) => {
    e.preventDefault();
    setModalError("");
    setModalLoading(true);

    try {
      await adminAPI.createUser({
        username: newUsername,
        email: newEmail,
        full_name: newFullName,
        password: newPassword,
        role: newRole,
      });
      setShowCreateModal(false);
      setSuccessMsg(`User '${newUsername}' successfully created.`);
      setNewUsername("");
      setNewEmail("");
      setNewFullName("");
      setNewPassword("");
      loadUsers();
    } catch (err) {
      console.error("Create user failed:", err);
      const detail = err.response?.data?.detail || "Failed to create user account.";
      setModalError(detail);
    } finally {
      setModalLoading(false);
    }
  };

  const handleDeleteUser = async (userId, username) => {
    if (currentUser?.id === userId) {
      alert("You cannot delete your own active administrator account.");
      return;
    }
    if (!window.confirm(`Are you sure you want to delete user '${username}'?`)) {
      return;
    }

    try {
      await adminAPI.deleteUser(userId);
      setSuccessMsg(`User '${username}' deleted successfully.`);
      loadUsers();
    } catch (err) {
      console.error("Delete user failed:", err);
      setError("Failed to delete user account.");
    }
  };

  const handleToggleUserStatus = async (userObj) => {
    try {
      await adminAPI.updateUser(userObj.id, { is_active: !userObj.is_active });
      loadUsers();
    } catch (err) {
      console.error("Toggle status failed:", err);
      setError("Failed to update user status.");
    }
  };

  return (
    <div className="space-y-6">
      {/* ─── Header ─────────────────────────────────────────────────────── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl lg:text-3xl font-extrabold text-slate-900 flex items-center gap-2.5">
            <span>Administration & Access Audits</span>
            <span className="p-1.5 rounded-xl bg-purple-100 text-purple-700">
              <ShieldCheck className="w-5 h-5" />
            </span>
          </h1>
          <p className="text-slate-500 text-sm mt-0.5">
            Manage system users, assign role privileges, and inspect immutable HIPAA access logs.
          </p>
        </div>

        {activeTab === "users" && (
          <button
            onClick={() => setShowCreateModal(true)}
            className="inline-flex items-center gap-2 px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded-xl text-xs font-semibold shadow-sm transition-all"
          >
            <UserPlus className="w-4 h-4" />
            <span>Create New User</span>
          </button>
        )}
      </div>

      {successMsg && (
        <div className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl text-xs text-emerald-800 flex items-center justify-between">
          <span>{successMsg}</span>
          <button onClick={() => setSuccessMsg(null)} className="text-emerald-600 hover:text-emerald-800">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {error && (
        <div className="p-3 bg-red-50 border border-red-200 rounded-xl text-xs text-red-700 flex items-center justify-between">
          <span>{error}</span>
          <button onClick={() => setError(null)} className="text-red-600 hover:text-red-800">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* ─── Navigation Tabs ────────────────────────────────────────────── */}
      <div className="flex border-b border-slate-200">
        <button
          onClick={() => setActiveTab("users")}
          className={`pb-3 text-xs font-bold uppercase tracking-wider transition-colors border-b-2 mr-6 ${
            activeTab === "users"
              ? "border-purple-600 text-purple-900"
              : "border-transparent text-slate-400 hover:text-slate-600"
          }`}
        >
          System Users Directory ({users.length})
        </button>
        <button
          onClick={() => setActiveTab("audit")}
          className={`pb-3 text-xs font-bold uppercase tracking-wider transition-colors border-b-2 ${
            activeTab === "audit"
              ? "border-purple-600 text-purple-900"
              : "border-transparent text-slate-400 hover:text-slate-600"
          }`}
        >
          Patient Access Audit Logs ({auditLogs.length})
        </button>
      </div>

      {/* ─── TAB 1: USERS DIRECTORY ──────────────────────────────────────── */}
      {activeTab === "users" && (
        <div className="card-clinical overflow-hidden">
          {loading ? (
            <div className="py-20 text-center text-slate-400 text-xs">Loading user accounts...</div>
          ) : users.length === 0 ? (
            <div className="py-20 text-center text-slate-400 text-xs">No users registered on Site 1.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-50/90 border-b border-slate-200 text-slate-600 font-semibold uppercase text-[11px]">
                    <th className="py-3 px-4">User</th>
                    <th className="py-3 px-4">Email</th>
                    <th className="py-3 px-4">Role</th>
                    <th className="py-3 px-4">Account Status</th>
                    <th className="py-3 px-4">Created</th>
                    <th className="py-3 px-4 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {users.map((u) => (
                    <tr key={u.id} className="hover:bg-slate-50/70 transition-colors">
                      <td className="py-3.5 px-4">
                        <div className="flex items-center gap-2.5">
                          <div className="w-8 h-8 rounded-full bg-slate-100 border border-slate-200 flex items-center justify-center font-bold text-slate-700 text-xs">
                            {u.username.charAt(0).toUpperCase()}
                          </div>
                          <div>
                            <span className="font-bold text-slate-900 block">{u.username}</span>
                            <span className="text-[11px] text-slate-400">{u.full_name || "—"}</span>
                          </div>
                        </div>
                      </td>
                      <td className="py-3.5 px-4 text-slate-600 font-mono text-[11px]">{u.email}</td>
                      <td className="py-3.5 px-4">
                        <span
                          className={`inline-block px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider ${
                            u.role === "admin"
                              ? "bg-purple-100 text-purple-800 border border-purple-200"
                              : "bg-teal-100 text-teal-800 border border-teal-200"
                          }`}
                        >
                          {u.role}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        <button
                          onClick={() => handleToggleUserStatus(u)}
                          className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded text-[10px] font-bold uppercase transition-colors ${
                            u.is_active
                              ? "bg-emerald-50 text-emerald-700 border border-emerald-200 hover:bg-emerald-100"
                              : "bg-slate-100 text-slate-600 border border-slate-200 hover:bg-slate-200"
                          }`}
                        >
                          {u.is_active ? <CheckCircle2 className="w-3 h-3" /> : <XCircle className="w-3 h-3" />}
                          <span>{u.is_active ? "Active" : "Disabled"}</span>
                        </button>
                      </td>
                      <td className="py-3.5 px-4 text-slate-500 font-mono text-[11px]">
                        {u.created_at ? new Date(u.created_at).toLocaleDateString() : "Seed"}
                      </td>
                      <td className="py-3.5 px-4 text-right">
                        {currentUser?.id !== u.id && (
                          <button
                            onClick={() => handleDeleteUser(u.id, u.username)}
                            className="p-1.5 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors"
                            title="Delete User"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* ─── TAB 2: AUDIT LOGS ───────────────────────────────────────────── */}
      {activeTab === "audit" && (
        <div className="card-clinical overflow-hidden">
          {loading ? (
            <div className="py-20 text-center text-slate-400 text-xs">Loading audit logs...</div>
          ) : auditLogs.length === 0 ? (
            <div className="py-20 text-center text-slate-400 text-xs">No audit logs recorded yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead>
                  <tr className="bg-slate-50/90 border-b border-slate-200 text-slate-600 font-semibold uppercase text-[11px]">
                    <th className="py-3 px-4">Timestamp</th>
                    <th className="py-3 px-4">Clinician / User</th>
                    <th className="py-3 px-4">Action</th>
                    <th className="py-3 px-4">Encounter ID</th>
                    <th className="py-3 px-4">Patient #</th>
                    <th className="py-3 px-4">Details</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-mono text-[11px]">
                  {auditLogs.map((log) => (
                    <tr key={log.id} className="hover:bg-slate-50/70">
                      <td className="py-2.5 px-4 text-slate-500">
                        {log.timestamp ? new Date(log.timestamp).toLocaleString() : "Just now"}
                      </td>
                      <td className="py-2.5 px-4 font-sans font-semibold text-slate-900">
                        {log.username}
                      </td>
                      <td className="py-2.5 px-4 font-sans">
                        <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-700">
                          {log.action}
                        </span>
                      </td>
                      <td className="py-2.5 px-4 font-bold text-teal-700">
                        {log.encounter_id || "—"}
                      </td>
                      <td className="py-2.5 px-4 text-slate-600">
                        {log.patient_nbr || "—"}
                      </td>
                      <td className="py-2.5 px-4 font-sans text-slate-500 max-w-xs truncate">
                        {log.details || "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* ─── CREATE USER MODAL ───────────────────────────────────────────── */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 overflow-hidden flex items-center justify-center p-4 bg-slate-900/50 backdrop-blur-xs">
          <div className="w-full max-w-md bg-white rounded-2xl shadow-xl border border-slate-200 p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="font-heading font-bold text-base text-slate-900">
                Create System User Account
              </h3>
              <button
                onClick={() => setShowCreateModal(false)}
                className="p-1 text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {modalError && (
              <div className="p-3 bg-red-50 border border-red-200 rounded-xl text-xs text-red-700">
                {modalError}
              </div>
            )}

            <form onSubmit={handleCreateUser} className="space-y-3 text-xs">
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Username</label>
                <input
                  type="text"
                  required
                  value={newUsername}
                  onChange={(e) => setNewUsername(e.target.value)}
                  placeholder="e.g. dr_adams"
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg focus:outline-none focus:ring-1 focus:ring-purple-500"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Full Name</label>
                <input
                  type="text"
                  value={newFullName}
                  onChange={(e) => setNewFullName(e.target.value)}
                  placeholder="e.g. Dr. John Adams, MD"
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Email Address</label>
                <input
                  type="email"
                  required
                  value={newEmail}
                  onChange={(e) => setNewEmail(e.target.value)}
                  placeholder="e.g. adams@hospital.org"
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">Temporary Password</label>
                <input
                  type="password"
                  required
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="••••••••••••"
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg"
                />
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">System Role</label>
                <select
                  value={newRole}
                  onChange={(e) => setNewRole(e.target.value)}
                  className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg font-semibold"
                >
                  <option value="healthcare_user">Healthcare User (Clinician)</option>
                  <option value="admin">Administrator (Full DDBMS Access)</option>
                </select>
              </div>

              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setShowCreateModal(false)}
                  className="px-4 py-2 border border-slate-200 text-slate-600 rounded-lg font-semibold hover:bg-slate-50"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={modalLoading}
                  className="px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded-lg font-semibold disabled:opacity-50"
                >
                  {modalLoading ? "Creating..." : "Save Account"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
