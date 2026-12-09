import { useEffect, useRef, useState } from "react";
import api, { errMsg } from "../api";
import { useAuth } from "../auth";
import { useToast } from "../components/UI";
import { API_BASE } from "../utils";

export default function Settings() {
  const { refreshOrg } = useAuth();
  const toast = useToast();
  const fileRef = useRef(null);

  const [orgName, setOrgName] = useState("");
  const [orgInfo, setOrgInfo] = useState(null);
  const [orgBusy, setOrgBusy] = useState(false);
  const [orgErr, setOrgErr] = useState("");

  const [pwForm, setPwForm] = useState({ current_password: "", new_password: "", confirm_password: "" });
  const [pwBusy, setPwBusy] = useState(false);
  const [pwErr, setPwErr] = useState("");

  useEffect(() => {
    api.get("/settings/organization")
      .then((r) => {
        setOrgInfo(r.data);
        setOrgName(r.data.org_name || "");
      })
      .catch((e) => setOrgErr(errMsg(e)));
  }, []);

  async function saveOrgName(e) {
    e.preventDefault();
    setOrgBusy(true);
    setOrgErr("");
    try {
      const r = await api.patch("/settings/organization", { org_name: orgName });
      setOrgInfo(r.data);
      await refreshOrg();
      toast("Organization name saved", "ok");
    } catch (err) {
      setOrgErr(errMsg(err));
    } finally {
      setOrgBusy(false);
    }
  }

  async function uploadLogo(e) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (file.size > 2 * 1024 * 1024) {
      return setOrgErr("Logo must be 2 MB or smaller");
    }
    setOrgBusy(true);
    setOrgErr("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const r = await api.post("/settings/organization/logo", fd);
      setOrgInfo(r.data);
      await refreshOrg();
      toast("Organization logo updated", "ok");
    } catch (err) {
      setOrgErr(errMsg(err));
    } finally {
      setOrgBusy(false);
    }
  }

  async function removeLogo() {
    setOrgBusy(true);
    setOrgErr("");
    try {
      const r = await api.delete("/settings/organization/logo");
      setOrgInfo(r.data);
      await refreshOrg();
      toast("Organization logo removed", "ok");
    } catch (err) {
      setOrgErr(errMsg(err));
    } finally {
      setOrgBusy(false);
    }
  }

  async function changePassword(e) {
    e.preventDefault();
    setPwErr("");
    if (pwForm.new_password !== pwForm.confirm_password) {
      return setPwErr("New passwords do not match");
    }
    if (pwForm.new_password.length < 8 || !/[A-Za-z]/.test(pwForm.new_password) || !/\d/.test(pwForm.new_password)) {
      return setPwErr("New password must be at least 8 characters and include a letter and a number");
    }
    setPwBusy(true);
    try {
      const r = await api.post("/auth/change-password", pwForm);
      if (r.data.access_token) {
        localStorage.setItem("token", r.data.access_token);
      }
      setPwForm({ current_password: "", new_password: "", confirm_password: "" });
      toast("Password changed. Other sessions invalidated.", "ok");
    } catch (err) {
      setPwErr(errMsg(err));
    } finally {
      setPwBusy(false);
    }
  }

  const logoSrc = orgInfo?.has_logo && orgInfo?.logo_url ? `${API_BASE}${orgInfo.logo_url}` : null;

  return (
    <div className="page-stack">
      <div className="settings-grid">
        <div className="card">
          <h2 style={{ marginTop: 0 }}>Organization Settings</h2>
          <p className="muted">Customize your organization name and logo across the sidebar and login experience.</p>

          <div className="logo-preview-row">
            <div className="logo-preview-box">
              {logoSrc ? (
                <img src={logoSrc} alt="Organization logo" />
              ) : (
                <span className="logo" style={{ width: 48, height: 48, fontSize: 20 }}>
                  {(orgName || "C")[0].toUpperCase()}
                </span>
              )}
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              <input ref={fileRef} type="file" accept=".png,.jpg,.jpeg,.webp" hidden onChange={uploadLogo} />
              <button type="button" className="btn" disabled={orgBusy} onClick={() => fileRef.current.click()}>
                {logoSrc ? "Change logo" : "Upload logo"}
              </button>
              {logoSrc && (
                <button type="button" className="btn btn-danger" disabled={orgBusy} onClick={removeLogo}>
                  Remove logo
                </button>
              )}
              <span className="muted" style={{ fontSize: 12 }}>PNG, JPG, or WEBP up to 2 MB.</span>
            </div>
          </div>

          <form onSubmit={saveOrgName} style={{ display: "grid", gap: 12, marginTop: 16 }}>
            <label>
              Organization name
              <input required maxLength={120} value={orgName} onChange={(e) => setOrgName(e.target.value)} />
            </label>
            {orgErr && <div className="alert alert-error">{orgErr}</div>}
            <div>
              <button className="btn btn-primary" disabled={orgBusy}>
                {orgBusy ? "Saving..." : "Save organization settings"}
              </button>
            </div>
          </form>
        </div>

        <div className="card">
          <h2 style={{ marginTop: 0 }}>Admin Security &amp; Password</h2>
          <p className="muted">Update your account password. All other active sessions will be signed out.</p>

          <form onSubmit={changePassword} style={{ display: "grid", gap: 12, marginTop: 14 }}>
            <label>
              Current password
              <input
                type="password"
                required
                value={pwForm.current_password}
                onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
              />
            </label>
            <label>
              New password
              <input
                type="password"
                required
                minLength={8}
                value={pwForm.new_password}
                onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
              />
            </label>
            <label>
              Confirm new password
              <input
                type="password"
                required
                minLength={8}
                value={pwForm.confirm_password}
                onChange={(e) => setPwForm({ ...pwForm, confirm_password: e.target.value })}
              />
            </label>
            <div className="muted" style={{ fontSize: 12 }}>
              At least 8 characters with at least one letter and one number.
            </div>
            {pwErr && <div className="alert alert-error">{pwErr}</div>}
            <div>
              <button className="btn btn-primary" disabled={pwBusy}>
                {pwBusy ? "Updating..." : "Change password"}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}
