import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import api, { errMsg } from "../api";
import { useAuth } from "../auth";
import StatusBadge from "../components/StatusBadge";
import { useToast } from "../components/UI";
import { fmtDateTime, fmtMoney } from "../utils";

export default function VendorDetail() {
  const { id } = useParams();
  const { can } = useAuth();
  const canManage = can("manageVendors");
  const navigate = useNavigate();
  const toast = useToast();

  const [vendor, setVendor] = useState(null);
  const [invoices, setInvoices] = useState([]);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({});
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const r = await api.get(`/vendors/${id}`);
      setVendor(r.data.vendor);
      setInvoices(r.data.invoices);
      setForm({
        name: r.data.vendor.name || "",
        email: r.data.vendor.email || "",
        phone: r.data.vendor.phone || "",
        address: r.data.vendor.address || "",
        tax_id: r.data.vendor.tax_id || "",
      });
      setError("");
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => { load(); }, [load]);

  async function save(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const r = await api.patch(`/vendors/${id}`, form);
      setVendor(r.data);
      setEditing(false);
      toast("Vendor profile updated (historical invoices preserved)", "ok");
    } catch (err) {
      setError(errMsg(err));
    } finally {
      setBusy(false);
    }
  }

  async function toggleActive() {
    setBusy(true);
    setError("");
    try {
      const r = await api.patch(`/vendors/${id}`, { is_active: vendor.is_active === false });
      setVendor(r.data);
      toast(`Vendor ${r.data.is_active ? "activated" : "deactivated"}`, "ok");
    } catch (err) {
      setError(errMsg(err));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <div className="card narrow muted">Loading vendor details...</div>;
  if (error && !vendor) return <div className="card narrow"><div className="alert alert-error">{error}</div><Link to="/vendors">Back to vendors</Link></div>;

  return (
    <div className="page-stack">
      <div className="review-head">
        <div>
          <Link to="/vendors" className="muted">&larr; Vendors</Link>
          <h2>
            {vendor.name}
            {vendor.is_active !== false ? <span className="badge badge-approved">Active</span> : <span className="badge badge-rejected">Inactive</span>}
          </h2>
        </div>
        {canManage && (
          <div className="actions" style={{ display: "flex", gap: 8 }}>
            <button className="btn" onClick={() => setEditing((v) => !v)}>{editing ? "Cancel edit" : "Edit profile"}</button>
            <button className={`btn ${vendor.is_active !== false ? "btn-danger" : ""}`} disabled={busy} onClick={toggleActive}>
              {vendor.is_active !== false ? "Deactivate" : "Activate"}
            </button>
          </div>
        )}
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="kpi-grid" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))" }}>
        <div className="card kpi-card">
          <div className="kpi-label">Total Invoices</div>
          <div className="kpi-val">{vendor.total_invoices}</div>
        </div>
        <div className="card kpi-card kpi-primary">
          <div className="kpi-label">Total Spending</div>
          <div className="kpi-val">{fmtMoney(vendor.total_amount, "USD")}</div>
        </div>
        <div className="card kpi-card">
          <div className="kpi-label">First Invoice</div>
          <div className="kpi-val" style={{ fontSize: 18 }}>{vendor.first_invoice_date || "-"}</div>
        </div>
        <div className="card kpi-card">
          <div className="kpi-label">Last Invoice</div>
          <div className="kpi-val" style={{ fontSize: 18 }}>{vendor.last_invoice_date || "-"}</div>
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Vendor Profile</h3>
        {editing ? (
          <form className="vendor-form" onSubmit={save}>
            <label>Name *<input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
            <label>Email<input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
            <label>Phone<input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></label>
            <label>Tax ID<input value={form.tax_id} onChange={(e) => setForm({ ...form, tax_id: e.target.value })} /></label>
            <label style={{ gridColumn: "1 / -1" }}>Address<input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></label>
            <div>
              <button className="btn btn-primary" disabled={busy}>{busy ? "Saving..." : "Save changes"}</button>
            </div>
          </form>
        ) : (
          <div className="detail-grid">
            <div><span className="muted">Email:</span> <b>{vendor.email || "-"}</b></div>
            <div><span className="muted">Phone:</span> <b>{vendor.phone || "-"}</b></div>
            <div><span className="muted">Tax ID:</span> <b>{vendor.tax_id || "-"}</b></div>
            <div><span className="muted">Address:</span> <b>{vendor.address || "-"}</b></div>
          </div>
        )}
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0 }}>Invoice History ({invoices.length})</h3>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Status</th>
                <th>File</th>
                <th>Invoice #</th>
                <th>Invoice Date</th>
                <th className="num">Total</th>
                <th>Uploaded</th>
              </tr>
            </thead>
            <tbody>
              {invoices.map((inv) => {
                const d = inv.extracted_data || {};
                return (
                  <tr key={inv.id} onClick={() => navigate(`/invoices/${inv.id}`)}>
                    <td><StatusBadge status={inv.status} /></td>
                    <td className="ellipsis">{inv.original_filename}</td>
                    <td>{d.invoice_number || "-"}</td>
                    <td>{d.invoice_date || "-"}</td>
                    <td className="num">{fmtMoney(d.total, d.currency)}</td>
                    <td>{fmtDateTime(inv.created_at)}</td>
                  </tr>
                );
              })}
              {invoices.length === 0 && <tr><td colSpan="6" className="empty">No invoices linked to this vendor yet.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
