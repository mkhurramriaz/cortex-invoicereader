import { useCallback, useEffect, useState } from "react";
import api, { blobErrMsg, errMsg } from "../api";
import { useAuth } from "../auth";
import { fmtDateTime } from "../utils";

const PAGE = 25;

export default function Audit() {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";

  const [search, setSearch] = useState("");
  const [q, setQ] = useState("");
  const [action, setAction] = useState("");
  const [userId, setUserId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [page, setPage] = useState(0);

  const [data, setData] = useState({ total: 0, items: [], actions: [], users: [] });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => { setQ(search); setPage(0); }, 250);
    return () => clearTimeout(t);
  }, [search]);

  const buildParams = useCallback(() => {
    const params = {};
    if (q) params.search = q;
    if (action) params.action = action;
    if (userId) params.user_id = userId;
    if (dateFrom) params.date_from = dateFrom;
    if (dateTo) params.date_to = dateTo;
    return params;
  }, [q, action, userId, dateFrom, dateTo]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const r = await api.get("/audit", { params: { ...buildParams(), skip: page * PAGE, limit: PAGE } });
      setData(r.data);
      setError("");
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, [buildParams, page]);

  useEffect(() => { load(); }, [load]);

  async function exportCsv() {
    setExporting(true);
    try {
      const r = await api.get("/audit/export", { params: buildParams(), responseType: "blob" });
      const url = URL.createObjectURL(r.data);
      const a = document.createElement("a");
      a.href = url;
      a.download = "audit_logs.csv";
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(await blobErrMsg(e));
    } finally {
      setExporting(false);
    }
  }

  const pages = Math.max(1, Math.ceil(data.total / PAGE));

  return (
    <div className="page-stack">
      <div className="card">
        <div className="card-head">
          <div>
            <h2 style={{ margin: 0 }}>Audit &amp; Compliance Center</h2>
            <p className="muted" style={{ margin: "4px 0 0" }}>
              Append-only audit trail across authentication, invoices, duplicates, vendors, users, and settings.
            </p>
          </div>
          {isAdmin && (
            <button className="btn btn-primary" onClick={exportCsv} disabled={exporting || data.total === 0}>
              {exporting ? "Exporting..." : "Export CSV"}
            </button>
          )}
        </div>

        <div className="audit-filters">
          <input
            placeholder="Search email, action, entity ID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <select value={action} onChange={(e) => { setAction(e.target.value); setPage(0); }}>
            <option value="">All actions</option>
            {(data.actions || []).map((a) => (
              <option key={a} value={a}>{a.replaceAll("_", " ")}</option>
            ))}
          </select>
          {isAdmin && (
            <select value={userId} onChange={(e) => { setUserId(e.target.value); setPage(0); }}>
              <option value="">All users</option>
              {(data.users || []).map((u) => (
                <option key={u.id} value={u.id}>{u.email}</option>
              ))}
            </select>
          )}
          <input type="date" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setPage(0); }} title="From date" />
          <input type="date" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setPage(0); }} title="To date" />
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <div className="table-wrap" style={{ marginTop: 12 }}>
          <table className="table">
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>User / Email</th>
                <th>Action</th>
                <th>Entity Type</th>
                <th>Entity ID</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((item) => (
                <tr key={item.id} onClick={() => setSelected(item)}>
                  <td>{fmtDateTime(item.timestamp)}</td>
                  <td>{item.user_email}</td>
                  <td><span className="pill-action">{item.action.replaceAll("_", " ")}</span></td>
                  <td>{item.entity_type || "-"}</td>
                  <td className="mono ellipsis" style={{ maxWidth: 150 }}>{item.entity_id || "-"}</td>
                  <td className="details ellipsis" style={{ maxWidth: 260 }}>
                    {Object.keys(item.changes || {}).length ? JSON.stringify(item.changes) : "-"}
                  </td>
                </tr>
              ))}
              {loading && <tr><td colSpan="6" className="empty">Loading audit logs...</td></tr>}
              {!loading && data.items.length === 0 && <tr><td colSpan="6" className="empty">No audit records match the filters.</td></tr>}
            </tbody>
          </table>
        </div>

        <div className="pager">
          <button className="btn btn-sm" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</button>
          <span>Page {page + 1} of {pages} ({data.total} events)</span>
          <button className="btn btn-sm" disabled={page + 1 >= pages} onClick={() => setPage(page + 1)}>Next</button>
        </div>
      </div>

      {selected && (
        <div className="modal-backdrop" onClick={() => setSelected(null)}>
          <div className="modal-card" style={{ maxWidth: 560 }} onClick={(e) => e.stopPropagation()}>
            <h3>Audit Event Details</h3>
            <div className="detail-grid" style={{ marginTop: 10 }}>
              <div><span className="muted">Timestamp:</span> <b>{fmtDateTime(selected.timestamp)}</b></div>
              <div><span className="muted">User:</span> <b>{selected.user_email}</b></div>
              <div><span className="muted">Action:</span> <b>{selected.action}</b></div>
              <div><span className="muted">Entity:</span> <b>{selected.entity_type} ({selected.entity_id || "-"})</b></div>
            </div>
            <pre className="json-pre">{JSON.stringify(selected.changes || {}, null, 2)}</pre>
            <div className="modal-actions">
              <button className="btn btn-primary" onClick={() => setSelected(null)}>Close</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
