"""Generate realistic sample pharma TAX INVOICE PDFs matching the reference layout.

Per-line calc (matches reference sample):
    taxable = Qty * (List Price - Disc)      # Disc = flat Rs off per unit
    Amount  = taxable * (1 + Tax% / 100)      # rounded to 2dp
Invoice total = sum of line amounts. CGST/SGST = tax/2 per rate slab (intra-state).

Run:  pip install reportlab && python3 generate_pharma_samples.py
Outputs PDFs next to this script + pharma_samples_summary.csv (per-line + per-invoice
totals, so figures can be cross-checked across all PDFs).
"""
import csv
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).parent
D = lambda x: Decimal(str(x))
CENT = Decimal("0.01")
def r2(x): return x.quantize(CENT, rounding=ROUND_HALF_UP)
def money(x): return f"{r2(x):,.2f}"          # Indian grouping not needed for <1 lakh style; plain Western is fine/readable

def in_words(n):
    n = int(r2(D(n)))
    ones = ["","One","Two","Three","Four","Five","Six","Seven","Eight","Nine","Ten",
            "Eleven","Twelve","Thirteen","Fourteen","Fifteen","Sixteen","Seventeen","Eighteen","Nineteen"]
    tens = ["","","Twenty","Thirty","Forty","Fifty","Sixty","Seventy","Eighty","Ninety"]
    def two(x): return ones[x] if x < 20 else (tens[x//10] + (" "+ones[x%10] if x%10 else ""))
    def three(x): return (ones[x//100]+" Hundred"+((" "+two(x%100)) if x%100 else "")) if x>99 else two(x)
    parts = []
    if n >= 10000000: parts.append(three(n//10000000)+" Crore"); n %= 10000000
    if n >= 100000:   parts.append(two(n//100000)+" Lakh");    n %= 100000
    if n >= 1000:     parts.append(two(n//1000)+" Thousand");  n %= 1000
    if n: parts.append(three(n))
    return " ".join(parts) + " Only"

# item: (description, HSN, Batch, Expiry MM/YY, Qty, List Price, Disc/unit Rs, Tax%)
# Modified: PDFs 1-3 share common items (Paracetamol, Face Mask, Surgical Gloves);
# PDF 4 has unique items plus some overlap with PDF 2
INVOICES = [
  dict(file="pharma_invoice_01.pdf", company="My Company",
       addr="2 507/8, Meerut, Uttar Pradesh, 250002, India.", mobile="+91 8282828281",
       gstin="09AAACH7409R1ZZ", pan="BEUPK7566Y", inv_no="0002/25-26", inv_date="12-Aug-25",
       place="09 - Uttar Pradesh", due="12-Aug-25", reverse="No",
       bill=("Cash", "Uttar Pradesh, India"), ship=("Cash", "Uttar Pradesh, India"),
       acct="234000991111899", bank="ICICI", ifsc="ICICI560000078", branch="Meerut", name="Kamal",
       items=[
         ("Paracetamol 500mg", "3004", "B1234", "12/26", 2, 20.00, 0, 5),      # common: PDFs 1,2,3
         ("Cough Syrup 100ml", "3004", "C5678", "10/26", 1, 80.00, 5, 12),      # unique: PDF 1 only
         ("Face Mask (pack of 10)", "6307", "M9087", "11/27", 1, 100.00, 0, 5), # common: PDFs 1,2,3
         ("Azithromycin 500mg (10 tabs)", "3004", "AZ221", "03/27", 4, 145.00, 10, 12), # unique: PDF 1 only
         ("Vitamin C 500mg Chewable (15 tabs)", "2936", "VC118", "08/26", 3, 95.50, 0, 18), # unique: PDF 1 only
         ("ORS Sachet (21.8g)", "3004", "OR504", "01/27", 10, 22.00, 2, 5), # unique: PDF 1 only
         ("Digital Thermometer", "9025", "DT771", "—", 2, 249.00, 24, 18), # unique: PDF 1 only
         ("Betadine Ointment 15g", "3004", "BD309", "06/27", 5, 68.00, 3, 12), # unique: PDF 1 only
         ("Surgical Gloves (pair, sterile)", "4015", "SG778", "04/28", 100, 28.00, 3, 12), # common: PDFs 1,2
       ]),
  dict(file="pharma_invoice_02.pdf", company="Apex Life Sciences",
       addr="14, MG Road, Lucknow, Uttar Pradesh, 226001, India.", mobile="+91 9415022334",
       gstin="09AAKCA4821F1Z5", pan="AAKCA4821F", inv_no="APL/2025-26/0147", inv_date="19-Aug-25",
       place="09 - Uttar Pradesh", due="18-Sep-25", reverse="No",
       bill=("City Care Hospital, Hazratganj", "Lucknow, Uttar Pradesh, India"),
       ship=("City Care Hospital, Hazratganj", "Lucknow, Uttar Pradesh, India"),
       acct="50200044717890", bank="HDFC Bank", ifsc="HDFC0000140", branch="Aliganj, Lucknow", name="R. Srivastava",
       items=[
         ("Paracetamol 500mg", "3004", "B1234", "12/26", 2, 20.00, 0, 5),      # common: PDFs 1,2,3
         ("Face Mask (pack of 10)", "6307", "M9087", "11/27", 1, 100.00, 0, 5), # common: PDFs 1,2,3
         ("Surgical Gloves (pair, sterile)", "4015", "SG778", "04/28", 100, 28.00, 3, 12), # common: PDFs 1,2
         ("Metformin 850mg (20 tabs)", "3004", "MF850", "02/27", 25, 42.00, 2, 12), # unique: PDF 2 only
         ("Atorvastatin 10mg (15 tabs)", "3004", "AT310", "05/27", 20, 118.00, 8, 12), # unique: PDF 2 only
         ("Amlodipine 5mg (20 tabs)", "3004", "AM205", "11/26", 15, 54.00, 4, 12), # unique: PDF 2 only
         ("Pantoprazole 40mg Injection", "3004", "PN440", "01/27", 30, 86.50, 6.50, 12), # unique: PDF 2 only
         ("IV Drip Set (with burette)", "9018", "IV119", "07/28", 40, 95.00, 0, 5), # unique: PDF 2 only
         ("Cotton Bandage Roll (10cm x 4m)", "3005", "CB204", "—", 50, 35.00, 2, 5), # unique: PDF 2 only
         ("Digital BP Monitor", "9018", "BP606", "—", 3, 1749.00, 150, 18), # unique: PDF 2 only
       ]),
  dict(file="pharma_invoice_03.pdf", company="Sunrise Pharma Distributors",
       addr="Plot 8, Industrial Estate, Kanpur, Uttar Pradesh, 208001, India.", mobile="+91 9988776655",
       gstin="09ABKCS9903M1Z2", pan="ABKCS9903M", inv_no="SPD/25-26/0891", inv_date="26-Aug-25",
       place="09 - Uttar Pradesh", due="25-Sep-25", reverse="No",
       bill=("Wellness Medical Store", "Agra, Uttar Pradesh, India"),
       ship=("Wellness Medical Store", "Agra, Uttar Pradesh, India"),
       acct="340205771204", bank="State Bank of India", ifsc="SBIN0008444", branch="Kanpur Central", name="A. Khan",
       items=[
         ("Paracetamol 500mg", "3004", "B1234", "12/26", 2, 20.00, 0, 5),      # common: PDFs 1,2,3
         ("Face Mask (pack of 10)", "6307", "M9087", "11/27", 1, 100.00, 0, 5), # common: PDFs 1,2,3
         ("Ibuprofen 400mg (15 tabs)", "3004", "IB415", "09/26", 30, 48.00, 3, 12), # unique: PDF 3 only
         ("Cetirizine 10mg (10 tabs)", "3004", "CT110", "06/27", 40, 32.00, 2, 12), # unique: PDF 3 only
         ("Antiseptic Liquid 500ml", "3808", "AL512", "10/27", 12, 210.00, 20, 18), # unique: PDF 3 only
         ("Glucometer Strips (50s)", "9018", "GS050", "03/27", 8, 890.00, 90, 12), # unique: PDF 3 only
         ("Protein Powder 200g", "2106", "PP200", "01/27", 15, 345.00, 45, 18), # unique: PDF 3 only
         ("Electrolyte Drink (200ml x 6)", "3004", "ED206", "05/26", 18, 150.00, 15, 12), # unique: PDF 3 only
       ]),
  dict(file="pharma_invoice_04.pdf", company="Vishal Surgical & Pharma",
       addr="32, Delhi Road, Ghaziabad, Uttar Pradesh, 201001, India.", mobile="+91 9811044556",
       gstin="09AAKCV2210P1Z7", pan="AAKCV2210P", inv_no="VS/2025/3310", inv_date="02-Sep-25",
       place="09 - Uttar Pradesh", due="02-Oct-25", reverse="No",
       bill=("Shree Ram Hospital, Vaishali", "Ghaziabad, Uttar Pradesh, India"),
       ship=("Shree Ram Hospital, Vaishali", "Ghaziabad, Uttar Pradesh, India"),
       acct="915020052447811", bank="Axis Bank", ifsc="UTIB0000319", branch="Raj Nagar, Ghaziabad", name="P. Sharma",
       items=[
         ("Amoxicillin 625mg (10 tabs)", "3004", "AM625", "04/27", 60, 132.00, 12, 12), # unique: PDF 4 only
         ("Paracetamol IV 1g/100ml", "3004", "PI100", "12/26", 40, 145.00, 10, 5), # unique: PDF 4 only
         ("Syringe Disposable 5ml (pack of 100)", "9018", "SY501", "—", 10, 420.00, 40, 18), # unique: PDF 4 only
         ("Suture Nylon 3-0 (pack of 12)", "9018", "SN312", "09/28", 6, 685.00, 85, 18), # unique: PDF 4 only
         ("Adhesive Bandage (pack of 100)", "3005", "AB100", "—", 15, 195.00, 15, 5), # unique: PDF 4 only
         ("Vitamin B-Complex Injection 2ml", "3003", "VB202", "07/26", 50, 38.00, 0, 5), # unique: PDF 4 only
         ("Hydrogen Peroxide 500ml", "2847", "HP509", "11/27", 20, 92.00, 7, 18), # unique: PDF 4 only
         ("ECG Electrode Gel 250ml", "3305", "EG250", "02/27", 12, 260.00, 20, 18), # unique: PDF 4 only
         ("Wheelchair (folding)", "8713", "WC014", "—", 2, 6850.00, 850, 5), # unique: PDF 4 only
         ("Hospital Bed Sheet Set (pair)", "6302", "BS330", "—", 30, 385.00, 35, 5), # unique: PDF 4 only
         ("Saline 0.9% 500ml Bottle", "3004", "SL500", "06/27", 80, 42.00, 2, 5), # unique: PDF 4 only
         ("Dettol Antiseptic 550ml", "3808", "DT551", "10/26", 24, 235.00, 25, 18), # unique: PDF 4 only
       ]),
]

def calc(items):
    lines, slabs = [], defaultdict(lambda: [Decimal("0"), Decimal("0")])  # taxable, tax
    for desc, hsn, batch, exp, qty, lst, disc, taxp in items:
        taxable = D(qty) * (D(lst) - D(disc))
        amt = r2(taxable * (1 + D(taxp) / 100))
        tax = amt - r2(taxable)  # keeps Amount = taxable + tax exactly, paise-clean
        lines.append(dict(desc=desc, hsn=hsn, batch=batch, exp=exp, qty=qty, lst=D(lst),
                          disc=D(disc), taxp=D(taxp), taxable=r2(taxable), tax=tax, amt=amt))
        slabs[taxp][0] += r2(taxable); slabs[taxp][1] += tax
    total_sale = sum(l["taxable"] for l in lines)
    total_tax = sum(l["tax"] for l in lines)
    return lines, slabs, total_sale, total_tax, total_sale + total_tax

S = ParagraphStyle("s", fontName="Helvetica", fontSize=8.5, leading=11)
B = ParagraphStyle("b", parent=S, fontName="Helvetica-Bold")
SM = ParagraphStyle("sm", parent=S, fontSize=7.5, leading=9.5)

GRID=(0,0,(-1,-1),0.4,colors.black)

def style(t, extra=None):
    t.setStyle(TableStyle([("GRID", (0,0), (-1,-1), 0.4, colors.black)] + (extra or [])))
    return t

def build(inv):
    lines, slabs, sale, tax, grand = calc(inv["items"])
    W = [24, 112, 54, 58, 42, 28, 52, 36, 36, 68]          # sums to 510pt = A4 width - 2x15mm margins
    C = ParagraphStyle("c9", parent=S, fontSize=9, leading=11)
    CB = ParagraphStyle("cb9", parent=C, fontName="Helvetica-Bold")
    CTR = ParagraphStyle("ctr", parent=C, alignment=1)
    RGT = ParagraphStyle("rgt", parent=C, alignment=2)
    RGB = ParagraphStyle("rgb", parent=CB, alignment=2)
    LFT = ParagraphStyle("lft", parent=C, alignment=0)
    TIT = ParagraphStyle("tit", parent=CB, fontSize=11, alignment=1)
    rows, spans = [], []
    def add(cells, span_cmds=()):
        rows.append(cells); spans.extend(span_cmds)
    # banner
    add(["Page No. 1 of 1", "", Paragraph("TAX INVOICE", TIT), "", "", "", "", "",
         Paragraph("Original Copy", RGT), ""],
        [("SPAN", (0,0), (1,0)), ("SPAN", (2,0), (7,0)), ("SPAN", (8,0), (9,0))])
    # seller (rowspan 1-3) + meta block
    seller = Paragraph(f"<b><font size=11>{inv['company']}</font></b><br/>{inv['addr']}<br/>"
                       f"Mobile: {inv['mobile']}<br/>GSTIN - {inv['gstin']} | PAN - {inv['pan']}", C)
    r = len(rows)
    add([seller, "", "", "", "",
         Paragraph("<b>Invoice Number</b><br/>"+inv["inv_no"], C), "", "",
         Paragraph("<b>Invoice Date</b><br/>"+inv["inv_date"], C), ""],
        [("SPAN", (0,r), (4,r+2)), ("SPAN", (5,r), (7,r)), ("SPAN", (8,r), (9,r))])
    r = len(rows)
    add(["", "", "", "", "",
         Paragraph("<b>Place of Supply</b><br/>"+inv["place"], C), "", "",
         Paragraph("<b>Due date</b><br/>"+inv["due"], C), ""],
        [("SPAN", (5,r), (7,r)), ("SPAN", (8,r), (9,r))])
    r = len(rows)
    add(["", "", "", "", "",
         Paragraph("<b>Reverse Charge</b><br/>"+inv["reverse"], C), "", "", "", ""],
        [("SPAN", (5,r), (7,r)), ("SPAN", (8,r), (9,r))])
    # billing / shipping
    r = len(rows)
    add([Paragraph(f"<b>Billing Details</b><br/><b>{inv['bill'][0]}</b><br/>{inv['bill'][1]}", C), "", "", "", "",
         Paragraph(f"<b>Shipping Details</b><br/><b>{inv['ship'][0]}</b><br/>{inv['ship'][1]}", C), "", "", "", ""],
        [("SPAN", (0,r), (4,r)), ("SPAN", (5,r), (9,r))])
    # item header
    hdr = len(rows)
    add([Paragraph(f"<b>{h}</b>", CTR if i != 1 else LFT) for i, h in enumerate(
        ["Sr.", "Item Description", "HSN/SAC", "Batch No.", "Expiry", "Qty", "List Price", "Disc.", "Tax %", "Amount (Rs.)"])])
    # items, then blank filler rows so the printed invoice fills the page like the reference
    for i, l in enumerate(lines, 1):
        add([str(i), Paragraph(l["desc"], LFT), l["hsn"], l["batch"], l["exp"], str(l["qty"]),
             money(l["lst"]), money(l["disc"]) if l["disc"] else "0", f'{l["taxp"]:.2f}', money(l["amt"])])
    for _ in range(max(0, 20 - len(lines))):
        add(["", Paragraph("&nbsp;", LFT), "", "", "", "", "", "", "", ""])
    # total
    r = len(rows)
    add([Paragraph("<b>Total</b>", RGB)] + [""] * 8 + [Paragraph(f"<b>{money(grand)}</b>", RGB)],
        [("SPAN", (0,r), (8,r))])
    # amount in words + tax breakup
    r = len(rows); add([Paragraph(f"<b>Rs. {in_words(grand)}</b>", CB)] + [""]*9, [("SPAN", (0,r), (9,r))])
    slab_txt = " | ".join(f"Sale @{p}% = {money(v[0])}, CGST = {money(v[1]/2)}, SGST = {money(v[1]-v[1]/2)}"
                           for p, v in sorted(slabs.items()))
    r = len(rows)
    add([Paragraph(f"{slab_txt} | Total Sale = {money(sale)}, Tax = {money(tax)}, Cess = 0.00, Add. Cess = 0.00 | Grand Total: {money(grand)}", SM)] + [""]*9,
        [("SPAN", (0,r), (9,r))])
    # footer: terms | bank account | signature
    terms = Paragraph("<b>Terms and Conditions</b><br/>E &amp; O.E<br/><b>1.</b> Goods once sold will not be taken back.<br/>"
                      "<b>2.</b> Interest @ 18% p.a. will be charged if the payment is not made within the stipulated time.<br/>"
                      "<b>3.</b> Subject to 'Delhi' Jurisdiction only.", SM)
    acct = Paragraph(f"<b>Account Number:</b><br/>{inv['acct']}<br/><br/><b>Bank:</b> {inv['bank']}<br/><b>IFSC:</b> {inv['ifsc']}<br/>"
                     f"<b>Branch:</b> {inv['branch']}<br/><b>Name:</b> {inv['name']}", SM)
    sign = Paragraph(f"<b>For {inv['company']}</b><br/><br/><br/><br/><br/><b>Signature</b>",
                     ParagraphStyle("sg", parent=C, alignment=2))
    r = len(rows)
    add([terms, "", "", "", acct, "", "", sign, "", ""], [("SPAN", (0,r), (3,r)), ("SPAN", (4,r), (6,r)), ("SPAN", (7,r), (9,r))])
    total_row = hdr + 1 + 20
    style_cmds = [
        ("GRID", (0,0), (-1,-1), 0.5, colors.black),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("VALIGN", (0,1), (-1,4), "TOP"),
        ("LEFTPADDING", (0,0), (-1,-1), 5), ("RIGHTPADDING", (0,0), (-1,-1), 5),
        ("TOPPADDING", (0,0), (-1,-1), 4), ("BOTTOMPADDING", (0,0), (-1,-1), 4),
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#D9D9D9")),
        ("BACKGROUND", (0,hdr), (-1,hdr), colors.HexColor("#D9D9D9")),
        ("BACKGROUND", (0,total_row), (-1,total_row), colors.HexColor("#EDEDED")),
        ("BACKGROUND", (0,total_row+1), (-1,total_row+1), colors.HexColor("#F2F2F2")),
        ("ALIGN", (0,hdr+1), (0,-1), "CENTER"),
        ("ALIGN", (2,hdr+1), (5,-1), "CENTER"),
        ("ALIGN", (6,hdr+1), (9,-1), "RIGHT"),
        ("FONTNAME", (0,hdr+1), (-1,-1), "Helvetica"),
        ("FONTSIZE", (0,hdr+1), (-1,-1), 9),
    ] + spans
    tbl = Table(rows, colWidths=W, style=TableStyle(style_cmds))
    doc = SimpleDocTemplate(str(OUT / inv["file"]), pagesize=A4,
                            leftMargin=15*mm, rightMargin=15*mm, topMargin=12*mm, bottomMargin=12*mm,
                            title=f"TAX INVOICE {inv['inv_no']}", author=inv["company"])
    doc.build([tbl])
    return lines, slabs, sale, tax, grand

all_rows, grand_all = [], Decimal("0")
for inv in INVOICES:
    lines, slabs, sale, tax, grand = build(inv)
    grand_all += grand
    print(f"{inv['file']}: items={len(lines)} Sale={money(sale)} Tax={money(tax)} GrandTotal={money(grand)}")
    for i, l in enumerate(lines, 1):
        all_rows.append([inv["file"], inv["inv_no"], i, l["desc"], l["hsn"], l["batch"], l["exp"], l["qty"],
                         money(l["lst"]), money(l["disc"]), f'{l["taxp"]:.2f}', money(l["taxable"]), money(l["tax"]), money(l["amt"]), money(grand)])
with open(OUT / "pharma_samples_summary.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["file","invoice_no","sr","description","hsn","batch","expiry","qty","list_price","disc_per_unit_rs","tax_pct","taxable_rs","tax_rs","line_amount_rs","invoice_grand_total_rs"])
    w.writerows(all_rows)
print(f"ACROSS ALL PDFs: {len(INVOICES)} invoices, {len(all_rows)} items, combined total = {money(grand_all)}")
