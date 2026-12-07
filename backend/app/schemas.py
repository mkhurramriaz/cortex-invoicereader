from datetime import datetime
from enum import Enum

from pydantic import BaseModel, EmailStr, Field, field_validator


class Role(str, Enum):
    admin = "admin"
    reviewer = "reviewer"
    uploader = "uploader"
    viewer = "viewer"


class InvoiceStatus(str, Enum):
    uploaded = "uploaded"
    processing = "processing"
    needs_review = "needs_review"
    approved = "approved"
    rejected = "rejected"
    exported = "exported"
    failed = "failed"


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = ""
    password: str = Field(min_length=8)
    role: Role = Role.uploader


class UserUpdate(BaseModel):
    full_name: str | None = None
    role: Role | None = None
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=8)


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str = ""
    role: Role
    is_active: bool
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class LineItem(BaseModel):
    description: str = ""
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None


class InvoiceFields(BaseModel):
    """Editable extraction fields. Used as a partial-update body (PATCH)."""

    vendor_name: str | None = None
    vendor_address: str | None = None
    vendor_tax_id: str | None = None
    customer_name: str | None = None
    invoice_number: str | None = None
    po_number: str | None = None
    invoice_date: str | None = None
    due_date: str | None = None
    currency: str | None = None
    payment_terms: str | None = None
    subtotal: float | None = None
    tax_total: float | None = None
    total: float | None = None
    line_items: list[LineItem] | None = None

    @field_validator("*", mode="before")
    @classmethod
    def _blank_to_none(cls, v):
        if isinstance(v, str):
            v = v.strip()
            return v or None
        return v


class ApproveBody(BaseModel):
    force: bool = False  # approve even though validation errors remain


class RejectBody(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
