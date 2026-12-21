"""One-page board summary of current members, dues, and membership health."""

from decimal import Decimal
from io import BytesIO
from pathlib import Path

from django.db.models import Count, Sum
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

from ..models import Member, MemberType, Payment

LOGO = Path(__file__).resolve().parents[1] / "static/members/images/alano-club-logo.png"
LEFT = 0.5 * inch
RIGHT = letter[0] - LEFT
WIDTH = RIGHT - LEFT
NAVY = HexColor("#1E3A5F")
BLUE = HexColor("#4779A8")
INK = HexColor("#263238")
MUTED = HexColor("#506478")
PANEL = HexColor("#F1F5F9")
TRACK = HexColor("#DDE5ED")

TENURE_BUCKETS = (
    ("Under 1 year", 0, 1),
    ("1–2 years", 1, 3),
    ("3–5 years", 3, 6),
    ("6–10 years", 6, 11),
    ("Over 10 years", 11, None),
)
BEHIND_BUCKETS = {
    "Current": HexColor("#39865A"),
    "1–30 days": HexColor("#DBA538"),
    "31–60 days": HexColor("#CF702D"),
    "61+ days": HexColor("#B94A48"),
}


def _long_date(value):
    return f"{value.strftime('%B')} {value.day}, {value.year}"


def _money(amount):
    return f"${amount:,.2f}"


def _years_since(joined, today):
    years = today.year - joined.year
    if (today.month, today.day) < (joined.month, joined.day):
        years -= 1
    return years


def board_summary_data(start, end, today):
    """Current membership figures and dues received between start and end.

    A member who paid more than once is counted once in the type rows. Both
    payments are included in the dues total. Every membership type is listed,
    including those with no payments in the range.
    """
    payments = Payment.objects.filter(date__gte=start, date__lte=end)
    type_totals = {
        row["member__member_type_id"]: row
        for row in payments.values("member__member_type_id").annotate(
            members=Count("member", distinct=True),
            amount=Sum("amount"),
        )
    }
    rows = []
    for member_type in MemberType.objects.all():
        data = type_totals.get(member_type.pk, {})
        rows.append(
            {
                "name": member_type.member_type,
                "members": data.get("members") or 0,
                "amount": data.get("amount") or Decimal("0.00"),
            }
        )

    current = list(Member.objects.filter(status="active"))
    behind = dict.fromkeys(BEHIND_BUCKETS, 0)
    tenure = {name: 0 for name, _low, _high in TENURE_BUCKETS}
    reactivated = 0
    for member in current:
        if member.date_reactivated and start <= member.date_reactivated <= end:
            reactivated += 1
        days = (today - member.expiration_date).days
        if days <= 0:
            behind["Current"] += 1
        elif days <= 30:
            behind["1–30 days"] += 1
        elif days <= 60:
            behind["31–60 days"] += 1
        else:
            behind["61+ days"] += 1
        years = _years_since(member.date_joined, today)
        for name, low, high in TENURE_BUCKETS:
            if years >= low and (high is None or years < high):
                tenure[name] += 1
                break

    return {
        "report_date": today,
        "start": start,
        "end": end,
        "current_members": len(current),
        "new_members": Member.objects.filter(
            date_joined__gte=start, date_joined__lte=end
        )
        .exclude(status="deceased")
        .count(),
        "reactivated": reactivated,
        "rows": rows,
        "behind": [{"name": name, "count": behind[name]} for name in BEHIND_BUCKETS],
        "tenure": [
            {"name": name, "count": tenure[name]} for name, _l, _h in TENURE_BUCKETS
        ],
        "total_members": sum(row["members"] for row in rows),
        "total_amount": sum((row["amount"] for row in rows), Decimal("0.00")),
    }


def generate_board_summary_pdf(summary):
    """Draw the board summary on one US Letter portrait page."""
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=letter, pageCompression=0)
    c.setTitle("Board Summary Report")
    _draw_header(c, summary)
    total_y = _draw_dues(c, summary)
    _draw_health(c, summary, total_y - 38)
    _draw_dues_banner(c, summary)
    _text(
        c,
        LEFT,
        49,
        f"Active membership as of {_long_date(summary['report_date'])}. Dues, new members and reactivations cover the selected dates.",
        8,
        MUTED,
    )
    _text(
        c,
        LEFT,
        36,
        "Dues are grouped by each member's current membership type.",
        8,
        MUTED,
    )
    c.save()
    return buf.getvalue()


def _text(
    c, x, y, text, size=10, color=INK, *, bold=False, right=False, max_width=None
):
    font = "Helvetica-Bold" if bold else "Helvetica"
    if max_width:
        width = c.stringWidth(text, font, size)
        if width > max_width:
            size *= max_width / width
    c.setFillColor(color)
    c.setFont(font, size)
    draw = c.drawRightString if right else c.drawString
    draw(x, y, text)


def _bar(c, x, y, width, share):
    c.setFillColor(TRACK)
    c.roundRect(x, y, width, 6, 3, fill=1, stroke=0)
    filled = width * min(1, max(0, share))
    if filled:
        c.setFillColor(BLUE)
        c.roundRect(x, y, filled, 6, min(3, filled / 2), fill=1, stroke=0)


def _draw_header(c, summary):
    _text(c, LEFT, 748, "THE ALANO CLUB OF SAN JOSE", 10, BLUE, bold=True)
    _text(c, LEFT, 720, "Board Summary Report", 22, NAVY, bold=True)
    period = f"{_long_date(summary['start'])} through {_long_date(summary['end'])}"
    _text(c, LEFT, 701, period, 11, MUTED)
    _text(c, RIGHT, 736, "REPORT DATE", 9, MUTED, bold=True, right=True)
    _text(c, RIGHT, 720, _long_date(summary["report_date"]), 11, NAVY, right=True)

    metrics = (
        ("Active members", f"{summary['current_members']:,}"),
        ("Dues received", _money(summary["total_amount"])),
        ("New members", f"{summary['new_members']:,}"),
        ("Reactivated", f"{summary['reactivated']:,}"),
    )
    c.setFillColor(PANEL)
    c.roundRect(LEFT, 614, WIDTH, 68, 6, fill=1, stroke=0)
    c.setStrokeColor(TRACK)
    cell = WIDTH / len(metrics)
    for i, (label, value) in enumerate(metrics):
        x = LEFT + i * cell
        if i:
            c.line(x, 628, x, 668)
        _text(c, x + 14, 660, label, 9, MUTED, bold=True)
        _text(c, x + 14, 631, value, 20, NAVY, bold=True, max_width=cell - 24)


def _draw_dues(c, summary):
    _text(c, LEFT, 582, "Dues by membership type", 13, NAVY, bold=True)
    bar_x = LEFT + 190
    paid_x = RIGHT - 108
    _text(c, LEFT, 557, "Membership type", 9, MUTED, bold=True)
    _text(c, bar_x, 557, "Share of dues", 9, MUTED, bold=True)
    _text(c, paid_x, 557, "Members paid", 9, MUTED, bold=True, right=True)
    _text(c, RIGHT, 557, "Amount", 9, MUTED, bold=True, right=True)
    c.setStrokeColor(TRACK)
    c.setLineWidth(0.7)
    top = 548
    c.line(LEFT, top, RIGHT, top)

    # Reserve the lower half for membership health, the banner and notes.
    rows = summary["rows"]
    step = min(33, 198 / max(1, len(rows)))
    size = min(10, step * 0.7)
    total = summary["total_amount"]
    for i, row in enumerate(rows):
        y = top - (i + 0.5) * step - size / 3
        share = float(row["amount"] / total) if total else 0
        _text(c, LEFT, y, row["name"], size, max_width=bar_x - LEFT - 10)
        _bar(c, bar_x, y, 110, share)
        _text(c, bar_x + 158, y, f"{share:.1%}", size, MUTED, right=True)
        _text(c, paid_x, y, f"{row['members']:,}", size, right=True)
        _text(c, RIGHT, y, _money(row["amount"]), size, right=True)
    bottom = top - len(rows) * step
    c.setStrokeColor(BLUE)
    c.line(LEFT, bottom, RIGHT, bottom)
    y = bottom - 19
    _text(c, LEFT, y, "Total", 11, NAVY, bold=True)
    _text(
        c, paid_x, y, f"{summary['total_members']:,}", 11, NAVY, right=True, bold=True
    )
    _text(c, RIGHT, y, _money(total), 11, NAVY, right=True, bold=True)
    return y


def _draw_health(c, summary, y):
    _text(c, LEFT, y, "Membership Health", 13, NAVY, bold=True)
    _text(
        c,
        RIGHT,
        y,
        f"As of {_long_date(summary['report_date'])}",
        10,
        MUTED,
        right=True,
    )
    c.setStrokeColor(TRACK)
    c.line(LEFT, y - 10, RIGHT, y - 10)
    gap = 40
    column = (WIDTH - gap) / 2
    tenure_x = RIGHT - column
    _text(c, LEFT, y - 32, "Dues status", 11, NAVY, bold=True)
    _text(c, tenure_x, y - 32, "Membership tenure", 11, NAVY, bold=True)
    c.line(LEFT + WIDTH / 2, y - 24, LEFT + WIDTH / 2, 155)

    # Align the status bar and its four labels with the five tenure rows.
    first = y - 52
    step = (first - 158) / 4
    total = summary["current_members"] or 1
    x = LEFT
    for i, row in enumerate(summary["behind"]):
        share = row["count"] / total
        color = BEHIND_BUCKETS[row["name"]]
        baseline = first - (i + 1) * step
        c.setFillColor(color)
        c.rect(x, first - 2, column * share, 10, fill=1, stroke=0)
        x += column * share
        c.circle(LEFT + 4, baseline + 3, 3.5, fill=1, stroke=0)
        _text(c, LEFT + 15, baseline, row["name"])
        _text(
            c, LEFT + column - 54, baseline, f"{row['count']:,}", bold=True, right=True
        )
        _text(c, LEFT + column, baseline, f"{share:.1%}", 10, MUTED, right=True)

    peak = max((row["count"] for row in summary["tenure"]), default=0) or 1
    for i, row in enumerate(summary["tenure"]):
        baseline = first - i * step
        _text(c, tenure_x, baseline, row["name"])
        _bar(c, tenure_x + 84, baseline, column - 124, row["count"] / peak)
        _text(c, RIGHT, baseline, f"{row['count']:,}", bold=True, right=True)


def _draw_dues_banner(c, summary):
    c.setFillColor(NAVY)
    c.roundRect(LEFT, 74, WIDTH, 60, 6, fill=1, stroke=0)
    c.drawImage(
        str(LOGO),
        LEFT + 15,
        87,
        width=146,
        height=34,
        preserveAspectRatio=True,
        mask="auto",
    )
    c.setStrokeColor(BLUE)
    c.line(LEFT + 178, 87, LEFT + 178, 121)

    counts = {row["name"]: row["count"] for row in summary["behind"]}
    total = summary["current_members"]
    metrics = (
        ("Dues current", f"{counts['Current'] / total:.1%}" if total else "N/A"),
        ("Past due", f"{total - counts['Current']:,}"),
        ("31+ days overdue", f"{counts['31–60 days'] + counts['61+ days']:,}"),
    )
    for i, (label, value) in enumerate(metrics):
        x = LEFT + 244 + 116 * i
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 16)
        c.drawCentredString(x, 107, value)
        c.setFont("Helvetica", 10)
        c.drawCentredString(x, 90, label)
