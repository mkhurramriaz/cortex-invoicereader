import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import api, { errMsg } from "../api";
import { useAuth } from "../auth";
import StatusBadge from "../components/StatusBadge";
import { Icons } from "../components/UI";
import { fmtDateTime, fmtMoney, STATUS_LABELS } from "../utils";

const STATUS_COLORS = {
  needs_review: "#b45309",
  approved: "#15803d",
  exported: "#475569",
  rejected: "#b91c1c",
  failed: "#991b1b",
  processing: "#4f46e5",
  uploaded: "#64748b",
};

function BarChart({ data, valueKey, labelKey = "month", color = "#4f46e5", formatVal = (v) => v }) {
  if (!data || data.length === 0) return <div className="chart-empty">No data in selected date range</div>;
  const max = Math.max(1, ...data.map((d) => Number(d[valueKey]) || 0));
  return (
    <div className="bar-chart">
      <div className="bars-wrap">
        {data.map((d) => {
          const val = Number(d[valueKey]) || 0;
          const pct = Math.max(4, Math.round((val / max) * 100));
          return (
            <div key={d[labelKey]} className="bar-col" title={`${d[labelKey]}: ${formatVal(val)}`}>
              <span className="bar-val">{formatVal(val)}</span>
              <div className="bar-track">
                <div className="bar-fill" style={{ height: `${pct}%`, background: color }} />
              </div>
              <span className="bar-lbl">{d[labelKey]}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function Dashboard() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params = {};
      if (dateFrom) params.date_from = dateFrom;
      if (dateTo) params.date_to = dateTo;
      const r = await api.get("/analytics/dashboard", { params });
      setData(r.data);
      setError("");
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo]);

  useEffect(() => {
    load();
  }, [load]);

  const applyPreset = (days) => {
    if (!days) {
      setDateFrom("");
      setDateTo("");
      return;
    }
    const end = new Date();
    const start = new Date();
    start.setDate(end.getDate() - days);
    setDateFrom(start.toISOString().slice(0, 10));
    setDateTo(end.toISOString().slice(0, 10));
  };

  const s = data?.summary || {};
  const primaryCards = [
    { label: "Total invoices", value: s.total_invoices ?? 0, to: "/invoices", tone: "navy", icon: <Icons.Invoices /> },
    { label: "Total amount", value: fmtMoney(s.total_amount ?? 0, "USD"), to: "/invoices", tone: "indigo", icon: <Icons.Dollar /> },
    {
      label: "Pending review",
      value: s.pending_invoices ?? 0,
      sub: `${s.needs_review_invoices ?? 0} awaiting review`,
      to: "/invoices?status=needs_review",
      tone: "warn",
      icon: <Icons.Clock />,
    },
    { label: "Approved", value: s.approved_invoices ?? 0, to: "/invoices?status=approved", tone: "ok", icon: <Icons.CheckCircle /> },
  ];

  const secondaryCards = [
    { label: "Rejected", value: s.rejected_invoices ?? 0, to: "/invoices?status=rejected", tone: "err", icon: <Icons.XCircle /> },
    { label: "Exported", value: s.exported_invoices ?? 0, to: "/invoices?status=exported", tone: "slate", icon: <Icons.Send /> },
    { label: "Total vendors", value: s.total_vendors ?? 0, to: can("vendors") ? "/vendors" : "/invoices", tone: "navy", icon: <Icons.Vendors /> },
  ];

  const statusDist = data?.status_distribution || [];
  const totalDist = Math.max(1, statusDist.reduce((a, b) => a + b.count, 0));
  const topVendors = data?.top_vendors || [];
  const maxVendorSpend = Math.max(1, ...topVendors.map((v) => v.total_amount || 0));

  return (
    <div className="page-stack">
      <div className="page-head">
        <div>
          <h2>Dashboard</h2>
          <p className="muted" style={{ margin: 0 }}>Invoice throughput, spending, and review status</p>
        </div>
        <div className="filter-bar">
          <label className="inline-field">
            <span>From</span>
            <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
          </label>
          <label className="inline-field">
            <span>To</span>
            <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
          </label>
          <button className="btn btn-sm" onClick={() => applyPreset(30)}>30d</button>
          <button className="btn btn-sm" onClick={() => applyPreset(90)}>90d</button>
          {(dateFrom || dateTo) && (
            <button className="btn btn-sm btn-ghost" onClick={() => applyPreset(0)}>Reset</button>
          )}
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {loading && !data ? (
        <>
          <div className="kpi-grid">
            {Array.from({ length: 4 }).map((_, i) => (
              <div key={i} className="card kpi-card skeleton" style={{ height: 108 }} />
            ))}
          </div>
          <div className="charts-grid">
            <div className="card skeleton" style={{ height: 260 }} />
            <div className="card skeleton" style={{ height: 260 }} />
          </div>
        </>
      ) : (
        <>
          <div className="kpi-grid">
            {primaryCards.map((c) => (
              <button key={c.label} className={`card kpi-card kpi-${c.tone}`} onClick={() => navigate(c.to)}>
                <div className="kpi-head">
                  <span className="kpi-label">{c.label}</span>
                  <span className={`kpi-icon kpi-icon-${c.tone}`}>{c.icon}</span>
                </div>
                <div className="kpi-val">{c.value}</div>
                {c.sub && <div className="kpi-sub">{c.sub}</div>}
              </button>
            ))}
          </div>

          <div className="kpi-grid kpi-grid-secondary">
            {secondaryCards.map((c) => (
              <button key={c.label} className={`card kpi-card kpi-compact kpi-${c.tone}`} onClick={() => navigate(c.to)}>
                <div className="kpi-head">
                  <span className="kpi-label">{c.label}</span>
                  <span className={`kpi-icon kpi-icon-sm kpi-icon-${c.tone}`}>{c.icon}</span>
                </div>
                <div className="kpi-val">{c.value}</div>
              </button>
            ))}
          </div>

          <div className="charts-grid">
            <div className="card">
              <div className="card-head">
                <h3 style={{ margin: 0 }}>Monthly invoice volume</h3>
                <span className="muted chart-meta">Invoices / month</span>
              </div>
              <BarChart data={data?.monthly_volume} valueKey="count" color="#172554" />
            </div>

            <div className="card">
              <div className="card-head">
                <h3 style={{ margin: 0 }}>Monthly spending</h3>
                <span className="muted chart-meta">Excluding rejected/failed</span>
              </div>
              <BarChart
                data={data?.monthly_spending}
                valueKey="amount"
                color="#4f46e5"
                formatVal={(v) => (v >= 1000 ? `$${(v / 1000).toFixed(1)}k` : `$${v.toFixed(0)}`)}
              />
            </div>

            <div className="card">
              <div className="card-head">
                <h3 style={{ margin: 0 }}>Status distribution</h3>
              </div>
              {statusDist.length === 0 ? (
                <div className="chart-empty">No invoices yet</div>
              ) : (
                <div className="dist-box">
                  <div className="dist-bar">
                    {statusDist.map((st) => (
                      <div
                        key={st.status}
                        title={`${STATUS_LABELS[st.status] || st.status}: ${st.count}`}
                        style={{
                          width: `${(st.count / totalDist) * 100}%`,
                          background: STATUS_COLORS[st.status] || "#8892a0",
                        }}
                      />
                    ))}
                  </div>
                  <div className="dist-legend">
                    {statusDist.map((st) => (
                      <button
                        key={st.status}
                        className="legend-row"
                        onClick={() => navigate(`/invoices?status=${st.status}`)}
                      >
                        <span className="dot" style={{ background: STATUS_COLORS[st.status] || "#8892a0" }} />
                        <span>{STATUS_LABELS[st.status] || st.status}</span>
                        <b>{st.count}</b>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="card">
              <div className="card-head">
                <h3 style={{ margin: 0 }}>Top vendors by spending</h3>
                {can("vendors") && <Link to="/vendors" style={{ fontSize: 13 }}>All vendors &rarr;</Link>}
              </div>
              {topVendors.length === 0 ? (
                <div className="chart-empty">No vendor spending recorded yet</div>
              ) : (
                <div className="hbar-list">
                  {topVendors.map((v) => (
                    <div
                      key={v.vendor_id || v.vendor_name}
                      className={`hbar-row ${v.vendor_id && can("vendors") ? "clickable" : ""}`}
                      onClick={() => v.vendor_id && can("vendors") && navigate(`/vendors/${v.vendor_id}`)}
                    >
                      <div className="hbar-head">
                        <span className="ellipsis">{v.vendor_name}</span>
                        <span>
                          <b>{fmtMoney(v.total_amount, "USD")}</b> <span className="muted">({v.invoice_count})</span>
                        </span>
                      </div>
                      <div className="hbar-track">
                        <div className="hbar-fill" style={{ width: `${Math.max(4, (v.total_amount / maxVendorSpend) * 100)}%` }} />
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="charts-grid">
            <div className="card">
              <div className="card-head">
                <h3 style={{ margin: 0 }}>Pending review queue</h3>
                <Link to="/invoices?status=needs_review" style={{ fontSize: 13 }}>View all &rarr;</Link>
              </div>
              <div className="table-wrap" style={{ marginTop: 10 }}>
                <table className="table">
                  <thead>
                    <tr><th>Vendor</th><th>Invoice #</th><th className="num">Total</th><th>Uploaded</th></tr>
                  </thead>
                  <tbody>
                    {(data?.pending_review || []).map((inv) => (
                      <tr key={inv.id} onClick={() => navigate(`/invoices/${inv.id}`)}>
                        <td>{inv.vendor_name || inv.original_filename}</td>
                        <td>{inv.invoice_number || "-"}</td>
                        <td className="num">{fmtMoney(inv.total, inv.currency)}</td>
                        <td>{fmtDateTime(inv.created_at)}</td>
                      </tr>
                    ))}
                    {(data?.pending_review || []).length === 0 && (
                      <tr><td colSpan="4" className="empty">No invoices pending review.</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="card">
              <div className="card-head">
                <h3 style={{ margin: 0 }}>Recent invoice activity</h3>
                <Link to="/invoices" style={{ fontSize: 13 }}>All invoices &rarr;</Link>
              </div>
              <div className="table-wrap" style={{ marginTop: 10 }}>
                <table className="table">
                  <thead>
                    <tr><th>Status</th><th>Vendor / File</th><th className="num">Total</th><th>Date</th></tr>
                  </thead>
                  <tbody>
                    {(data?.recent_activity || []).map((inv) => (
                      <tr key={inv.id} onClick={() => navigate(`/invoices/${inv.id}`)}>
                        <td><StatusBadge status={inv.status} /></td>
                        <td className="ellipsis">{inv.vendor_name || inv.original_filename}</td>
                        <td className="num">{fmtMoney(inv.total, inv.currency)}</td>
                        <td>{fmtDateTime(inv.created_at)}</td>
                      </tr>
                    ))}
                    {(data?.recent_activity || []).length === 0 && (
                      <tr><td colSpan="4" className="empty">No recent activity.</td></tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
