"""Generate 3 demo invoice PNGs into ./samples (uses OpenCV only).
  1. clean invoice          -> should pass validation
  2. slightly skewed scan   -> exercises deskew
  3. wrong printed total    -> triggers TOTAL_MISMATCH in the review UI
"""
from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).resolve().parent.parent / "samples"
OUT.mkdir(exist_ok=True)
F = cv2.FONT_HERSHEY_SIMPLEX


def make(name, vendor, number, date, due, items, tax_rate, total_override=None, skew=0.0):
    img = np.full((1300, 1000, 3), 255, np.uint8)
    t = lambda s, x, y, sc=0.8, th=2: cv2.putText(img, s, (x, y), F, sc, (20, 20, 20), th, cv2.LINE_AA)
    t(vendor, 60, 90, 1.4, 3)
    t("INVOICE", 700, 90, 1.4, 3)
    t("12 Market Road, Lahore, Pakistan", 60, 130, 0.7, 1)
    t(f"Invoice No: {number}", 600, 180)
    t(f"Date: {date}", 600, 215)
    t(f"Due Date: {due}", 600, 250)
    t("Bill To: Cortex Demo Customer Ltd", 60, 250)
    cv2.line(img, (60, 320), (940, 320), (0, 0, 0), 2)
    for x, h in [(60, "Description"), (520, "Qty"), (640, "Unit price"), (820, "Amount")]:
        t(h, x, 355, 0.8, 2)
    cv2.line(img, (60, 370), (940, 370), (0, 0, 0), 1)
    y, subtotal = 415, 0.0
    for desc, q, p in items:
        amt = round(q * p, 2)
        subtotal += amt
        t(desc, 60, y); t(f"{q}", 520, y); t(f"{p:.2f}", 640, y); t(f"{amt:.2f}", 820, y)
        y += 50
    tax = round(subtotal * tax_rate, 2)
    total = total_override if total_override is not None else round(subtotal + tax, 2)
    cv2.line(img, (560, y), (940, y), (0, 0, 0), 1)
    t("Subtotal:", 560, y + 45); t(f"{subtotal:.2f}", 820, y + 45)
    t(f"Tax ({tax_rate:.0%}):", 560, y + 90); t(f"{tax:.2f}", 820, y + 90)
    t("TOTAL (USD):", 560, y + 145, 0.9, 2); t(f"{total:.2f}", 820, y + 145, 0.9, 2)
    t("Payment terms: Net 30", 60, y + 220, 0.7, 1)
    if skew:
        m = cv2.getRotationMatrix2D((500, 650), skew, 1.0)
        img = cv2.warpAffine(img, m, (1000, 1300), borderValue=(255, 255, 255))
        img = cv2.GaussianBlur(img, (3, 3), 0)
    cv2.imwrite(str(OUT / name), img)
    print("wrote", OUT / name)


make("invoice_clean.png", "Acme Supplies Ltd", "INV-1001", "2026-11-20", "2026-12-20",
     [("Steel bolts (box)", 10, 12.50), ("Copper wire 5m", 4, 22.00), ("Safety gloves", 20, 3.75)], 0.10)
make("invoice_skewed.png", "Northwind Traders", "NW-2207", "2026-11-25", "2026-12-25",
     [("Consulting hours", 8, 95.00), ("Travel expenses", 1, 140.00)], 0.08, skew=3.5)
make("invoice_wrong_total.png", "Globex Corporation", "GX-5531", "2026-11-28", "2026-12-28",
     [("Cloud hosting (month)", 3, 199.00), ("Support plan", 1, 450.00)], 0.05, total_override=1200.00)
