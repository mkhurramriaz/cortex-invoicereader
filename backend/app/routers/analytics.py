from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query

from ..database import get_db
from ..deps import get_current_user
from ..schemas import Role
from ..services.vendors import normalize_vendor_name
from ..utils import serialize

router = APIRouter(prefix="/analytics", tags=["analytics"])


def _parse_dt(val: str | None, end_of_day: bool = False) -> datetime | None:
    if not val:
        return None
    try:
        dt = datetime.strptime(val, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        if end_of_day:
            dt = dt.replace(hour=23, minute=59, second=59, microsecond=999999)
        return dt
    except ValueError:
        return None


@router.get("/dashboard")
async def dashboard_analytics(
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    user: dict = Depends(get_current_user),
):
    db = get_db()
    query: dict = {}
    if user["role"] == Role.uploader.value:
        query["uploaded_by"] = str(user["_id"])

    dt_from = _parse_dt(date_from, end_of_day=False)
    dt_to = _parse_dt(date_to, end_of_day=True)
    if dt_from or dt_to:
        ts_q: dict = {}
        if dt_from:
            ts_q["$gte"] = dt_from
        if dt_to:
            ts_q["$lte"] = dt_to
        query["created_at"] = ts_q

    invoices = await db.invoices.find(query).sort("created_at", -1).to_list(10000)

    status_counts: dict[str, int] = {}
    total_amount = 0.0
    duplicate_flagged = 0
    monthly_map: dict[str, dict] = {}
    vendor_map: dict[str, dict] = {}

    for inv in invoices:
        st = inv.get("status", "uploaded")
        status_counts[st] = status_counts.get(st, 0) + 1
        if inv.get("duplicate_status") in ("suspected", "confirmed_duplicate"):
            duplicate_flagged += 1

        ed = inv.get("extracted_data") or {}
        amt = ed.get("total")
        valid_spend = amt is not None and st not in ("rejected", "failed")
        if valid_spend:
            total_amount += float(amt)

        # Month key from invoice_date if YYYY-MM-DD else created_at
        inv_date = ed.get("invoice_date") or ""
        if len(inv_date) >= 7 and inv_date[4] == "-":
            mkey = inv_date[:7]
        elif inv.get("created_at"):
            mkey = inv["created_at"].strftime("%Y-%m")
        else:
            mkey = "Unknown"

        m_entry = monthly_map.setdefault(mkey, {"month": mkey, "count": 0, "amount": 0.0})
        m_entry["count"] += 1
        if valid_spend:
            m_entry["amount"] = round(m_entry["amount"] + float(amt), 2)

        vname = (ed.get("vendor_name") or "").strip()
        vnorm = normalize_vendor_name(vname)
        if vnorm:
            v_key = inv.get("vendor_id") or f"name:{vnorm}"
            v_entry = vendor_map.setdefault(
                v_key,
                {"vendor_id": inv.get("vendor_id"), "vendor_name": vname, "invoice_count": 0, "total_amount": 0.0},
            )
            v_entry["invoice_count"] += 1
            if valid_spend:
                v_entry["total_amount"] = round(v_entry["total_amount"] + float(amt), 2)

    if user["role"] == Role.uploader.value:
        total_vendors = len(vendor_map)
    else:
        total_vendors = await db.vendors.count_documents({"is_active": {"$ne": False}})

    monthly_sorted = [monthly_map[k] for k in sorted(k for k in monthly_map if k != "Unknown")]
    if "Unknown" in monthly_map:
        monthly_sorted.append(monthly_map["Unknown"])

    top_vendors = sorted(vendor_map.values(), key=lambda x: x["total_amount"], reverse=True)[:6]

    def _brief(inv: dict) -> dict:
        ed = inv.get("extracted_data") or {}
        return {
            "id": str(inv["_id"]),
            "original_filename": inv.get("original_filename"),
            "status": inv.get("status"),
            "duplicate_status": inv.get("duplicate_status", "none"),
            "vendor_name": ed.get("vendor_name"),
            "invoice_number": ed.get("invoice_number"),
            "invoice_date": ed.get("invoice_date"),
            "total": ed.get("total"),
            "currency": ed.get("currency"),
            "uploaded_by_email": inv.get("uploaded_by_email"),
            "created_at": inv.get("created_at"),
            "updated_at": inv.get("updated_at"),
        }

    pending_review = [_brief(inv) for inv in invoices if inv.get("status") == "needs_review"][:8]
    recent_activity = [_brief(inv) for inv in invoices[:8]]

    pending_total = (
        status_counts.get("uploaded", 0)
        + status_counts.get("processing", 0)
        + status_counts.get("needs_review", 0)
    )

    return {
        "summary": {
            "total_invoices": len(invoices),
            "total_amount": round(total_amount, 2),
            "pending_invoices": pending_total,
            "needs_review_invoices": status_counts.get("needs_review", 0),
            "approved_invoices": status_counts.get("approved", 0),
            "rejected_invoices": status_counts.get("rejected", 0),
            "exported_invoices": status_counts.get("exported", 0),
            "failed_invoices": status_counts.get("failed", 0),
            "total_vendors": total_vendors,
            "duplicate_flagged": duplicate_flagged,
        },
        "monthly_volume": [{"month": m["month"], "count": m["count"]} for m in monthly_sorted[-12:]],
        "monthly_spending": [{"month": m["month"], "amount": m["amount"]} for m in monthly_sorted[-12:]],
        "status_distribution": [{"status": k, "count": v} for k, v in status_counts.items()],
        "top_vendors": serialize(top_vendors),
        "recent_activity": serialize(recent_activity),
        "pending_review": serialize(pending_review),
    }
