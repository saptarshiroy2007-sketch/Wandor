"""Progress report PDF for the parent dashboard (GET /parents/report). Built from the same
numbers the dashboard shows - attendance, submitted tests, fees - nothing invented."""
import io
from datetime import datetime, timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

RED = colors.HexColor("#b3261e")
GREY = colors.HexColor("#666666")


def _rs(n: float) -> str:
    return f"Rs. {n:,.0f}" if float(n).is_integer() else f"Rs. {n:,.2f}"


def _day(d) -> str:
    return d.strftime("%d %b %Y") if d else "-"


def build_report_pdf(*, child_name, batch_name, attendance, tests, fees, monthly=()) -> bytes:
    """attendance: AttendanceSummary; tests: [(title, submitted_at, score, max_score)];
    fees: [FeeRecord-like with amount_due, amount_paid, due_date, description]."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title=f"Progress report - {child_name}")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=20, alignment=0, textColor=RED, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12, spaceBefore=14, spaceAfter=6)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=10, leading=14)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, textColor=GREY)
    cell = ParagraphStyle("c", parent=body, fontSize=9, leading=12)

    def table(rows, widths):
        t = Table(rows, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f3eeee")),
            ("FONTSIZE", (0, 0), (-1, -1), 9), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d8d0d0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        return t

    out = [
        Paragraph("Progress report", h1),
        Paragraph(f"<b>{escape(child_name)}</b> &nbsp;|&nbsp; {escape(batch_name or 'No batch yet')}", body),
        Paragraph(f"Generated {datetime.now(timezone.utc).strftime('%d %b %Y')} from the Wandor parent dashboard", small),
    ]

    out.append(Paragraph("Attendance", h2))
    if attendance.total_classes:
        out.append(Paragraph(
            f"{attendance.attendance_pct:g}% attendance: present in {attendance.present_count} of "
            f"{attendance.total_classes} classes"
            + (f" ({attendance.late_count} of them late)." if attendance.late_count else "."), body))
        shown = [m for m in monthly if m.total]
        if shown:
            out.append(Spacer(1, 6))
            rows = [["Month", "On time", "Late", "Absent"]]
            for m in shown:
                rows.append([datetime(int(m.month[:4]), int(m.month[5:]), 1).strftime("%b %Y"), m.on_time, m.late, m.absent])
            out.append(table(rows, [50 * mm, 30 * mm, 30 * mm, 30 * mm]))
    else:
        out.append(Paragraph("No classes have been marked yet.", body))

    out.append(Paragraph("Test results", h2))
    if not tests:
        out.append(Paragraph("No tests submitted yet.", body))
    else:
        rows = [["Test", "Submitted", "Score", "%"]]
        pcts = []
        for title, sub, score, mx in tests:
            if score is not None and mx:
                p = round(score / mx * 100)
                pcts.append(p)
                rows.append([Paragraph(escape(title), cell), _day(sub), f"{score:g}/{mx:g}", f"{p}%"])
            else:
                rows.append([Paragraph(escape(title), cell), _day(sub), "Awaiting grading", "-"])
        out.append(table(rows, [78 * mm, 30 * mm, 38 * mm, 20 * mm]))
        if pcts:
            out.append(Spacer(1, 4))
            out.append(Paragraph(f"Average across {len(pcts)} graded test{'s' if len(pcts) != 1 else ''}: <b>{round(sum(pcts) / len(pcts))}%</b>", body))

    out.append(Paragraph("Fees", h2))
    if not fees:
        out.append(Paragraph("No fee records.", body))
    else:
        rows = [["Fee", "Due date", "Amount", "Paid", "Status"]]
        for f in fees:
            left = max(0.0, f.amount_due - f.amount_paid)
            rows.append([Paragraph(escape(f.description or "Fee"), cell), _day(f.due_date), _rs(f.amount_due),
                         _rs(f.amount_paid), "Paid" if f.is_paid or left <= 0 else f"{_rs(left)} due"])
        out.append(table(rows, [52 * mm, 28 * mm, 28 * mm, 28 * mm, 30 * mm]))

    doc.build(out)
    return buf.getvalue()
