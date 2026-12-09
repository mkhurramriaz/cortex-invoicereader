import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { errMsg } from "../api";
import { useAuth } from "../auth";
import { API_BASE } from "../utils";

export default function Login() {
  const { user, org, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (user) return <Navigate to="/" replace />;

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password);
      navigate(location.state?.from?.pathname || "/", { replace: true });
    } catch (err) {
      setError(errMsg(err));
    } finally {
      setBusy(false);
    }
  }

  const logoSrc = org?.has_logo && org?.logo_url ? `${API_BASE}${org.logo_url}` : null;

  return (
    <div className="login-wrap">
      <form className="card login-card" onSubmit={submit}>
        <div className="brand big">
          {logoSrc ? (
            <img src={logoSrc} alt={org.org_name} className="org-logo-img" />
          ) : (
            <span className="logo">{(org?.org_name || "C")[0].toUpperCase()}</span>
          )}
          <span>{org?.org_name || "Cortex InvoiceReader"}</span>
        </div>
        <p className="muted">Sign in to your workspace to review and manage invoices.</p>
        <label>
          Email
          <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoFocus />
        </label>
        <label>
          Password
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        {error && <div className="alert alert-error">{error}</div>}
        <button className="btn btn-primary" disabled={busy}>
          {busy ? "Signing in..." : "Sign in"}
        </button>
        <div className="auth-switch muted">
          Need an account? <Link to="/signup">Request access</Link>
        </div>
      </form>
    </div>
  );
}
