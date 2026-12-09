import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import api, { errMsg } from "../api";
import { useAuth } from "../auth";
import FileViewer from "../components/FileViewer";
import StatusBadge from "../components/StatusBadge";
import { ConfirmDialog, Icons, useToast } from "../components/UI";
import { ACTIVE_STATUSES, fmtDateTime, fmtMoney } from "../utils";

const FIELDS = [
  { key: "vendor_name", label: "Vendor name" },
  { key: "vendor_address", label: "Vendor address" },
  { key: "vendor_tax_id", label: "Vendor tax ID" },
  { key: "customer_name", label: "Customer" },
  { key: "invoice_number", label: "Invoice number" },
  { key: "po_number", label: "PO number" },
  { key: "invoice_date", label: "Invoice date", placeholder: "YYYY-MM-DD" },
  { key: "due_date", label: "Due date", placeholder: "YYYY-MM-DD" },
  { key: "currency", label: "Currency", placeholder: "USD" },
  { key: "payment_terms", label: "Payment terms" },
  { key: "subtotal", label: "Subtotal", number: true },
  { key: "tax_total", label: "Tax", number: true },
  { key: "total", label: "Total", number: true },
];
const NUMERIC_ITEM = ["quantity", "unit_price", "amount"];
const LOW_CONF = 0.7;
const EDITABLE = ["needs_review", "failed"];

const s = (v) => (v === null || v === undefined ? "" : String(v));
const toForm = (d) => {
  const data = d || {};
  const f = {};
  FIELDS.forEach(({ key }) => (f[key] = s(data[key])));
  f.line_items = (data.line_items || []).map((it) => ({
    description: s(it.description), quantity: s(it.quantity), unit_price: s(it.unit_price), amount: s(it.amount),
  }));
  return f;
};
const num = (v) => {
  const t = String(v).trim();
  if (t === "") return null;
  const n = Number(t);
  return Number.isNaN(n) ? null : n;
};
const toPayload = (f) => {
  const p = {};
  FIELDS.forEach(({ key, number }) => (p[key] = number ? num(f[key]) : f[key].trim() || null));
  p.line_items = f.line_items.map((it) => ({
    description: it.description.trim(),
    quantity: num(it.quantity), unit_price: num(it.unit_price), amount: num(it.amount),
  }));
  return p;
};

export default function InvoiceReview() {
  const { id } = useParams();
  const { can } = useAuth();
  const canReview = can("review");
  const canVendors = can("vendors");
  const toast = useToast();

  const [inv, setInv] = useState(null);
  const [form, setForm] = useState(null);
  const [audit, setAudit] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [reason, setReason] = useState("");
  const [forceApproveModal, setForceApproveModal] = useState(null);
  const baseline = useRef("");

  const dirty = useMemo(() => form && JSON.stringify(form) !== baseline.current, [form]);

  const loadAudit = useCallback(() => api.get(`/invoices/${id}/audit`).then((r) => setAudit(r.data)).catch(() => {}), [id]);

  const apply = useCallback((data, resetForm = true) => {
    setInv(data);
    if (resetForm) {
      const f = toForm(data.extracted_data);
      baseline.current = JSON.stringify(f);
      setForm(f);
    }
  }, []);

  const load = useCallback(async (resetForm = true) => {
    try {
      const r = await api.get(`/invoices/${id}`);
      apply(r.data, resetForm);
      setError("");
    } catch (e) {
      setError(errMsg(e));
    }
  }, [id, apply]);

  useEffect(() => { load(); loadAudit(); }, [load, loadAudit]);

  // poll while extraction is running
  const active = inv && ACTIVE_STATUSES.includes(inv.status);
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => { load(); loadAudit(); }, 2500);
    return () => clearInterval(t);
  }, [active, load, loadAudit]);

  const issues = inv?.validation_errors || [];
  const byField = useMemo(() => {
    const m = {};
    issues.forEach((i) => {
      const root = i.field.split("[")[0];
      (m[root] = m[root] || []).push(i);
    });
    return m;
  }, [issues]);
  const errors = issues.filter((i) => i.severity === "error");

  const editable = canReview && inv && EDITABLE.includes(inv.status);

  function setField(key, value) { setForm((f) => ({ ...f, [key]: value })); }
  function setItem(i, key, value) {
    setForm((f) => ({ ...f, line_items: f.line_items.map((it, j) => (j === i ? { ...it, [key]: value } : it)) }));
  }
  const addItem = () => setForm((f) => ({ ...f, line_items: [...f.line_items, { description: "", quantity: "", unit_price: "", amount: "" }] }));
  const removeItem = (i) => setForm((f) => ({ ...f, line_items: f.line_items.filter((_, j) => j !== i) }));

  function fieldClass(key) {
    const list = byField[key] || [];
    if (list.some((i) => i.severity === "error")) return "has-error";
    if (list.some((i) => i.code !== "LOW_CONFIDENCE")) return "has-warn";
    const c = inv?.confidences?.[key];
    if (c !== undefined && c < LOW_CONF && form[key] !== "") return "low-conf";
    return "";
  }

  async function run(fn, okMsg) {
    setBusy(true); setError(""); setNotice("");
    try {
      await fn();
      if (okMsg) {
        setNotice(okMsg);
        toast(okMsg, "ok");
      }
      await loadAudit();
    } catch (e) {
      if (e.message !== "cancelled") setError(errMsg(e));
    } finally {
      setBusy(false);
    }
  }

  const saveCall = async () => {
    const r = await api.patch(`/invoices/${id}`, toPayload(form));
    apply(r.data);
  };

  const save = () => run(saveCall, "Changes saved and re-validated");

  const approve = () =>
    run(async () => {
      if (dirty) await saveCall();
      try {
        const r = await api.post(`/invoices/${id}/approve`, { force: false });
        apply(r.data);
      } catch (e) {
        const detail = e.response?.data?.detail;
        if (e.response?.status === 409 && (detail?.errors || detail?.duplicates)) {
          await load(false);
          setForceApproveModal(detail);
          throw new Error("cancelled");
        } else throw e;
      }
    }, "Invoice approved");

  const confirmForceApprove = () => {
    setForceApproveModal(null);
    run(async () => {
      const r = await api.post(`/invoices/${id}/approve`, { force: true });
      apply(r.data);
    }, "Invoice approved (override recorded)");
  };

  const reviewDuplicate = (decision) =>
    run(async () => {
      const r = await api.post(`/invoices/${id}/duplicate-review`, { decision, note: "" });
      apply(r.data, false);
    }, decision === "dismissed" ? "Duplicate warning dismissed" : "Confirmed as duplicate");

  const reject = () =>
    run(async () => {
      const r = await api.post(`/invoices/${id}/reject`, { reason });
      apply(r.data);
      setRejecting(false); setReason("");
    }, "Invoice rejected");

  const reopen = () => run(async () => apply((await api.post(`/invoices/${id}/reopen`)).data), "Invoice reopened for review");
  const reprocess = () => run(async () => { await api.post(`/invoices/${id}/reprocess`); await load(); }, "Re-extraction started");

  if (error && !inv) return <div className="card narrow"><div className="alert alert-error">{error}</div><Link to="/invoices">Back to invoices</Link></div>;
  if (!inv || !form) return <div className="card narrow muted">Loading...</div>;

  const itemsSum = form.line_items.reduce((a, it) => a + (num(it.amount) || 0), 0);
  const placeholderMode = active;

  return (
    <div>
      <div className="review-head">
        <div>
          <Link to="/invoices" className="muted">&larr; Invoices</Link>
          <h2>{inv.original_filename} <StatusBadge status={inv.status} /></h2>
          <div className="muted">
            Uploaded by {inv.uploaded_by_email} on {fmtDateTime(inv.created_at)}
            {inv.extractor && <> &middot; extracted with {inv.extractor}</>}
            {inv.reviewed_by_email && <> &middot; reviewed by {inv.reviewed_by_email}</>}
            {inv.vendor_id && canVendors && (
              <> &middot; <Link to={`/vendors/${inv.vendor_id}`}>View vendor profile</Link></>
            )}
          </div>
        </div>
        {canReview && (
          <div className="actions">
            {inv.status !== "processing" && inv.status !== "approved" && inv.status !== "exported" && inv.status !== "uploaded" && (
              <button className="btn" onClick={reprocess} disabled={busy}>Re-extract</button>
            )}
          </div>
        )}
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {notice && <div className="alert alert-ok">{notice}</div>}
      {inv.status === "rejected" && <div className="alert alert-error">Rejected: {inv.reject_reason}</div>}
      {inv.status === "failed" && (
        <div className="alert alert-error">Extraction failed: {inv.error}. You can fill the fields in manually, or re-extract.</div>
      )}
      {placeholderMode && <div className="alert alert-info">Extraction in progress... this page will update automatically.</div>}
      {!canReview && <div className="alert alert-info">Read-only view. Your role cannot edit or approve invoices.</div>}

      {(inv.duplicate_matches || []).length > 0 && (
        <div className={`card dup-panel ${inv.duplicate_status === "dismissed" ? "dup-dismissed" : ""}`}>
          <div className="card-head">
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Icons.Warning />
              <strong>
                {inv.duplicate_status === "dismissed"
                  ? "Duplicate warning dismissed"
                  : inv.duplicate_status === "confirmed_duplicate"
                    ? "Confirmed duplicate invoice"
                    : "Potential duplicate invoice detected"}
              </strong>
              <span className="count">{inv.duplicate_matches.length}</span>
            </div>
            {canReview && (
              <div style={{ display: "flex", gap: 8 }}>
                {inv.duplicate_status !== "dismissed" && (
                  <button className="btn btn-sm" disabled={busy} onClick={() => reviewDuplicate("dismissed")}>
                    Dismiss (Not a duplicate)
                  </button>
                )}
                {inv.duplicate_status !== "confirmed_duplicate" && (
                  <button className="btn btn-sm btn-danger" disabled={busy} onClick={() => reviewDuplicate("confirmed_duplicate")}>
                    Confirm duplicate
                  </button>
                )}
              </div>
            )}
          </div>
          <div className="dup-list">
            {inv.duplicate_matches.map((m) => (
              <div key={m.invoice_id} className="dup-item">
                <div>
                  <span className={`pill ${m.match_type === "strong" ? "pill-err" : "pill-warn"}`}>
                    {m.match_type === "strong" ? "Strong match" : "Possible match"}
                  </span>
                  <b>{m.vendor_name || "Vendor"}</b> &middot; #{m.invoice_number || "-"} &middot; {m.invoice_date || "-"} &middot; {fmtMoney(m.total, m.currency)}
                  <div className="muted" style={{ fontSize: 12 }}>{m.reason}</div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <StatusBadge status={m.status} />
                  <Link className="btn btn-sm" to={`/invoices/${m.invoice_id}`}>Inspect</Link>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="review-grid">
        <div className="card viewer-card"><FileViewer invoiceId={id} contentType={inv.content_type} /></div>

        <div className="card form-card">
          {issues.length > 0 && (
            <div className="issues">
              <h3>Validation ({errors.length} error{errors.length !== 1 ? "s" : ""}, {issues.length - errors.length} warning{issues.length - errors.length !== 1 ? "s" : ""})</h3>
              <ul>
                {issues.map((i, k) => (
                  <li key={k} className={i.severity === "error" ? "i-err" : "i-warn"}>
                    <b>{i.severity === "error" ? "Error" : "Warning"}</b> {i.message}
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="fields">
            {FIELDS.map(({ key, label, number, placeholder }) => {
              const conf = inv.confidences?.[key];
              const edited = (inv.edited_fields || []).includes(key);
              return (
                <label key={key} className={`field ${fieldClass(key)}`}>
                  <span className="flabel">
                    {label}
                    {edited ? <em className="tag tag-edit">edited</em> : conf !== undefined && inv.extracted_data && (
                      <em className={`tag ${conf < LOW_CONF ? "tag-low" : ""}`}>{Math.round(conf * 100)}%</em>
                    )}
                  </span>
                  <input
                    type="text"
                    inputMode={number ? "decimal" : undefined}
                    value={form[key]}
                    placeholder={placeholder}
                    disabled={!editable}
                    onChange={(e) => setField(key, e.target.value)}
                  />
                </label>
              );
            })}
          </div>

          <h3>Line items</h3>
          <div className="table-wrap">
            <table className="table items">
              <thead><tr><th>Description</th><th className="num">Qty</th><th className="num">Unit price</th><th className="num">Amount</th><th /></tr></thead>
              <tbody>
                {form.line_items.map((it, i) => {
                  const rowIssue = issues.find((x) => x.field === `line_items[${i}]`);
                  return (
                    <tr key={i} className={rowIssue ? "row-warn" : ""} title={rowIssue?.message}>
                      <td><input value={it.description} disabled={!editable} onChange={(e) => setItem(i, "description", e.target.value)} /></td>
                      {NUMERIC_ITEM.map((k) => (
                        <td key={k}><input className="num" inputMode="decimal" value={it[k]} disabled={!editable} onChange={(e) => setItem(i, k, e.target.value)} /></td>
                      ))}
                      <td>{editable && <button className="link" onClick={() => removeItem(i)}>remove</button>}</td>
                    </tr>
                  );
                })}
                {form.line_items.length === 0 && <tr><td colSpan="5" className="empty">No line items</td></tr>}
              </tbody>
              <tfoot><tr><td colSpan="3" className="num">Items sum</td><td className="num">{fmtMoney(itemsSum, form.currency || "USD")}</td><td /></tr></tfoot>
            </table>
          </div>
          {editable && <button className="btn btn-sm" onClick={addItem}>+ Add line item</button>}

          <div className="form-actions">
            {editable && (
              <>
                <button className="btn" onClick={save} disabled={busy || !dirty}>Save changes</button>
                <button className="btn btn-primary" onClick={approve} disabled={busy || placeholderMode}>
                  {dirty ? "Save & approve" : "Approve"}
                </button>
                {!rejecting && <button className="btn btn-danger" onClick={() => setRejecting(true)} disabled={busy}>Reject</button>}
              </>
            )}
            {canReview && (inv.status === "rejected" || inv.status === "approved") && (
              <button className="btn" onClick={reopen} disabled={busy}>Reopen for review</button>
            )}
          </div>

          {rejecting && (
            <div className="reject-box">
              <textarea placeholder="Reason for rejection (required)" value={reason} onChange={(e) => setReason(e.target.value)} rows={3} />
              <div className="form-actions">
                <button className="btn btn-danger" onClick={reject} disabled={busy || reason.trim().length < 3}>Confirm reject</button>
                <button className="btn" onClick={() => { setRejecting(false); setReason(""); }}>Cancel</button>
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <h3>Audit trail</h3>
        <table className="table">
          <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Details</th></tr></thead>
          <tbody>
            {audit.map((a) => (
              <tr key={a.id} className="static">
                <td>{fmtDateTime(a.timestamp)}</td>
                <td>{a.user_email}</td>
                <td>{a.action.replaceAll("_", " ")}</td>
                <td className="details">{summarize(a)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ConfirmDialog
        open={!!forceApproveModal}
        title="Warnings remain before approval"
        message={forceApproveModal?.message}
        confirmLabel="Approve anyway"
        danger
        busy={busy}
        onCancel={() => setForceApproveModal(null)}
        onConfirm={confirmForceApprove}
        details={
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {(forceApproveModal?.errors || []).map((x, idx) => (
              <li key={`e-${idx}`}>{x.message}</li>
            ))}
            {(forceApproveModal?.duplicates || []).map((d, idx) => (
              <li key={`d-${idx}`}>Duplicate ({d.match_type}): {d.reason}</li>
            ))}
          </ul>
        }
      />
    </div>
  );
}

function summarize(a) {
  const c = a.changes || {};
  if (a.action === "invoice_edited")
    return Object.entries(c).map(([k, v]) => `${k}: ${short(v.from)} -> ${short(v.to)}`).join("; ");
  if (a.action === "invoice_rejected") return c.reason || "";
  if (a.action === "invoice_approved") return c.forced ? `forced (${c.open_errors || 0} error(s), ${c.duplicate_matches || 0} dup(s))` : "";
  if (a.action === "invoice_uploaded") return c.filename || "";
  if (a.action === "extraction_failed") return c.error || "";
  if (a.action === "duplicate_detected") return `${c.match_count || 0} matching invoice(s)`;
  if (a.action === "duplicate_reviewed") return `${c.decision || ""}${c.note ? `: ${c.note}` : ""}`;
  return "";
}
const short = (v) => {
  const t = Array.isArray(v) ? `${v.length} line item(s)` : s(v) || "empty";
  return t.length > 40 ? t.slice(0, 37) + "..." : t;
};
