"""Generate 5 distinct pharma invoice PDF variants (zero external dependencies).

Variants created under sample_invoices/variants/:
  1. variant_01_separate_cgst_sgst.pdf     — Separate CGST% + SGST% columns, teal header, no discount
  2. variant_02_percent_discount.pdf       — Percentage discount (Disc %) column, Rate/Net Amt labels
  3. variant_03_compact_pharmacy_bill.pdf  — Narrow retail cash-memo layout (PTR, Units, GST)
  4. variant_04_multi_slab_igst.pdf        — Inter-state IGST with 0%, 5%, 12%, 18%, 28% slabs
  5. variant_05_non_itemized_summary.pdf   — Landscape consolidated summary (no line-item table)

Also outputs variants_summary.csv with exact Decimal ground-truth totals.
"""

import csv
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

OUT = Path(__file__).parent / "variants"
OUT.mkdir(parents=True, exist_ok=True)

D = lambda x: Decimal(str(x))
CENT = Decimal("0.01")


def r2(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def money(x: Decimal) -> str:
    return f"{r2(x):,.2f}"


def _esc(text: str) -> str:
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace("(", "\\(")
        .replace(")", "\\)")
    )


class SimplePDF:
    """Minimal vector PDF 1.4 canvas using built-in Helvetica / Helvetica-Bold / Courier."""

    def __init__(self, width: float = 595.28, height: float = 841.89, title: str = "Invoice") -> None:
        self.w = width
        self.h = height
        self.title = title
        self.cmds: list[str] = []

    def _y(self, top_y: float) -> float:
        return self.h - top_y

    def rect(self, x: float, top_y: float, w: float, h: float, fill=None, stroke=None, lw: float = 0.5) -> None:
        self.cmds.append(f"{lw:.2f} w")
        y = self._y(top_y + h)
        if fill:
            self.cmds.append(f"{fill[0]:.3f} {fill[1]:.3f} {fill[2]:.3f} rg")
        if stroke:
            self.cmds.append(f"{stroke[0]:.3f} {stroke[1]:.3f} {stroke[2]:.3f} RG")
        op = "B" if (fill and stroke) else ("f" if fill else "S")
        self.cmds.append(f"{x:.2f} {y:.2f} {w:.2f} {h:.2f} re {op}")

    def line(self, x1: float, y1: float, x2: float, y2: float, stroke=(0.2, 0.2, 0.2), lw: float = 0.5, dashed: bool = False) -> None:
        self.cmds.append(f"{lw:.2f} w")
        if dashed:
            self.cmds.append("[3 2] 0 d")
        self.cmds.append(f"{stroke[0]:.3f} {stroke[1]:.3f} {stroke[2]:.3f} RG")
        self.cmds.append(f"{x1:.2f} {self._y(y1):.2f} m {x2:.2f} {self._y(y2):.2f} l S")
        if dashed:
            self.cmds.append("[] 0 d")

    def text(self, x: float, top_y: float, s: str, size: float = 9, font: str = "F1", color=(0.08, 0.1, 0.14), align: str = "left") -> None:
        # Rough Helvetica average char width estimate for right/center alignment
        est_w = len(str(s)) * size * (0.56 if font == "F2" else 0.52 if font == "F1" else 0.60)
        tx = x
        if align == "right":
            tx = x - est_w
        elif align == "center":
            tx = x - est_w / 2
        self.cmds.append(f"{color[0]:.3f} {color[1]:.3f} {color[2]:.3f} rg")
        self.cmds.append(f"BT /{font} {size:.1f} Tf {tx:.2f} {self._y(top_y):.2f} Td ({_esc(s)}) Tj ET")

    def build(self) -> bytes:
        stream = "\n".join(self.cmds).encode("latin-1", errors="replace")
        objs = [
            b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
            b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
            (
                f"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {self.w:.2f} {self.h:.2f}] "
                f"/Contents 4 0 R /Resources << /Font << /F1 5 0 R /F2 6 0 R /F3 7 0 R >> >> >>\nendobj\n"
            ).encode("latin-1"),
            f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream\nendobj\n",
            b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
            b"6 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n",
            b"7 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>\nendobj\n",
            f"8 0 obj\n<< /Title ({_esc(self.title)}) >>\nendobj\n".encode("latin-1"),
        ]
        buf = bytearray(b"%PDF-1.4\n")
        offsets = [0]
        for o in objs:
            offsets.append(len(buf))
            buf.extend(o)
        xref_pos = len(buf)
        buf.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
        for off in offsets[1:]:
            buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
        buf.extend(
            f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R /Info 8 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
        )
        return bytes(buf)


def build_variant_01_separate_cgst_sgst(summary_rows: list) -> None:
    """Teal-accented hospital invoice with SEPARATE CGST % and SGST % columns, no discount."""
    fname = "variant_01_separate_cgst_sgst.pdf"
    inv_no = "MED/26-27/1104"
    items = [
        # (desc, hsn, batch, exp, qty, list_price, cgst_pct, sgst_pct)
        ("Paracetamol 500mg", "3004", "PC2601", "08/28", 10, "20.00", "2.5", "2.5"),
        ("Ceftriaxone 1g Injection", "3004", "CF882", "11/27", 15, "112.00", "6", "6"),
        ("Normal Saline 500ml", "3004", "NS404", "05/28", 25, "38.00", "2.5", "2.5"),
        ("Pulse Oximeter (Fingertip)", "9018", "PO901", "-", 2, "1250.00", "9", "9"),
        ("Sterile Gauze Pad 10x10cm", "3005", "GZ312", "03/28", 40, "18.50", "6", "6"),
        ("Omeprazole 20mg (15 tabs)", "3004", "OM771", "01/28", 12, "65.00", "6", "6"),
    ]
    teal = (0.059, 0.463, 0.431)
    soft_teal = (0.902, 0.965, 0.957)
    pdf = SimplePDF(title=f"Tax Invoice {inv_no}")

    pdf.rect(0, 0, pdf.w, 86, fill=teal)
    pdf.text(36, 36, "MEDCORE PHARMA SUPPLIES", size=17, font="F2", color=(1, 1, 1))
    pdf.text(36, 54, "45 Residency Road, Bengaluru, Karnataka - 560025", size=8.5, color=(0.88, 0.97, 0.96))
    pdf.text(36, 68, "GSTIN: 29AABCM4512R1Z8  |  DL No: KA-B2-2026-0091", size=8, color=(0.88, 0.97, 0.96))
    pdf.text(559, 44, "TAX INVOICE", size=16, font="F2", color=(1, 1, 1), align="right")
    pdf.text(559, 62, f"Invoice #: {inv_no}", size=9, color=(0.95, 1, 1), align="right")

    pdf.rect(36, 102, 260, 62, stroke=(0.8, 0.85, 0.86))
    pdf.text(46, 118, "BILL TO", size=7.5, font="F2", color=teal)
    pdf.text(46, 134, "Apollo Hospitals - Bannerghatta", size=9.5, font="F2")
    pdf.text(46, 148, "Bengaluru, Karnataka - 560076", size=8.5, color=(0.35, 0.4, 0.45))

    pdf.rect(308, 102, 251, 62, stroke=(0.8, 0.85, 0.86))
    pdf.text(318, 118, "INVOICE DETAILS", size=7.5, font="F2", color=teal)
    pdf.text(318, 134, "Invoice Date: 12-Dec-2026", size=8.5)
    pdf.text(318, 148, "Supply Type: Intra-State (CGST + SGST)", size=8.5)

    cols = [36, 60, 212, 260, 312, 344, 398, 440, 482, 559]
    headers = ["#", "Description", "HSN", "Batch", "Qty", "Unit Price", "CGST %", "SGST %", "Amount"]
    aligns = ["center", "left", "center", "center", "right", "right", "right", "right", "right"]

    y = 186
    pdf.rect(36, y, 523, 24, fill=teal)
    for i, h in enumerate(headers):
        tx = (cols[i] + cols[i + 1]) / 2 if aligns[i] == "center" else (cols[i] + 5 if aligns[i] == "left" else cols[i + 1] - 5)
        pdf.text(tx, y + 15, h, size=8, font="F2", color=(1, 1, 1), align=aligns[i])

    y += 24
    tot_taxable = tot_tax = tot_amt = Decimal("0")
    for idx, (desc, hsn, batch, exp, qty, lp, cgst, sgst) in enumerate(items, 1):
        taxable_raw = D(qty) * D(lp)
        tax_pct = D(cgst) + D(sgst)
        taxable = r2(taxable_raw)
        amt = r2(taxable_raw * (D("1") + tax_pct / D("100")))
        tax = amt - taxable
        tot_taxable += taxable
        tot_tax += tax
        tot_amt += amt

        if idx % 2 == 0:
            pdf.rect(36, y, 523, 22, fill=soft_teal)
        pdf.rect(36, y, 523, 22, stroke=(0.82, 0.87, 0.88), lw=0.4)
        vals = [str(idx), desc, hsn, batch, str(qty), money(D(lp)), f"{cgst}%", f"{sgst}%", money(amt)]
        for i, v in enumerate(vals):
            tx = (cols[i] + cols[i + 1]) / 2 if aligns[i] == "center" else (cols[i] + 5 if aligns[i] == "left" else cols[i + 1] - 5)
            pdf.text(tx, y + 14, v, size=8, font="F2" if i == 8 else "F1", align=aligns[i])
        y += 22
        summary_rows.append([fname, inv_no, idx, desc, hsn, batch, exp, qty, money(D(lp)), "0.00", "", f"{tax_pct}", money(taxable), money(tax), money(amt), ""])

    for i in range(len(summary_rows) - len(items), len(summary_rows)):
        summary_rows[i][-1] = money(tot_amt)

    y += 14
    pdf.rect(350, y, 209, 70, fill=soft_teal, stroke=teal, lw=0.8)
    pdf.text(362, y + 18, "Subtotal (Taxable)", size=8.5)
    pdf.text(548, y + 18, money(tot_taxable), size=8.5, align="right")
    pdf.text(362, y + 34, "Total CGST + SGST", size=8.5)
    pdf.text(548, y + 34, money(tot_tax), size=8.5, align="right")
    pdf.line(360, y + 44, 549, y + 44, stroke=teal, lw=0.6)
    pdf.text(362, y + 59, "Grand Total (INR)", size=10, font="F2", color=teal)
    pdf.text(548, y + 59, money(tot_amt), size=10, font="F2", color=teal, align="right")

    pdf.text(36, y + 30, "Note: Separate CGST % and SGST % columns (no discount column).", size=8, color=(0.4, 0.45, 0.5))
    pdf.text(36, y + 44, "Authorized Signatory: MedCore Pharma Supplies", size=8, color=(0.25, 0.3, 0.35))

    (OUT / fname).write_bytes(pdf.build())
    print(f"Created {fname}: {len(items)} items, Taxable={money(tot_taxable)}, Tax={money(tot_tax)}, Grand={money(tot_amt)}")


def build_variant_02_percent_discount(summary_rows: list) -> None:
    """Minimal navy invoice using Disc % (percentage discount) and Rate / Net Amt headers."""
    fname = "variant_02_percent_discount.pdf"
    inv_no = "NHP-2026-4418"
    items = [
        # (desc, hsn, batch, exp, qty, rate, disc_pct, gst_pct)
        ("Pantoprazole 40mg (15 tabs)", "3004", "PT902", "09/27", 30, "140.00", "10", "12"),
        ("Montelukast 10mg (10 tabs)", "3004", "ML411", "04/28", 20, "185.00", "15", "12"),
        ("Insulin Glargine Pen", "3004", "IG118", "06/27", 5, "1200.00", "5", "5"),
        ("Face Mask (pack of 10)", "6307", "M9087", "11/27", 15, "100.00", "10", "5"),
        ("Alcohol Swab Box (100s)", "3005", "AS220", "01/28", 10, "160.00", "12.5", "12"),
    ]
    navy = (0.078, 0.145, 0.255)
    light = (0.955, 0.965, 0.98)
    pdf = SimplePDF(title=f"Invoice {inv_no}")

    pdf.text(40, 44, "NOVACARE HEALTHCARE PHARMA", size=16, font="F2", color=navy)
    pdf.text(40, 60, "18 Park Street, Kolkata, West Bengal - 700016 | GSTIN: 19AAACN8841D1Z3", size=8, color=(0.38, 0.43, 0.5))
    pdf.text(555, 44, "INVOICE", size=18, font="F2", color=navy, align="right")
    pdf.text(555, 60, f"No: {inv_no}  |  Date: 15-Dec-2026", size=8.5, color=(0.38, 0.43, 0.5), align="right")
    pdf.line(40, 74, 555, 74, stroke=navy, lw=1.6)

    pdf.text(40, 96, "Customer: Fortis Healthcare, Anandapur, Kolkata", size=9, font="F2")
    pdf.text(40, 110, "Payment Terms: Net 30 Days  |  Discount Column: Percentage (%)", size=8, color=(0.4, 0.45, 0.5))

    cols = [40, 214, 266, 306, 360, 412, 462, 555]
    headers = ["Item Description", "HSN", "Qty", "Rate", "Disc %", "GST %", "Net Amt"]
    aligns = ["left", "center", "right", "right", "right", "right", "right"]

    y = 132
    pdf.rect(40, y, 515, 22, fill=light, stroke=navy, lw=0.7)
    for i, h in enumerate(headers):
        tx = (cols[i] + cols[i + 1]) / 2 if aligns[i] == "center" else (cols[i] + 5 if aligns[i] == "left" else cols[i + 1] - 5)
        pdf.text(tx, y + 14, h, size=8, font="F2", color=navy, align=aligns[i])

    y += 22
    tot_taxable = tot_tax = tot_amt = Decimal("0")
    for idx, (desc, hsn, batch, exp, qty, rate, disc_pct, gst_pct) in enumerate(items, 1):
        net_unit = D(rate) * (D("1") - D(disc_pct) / D("100"))
        taxable_raw = D(qty) * net_unit
        taxable = r2(taxable_raw)
        amt = r2(taxable_raw * (D("1") + D(gst_pct) / D("100")))
        tax = amt - taxable
        tot_taxable += taxable
        tot_tax += tax
        tot_amt += amt

        pdf.line(40, y + 24, 555, y + 24, stroke=(0.84, 0.87, 0.91), lw=0.5)
        vals = [desc, hsn, str(qty), money(D(rate)), f"{disc_pct}%", f"{gst_pct}%", money(amt)]
        for i, v in enumerate(vals):
            tx = (cols[i] + cols[i + 1]) / 2 if aligns[i] == "center" else (cols[i] + 5 if aligns[i] == "left" else cols[i + 1] - 5)
            pdf.text(tx, y + 15, v, size=8.5, font="F2" if i == 6 else "F1", align=aligns[i])
        y += 24
        summary_rows.append([fname, inv_no, idx, desc, hsn, batch, exp, qty, money(D(rate)), "", f"{disc_pct}", f"{gst_pct}", money(taxable), money(tax), money(amt), ""])

    for i in range(len(summary_rows) - len(items), len(summary_rows)):
        summary_rows[i][-1] = money(tot_amt)

    y += 18
    pdf.rect(365, y, 190, 66, fill=light, stroke=navy, lw=0.8)
    pdf.text(377, y + 18, "Taxable Total", size=8.5)
    pdf.text(543, y + 18, money(tot_taxable), size=8.5, align="right")
    pdf.text(377, y + 34, "Total GST", size=8.5)
    pdf.text(543, y + 34, money(tot_tax), size=8.5, align="right")
    pdf.line(375, y + 43, 545, y + 43, stroke=navy, lw=0.6)
    pdf.text(377, y + 57, "Invoice Total", size=10, font="F2", color=navy)
    pdf.text(543, y + 57, f"Rs. {money(tot_amt)}", size=10, font="F2", color=navy, align="right")

    (OUT / fname).write_bytes(pdf.build())
    print(f"Created {fname}: {len(items)} items, Taxable={money(tot_taxable)}, Tax={money(tot_tax)}, Grand={money(tot_amt)}")


def build_variant_03_compact_pharmacy_bill(summary_rows: list) -> None:
    """Narrow retail cash-memo receipt style (300pt wide) using PTR / Units / GST headers."""
    fname = "variant_03_compact_pharmacy_bill.pdf"
    inv_no = "CM-7731"
    items = [
        # (desc, batch, qty, ptr, gst_pct)
        ("Paracetamol 500mg", "B1234", 5, "20.00", "5"),
        ("ORS Sachet (21.8g)", "OR504", 20, "20.00", "5"),
        ("Cough Syrup 100ml", "C5678", 3, "75.00", "12"),
        ("N95 Mask (Single)", "NM202", 10, "45.00", "12"),
        ("Hand Sanitizer 100ml", "HS303", 8, "55.00", "18"),
    ]
    h = 460
    pdf = SimplePDF(width=300, height=h, title=f"Cash Memo {inv_no}")

    pdf.text(150, 32, "CITY CARE CHEMISTS", size=12, font="F2", align="center")
    pdf.text(150, 46, "Shop 4, Main Market, Pune - 411001", size=7.5, color=(0.35, 0.35, 0.35), align="center")
    pdf.text(150, 58, "GSTIN: 27AAFCC1234M1Z5", size=7, color=(0.4, 0.4, 0.4), align="center")
    pdf.line(18, 68, 282, 68, dashed=True)

    pdf.text(18, 82, f"Bill No: {inv_no}", size=8, font="F3")
    pdf.text(282, 82, "18-Dec-2026", size=8, font="F3", align="right")
    pdf.text(18, 94, "Patient/Party: Manipal Hospital OPD", size=7.5, font="F3")
    pdf.line(18, 102, 282, 102, dashed=True)

    pdf.text(18, 116, "Item", size=7.5, font="F2")
    pdf.text(152, 116, "Units", size=7.5, font="F2", align="right")
    pdf.text(196, 116, "PTR", size=7.5, font="F2", align="right")
    pdf.text(230, 116, "GST", size=7.5, font="F2", align="right")
    pdf.text(282, 116, "Amt", size=7.5, font="F2", align="right")
    pdf.line(18, 122, 282, 122, stroke=(0.2, 0.2, 0.2), lw=0.6)

    y = 136
    tot_taxable = tot_tax = tot_amt = Decimal("0")
    for idx, (desc, batch, qty, ptr, gst_pct) in enumerate(items, 1):
        taxable_raw = D(qty) * D(ptr)
        taxable = r2(taxable_raw)
        amt = r2(taxable_raw * (D("1") + D(gst_pct) / D("100")))
        tax = amt - taxable
        tot_taxable += taxable
        tot_tax += tax
        tot_amt += amt

        pdf.text(18, y, desc, size=7.5)
        pdf.text(152, y, str(qty), size=7.5, font="F3", align="right")
        pdf.text(196, y, money(D(ptr)), size=7.5, font="F3", align="right")
        pdf.text(230, y, f"{gst_pct}%", size=7.5, font="F3", align="right")
        pdf.text(282, y, money(amt), size=7.5, font="F3", align="right")
        pdf.text(18, y + 10, f"Batch: {batch}", size=6.5, color=(0.45, 0.45, 0.45))
        y += 28
        summary_rows.append([fname, inv_no, idx, desc, "", batch, "", qty, money(D(ptr)), "0.00", "", f"{gst_pct}", money(taxable), money(tax), money(amt), ""])

    for i in range(len(summary_rows) - len(items), len(summary_rows)):
        summary_rows[i][-1] = money(tot_amt)

    pdf.line(18, y, 282, y, dashed=True)
    y += 16
    pdf.text(18, y, "Taxable Value:", size=8)
    pdf.text(282, y, money(tot_taxable), size=8, font="F3", align="right")
    y += 14
    pdf.text(18, y, "Total GST:", size=8)
    pdf.text(282, y, money(tot_tax), size=8, font="F3", align="right")
    y += 10
    pdf.line(18, y, 282, y, stroke=(0.1, 0.1, 0.1), lw=0.8)
    y += 16
    pdf.text(18, y, "AMOUNT PAYABLE", size=9.5, font="F2")
    pdf.text(282, y, f"Rs. {money(tot_amt)}", size=9.5, font="F2", align="right")
    pdf.text(150, y + 26, "Thank you — Get well soon!", size=7.5, color=(0.4, 0.4, 0.4), align="center")

    (OUT / fname).write_bytes(pdf.build())
    print(f"Created {fname}: {len(items)} items, Taxable={money(tot_taxable)}, Tax={money(tot_tax)}, Grand={money(tot_amt)}")


def build_variant_04_multi_slab_igst(summary_rows: list) -> None:
    """Inter-state IGST invoice covering 0% (exempt), 5%, 12%, 18%, and 28% GST slabs."""
    fname = "variant_04_multi_slab_igst.pdf"
    inv_no = "IGST/2026/0512"
    items = [
        # (desc, hsn, batch, qty, unit_price, flat_disc, igst_pct)
        ("Blood Transfusion Bag (Exempt)", "3002", "BT101", 10, "450.00", "0.00", "0"),
        ("Oral Polio Vaccine Vial", "3002", "OPV22", 20, "180.00", "0.00", "0"),
        ("Saline 0.9% 500ml Bottle", "3004", "SL500", 50, "42.00", "2.00", "5"),
        ("Amoxicillin 625mg (10 tabs)", "3004", "AM625", 25, "132.00", "12.00", "12"),
        ("ECG Electrode Gel 250ml", "3305", "EG250", 10, "260.00", "20.00", "18"),
        ("Vitamin Energy Drink (24 pack)", "2202", "ED909", 4, "980.00", "80.00", "28"),
    ]
    slate = (0.2, 0.255, 0.333)
    amber = (0.98, 0.96, 0.91)
    pdf = SimplePDF(title=f"Inter-State Tax Invoice {inv_no}")

    pdf.rect(32, 28, 531, 56, fill=slate)
    pdf.text(44, 52, "DECCAN BIO-PHARMA DISTRIBUTORS", size=14, font="F2", color=(1, 1, 1))
    pdf.text(44, 68, "Hyderabad, Telangana - 500034  |  GSTIN: 36AABCD7719E1Z1", size=8, color=(0.86, 0.89, 0.93))
    pdf.text(551, 52, "INTER-STATE IGST", size=13, font="F2", color=(1, 1, 1), align="right")
    pdf.text(551, 68, f"{inv_no}  |  20-Dec-2026", size=8.5, color=(0.86, 0.89, 0.93), align="right")

    pdf.rect(32, 96, 531, 34, fill=amber, stroke=(0.85, 0.78, 0.62))
    pdf.text(42, 117, "Recipient: Narayana Health City, Hosur Road, Bengaluru (29 - Karnataka)   |   Includes 0% Exempt & 28% Slabs", size=8.5)

    cols = [32, 54, 218, 268, 306, 360, 412, 466, 563]
    headers = ["Sr", "Item Description", "HSN", "Nos", "Unit Price", "Disc (Rs)", "IGST %", "Line Total"]
    aligns = ["center", "left", "center", "right", "right", "right", "right", "right"]

    y = 148
    pdf.rect(32, y, 531, 22, fill=(0.91, 0.93, 0.95), stroke=slate, lw=0.6)
    for i, h in enumerate(headers):
        tx = (cols[i] + cols[i + 1]) / 2 if aligns[i] == "center" else (cols[i] + 5 if aligns[i] == "left" else cols[i + 1] - 5)
        pdf.text(tx, y + 14, h, size=8, font="F2", color=slate, align=aligns[i])

    y += 22
    slabs: dict[str, list[Decimal]] = defaultdict(lambda: [Decimal("0"), Decimal("0")])
    tot_taxable = tot_tax = tot_amt = Decimal("0")
    for idx, (desc, hsn, batch, qty, up, disc, igst) in enumerate(items, 1):
        taxable_raw = D(qty) * (D(up) - D(disc))
        taxable = r2(taxable_raw)
        amt = r2(taxable_raw * (D("1") + D(igst) / D("100")))
        tax = amt - taxable
        tot_taxable += taxable
        tot_tax += tax
        tot_amt += amt
        slabs[igst][0] += taxable
        slabs[igst][1] += tax

        pdf.rect(32, y, 531, 22, stroke=(0.82, 0.85, 0.88), lw=0.4)
        vals = [str(idx), desc, hsn, str(qty), money(D(up)), money(D(disc)), f"{igst}%", money(amt)]
        for i, v in enumerate(vals):
            tx = (cols[i] + cols[i + 1]) / 2 if aligns[i] == "center" else (cols[i] + 5 if aligns[i] == "left" else cols[i + 1] - 5)
            pdf.text(tx, y + 14, v, size=8, font="F2" if i == 7 else "F1", align=aligns[i])
        y += 22
        summary_rows.append([fname, inv_no, idx, desc, hsn, batch, "", qty, money(D(up)), money(D(disc)), "", f"{igst}", money(taxable), money(tax), money(amt), ""])

    for i in range(len(summary_rows) - len(items), len(summary_rows)):
        summary_rows[i][-1] = money(tot_amt)

    y += 16
    # Slab breakdown box on left
    pdf.text(32, y + 10, "IGST Slab Summary", size=8.5, font="F2", color=slate)
    sy = y + 18
    for pct in sorted(slabs.keys(), key=lambda x: int(x)):
        pdf.text(32, sy + 10, f"IGST @{pct}%  |  Taxable: {money(slabs[pct][0])}  |  Tax: {money(slabs[pct][1])}", size=7.8, font="F3")
        sy += 14

    # Totals box on right
    pdf.rect(368, y + 4, 195, 68, fill=(0.95, 0.96, 0.97), stroke=slate, lw=0.8)
    pdf.text(380, y + 22, "Total Taxable", size=8.5)
    pdf.text(552, y + 22, money(tot_taxable), size=8.5, align="right")
    pdf.text(380, y + 38, "Total IGST", size=8.5)
    pdf.text(552, y + 38, money(tot_tax), size=8.5, align="right")
    pdf.line(378, y + 48, 553, y + 48, stroke=slate, lw=0.6)
    pdf.text(380, y + 62, "Grand Total", size=10, font="F2", color=slate)
    pdf.text(552, y + 62, money(tot_amt), size=10, font="F2", color=slate, align="right")

    (OUT / fname).write_bytes(pdf.build())
    print(f"Created {fname}: {len(items)} items, Taxable={money(tot_taxable)}, Tax={money(tot_tax)}, Grand={money(tot_amt)}")


def build_variant_05_non_itemized_summary(summary_rows: list) -> None:
    """Landscape consolidated monthly billing summary (no itemized line-item table)."""
    fname = "variant_05_non_itemized_summary.pdf"
    inv_no = "CONSOL/2026-12/09"
    grand = D("18450.00")
    pdf = SimplePDF(width=841.89, height=595.28, title=f"Consolidated Statement {inv_no}")

    accent = (0.29, 0.22, 0.48)
    pdf.rect(0, 0, pdf.w, 82, fill=accent)
    pdf.text(44, 38, "ASTER DIAGNOSTICS & PHARMACY SERVICES", size=18, font="F2", color=(1, 1, 1))
    pdf.text(44, 58, "Consolidated Monthly Claim Statement  |  Non-Itemized Summary", size=9.5, color=(0.9, 0.88, 0.98))
    pdf.text(798, 46, f"Statement #: {inv_no}", size=11, font="F2", color=(1, 1, 1), align="right")
    pdf.text(798, 63, "Date: 22-Dec-2026", size=9, color=(0.9, 0.88, 0.98), align="right")

    pdf.rect(44, 118, 754, 120, fill=(0.97, 0.96, 0.99), stroke=accent, lw=0.8)
    pdf.text(64, 148, "Billed To:", size=10, font="F2", color=accent)
    pdf.text(140, 148, "Aster CMI Hospital, Hebbal, Bengaluru - 560092", size=11, font="F2")
    pdf.text(64, 174, "Billing Period:", size=10, font="F2", color=accent)
    pdf.text(140, 174, "01-Dec-2026 to 22-Dec-2026", size=10)
    pdf.text(64, 200, "Description:", size=10, font="F2", color=accent)
    pdf.text(140, 200, "Consolidated inpatient pharmacy & consumables retainer (attached schedules held on file).", size=10)

    pdf.rect(498, 270, 300, 74, fill=accent)
    pdf.text(518, 300, "Grand Total (INR)", size=12, font="F2", color=(0.92, 0.9, 1))
    pdf.text(778, 326, f"Rs. {money(grand)}", size=20, font="F2", color=(1, 1, 1), align="right")

    pdf.text(44, 310, "Note: This invoice intentionally has NO line-item table.", size=9.5, color=(0.35, 0.35, 0.42))
    pdf.text(44, 328, "Used to verify printed_grand_total fallback behavior.", size=9, color=(0.45, 0.45, 0.52))

    summary_rows.append([fname, inv_no, 0, "(No line items - consolidated summary)", "", "", "", 0, "0.00", "0.00", "", "0", "0.00", "0.00", "0.00", money(grand)])
    (OUT / fname).write_bytes(pdf.build())
    print(f"Created {fname}: non-itemized summary, Grand={money(grand)}")


def main() -> None:
    summary_rows: list = []
    build_variant_01_separate_cgst_sgst(summary_rows)
    build_variant_02_percent_discount(summary_rows)
    build_variant_03_compact_pharmacy_bill(summary_rows)
    build_variant_04_multi_slab_igst(summary_rows)
    build_variant_05_non_itemized_summary(summary_rows)

    csv_path = OUT / "variants_summary.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            "file", "invoice_no", "sr", "description", "hsn", "batch", "expiry",
            "qty", "list_price", "disc_per_unit_rs", "disc_pct", "tax_pct",
            "taxable_rs", "tax_rs", "line_amount_rs", "invoice_grand_total_rs",
        ])
        w.writerows(summary_rows)
    print(f"Wrote summary CSV: {csv_path}")


if __name__ == "__main__":
    main()
