"""Invoice status workflow (state machine)."""
from fastapi import HTTPException

TRANSITIONS: dict[str, set[str]] = {
    "uploaded": {"processing"},
    "processing": {"needs_review", "failed"},
    "needs_review": {"approved", "rejected", "processing"},
    "rejected": {"needs_review", "processing"},      # reopen / retry
    "failed": {"processing", "needs_review"},        # retry / manual entry
    "approved": {"exported", "needs_review"},        # export (Day 3) / reopen
    "exported": set(),
}

EDITABLE = {"needs_review", "failed"}


def assert_transition(current: str, target: str) -> None:
    if target not in TRANSITIONS.get(current, set()):
        raise HTTPException(409, f"Cannot move invoice from '{current}' to '{target}'")
