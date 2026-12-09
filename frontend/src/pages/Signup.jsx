import { useState } from "react";
import { Link, Navigate } from "react-router-dom";
import api, { errMsg } from "../api";
import { useAuth } from "../auth";
import { API_BASE } from "../utils";

const PUBLIC_ROLES = [
  { value: "viewer", label: "Viewer — Read-only access to invoices, vendors & analytics" },
  { value: "uploader", label: "Uploader — Upload invoices and track processing status" },
  { value: "reviewer", label: "Reviewer — Review, edit, approve/reject & export invoices" },
];

export default function Signup() {
  const { user, org } = useAuth();
  const [form, setForm] = useState({
    email: "",
    full_name: "",
    password: "",
    confirm_password: "",
    requested_role: "viewer",
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [submitted, setSubmitted] = useState(false);

  if (user) return <Navigate to="/" replace />;

  const logoSrc = org?.has_logo && org?.logo_url ? `${API_BASE}${org.logo_url}` : null;

  async function submit(e) {
    e.preventDefault();
    setError("");
    if (form.password !== form.confirm_password) {
      return setError("Passwords do not match");
    }
    if (form.password.length < 8 || !/[A-Za-z]/.test(form.password) || !/\d/.test(form.password)) {
      return setError("Password must be at least 8 characters and include a letter and a number");
    }
    setBusy(true);
    try {
      await api.post("/auth/signup", form);
      setSubmitted(true);
    } catch (err) {
      setError(errMsg(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-wrap">
      <div className="card login-card" style={{ width: 420 }}>
        <div className="brand big">
          {logoSrc ? (
            <img src={logoSrc} alt={org.org_name} className="org-logo-img" />
          ) : (
            <span className="logo">{(org?.org_name || "C")[0].toUpperCase()}</span>
          )}
          <span>{org?.org_name || "Cortex InvoiceReader"}</span>
        </div>

        {submitted ? (
          <div className="pending-box">
            <div className="alert alert-ok" style={{ margin: 0 }}>
              <strong>Registration pending approval</strong>
              <p style={{ margin: "6px 0 0" }}>
                Your request for <b>{form.email}</b> ({form.requested_role.toUpperCase()}) has been sent to an administrator. You will be able to sign in once approved.
              </p>
            </div>
            <Link to="/login" className="btn btn-primary" style={{ textAlign: "center" }}>
              Back to Sign in
            </Link>
          </div>
        ) : (
          <form onSubmit={submit} style={{ display: "grid", gap: 12 }}>
            <p className="muted">Create an account. Admin approval is required before signing in.</p>
            <label>
              Email
              <input type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} autoFocus />
            </label>
            <label>
              Full name
              <input value={form.full_name} placeholder="Optional" onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
            </label>
            <label>
              Requested role
              <select
                value={form.requested_role}
                onChange={(e) => setForm({ ...form, requested_role: e.target.value })}
              >
                {PUBLIC_ROLES.map((r) => (
                  <option key={r.value} value={r.value}>{r.label}</option>
                ))}
              </select>
            </label>
            <label>
              Password
              <input type="password" required minLength={8} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
            </label>
            <label>
              Confirm password
              <input type="password" required minLength={8} value={form.confirm_password} onChange={(e) => setForm({ ...form, confirm_password: e.target.value })} />
            </label>
            {error && <div className="alert alert-error">{error}</div>}
            <button className="btn btn-primary" disabled={busy}>
              {busy ? "Submitting..." : "Request account"}
            </button>
            <div className="auth-switch muted">
              Already have an account? <Link to="/login">Sign in</Link>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
