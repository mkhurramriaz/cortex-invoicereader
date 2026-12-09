import { useCallback, useEffect, useState } from "react";
import api, { errMsg } from "../api";
import { useAuth } from "../auth";
import { ConfirmDialog, useToast } from "../components/UI";
import { fmtDateTime } from "../utils";

const ROLES = ["admin", "reviewer", "uploader", "viewer"];
const EMPTY = { email: "", full_name: "", password: "", role: "uploader" };

export default function Users() {
  const { user: me } = useAuth();
  const toast = useToast();
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState(EMPTY);
  const [roleDraft, setRoleDraft] = useState({});
  const [statusFilter, setStatusFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [pwTarget, setPwTarget] = useState(null);
  const [pwValue, setPwValue] = useState("");
  const [rejectTarget, setRejectTarget] = useState(null);
  const [rejectReason, setRejectReason] = useState("");

  const load = useCallback(async () => {
    try {
      const r = await api.get("/users");
      setUsers(r.data);
      const drafts = {};
      r.data.forEach((u) => {
        if (u.status === "pending") drafts[u.id] = u.requested_role || u.role || "viewer";
      });
      setRoleDraft(drafts);
      setError("");
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  async function act(fn, okMsg) {
    setBusy(true);
    setError("");
    try {
      await fn();
      toast(okMsg, "ok");
      await load();
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  const create = (e) => {
    e.preventDefault();
    act(async () => {
      await api.post("/users", form);
      setForm(EMPTY);
    }, `User ${form.email} created`);
  };

  const patch = (u, body, msg) => act(() => api.patch(`/users/${u.id}`, body), msg);
  const approve = (u) =>
    act(
      () => api.post(`/users/${u.id}/approve`, { role: roleDraft[u.id] || u.requested_role || u.role }),
      `${u.email} approved as ${(roleDraft[u.id] || u.role).toUpperCase()}`
    );

  const confirmReject = () => {
    if (!rejectTarget) return;
    act(async () => {
      await api.post(`/users/${rejectTarget.id}/reject`, { reason: rejectReason });
      setRejectTarget(null);
      setRejectReason("");
    }, `${rejectTarget.email} registration rejected`);
  };

  const confirmPwReset = () => {
    if (!pwTarget) return;
    if (pwValue.length < 8) return setError("Password must be at least 8 characters");
    act(async () => {
      await api.patch(`/users/${pwTarget.id}`, { password: pwValue });
      setPwTarget(null);
      setPwValue("");
    }, `Password updated for ${pwTarget.email}`);
  };

  const pendingUsers = users.filter((u) => u.status === "pending");
  const filteredUsers = users.filter((u) => {
    if (!statusFilter) return true;
    return u.status === statusFilter;
  });

  const statusBadge = (u) => {
    if (u.status === "pending") return <span className="badge badge-needs_review">Pending</span>;
    if (u.status === "rejected") return <span className="badge badge-rejected">Rejected</span>;
    if (u.is_active) return <span className="badge badge-approved">Active</span>;
    return <span className="badge badge-rejected">Disabled</span>;
  };

  return (
    <div className="page-stack">
      {pendingUsers.length > 0 && (
        <div className="card pending-card">
          <div className="card-head">
            <div>
              <h2 style={{ margin: 0 }}>
                Pending Approval Requests <span className="count">{pendingUsers.length}</span>
              </h2>
              <p className="muted" style={{ margin: "4px 0 0" }}>
                Review signup requests, confirm or assign roles, and approve or reject access.
              </p>
            </div>
          </div>

          <div className="table-wrap" style={{ marginTop: 12 }}>
            <table className="table">
              <thead>
                <tr>
                  <th>Email</th>
                  <th>Name</th>
                  <th>Requested</th>
                  <th>Assign Role</th>
                  <th>Registered</th>
                  <th>Decision</th>
                </tr>
              </thead>
              <tbody>
                {pendingUsers.map((u) => (
                  <tr key={u.id} className="static">
                    <td><b>{u.email}</b></td>
                    <td>{u.full_name || "-"}</td>
                    <td><span className={`role role-${u.requested_role || u.role}`}>{u.requested_role || u.role}</span></td>
                    <td>
                      <select
                        value={roleDraft[u.id] || u.requested_role || u.role}
                        onChange={(e) => setRoleDraft((d) => ({ ...d, [u.id]: e.target.value }))}
                        disabled={busy}
                      >
                        {ROLES.map((r) => <option key={r} value={r}>{r.toUpperCase()}</option>)}
                      </select>
                    </td>
                    <td>{fmtDateTime(u.created_at)}</td>
                    <td className="row-actions">
                      <button className="btn btn-primary btn-sm" disabled={busy} onClick={() => approve(u)}>Approve</button>
                      <button className="btn btn-danger btn-sm" disabled={busy} onClick={() => setRejectTarget(u)}>Reject</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-head">
          <div>
            <h2 style={{ margin: 0 }}>User Management</h2>
            <p className="muted" style={{ margin: "4px 0 0" }}>Create accounts, assign roles, activate/deactivate users, and reset passwords.</p>
          </div>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} style={{ width: "auto" }}>
            <option value="">All statuses</option>
            <option value="active">Active</option>
            <option value="pending">Pending</option>
            <option value="disabled">Disabled</option>
            <option value="rejected">Rejected</option>
          </select>
        </div>

        <form className="user-form" onSubmit={create}>
          <label>Email<input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
          <label>Full name<input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></label>
          <label>Password<input type="password" required minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
          <label>Role
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              {ROLES.map((r) => <option key={r} value={r}>{r.toUpperCase()}</option>)}
            </select>
          </label>
          <button className="btn btn-primary" disabled={busy}>Create user</button>
        </form>

        {error && <div className="alert alert-error">{error}</div>}

        <div className="table-wrap" style={{ marginTop: 12 }}>
          <table className="table">
            <thead><tr><th>Email</th><th>Name</th><th>Role</th><th>Status</th><th>Created</th><th>Actions</th></tr></thead>
            <tbody>
              {filteredUsers.map((u) => {
                const self = u.id === me.id;
                return (
                  <tr key={u.id} className={`static ${u.is_active ? "" : "inactive"}`}>
                    <td>{u.email}{self && <span className="muted"> (you)</span>}</td>
                    <td>{u.full_name || "-"}</td>
                    <td>
                      <select
                        value={u.role}
                        disabled={self || busy}
                        onChange={(e) => patch(u, { role: e.target.value }, `Role updated for ${u.email}`)}
                      >
                        {ROLES.map((r) => <option key={r} value={r}>{r.toUpperCase()}</option>)}
                      </select>
                    </td>
                    <td>{statusBadge(u)}</td>
                    <td>{fmtDateTime(u.created_at)}</td>
                    <td className="row-actions">
                      {u.status === "pending" ? (
                        <>
                          <button className="link" disabled={busy} onClick={() => approve(u)}>Approve</button>
                          <button className="link error" disabled={busy} onClick={() => setRejectTarget(u)}>Reject</button>
                        </>
                      ) : (
                        <>
                          <button className="link" disabled={busy} onClick={() => { setPwTarget(u); setPwValue(""); }}>Reset password</button>
                          {!self && (
                            <button
                              className="link"
                              disabled={busy}
                              onClick={() => patch(u, { is_active: !u.is_active }, `${u.email} ${u.is_active ? "deactivated" : "activated"}`)}
                            >
                              {u.is_active ? "Deactivate" : "Activate"}
                            </button>
                          )}
                        </>
                      )}
                    </td>
                  </tr>
                );
              })}
              {loading && <tr><td colSpan="6" className="empty">Loading...</td></tr>}
              {!loading && filteredUsers.length === 0 && <tr><td colSpan="6" className="empty">No users match the filter.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>

      <ConfirmDialog
        open={!!rejectTarget}
        title={`Reject registration for ${rejectTarget?.email}?`}
        message="This user will not be able to sign in."
        confirmLabel="Reject request"
        danger
        busy={busy}
        onCancel={() => { setRejectTarget(null); setRejectReason(""); }}
        onConfirm={confirmReject}
        details={
          <label>
            Reason (optional)
            <input value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} placeholder="e.g. Unrecognized contractor" />
          </label>
        }
      />

      <ConfirmDialog
        open={!!pwTarget}
        title={`Reset password for ${pwTarget?.email}`}
        message="Enter a new password (minimum 8 characters). Existing sessions will be invalidated."
        confirmLabel="Update password"
        busy={busy}
        onCancel={() => { setPwTarget(null); setPwValue(""); }}
        onConfirm={confirmPwReset}
        details={
          <label>
            New password
            <input type="password" minLength={8} value={pwValue} onChange={(e) => setPwValue(e.target.value)} autoFocus />
          </label>
        }
      />
    </div>
  );
}
