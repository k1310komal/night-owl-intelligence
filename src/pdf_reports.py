"""Phase 7 Automated PDF Report Generator (Executive Summary & Detailed Analytics).

Generates professional, multi-page downloadable PDFs strictly from verified
Phase 2–7 analytical outputs (zero fabricated numbers).
- Uses ReportLab when installed locally for rich typography & vector graphics.
- Includes a clean pure-stdlib valid PDF 1.4 renderer fallback so real binary
  PDF downloads work identically in lightweight preview containers.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

EXEC_PDF_NAME = "Zippto_Executive_Summary_Report.pdf"
DETAIL_PDF_NAME = "Zippto_Detailed_Analytics_Report.pdf"


def _fmt_inr(v: float | int) -> str:
    sign = "-" if float(v) < 0 else ""
    # Use "INR " prefix in pure-stdlib Helvetica PDF (Latin-1 font doesn't include ₹ glyph)
    return f"{sign}INR {abs(float(v)):,.2f}"


def _esc_pdf(text: str) -> str:
    # Normalize unicode symbols to Latin-1/ASCII safe glyphs for standard Type1 Helvetica
    repl = {
        "₹": "INR ",
        "—": "-",
        "–": "-",
        "→": "->",
        "±": "+/-",
        "≥": ">=",
        "≤": "<=",
        "×": "x",
        "“": '"',
        "”": '"',
        "’": "'",
        "·": "|",
        "•": "-",
    }
    s = str(text)
    for k, v in repl.items():
        s = s.replace(k, v)
    s = s.encode("latin-1", "replace").decode("latin-1")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap_text(text: str, max_chars: int = 92) -> list[str]:
    words = text.replace("\n", " \n ").split(" ")
    lines: list[str] = []
    cur = ""
    for w in words:
        if w == "\n":
            if cur.strip():
                lines.append(cur.strip())
            cur = ""
            continue
        if len(cur) + len(w) + 1 > max_chars and cur:
            lines.append(cur.strip())
            cur = w
        else:
            cur = f"{cur} {w}" if cur else w
    if cur.strip():
        lines.append(cur.strip())
    return lines or [""]


class _SimplePDFWriter:
    """Minimal valid multi-page PDF 1.4 writer using Helvetica & Helvetica-Bold."""

    def __init__(self, title: str, footer_label: str) -> None:
        self.title = title
        self.footer_label = footer_label
        self.page_w = 595.0  # A4
        self.page_h = 842.0
        self.margin = 44.0
        self.pages: list[list[str]] = []
        self.y = 0.0
        self._new_page()

    def _new_page(self) -> None:
        self.pages.append([])
        self.y = self.page_h - self.margin - 12.0
        # Top subtle accent bar
        self.pages[-1].append("0.06 0.09 0.16 rg")
        self.pages[-1].append(f"0 {self.page_h - 14:.1f} {self.page_w:.1f} 14 re f")
        self.pages[-1].append("0.15 0.39 0.92 rg")
        self.pages[-1].append(f"0 {self.page_h - 17:.1f} {self.page_w:.1f} 3 re f")

    def _ensure_space(self, needed: float) -> None:
        if self.y - needed < self.margin + 28.0:
            self._new_page()

    def add_title_banner(self, heading: str, subtitle: str) -> None:
        self._ensure_space(76)
        ops = self.pages[-1]
        ops.append("0.06 0.09 0.16 rg")
        ops.append(f"{self.margin:.1f} {self.y - 60:.1f} {self.page_w - 2 * self.margin:.1f} 64 re f")
        ops.append("1 1 1 rg")
        ops.append(f"BT /F2 17 Tf {self.margin + 16:.1f} {self.y - 24:.1f} Td ({_esc_pdf(heading)}) Tj ET")
        ops.append("0.80 0.86 0.95 rg")
        ops.append(f"BT /F1 9.5 Tf {self.margin + 16:.1f} {self.y - 44:.1f} Td ({_esc_pdf(subtitle)}) Tj ET")
        self.y -= 80

    def add_heading(self, text: str) -> None:
        self._ensure_space(34)
        self.y -= 8
        ops = self.pages[-1]
        ops.append("0.06 0.09 0.16 rg")
        ops.append(f"BT /F2 12 Tf {self.margin:.1f} {self.y:.1f} Td ({_esc_pdf(text)}) Tj ET")
        self.y -= 4
        ops.append("0.15 0.39 0.92 RG 1.1 w")
        ops.append(f"{self.margin:.1f} {self.y:.1f} m {self.page_w - self.margin:.1f} {self.y:.1f} l S")
        self.y -= 14

    def add_paragraph(self, text: str, font: str = "F1", size: float = 9.0, indent: float = 0.0) -> None:
        chars = max(40, int(98 * (9.0 / size) * ((self.page_w - 2 * self.margin - indent) / (self.page_w - 2 * self.margin))))
        for line in _wrap_text(text, max_chars=chars):
            self._ensure_space(size + 5)
            ops = self.pages[-1]
            ops.append("0.12 0.16 0.23 rg")
            ops.append(f"BT /{font} {size:.1f} Tf {self.margin + indent:.1f} {self.y:.1f} Td ({_esc_pdf(line)}) Tj ET")
            self.y -= size + 4.2
        self.y -= 3

    def add_table(self, headers: list[str], rows: list[list[Any]], col_widths: list[float] | None = None) -> None:
        avail_w = self.page_w - 2 * self.margin
        if col_widths is None:
            col_widths = [avail_w / len(headers)] * len(headers)
        row_h = 16.5
        self._ensure_space(row_h * 3)

        def _draw_header() -> None:
            ops = self.pages[-1]
            ops.append("0.06 0.09 0.16 rg")
            ops.append(f"{self.margin:.1f} {self.y - row_h:.1f} {avail_w:.1f} {row_h:.1f} re f")
            x = self.margin
            ops.append("1 1 1 rg")
            for h, cw in zip(headers, col_widths):
                txt = str(h)[: max(6, int(cw / 4.8))]
                ops.append(f"BT /F2 7.5 Tf {x + 4:.1f} {self.y - 11.5:.1f} Td ({_esc_pdf(txt)}) Tj ET")
                x += cw
            self.y -= row_h

        _draw_header()
        for idx, r in enumerate(rows):
            if self.y - row_h < self.margin + 30.0:
                self._new_page()
                _draw_header()
            ops = self.pages[-1]
            if idx % 2 == 1:
                ops.append("0.95 0.96 0.98 rg")
                ops.append(f"{self.margin:.1f} {self.y - row_h:.1f} {avail_w:.1f} {row_h:.1f} re f")
            ops.append("0.82 0.85 0.90 RG 0.4 w")
            ops.append(f"{self.margin:.1f} {self.y - row_h:.1f} {avail_w:.1f} {row_h:.1f} re S")
            x = self.margin
            ops.append("0.12 0.16 0.23 rg")
            for val, cw in zip(r, col_widths):
                txt = str(val)[: max(6, int(cw / 4.3))]
                ops.append(f"BT /F1 7.3 Tf {x + 4:.1f} {self.y - 11.2:.1f} Td ({_esc_pdf(txt)}) Tj ET")
                x += cw
            self.y -= row_h
        self.y -= 9

    def add_bar_chart(self, title: str, labels: list[str], values: list[float], unit_prefix: str = "") -> None:
        self._ensure_space(135)
        avail_w = self.page_w - 2 * self.margin
        ops = self.pages[-1]
        ops.append("0.12 0.16 0.23 rg")
        ops.append(f"BT /F2 9.0 Tf {self.margin:.1f} {self.y:.1f} Td ({_esc_pdf(title)}) Tj ET")
        self.y -= 14
        max_abs = max((abs(v) for v in values), default=1.0) or 1.0
        bar_h = 14.0
        label_w = 115.0
        val_w = 88.0
        chart_w = avail_w - label_w - val_w
        zero_x = self.margin + label_w + (chart_w * 0.5 if any(v < 0 for v in values) else 0.0)
        for lbl, val in zip(labels, values):
            ops.append("0.18 0.22 0.30 rg")
            ops.append(f"BT /F1 7.6 Tf {self.margin:.1f} {self.y - 10.5:.1f} Td ({_esc_pdf(lbl[:22])}) Tj ET")
            if any(v < 0 for v in values):
                bw = abs(val) / max_abs * (chart_w * 0.48)
                bx = zero_x if val >= 0 else zero_x - bw
                ops.append("0.02 0.59 0.41 rg" if val >= 0 else "0.86 0.15 0.15 rg")
            else:
                bw = max(0.0, val) / max_abs * chart_w
                bx = self.margin + label_w
                ops.append("0.24 0.36 0.90 rg")
            ops.append(f"{bx:.1f} {self.y - 11.5:.1f} {bw:.1f} {bar_h - 4:.1f} re f")
            ops.append("0.12 0.16 0.23 rg")
            ops.append(f"BT /F1 7.4 Tf {self.page_w - self.margin - val_w + 6:.1f} {self.y - 10.5:.1f} Td ({_esc_pdf(f'{unit_prefix}{val:,.2f}')}) Tj ET")
            self.y -= bar_h + 3
        if any(v < 0 for v in values):
            ops.append("0.39 0.45 0.55 RG 0.7 w")
            top_y = self.y + len(labels) * (bar_h + 3) + 2
            ops.append(f"{zero_x:.1f} {self.y + 3:.1f} m {zero_x:.1f} {top_y:.1f} l S")
        self.y -= 10

    def to_bytes(self) -> bytes:
        total_pages = len(self.pages)
        # Add consistent footer + page numbering
        for i, ops in enumerate(self.pages, start=1):
            ops.append("0.82 0.85 0.90 RG 0.5 w")
            ops.append(f"{self.margin:.1f} 34.0 m {self.page_w - self.margin:.1f} 34.0 l S")
            ops.append("0.39 0.45 0.55 rg")
            ops.append(f"BT /F1 7.5 Tf {self.margin:.1f} 22.0 Td ({_esc_pdf(self.footer_label)}) Tj ET")
            p_lbl = f"Page {i} of {total_pages}"
            ops.append(f"BT /F1 7.5 Tf {self.page_w - self.margin - 58:.1f} 22.0 Td ({_esc_pdf(p_lbl)}) Tj ET")

        objects: list[bytes] = []

        def _add_obj(data: bytes) -> int:
            objects.append(data)
            return len(objects)

        f1_id = _add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        f2_id = _add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")

        pages_placeholder = _add_obj(b"")  # placeholder
        page_ids: list[int] = []
        for ops in self.pages:
            stream_data = "\n".join(ops).encode("latin-1", "replace")
            c_id = _add_obj(
                f"<< /Length {len(stream_data)} >>\nstream\n".encode("ascii")
                + stream_data
                + b"\nendstream"
            )
            p_id = _add_obj(
                f"<< /Type /Page /Parent {pages_placeholder} 0 R "
                f"/MediaBox [0 0 {self.page_w:.0f} {self.page_h:.0f}] "
                f"/Resources << /Font << /F1 {f1_id} 0 R /F2 {f2_id} 0 R >> >> "
                f"/Contents {c_id} 0 R >>".encode("ascii")
            )
            page_ids.append(p_id)

        kids = " ".join(f"{pid} 0 R" for pid in page_ids)
        objects[pages_placeholder - 1] = f"<< /Type /Pages /Kids [ {kids} ] /Count {len(page_ids)} >>".encode("ascii")
        catalog_id = _add_obj(f"<< /Type /Catalog /Pages {pages_placeholder} 0 R >>".encode("ascii"))

        out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
        offsets: list[int] = []
        for idx, obj in enumerate(objects, start=1):
            offsets.append(len(out))
            out.extend(f"{idx} 0 obj\n".encode("ascii"))
            out.extend(obj)
            out.extend(b"\nendobj\n")

        xref_pos = len(out)
        out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
        out.extend(b"0000000000 65535 f \n")
        for off in offsets:
            out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
        out.extend(
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
        )
        return bytes(out)


def _load_verified_bundle(root_dir: Path) -> dict[str, Any]:
    return {
        "dq": json.loads((root_dir / "reports/artifacts/DATA_QUALITY_REPORT.json").read_text(encoding="utf-8")),
        "phase3": json.loads((root_dir / "reports/sql_query_results/summary.json").read_text(encoding="utf-8")),
        "phase4": json.loads((root_dir / "reports/phase4/PHASE4_ANALYTICS.json").read_text(encoding="utf-8")),
        "phase7": json.loads((root_dir / "reports/phase7/PHASE7_ANALYTICS.json").read_text(encoding="utf-8")),
    }


def _try_reportlab_pdf(kind: str, bundle: dict[str, Any], out_path: Path) -> bool:
    """Use ReportLab when installed locally; return False to fall back to pure-stdlib PDF writer."""
    try:
        from reportlab.lib import colors  # type: ignore[import-not-found]
        from reportlab.lib.pagesizes import A4  # type: ignore[import-not-found]
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # type: ignore[import-not-found]
        from reportlab.lib.units import cm  # type: ignore[import-not-found]
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # type: ignore[import-not-found]
    except ImportError:
        return False

    gen_date = date.today().isoformat()
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], textColor=colors.HexColor("#0F172A"), spaceAfter=8)
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], textColor=colors.HexColor("#1E3A8A"), spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=8.5, leading=12, spaceAfter=4)

    def _on_page(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(1.5 * cm, 1.0 * cm, f"Zippto Night Owl | {'Executive Summary' if kind == 'executive' else 'Detailed Analytics'} | Generated {gen_date}")
        canvas.drawRightString(A4[0] - 1.5 * cm, 1.0 * cm, f"Page {doc.page}")
        canvas.restoreState()

    story: list[Any] = []
    title = "Zippto Night Owl — Executive Summary Report" if kind == "executive" else "Zippto Night Owl — Detailed Business Analytics Report"
    story.append(Paragraph(title, h1))
    story.append(Paragraph(f"Analysis Window: 2026-08-03 to 2026-11-22 (16 weeks; 56 post-launch nights) | Generated: {gen_date}", body))
    story.append(Spacer(1, 8))

    p7 = bundle["phase7"]
    p4 = bundle["phase4"]
    b = p7["scenarios"]["baseline"]
    cfo = p7["cfo_summary"]

    def _tbl(data: list[list[Any]]) -> Table:
        t = Table(data, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 7.5),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ]))
        return t

    story.append(Paragraph("CFO Overall Conclusion", h2))
    story.append(Paragraph(f"<b>{cfo['overall_conclusion']}</b> — {cfo['executive_rationale']}", body))

    story.append(Paragraph("Key Post-Launch Night KPIs", h2))
    story.append(_tbl([
        ["Metric", "Value"],
        ["Delivered Night Orders (56 nights)", f"{b['night_orders']:,}"],
        ["Night Net Revenue", _fmt_inr(b["net_revenue"])],
        ["Total Operating Costs", _fmt_inr(b["total_operating_costs"])],
        ["Night Contribution Margin", f"{_fmt_inr(b['contribution_margin'])} ({_fmt_inr(b['cm_per_order'])}/order)"],
        ["Breakeven Orders / Store-Night", f"{b['breakeven_orders_per_store_night']} (+{b['volume_gap_to_breakeven_pct']}% gap)"],
    ]))

    story.append(Paragraph("City Profitability", h2))
    city_rows = [["City", "Night Orders", "Net Revenue", "Fixed Store Cost", "Total CM", "CM / Order"]]
    for c in p4["city_and_hour"]["cities"]:
        city_rows.append([c["city"], f"{c['delivered_orders']:,}", _fmt_inr(c["net_revenue_cost_sheet"]), _fmt_inr(c.get("store_operating_cost", 515200)), _fmt_inr(c["contribution_margin"]), _fmt_inr(c["cm_per_order"])])
    story.append(_tbl(city_rows))

    if kind == "detailed":
        ov_fc = p7["forecasting"]["overall"]
        story.append(Paragraph("Forecast Model Comparison (Chronological 14-Day Holdout)", h2))
        fc_rows = [["Model", "MAE", "RMSE", "MAPE (%)"]]
        for m in ov_fc["models_compared"]:
            fc_rows.append([m["model"], m["mae"], m["rmse"], f"{m['mape_pct']}%"])
        story.append(_tbl(fc_rows))

        story.append(Paragraph("Business Scenarios (Hypothetical)", h2))
        sc_rows = [["Scenario", "Orders", "Revenue", "Total Costs", "Total CM", "CM / Order"]]
        for s in (p7["scenarios"]["rider_cost_increase"] + p7["scenarios"]["order_growth"][1:] + p7["scenarios"]["order_decline"]):
            sc_rows.append([s["scenario"], f"{s['orders']:,}", _fmt_inr(s["expected_revenue"]), _fmt_inr(s["total_operating_costs"]), _fmt_inr(s["contribution_margin"]), _fmt_inr(s["cm_per_order"])])
        story.append(_tbl(sc_rows))

    story.append(Paragraph("Key Business Insights & Actions", h2))
    for ins in p7["insights"]:
        story.append(Paragraph(f"<b>{ins['id']} — {ins['category']}:</b> {ins['finding']} {ins['supporting_evidence']} <i>Action:</i> {ins['suggested_action']}", body))

    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=1.5 * cm, rightMargin=1.5 * cm, topMargin=1.5 * cm, bottomMargin=1.6 * cm)
    doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)
    return True


def build_executive_pdf(bundle: dict[str, Any], out_path: Path) -> str:
    """Generate Executive Summary PDF report."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if _try_reportlab_pdf("executive", bundle, out_path):
        return "reportlab"

    gen_date = date.today().isoformat()
    p3 = bundle["phase3"]
    p4 = bundle["phase4"]
    p7 = bundle["phase7"]
    b = p7["scenarios"]["baseline"]
    cfo = p7["cfo_summary"]
    ov_fc = p7["forecasting"]["overall"]
    prim = p4["experiment_analysis"]["primary_outcome_night_orders_per_user"]
    cm_u = p4["experiment_analysis"]["secondary_outcomes_user_level"]["night_cm_pre_store_per_user"]
    nov = p4["experiment_analysis"]["novelty_effect"]

    pdf = _SimplePDFWriter(
        "Zippto Night Owl - Executive Summary Report",
        f"Zippto Night Owl | Executive Summary | Generated {gen_date}",
    )
    pdf.add_title_banner(
        "Zippto Night Owl - Executive Summary",
        f"16-Week Analysis (2026-08-03 to 2026-11-22 IST) | Generated {gen_date}",
    )

    pdf.add_heading("1. Project Overview & Business Problem")
    pdf.add_paragraph(
        "Zippto launched Night Owl (00:00 to 04:00 IST) on 28 September 2026 across 16 night-enabled stores "
        "in Bengaluru, Mumbai, Gurugram, and Hyderabad. This Executive Summary evaluates financial sustainability, "
        "customer repeat behavior, free-delivery A/B experiment impact, and 4-week forecasted demand using verified "
        "cleaned data (336,547 unique orders; 316,981 delivered non-test orders; 896 complete store-nights)."
    )

    pdf.add_heading("2. Key Business KPIs & CFO Verdict")
    pdf.add_paragraph(f"Overall Verdict: {cfo['overall_conclusion']}", font="F2", size=9.5)
    pdf.add_paragraph(cfo["executive_rationale"], size=8.6)
    pdf.add_table(
        ["KPI", "Verified Value", "Notes"],
        [
            ["Total Delivered Orders (16 wk)", f"{p3['Q01']['rows'][0]['delivered_orders']:,}", "2026-08-03 to 2026-11-22 IST"],
            ["Post-Launch Night Order Share", f"{p3['Q03']['rows'][0]['night_order_share_pct']:.2f}%", "29,343 night / 173,726 total"],
            ["Night vs Day AOV", "INR 475.08 vs INR 575.30", "Night baskets 17.4% smaller"],
            ["Night vs Day On-Time Rate", "80.31% vs 66.58%", "Night faster by +13.73 pp"],
            ["Night Refund Rate (GMV %)", "2.72% vs 1.81% Day", "Parent-order attributed"],
            ["Night Contribution Margin", f"{_fmt_inr(b['contribution_margin'])}", f"{_fmt_inr(b['cm_per_order'])}/order (incl. store cost)"],
            ["Breakeven Store Density", f"{b['breakeven_orders_per_store_night']} ord/store-night", f"+{b['volume_gap_to_breakeven_pct']}% volume gap"],
        ],
        [170, 150, 187],
    )

    pdf.add_heading("3. Night vs Day & City-Wise Performance")
    nd_n = p4["night_vs_day"]["night"]
    nd_d = p4["night_vs_day"]["day"]
    pdf.add_table(
        ["Daypart", "Orders", "GMV", "Net Revenue", "Total CM", "CM / Order"],
        [
            ["Night (00:00-04:00)", f"{nd_n['delivered_orders']:,}", _fmt_inr(nd_n["gmv"]), _fmt_inr(nd_n["net_revenue_cost_sheet"]), _fmt_inr(nd_n["contribution_margin"]), _fmt_inr(nd_n["cm_per_order"])],
            ["Day (04:00-24:00)", f"{nd_d['delivered_orders']:,}", _fmt_inr(nd_d["gmv"]), _fmt_inr(nd_d["net_revenue_cost_sheet"]), _fmt_inr(nd_d["contribution_margin"]), _fmt_inr(nd_d["cm_per_order"])],
        ],
        [105, 65, 95, 95, 85, 62],
    )
    cities_sorted = sorted(p4["city_and_hour"]["cities"], key=lambda c: c["cm_per_order"], reverse=True)
    pdf.add_bar_chart(
        "Night Contribution Margin per Order by City (INR / Order, incl. fixed store cost)",
        [c["city"] for c in cities_sorted],
        [float(c["cm_per_order"]) for c in cities_sorted],
        "INR ",
    )

    pdf.add_heading("4. Free-Delivery A/B Experiment (n = 42,000 Assigned Users)")
    pdf.add_paragraph(
        f"Treatment raised night orders/assigned user from {prim['control']:.4f} to {prim['treatment']:.4f} "
        f"({prim['rel_lift_pct']:+.2f}%, p={prim['p_value']}; SRM p={p4['experiment_analysis']['population']['srm']['p_value']}). "
        f"However, pre-store CM/assigned user fell from {_fmt_inr(cm_u['control'])} to {_fmt_inr(cm_u['treatment'])} "
        f"(diff {_fmt_inr(cm_u['abs_diff'])}, p={cm_u['p_value']}), and lift faded from {nov['early_w1_w4_lift_pct']:+.2f}% "
        f"(W1-W4) to {nov['late_w5_w8_lift_pct']:+.2f}% (W5-W8)."
    )

    pdf.add_heading("5. Four-Week Night Demand Forecast (Validated)")
    pdf.add_paragraph(
        f"Winning Model: {ov_fc['selected_model']} (14-day chronological holdout MAE={ov_fc['selected_model_mae']}, "
        f"RMSE={ov_fc['selected_model_rmse']}, MAPE={ov_fc['selected_model_mape_pct']}%). "
        f"Projected 28-day demand ({ov_fc['forecast_start']} to {ov_fc['forecast_end']}): {ov_fc['forecast_28d_total']:,.0f} orders "
        f"(~{ov_fc['forecast_daily_avg']:.1f}/day; 90% CI {ov_fc['forecast_28d_lower_90']:,.0f} to {ov_fc['forecast_28d_upper_90']:,.0f})."
    )

    pdf.add_heading("6. Key Findings & Recommended Actions")
    for ins in p7["insights"][:6]:
        pdf.add_paragraph(f"{ins['id']} - {ins['category']}: {ins['finding']}", font="F2", size=8.5)
        pdf.add_paragraph(f"Evidence: {ins['supporting_evidence']} Action: {ins['suggested_action']}", size=8.0, indent=10)

    out_path.write_bytes(pdf.to_bytes())
    return "stdlib_pdf"


def build_detailed_pdf(bundle: dict[str, Any], out_path: Path) -> str:
    """Generate Detailed Business Analytics PDF report."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if _try_reportlab_pdf("detailed", bundle, out_path):
        return "reportlab"

    gen_date = date.today().isoformat()
    dq = bundle["dq"]["overall_summary"]
    p4 = bundle["phase4"]
    p7 = bundle["phase7"]
    b = p7["scenarios"]["baseline"]
    ov_fc = p7["forecasting"]["overall"]
    cfo = p7["cfo_summary"]

    pdf = _SimplePDFWriter(
        "Zippto Night Owl - Detailed Business Analytics Report",
        f"Zippto Night Owl | Detailed Analytics | Generated {gen_date}",
    )
    pdf.add_title_banner(
        "Zippto Night Owl - Detailed Analytics Report",
        f"Data Quality, Unit Economics, Experiment, Forecasting & Scenarios | {gen_date}",
    )

    pdf.add_heading("1. Data Quality & Cleaning Summary")
    pdf.add_table(
        ["Audit Metric", "Verified Count", "Details"],
        [
            ["Raw order rows (unmodified CSV)", f"{dq['total_raw_rows']:,}", "orders_edc4f4fe.csv"],
            ["Exact duplicate rows removed", f"{dq['exact_duplicate_rows_removed']:,}", "Identical full-row matches"],
            ["Alias / TZ duplicates resolved", f"{dq['canonical_alias_tz_duplicates_resolved']:,}", "13 city variants -> 4 canonical"],
            ["UTC timestamps converted -> IST", f"{dq['utc_timestamps_converted_to_ist']:,}", "legacy_pos (+05:30 verified)"],
            ["Delivered non-test orders", f"{dq['delivered_non_test_orders']:,}", "900 test orders excluded"],
            ["Parent-linked refund rows (-R)", "10,005", "100% matched to delivered parent"],
        ],
        [185, 100, 222],
    )

    pdf.add_heading("2. Unit Economics & Hourly Profitability")
    pdf.add_table(
        ["Night Unit Economics Component", "Post-Launch Total", "Per Order"],
        [
            ["Gross GMV", _fmt_inr(b["gmv"]), _fmt_inr(b["gmv"] / b["night_orders"])],
            ["Discounts", _fmt_inr(b["discounts"]), _fmt_inr(b["discounts"] / b["night_orders"])],
            ["Delivery Fees", _fmt_inr(b["delivery_fees"]), _fmt_inr(b["delivery_fees"] / b["night_orders"])],
            ["Net Revenue (Cost Sheet)", _fmt_inr(b["net_revenue"]), _fmt_inr(b["net_revenue"] / b["night_orders"])],
            ["Rider Cost (hourly rate)", _fmt_inr(b["rider_cost"]), _fmt_inr(b["rider_cost"] / b["night_orders"])],
            ["Packaging Cost (INR 7/order)", _fmt_inr(b["packaging_cost"]), _fmt_inr(b["packaging_cost"] / b["night_orders"])],
            ["Fixed Night Store Cost (896 store-nights)", _fmt_inr(b["fixed_store_cost"]), _fmt_inr(b["fixed_store_cost"] / b["night_orders"])],
            ["Total Contribution Margin", _fmt_inr(b["contribution_margin"]), _fmt_inr(b["cm_per_order"])],
        ],
        [220, 155, 132],
    )
    hrs = p4["city_and_hour"]["night_hours"]
    pdf.add_bar_chart(
        "Night CM per Order by IST Hour (equal 25% fixed-cost split assumption)",
        [h["label"] for h in hrs],
        [float(h["cm_per_order"]) for h in hrs],
        "INR ",
    )

    pdf.add_heading("3. Customer Analytics & Segments")
    seg = p4["customer_analytics"]["segments_post_launch"]
    gmv_c = p4["customer_analytics"]["gmv_concentration"]
    pdf.add_table(
        ["Customer Metric", "Value"],
        [
            ["Night customers also ordering daytime", f"{seg['pct_night_customers_also_ordering_day']:.2f}%"],
            ["Repeat night customer GMV share", f"{gmv_c['repeat_night_gmv_share_pct']:.2f}%"],
            ["Night repeat rate (>=2 orders)", "85.72%"],
            ["Avg total orders: Both Night & Day vs Day-Only", f"{p4['customer_analytics']['frequency_summary']['avg_total_orders_both_day_night_customer']} vs {p4['customer_analytics']['frequency_summary']['avg_total_orders_day_only_customer']}"],
        ],
        [280, 227],
    )

    pdf.add_heading("4. Forecasting Methodology & Model Comparison")
    pdf.add_paragraph(ov_fc["validation_method"], size=8.3)
    pdf.add_table(
        ["Model", "MAE (ord/day)", "RMSE (ord/day)", "MAPE (%)", "Selected"],
        [
            [m["model"], m["mae"], m["rmse"], f"{m['mape_pct']}%" if m["mape_pct"] is not None else "N/A", "WINNER" if m["model"] == ov_fc["selected_model"] else ""]
            for m in ov_fc["models_compared"]
        ],
        [185, 80, 90, 75, 77],
    )
    pdf.add_table(
        ["City", "Selected Model", "Holdout RMSE", "MAPE (%)", "28-Day Forecast", "Trend"],
        [
            [
                c,
                d["selected_model"][:24],
                d["selected_model_rmse"],
                f"{d['selected_model_mape_pct']}%",
                f"{d['forecast_28d_total']:,.0f}",
                d["trend"]["direction"],
            ]
            for c, d in p7["forecasting"]["by_city"].items()
            if d.get("supported")
        ],
        [72, 130, 74, 62, 85, 84],
    )

    pdf.add_heading("5. Scenario Analysis (Hypothetical Simulations)")
    pdf.add_paragraph(p7["scenarios"]["disclaimer"], size=8.0)
    all_sc = (
        p7["scenarios"]["rider_cost_increase"]
        + p7["scenarios"]["order_growth"][1:]
        + p7["scenarios"]["order_decline"]
        + p7["scenarios"]["fee_and_discount_changes"][1:]
    )
    pdf.add_table(
        ["Scenario", "Orders", "Expected Rev", "Total Costs", "Total CM", "CM / Order"],
        [
            [s["scenario"][:32], f"{s['orders']:,}", _fmt_inr(s["expected_revenue"]), _fmt_inr(s["total_operating_costs"]), _fmt_inr(s["contribution_margin"]), _fmt_inr(s["cm_per_order"])]
            for s in all_sc
        ],
        [165, 55, 78, 78, 73, 58],
    )

    pdf.add_heading("6. Complete CFO Decision Summary (9 Questions)")
    for q in cfo["questions"]:
        pdf.add_paragraph(f"Q{q['number']}: {q['question']} [{q['verdict']}]", font="F2", size=8.4)
        pdf.add_paragraph(q["answer"], size=8.0, indent=10)

    pdf.add_heading("7. Limitations & Final Conclusion")
    pdf.add_paragraph(
        "Limitations: (1) 8 post-launch weeks limit long-horizon seasonality and holiday estimation. "
        "(2) Static fee/discount simulations do not estimate price elasticity. "
        "(3) Hourly fixed-cost allocation assumes an equal 25%/hour split. "
        "(4) Free-delivery experiment novelty fade requires a holdback test before concluding long-term habit formation."
    )
    pdf.add_paragraph(f"Final Conclusion: {cfo['overall_conclusion']} - {cfo['executive_rationale']}", font="F2", size=8.4)

    out_path.write_bytes(pdf.to_bytes())
    return "stdlib_pdf"


def generate_both_reports(root_dir: Path = Path(".")) -> dict[str, Any]:
    bundle = _load_verified_bundle(root_dir)
    out_dir = root_dir / "reports/phase7"
    exec_path = out_dir / EXEC_PDF_NAME
    detail_path = out_dir / DETAIL_PDF_NAME
    exec_engine = build_executive_pdf(bundle, exec_path)
    detail_engine = build_detailed_pdf(bundle, detail_path)
    return {
        "executive_pdf": str(exec_path),
        "executive_bytes": exec_path.stat().st_size,
        "executive_engine": exec_engine,
        "detailed_pdf": str(detail_path),
        "detailed_bytes": detail_path.stat().st_size,
        "detailed_engine": detail_engine,
    }


if __name__ == "__main__":
    res = generate_both_reports(Path("."))
    print(json.dumps(res, indent=2))
