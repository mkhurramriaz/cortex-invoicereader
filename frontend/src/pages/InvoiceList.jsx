import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { errMsg } from "../api";
import StatusBadge from "../components/StatusBadge";
import { ACTIVE_STATUSES, fmtDateTime, fmtMoney } from "../utils";

const TABS = [
  ["", "All"],
  ["needs_review", "Needs review"],
  ["processing", "Processing"],
  ["approved", "Approved"],
  ["rejected", "Rejected"],
  ["failed", "Failed"],
  ["exported", "Exported"],
];
const PAGE = 15;

export default function InvoiceList() {
  const navigate = useNavigate();
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const [data, setData] = useState({ total: 0, items: [] });
  const [counts, setCounts] = useState({ counts: {}, total: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  // debounce search box
  useEffect(() => {
    const t = setTimeout(() => { setQ(search); setPage(0); }, 300);
    return () => clearTimeout(t);
  }, [search]);

  const load = useCallback(async () => {
    try {
      const params = { skip: page * PAGE, limit: PAGE };
      if (status) params.status = status;
      if (q) params.search = q;
      const [list, stats] = await Promise.all([api.get("/invoices", { params }), api.get("/invoices/stats")]);
      setData(list.data);
      setCounts(stats.data);
      setError("");
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, [status, q, page]);

  useEffect(() => { setLoading(true); load(); }, [load]);

  // poll while anything is still being processed
  const hasActive = data.items.some((i) => ACTIVE_STATUSES.includes(i.status));
  useEffect(() => {
    if (!hasActive) return;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [hasActive, load]);

  const pages = Math.max(1, Math.ceil(data.total / PAGE));
  const count = (key) => (key === "" ? counts.total : counts.counts[key] || 0);

  return (
    <div className="card">
      <div className="card-head">
        <h2>Invoices</h2>
        <input className="search" placeholder="Search file, vendor, invoice no..." value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>

      <div className="tabs">
        {TABS.map(([key, label]) => (
          <button key={key} className={`tab ${status === key ? "active" : ""}`} onClick={() => { setStatus(key); setPage(0); }}>
            {label} <span className="count">{count(key)}</span>
          </button>
        ))}
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Status</th><th>File</th><th>Vendor</th><th>Invoice #</th>
              <th className="num">Total</th><th>Issues</th><th>Uploaded by</th><th>Uploaded</th>
            </tr>
          </thead>
          <tbody>
            {data.items.map((inv) => {
              const d = inv.extracted_data || {};
              const errs = (inv.validation_errors || []).filter((v) => v.severity === "error").length;
              const warns = (inv.validation_errors || []).filter((v) => v.severity === "warning").length;
              return (
                <tr key={inv.id} onClick={() => navigate(`/invoices/${inv.id}`)}>
                  <td><StatusBadge status={inv.status} /></td>
                  <td className="ellipsis">{inv.original_filename}</td>
                  <td>{d.vendor_name || "-"}</td>
                  <td>{d.invoice_number || "-"}</td>
                  <td className="num">{fmtMoney(d.total, d.currency)}</td>
                  <td>
                    {errs > 0 && <span className="pill pill-err">{errs} error{errs > 1 ? "s" : ""}</span>}
                    {warns > 0 && <span className="pill pill-warn">{warns} warn</span>}
                    {errs === 0 && warns === 0 && inv.extracted_data && <span className="muted">-</span>}
                  </td>
                  <td>{inv.uploaded_by_email}</td>
                  <td>{fmtDateTime(inv.created_at)}</td>
                </tr>
              );
            })}
            {!loading && data.items.length === 0 && (
              <tr><td colSpan="8" className="empty">No invoices found.</td></tr>
            )}
          </tbody>
        </table>
      </div>

      <div className="pager">
        <button className="btn btn-sm" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
        <span>Page {page + 1} of {pages}</span>
        <button className="btn btn-sm" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</button>
      </div>
    </div>
  );
}
