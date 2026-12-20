from __future__ import annotations
import csv, io
from datetime import date, timedelta
from decimal import Decimal
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session
from ..models import Organization
from . import dashboards as D
from .costs import money


def report_range(kind: str, ref: date) -> tuple[date, date, str]:
    if kind == "daily": return ref, ref, f"Daily report, {ref:%d %b %Y}"
    if kind == "weekly":
        s = ref - timedelta(days=ref.weekday()); return s, s + timedelta(days=6), f"Weekly report, {s:%d %b} to {s + timedelta(days=6):%d %b %Y}"
    s = ref.replace(day=1); e = (s.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    return s, e, f"Monthly report, {s:%B %Y}"


def build(db: Session, org: Organization, kind: str, ref: date) -> dict:
    s, e, title = report_range(kind, ref)
    return {"title": title, "start": s, "end": e, "summary": D.summary(db, org, s, e), "by_provider": D.breakdown(db, org, "provider", s, e),
            "by_model": D.breakdown(db, org, "model", s, e), "by_user": D.breakdown(db, org, "user", s, e),
            "by_team": D.breakdown(db, org, "team", s, e), "currency": org.currency}


def to_csv(rep: dict) -> bytes:
    buf = io.StringIO(); w = csv.writer(buf); cur = rep["currency"]
    w.writerow([rep["title"]]); w.writerow(["Costs are estimates calculated from token usage and the configured prices."]); w.writerow([])
    s = rep["summary"]
    w.writerow(["Total cost", s["cost"], cur]); w.writerow(["Requests", s["requests"]])
    w.writerow(["Input tokens", s["input_tokens"]]); w.writerow(["Output tokens", s["output_tokens"]]); w.writerow([])
    for title, key in (("By provider", "by_provider"), ("By model", "by_model"), ("By user", "by_user"), ("By team", "by_team")):
        w.writerow([title]); w.writerow(["Name", "Requests", "Input tokens", "Output tokens", f"Cost ({cur})", "Share %"])
        for r in rep[key]: w.writerow([r["name"], r["requests"], r["input_tokens"], r["output_tokens"], r["cost"], f"{r['share']:.1f}"])
        w.writerow([])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")   # BOM so Excel opens it as UTF-8


def to_pdf(rep: dict, org_name: str) -> bytes:
    buf = io.BytesIO(); cur = rep["currency"]
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
                            title=rep["title"], author="UACMP")
    st = getSampleStyleSheet(); h = st["Title"]; h.fontSize = 18; h.alignment = 0
    teal = colors.HexColor("#0F5C5C"); story = [Paragraph(rep["title"], h), Paragraph(org_name, st["Normal"]), Spacer(1, 6)]
    s = rep["summary"]
    story.append(Paragraph(f"<b>Total cost {money(s['cost'], cur)}</b> across {s['requests']:,} requests "
                           f"({s['input_tokens']:,} input and {s['output_tokens']:,} output tokens).", st["Normal"]))
    story.append(Paragraph("Costs are estimates calculated from token usage and the configured prices; they may differ slightly from provider invoices.", st["Italic"]))
    for title, key in (("Provider", "by_provider"), ("Model", "by_model"), ("User", "by_user"), ("Team", "by_team")):
        story += [Spacer(1, 10), Paragraph(f"Cost by {title.lower()}", st["Heading3"])]
        rows = [[title, "Requests", "Tokens in", "Tokens out", f"Cost ({cur})", "Share"]] + [
            [r["name"], f"{r['requests']:,}", f"{r['input_tokens']:,}", f"{r['output_tokens']:,}", f"{Decimal(r['cost']):,.2f}", f"{r['share']:.1f}%"] for r in rep[key]] or [["No usage in this period"]]
        t = Table(rows, repeatRows=1, colWidths=[52 * mm, 20 * mm, 24 * mm, 24 * mm, 26 * mm, 16 * mm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), teal), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F8F7")]),
                               ("LINEBELOW", (0, -1), (-1, -1), 0.5, teal)]))
        story.append(t)
    doc.build(story)
    return buf.getvalue()
