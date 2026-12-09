import { useCallback, useEffect, useState } from "react";
import api, { errMsg } from "../api";
import { useAuth } from "../auth";
import { fmtDateTime } from "../utils";

const ROLES = ["admin", "reviewer", "uploader", "viewer"];
const EMPTY = { email: "", full_name: "", password: "", role: "uploader" };

export default function Users() {
  const { user: me } = useAuth();
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      setUsers((await api.get("/users")).data);
      setError("");
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function act(fn, okMsg) {
    setBusy(true); setError(""); setNotice("");
    try { await fn(); setNotice(okMsg); await load(); } catch (e) { setError(errMsg(e)); } finally { setBusy(false); }
  }

  const create = (e) => {
    e.preventDefault();
    act(async () => { await api.post("/users", form); setForm(EMPTY); }, `User ${form.email} created`);
  };
  const patch = (u, body, msg) => act(() => api.patch(`/users/${u.id}`, body), msg);
  const resetPassword = (u) => {
    const pw = window.prompt(`New password for ${u.email} (min 8 characters):`);
    if (pw === null) return;
    if (pw.length < 8) return setError("Password must be at least 8 characters");
    patch(u, { password: pw }, `Password updated for ${u.email}`);
  };

  return (
    <div className="card">
      <h2>Users</h2>
      <p className="muted">Create accounts, change roles, disable access and reset passwords.</p>

      <form className="user-form" onSubmit={create}>
        <label>Email<input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
        <label>Full name<input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} /></label>
        <label>Password<input type="password" required minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
        <label>Role
          <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} style={{ width: "100%", padding: "8px 10px" }}>
            {ROLES.map((r) => <option key={r}>{r}</option>)}
          </select>
        </label>
        <button className="btn btn-primary" disabled={busy}>Create user</button>
      </form>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-ok">{notice}</div>}

      <div className="table-wrap">
        <table className="table">
          <thead><tr><th>Email</th><th>Name</th><th>Role</th><th>Status</th><th>Created</th><th>Actions</th></tr></thead>
          <tbody>
            {users.map((u) => {
              const self = u.id === me.id;
              return (
                <tr key={u.id} className={`static ${u.is_active ? "" : "inactive"}`}>
                  <td>{u.email}{self && <span className="muted"> (you)</span>}</td>
                  <td>{u.full_name || "-"}</td>
                  <td>
                    <select value={u.role} disabled={self || busy} onChange={(e) => patch(u, { role: e.target.value }, `Role updated for ${u.email}`)}>
                      {ROLES.map((r) => <option key={r}>{r}</option>)}
                    </select>
                  </td>
                  <td>{u.is_active ? <span className="badge badge-approved">Active</span> : <span className="badge badge-rejected">Disabled</span>}</td>
                  <td>{fmtDateTime(u.created_at)}</td>
                  <td className="row-actions">
                    <button className="link" disabled={busy} onClick={() => resetPassword(u)}>Reset password</button>
                    {!self && (
                      <button className="link" disabled={busy} onClick={() => patch(u, { is_active: !u.is_active }, `${u.email} ${u.is_active ? "disabled" : "enabled"}`)}>
                        {u.is_active ? "Disable" : "Enable"}
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
            {loading && <tr><td colSpan="6" className="empty">Loading...</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
