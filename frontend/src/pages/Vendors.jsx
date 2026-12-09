import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { errMsg } from "../api";
import { useAuth } from "../auth";
import { useToast } from "../components/UI";
import { fmtMoney } from "../utils";

const EMPTY_FORM = { name: "", email: "", phone: "", address: "", tax_id: "" };

export default function Vendors() {
  const { can } = useAuth();
  const canManage = can("manageVendors");
  const navigate = useNavigate();
  const toast = useToast();

  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [data, setData] = useState({ total: 0, items: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => setQ(search), 250);
    return () => clearTimeout(t);
  }, [search]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = { limit: 100 };
      if (q) params.search = q;
      if (statusFilter === "active") params.is_active = true;
      if (statusFilter === "inactive") params.is_active = false;
      const r = await api.get("/vendors", { params });
      setData(r.data);
      setError("");
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, [q, statusFilter]);

  useEffect(() => { load(); }, [load]);

  async function createVendor(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post("/vendors", form);
      toast(`Vendor "${form.name}" added`, "ok");
      setForm(EMPTY_FORM);
      setShowAdd(false);
      await load();
    } catch (err) {
      setError(errMsg(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page-stack">
      <div className="card">
        <div className="card-head">
          <div>
            <h2 style={{ margin: 0 }}>Vendors</h2>
            <p className="muted" style={{ margin: "4px 0 0" }}>
              Consolidated vendor profiles matched from extracted invoices.
            </p>
          </div>
          <div className="filter-bar">
            <input
              className="search"
              placeholder="Search name, email, tax ID..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} style={{ width: "auto" }}>
              <option value="all">All vendors</option>
              <option value="active">Active</option>
              <option value="inactive">Inactive</option>
            </select>
            {canManage && (
              <button className="btn btn-primary" onClick={() => setShowAdd((s) => !s)}>
                {showAdd ? "Close" : "+ Add vendor"}
              </button>
            )}
          </div>
        </div>

        {showAdd && canManage && (
          <form className="vendor-form" onSubmit={createVendor}>
            <label>Vendor name *<input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
            <label>Email<input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
            <label>Phone<input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></label>
            <label>Tax ID<input value={form.tax_id} onChange={(e) => setForm({ ...form, tax_id: e.target.value })} /></label>
            <label style={{ gridColumn: "1 / -1" }}>Address<input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></label>
            <div>
              <button className="btn btn-primary" disabled={busy}>{busy ? "Saving..." : "Save vendor"}</button>
            </div>
          </form>
        )}

        {error && <div className="alert alert-error">{error}</div>}

        <div className="table-wrap" style={{ marginTop: 14 }}>
          <table className="table">
            <thead>
              <tr>
                <th>Vendor</th>
                <th>Tax ID</th>
                <th>Contact</th>
                <th className="num">Invoices</th>
                <th className="num">Total Spend</th>
                <th>Last Invoice</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((v) => (
                <tr key={v.id} className={v.is_active === false ? "inactive" : ""} onClick={() => navigate(`/vendors/${v.id}`)}>
                  <td>
                    <b>{v.name}</b>
                    {v.address && <div className="muted ellipsis" style={{ fontSize: 12 }}>{v.address}</div>}
                  </td>
                  <td>{v.tax_id || "-"}</td>
                  <td>
                    <div>{v.email || "-"}</div>
                    {v.phone && <div className="muted" style={{ fontSize: 12 }}>{v.phone}</div>}
                  </td>
                  <td className="num">{v.total_invoices}</td>
                  <td className="num"><b>{fmtMoney(v.total_amount, "USD")}</b></td>
                  <td>{v.last_invoice_date || "-"}</td>
                  <td>
                    {v.is_active !== false ? (
                      <span className="badge badge-approved">Active</span>
                    ) : (
                      <span className="badge badge-rejected">Inactive</span>
                    )}
                  </td>
                </tr>
              ))}
              {loading && <tr><td colSpan="7" className="empty">Loading vendors...</td></tr>}
              {!loading && data.items.length === 0 && <tr><td colSpan="7" className="empty">No vendors found.</td></tr>}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
