import { useCallback, useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import api, { errMsg, blobErrMsg } from "../api";
import { useAuth } from "../auth";
import StatusBadge from "../components/StatusBadge";
import { Icons, useToast } from "../components/UI";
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
  const [searchParams, setSearchParams] = useSearchParams();
  const toast = useToast();
  const [status, setStatus] = useState(searchParams.get("status") || "");
  const [dupOnly, setDupOnly] = useState(searchParams.get("duplicate_only") === "true");
  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [page, setPage] = useState(0);
  const [data, setData] = useState({ total: 0, items: [] });
  const [counts, setCounts] = useState({ counts: {}, total: 0 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setStatus(searchParams.get("status") || "");
    setDupOnly(searchParams.get("duplicate_only") === "true");
    setPage(0);
  }, [searchParams]);

  // ---- export (reviewer/admin) ----
  const { can } = useAuth();
  const canExport = can("review");
  const [selected, setSelected] = useState(new Set());
  const [fmt, setFmt] = useState("csv");
  const [markExported, setMarkExported] = useState(true);
  const [exporting, setExporting] = useState(false);
  const exportable = (i) => ["approved", "exported"].includes(i.status);
  const selectable = data.items.filter(exportable);
  const allSelected = selectable.length > 0 && selectable.every((i) => selected.has(i.id));
  const toggle = (id) => setSelected((prev) => { const n = new Set(prev); n.has(id) ? n.delete(id) : n.add(id); return n; });
  const toggleAll = () => setSelected(allSelected ? new Set() : new Set(selectable.map((i) => i.id)));

  // debounce search box
  useEffect(() => {
    const t = setTimeout(() => { setQ(search); setPage(0); }, 300);
    return () => clearTimeout(t);
  }, [search]);

  const load = useCallback(async () => {
    try {
      const params = { skip: page * PAGE, limit: PAGE };
      if (status) params.status = status;
      if (dupOnly) params.duplicate_only = true;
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
  }, [status, dupOnly, q, page]);

  useEffect(() => { setLoading(true); setSelected(new Set()); load(); }, [load]);

  async function doExport() {
    setExporting(true);
    setError("");
    try {
      const body = { format: fmt, mark_exported: markExported };
      if (selected.size) body.invoice_ids = [...selected];
      const r = await api.post("/export", body, { responseType: "blob" });
      const name = /filename="?([^";]+)"?/.exec(r.headers["content-disposition"] || "")?.[1] || `invoices.${fmt === "json" ? "json" : "csv"}`;
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
      URL.revokeObjectURL(url);
      setSelected(new Set());
      toast("Export downloaded", "ok");
      await load();
    } catch (e) {
      setError(await blobErrMsg(e));
    } finally {
      setExporting(false);
    }
  }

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
        <div className="filter-bar">
          <label className="check" style={{ fontSize: 13 }}>
            <input
              type="checkbox"
              checked={dupOnly}
              onChange={(e) => {
                const next = new URLSearchParams(searchParams);
                if (e.target.checked) next.set("duplicate_only", "true");
                else next.delete("duplicate_only");
                setSearchParams(next);
              }}
            />
            Suspected duplicates
          </label>
          <div className="search-wrap">
            <span className="search-icon"><Icons.Search /></span>
            <input className="search" placeholder="Search file, vendor, invoice no" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
        </div>
      </div>

      <div className="tabs">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            className={`tab ${status === key ? "active" : ""}`}
            onClick={() => {
              const next = new URLSearchParams(searchParams);
              if (key) next.set("status", key);
              else next.delete("status");
              setSearchParams(next);
            }}
          >
            {label} <span className="count">{count(key)}</span>
          </button>
        ))}
      </div>

      {canExport && (
        <div className="export-bar">
          <strong>Export</strong>
          <select value={fmt} onChange={(e) => setFmt(e.target.value)}>
            <option value="csv">CSV</option>
            <option value="quickbooks">QuickBooks CSV</option>
            <option value="json">JSON</option>
          </select>
          <label className="check"><input type="checkbox" checked={markExported} onChange={(e) => setMarkExported(e.target.checked)} /> Mark as exported</label>
          <button className="btn btn-primary btn-sm" onClick={doExport} disabled={exporting || (selected.size === 0 && !counts.counts.approved)}>
            {exporting ? "Exporting..." : selected.size ? `Export ${selected.size} selected` : "Export all approved"}
          </button>
          <span className="muted">Select approved/exported rows, or export every approved invoice.</span>
        </div>
      )}

      {error && <div className="alert alert-error">{error}</div>}

      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              {canExport && <th><input type="checkbox" checked={allSelected} onChange={toggleAll} title="Select all approved on this page" /></th>}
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
                  {canExport && (
                    <td onClick={(e) => e.stopPropagation()}>
                      {exportable(inv) && <input type="checkbox" checked={selected.has(inv.id)} onChange={() => toggle(inv.id)} />}
                    </td>
                  )}
                  <td><StatusBadge status={inv.status} /></td>
                  <td className="ellipsis">{inv.original_filename}</td>
                  <td>{d.vendor_name || "-"}</td>
                  <td>{d.invoice_number || "-"}</td>
                  <td className="num">{fmtMoney(d.total, d.currency)}</td>
                  <td>
                    {inv.duplicate_status === "confirmed_duplicate" && <span className="pill pill-err">Duplicate</span>}
                    {inv.duplicate_status === "suspected" && <span className="pill pill-warn">Possible dup</span>}
                    {errs > 0 && <span className="pill pill-err">{errs} error{errs > 1 ? "s" : ""}</span>}
                    {warns > 0 && <span className="pill pill-warn">{warns} warn</span>}
                    {errs === 0 && warns === 0 && !["suspected", "confirmed_duplicate"].includes(inv.duplicate_status) && inv.extracted_data && <span className="muted">-</span>}
                  </td>
                  <td>{inv.uploaded_by_email}</td>
                  <td>{fmtDateTime(inv.created_at)}</td>
                </tr>
              );
            })}
            {loading && data.items.length === 0 &&
              Array.from({ length: 6 }).map((_, i) => (
                <tr key={`sk-${i}`} className="static">
                  <td colSpan={canExport ? 9 : 8}>
                    <div className="skeleton skeleton-row" />
                  </td>
                </tr>
              ))}
            {!loading && data.items.length === 0 && (
              <tr><td colSpan={canExport ? 9 : 8} className="empty">No invoices found.</td></tr>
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
