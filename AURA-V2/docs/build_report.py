"""Build the AURA-V / AURA-V2 project report PDF.

Every number in the results chapters is read from the saved evaluation files, so the report always matches the data.
Run:  .venv\Scripts\python.exe docs\build_report.py      ->  ..\AURA-V_Project_Report.pdf
"""
import csv
import json
from datetime import date
from pathlib import Path

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, CondPageBreak, Frame, Image, KeepTogether, PageBreak, PageTemplate,
                                Paragraph, Preformatted, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

V2 = Path(__file__).resolve().parents[1]
V1 = V2.parent / "AURA-V"
IMG = V2 / "docs" / "img"
OUT = V2.parent / "AURA-V_Project_Report.pdf"

# ---------------------------------------------------------------- fonts & styles
FONTS = Path("C:/Windows/Fonts")
pdfmetrics.registerFont(TTFont("Arial", str(FONTS / "arial.ttf")))
pdfmetrics.registerFont(TTFont("Arial-Bold", str(FONTS / "arialbd.ttf")))
pdfmetrics.registerFont(TTFont("Arial-Italic", str(FONTS / "ariali.ttf")))
pdfmetrics.registerFont(TTFont("Consolas", str(FONTS / "consola.ttf")))
pdfmetrics.registerFont(TTFont("Consolas-Bold", str(FONTS / "consolab.ttf")))
pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial-Italic", boldItalic="Arial-Bold")
pdfmetrics.registerFontFamily("Consolas", normal="Consolas", bold="Consolas-Bold", italic="Consolas", boldItalic="Consolas-Bold")

NAVY = colors.HexColor("#1F3A5F")
TEAL = colors.HexColor("#2A7F8F")
GREY = colors.HexColor("#5A6270")
LIGHT = colors.HexColor("#F2F5F8")
RULE = colors.HexColor("#C9D2DC")
CV_C = colors.HexColor("#FDE2E2")
AG_C = colors.HexColor("#DDF3E4")
PR_C = colors.HexColor("#E1E8FA")
LLM_C = colors.HexColor("#FFF1CC")

ST = {
    "title": ParagraphStyle("title", fontName="Arial-Bold", fontSize=30, leading=36, textColor=NAVY, alignment=TA_CENTER),
    "subtitle": ParagraphStyle("subtitle", fontName="Arial", fontSize=14, leading=20, textColor=GREY, alignment=TA_CENTER),
    "h1": ParagraphStyle("h1", fontName="Arial-Bold", fontSize=18, leading=23, textColor=NAVY, spaceBefore=6, spaceAfter=10),
    "h2": ParagraphStyle("h2", fontName="Arial-Bold", fontSize=13.5, leading=18, textColor=NAVY, spaceBefore=12, spaceAfter=6),
    "h3": ParagraphStyle("h3", fontName="Arial-Bold", fontSize=11, leading=15, textColor=TEAL, spaceBefore=8, spaceAfter=4),
    "body": ParagraphStyle("body", fontName="Arial", fontSize=10, leading=14.5, spaceAfter=6),
    "bullet": ParagraphStyle("bullet", fontName="Arial", fontSize=10, leading=14, leftIndent=14, bulletIndent=4, spaceAfter=2),
    "cell": ParagraphStyle("cell", fontName="Arial", fontSize=8.6, leading=11),
    "cellb": ParagraphStyle("cellb", fontName="Arial-Bold", fontSize=8.6, leading=11, textColor=colors.white),
    "caption": ParagraphStyle("caption", fontName="Arial-Italic", fontSize=8.6, leading=11, textColor=GREY,
                              alignment=TA_CENTER, spaceAfter=10),
    "code": ParagraphStyle("code", fontName="Consolas", fontSize=8.2, leading=10.6),
    "callout": ParagraphStyle("callout", fontName="Arial", fontSize=9.6, leading=13.5),
    "toc0": ParagraphStyle("toc0", fontName="Arial-Bold", fontSize=10.5, leading=16, leftIndent=0),
    "toc1": ParagraphStyle("toc1", fontName="Arial", fontSize=9.5, leading=13, leftIndent=16),
}


# ---------------------------------------------------------------- document with TOC + bookmarks
class ReportDoc(BaseDocTemplate):
    def __init__(self, path):
        super().__init__(str(path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2.1 * cm,
                         bottomMargin=2 * cm, title="AURA-V and AURA-V2 - Project Report",
                         author="Harsha", subject="Multi-agent visual incident reasoning and response")
        frame = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")
        self.addPageTemplates([PageTemplate("cover", [frame], onPage=lambda c, d: None),
                               PageTemplate("body", [frame], onPage=self._decorate)])
        self._heading_no = 0

    def beforeDocument(self):
        self._heading_no = 0  # multiBuild lays out several passes; keys must be identical in every pass

    def _decorate(self, canv, doc):
        canv.saveState()
        canv.setFont("Arial", 8)
        canv.setFillColor(GREY)
        canv.drawString(self.leftMargin, A4[1] - 1.3 * cm, "AURA-V / AURA-V2 - Project Report")
        canv.drawRightString(A4[0] - self.rightMargin, A4[1] - 1.3 * cm, "CS3235 Working with LLMs  |  Computer Vision")
        canv.setStrokeColor(RULE)
        canv.line(self.leftMargin, A4[1] - 1.45 * cm, A4[0] - self.rightMargin, A4[1] - 1.45 * cm)
        canv.drawCentredString(A4[0] / 2, 1.1 * cm, f"Page {doc.page}")
        canv.restoreState()

    def afterFlowable(self, flowable):
        level = getattr(flowable, "toc_level", None)
        if level is not None:
            text = flowable.getPlainText()
            key = f"h{self._heading_no}"
            self._heading_no += 1
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=level, closed=level > 0)
            self.notify("TOCEntry", (level, text, self.page, key))


story = []
SEC = [0, 0]


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def H1(text):
    SEC[0] += 1
    SEC[1] = 0
    story.append(CondPageBreak(6 * cm))
    p = Paragraph(f"{SEC[0]}. {text}", ST["h1"])
    p.toc_level = 0
    story.append(p)


def H2(text):
    SEC[1] += 1
    p = Paragraph(f"{SEC[0]}.{SEC[1]} {text}", ST["h2"])
    p.toc_level = 1
    story.append(CondPageBreak(3 * cm))
    story.append(p)


def H3(text):
    story.append(Paragraph(text, ST["h3"]))


def P(text):
    story.append(Paragraph(text, ST["body"]))


def B(items):
    for it in items:
        story.append(Paragraph(it, ST["bullet"], bulletText="•"))
    story.append(Spacer(1, 4))


def CODE(text):
    t = Table([[Preformatted(text.strip("\n"), ST["code"])]], colWidths=[17 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("BOX", (0, 0), (-1, -1), 0.5, RULE),
                           ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 6),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.append(t)
    story.append(Spacer(1, 8))


def CALLOUT(title, text, color=TEAL):
    t = Table([[Paragraph(f"<b>{title}</b><br/>{text}", ST["callout"])]], colWidths=[17 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#EEF6F7")),
                           ("LINEBEFORE", (0, 0), (0, -1), 3, color), ("LEFTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    story.append(t)
    story.append(Spacer(1, 8))


def TABLE(rows, widths, header=True, zebra=True, font_size=None):
    style = ST["cell"] if font_size is None else ParagraphStyle("c2", parent=ST["cell"], fontSize=font_size,
                                                                 leading=font_size + 2.5)
    data = []
    for i, r in enumerate(rows):
        cells = []
        for c in r:
            if isinstance(c, (Paragraph, Image, Drawing)):
                cells.append(c)
            else:
                cells.append(Paragraph(str(c), ST["cellb"] if header and i == 0 else style))
        data.append(cells)
    t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1 if header else 0)
    cmds = [("GRID", (0, 0), (-1, -1), 0.4, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if header:
        cmds.append(("BACKGROUND", (0, 0), (-1, 0), NAVY))
    if zebra:
        for i in range(1 if header else 0, len(data)):
            if i % 2 == 0:
                cmds.append(("BACKGROUND", (0, i), (-1, i), LIGHT))
    t.setStyle(TableStyle(cmds))
    story.append(t)
    story.append(Spacer(1, 8))


def IMAGE(path, width_cm, caption):
    if not Path(path).exists():
        return
    iw, ih = ImageReader(str(path)).getSize()
    w = width_cm * cm
    story.append(KeepTogether([Image(str(path), width=w, height=w * ih / iw), Spacer(1, 3),
                               Paragraph(caption, ST["caption"])]))


# ---------------------------------------------------------------- vector diagrams
def _box(d, x, y, w, h, lines, fill, bold_first=True, size=7.6):
    d.add(Rect(x, y, w, h, rx=5, ry=5, fillColor=fill, strokeColor=GREY, strokeWidth=0.7))
    n = len(lines)
    for i, ln in enumerate(lines):
        yy = y + h / 2 + (n / 2 - i - 0.75) * (size + 2.2)
        d.add(String(x + w / 2, yy, ln, fontName="Arial-Bold" if (i == 0 and bold_first) else "Arial",
                     fontSize=size, textAnchor="middle", fillColor=colors.black))


def _arrow(d, x1, y1, x2, y2, color=GREY, dash=None, label=None, width=1):
    d.add(Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=width, strokeDashArray=dash))
    import math
    a = math.atan2(y2 - y1, x2 - x1)
    s = 5
    d.add(Polygon([x2, y2, x2 - s * math.cos(a - 0.4), y2 - s * math.sin(a - 0.4),
                   x2 - s * math.cos(a + 0.4), y2 - s * math.sin(a + 0.4)], fillColor=color, strokeColor=color))
    if label:
        d.add(String((x1 + x2) / 2 + 3, (y1 + y2) / 2 + 3, label, fontName="Arial-Bold", fontSize=6.8, fillColor=color))


def architecture_diagram():
    d = Drawing(17 * cm, 11.2 * cm)
    W = 17 * cm
    # row 1: CV
    _box(d, 4, 250, 78, 50, ["Camera / clip", "webcam, mp4, webm"], CV_C)
    _box(d, 100, 244, 120, 62, ["CV pipeline", "YOLO11s fine-tuned (6 classes)", "ByteTrack tracking",
                                "YOLO11-pose fall check", "OpenVINO on CPU"], CV_C)
    _box(d, 238, 244, 112, 62, ["Incident Manager", "persistence rules", "fire+smoke / pose fusion",
                                "evidence frames", "open > ready > closed"], CV_C)
    _box(d, 368, 250, 108, 50, ["SQLite store", "events, incidents, messages,", "alerts, tool calls, usage"], PR_C)
    _arrow(d, 82, 275, 100, 275)
    _arrow(d, 220, 275, 238, 275)
    _arrow(d, 350, 275, 368, 275)
    # row 2: orchestration
    _box(d, 120, 160, 140, 56, ["Orchestrator", "dynamic | fixed | single", "A2A-style message bus",
                                "guardrail + failure recovery"], AG_C)
    _arrow(d, 294, 244, 210, 216, label="incident ready")
    _box(d, 4, 160, 100, 56, ["Team Former", "picks specialists", "+ one question each"], AG_C)
    _arrow(d, 120, 188, 104, 188)
    _box(d, 276, 160, 96, 56, ["Reality check", "deterministic fact +", "rule checker (V2)"], colors.HexColor("#EDE3FA"))
    _arrow(d, 260, 188, 276, 188)
    _box(d, 386, 160, 90, 56, ["Response -> Alert", "Report agent", "report + citations"], AG_C)
    _arrow(d, 372, 188, 386, 188)
    # row 3: specialists, verifier, mcp, llm
    _box(d, 4, 70, 128, 56, ["Specialist agents", "Analysis  Evidence  Risk", "(Langflow flows or direct)"], AG_C)
    _box(d, 146, 70, 108, 56, ["Verification agent", "separate A2A service", "JSON-RPC + Agent Card"], AG_C)
    _box(d, 268, 70, 108, 56, ["MCP tool server", "10 tools: frames, tracks,", "persistence, VLM, policy..."], PR_C)
    _box(d, 390, 70, 86, 56, ["NVIDIA NIM", "Nemotron 3.5", "LLM + VL", "backups: gpt-oss,", "Gemini"], LLM_C, size=6.6)
    _arrow(d, 150, 160, 80, 126)
    _arrow(d, 200, 160, 200, 126, color=colors.HexColor("#C0392B"), dash=[3, 2], label="A2A", width=1.4)
    # specialists -> MCP routed below the row so it does not cross the Verification box
    d.add(Line(68, 70, 68, 57, strokeColor=TEAL, strokeWidth=1))
    d.add(Line(68, 57, 300, 57, strokeColor=TEAL, strokeWidth=1))
    _arrow(d, 300, 57, 300, 70, color=TEAL)
    d.add(String(170, 59.5, "MCP", fontName="Arial-Bold", fontSize=6.8, fillColor=TEAL))
    _arrow(d, 254, 98, 268, 98, color=TEAL)
    _arrow(d, 376, 98, 390, 98, dash=[1, 2])
    # SQLite -> MCP through the gap between the Reality-check and Response boxes
    d.add(Line(379, 250, 379, 136, strokeColor=GREY, strokeWidth=1, strokeDashArray=[2, 2]))
    _arrow(d, 379, 136, 371, 126, dash=[2, 2])
    # row 4: dashboard
    _box(d, 4, 4, 472, 40, ["Streamlit dashboard", "Overview  |  Live (video, incidents, live agent chat, captions)  |  "
                            "Agent Room (team graph + A2A chat)  |  Report  |  Evaluation"], colors.HexColor("#F4F4F4"),
         size=7.2)
    return d


def lifecycle_diagram():
    d = Drawing(17 * cm, 3.4 * cm)
    states = [("no incident", "#EEEEEE"), ("open", "#FDE2E2"), ("ready", "#FFF1CC"), ("investigating", "#DDF3E4"),
              ("investigated", "#E1E8FA")]
    x = 4
    for i, (s, c) in enumerate(states):
        _box(d, x, 40, 82, 34, [s], colors.HexColor(c))
        if i:
            _arrow(d, x - 14, 57, x, 57)
        x += 96
    labels = ["class present in", "evidence >= 3 frames", "orchestrator", "report + alert"]
    sub = ["4 of last 10 frames", "or 20 frames open", "starts the team", "stored"]
    x = 86
    for a, b in zip(labels, sub):
        d.add(String(x + 5, 26, a, fontName="Arial", fontSize=6.6, textAnchor="middle", fillColor=GREY))
        d.add(String(x + 5, 17, b, fontName="Arial", fontSize=6.6, textAnchor="middle", fillColor=GREY))
        x += 96
    d.add(String(150, 84, "closed: family absent for 40 processed frames (any time after 'open')", fontName="Arial-Italic",
                 fontSize=7, fillColor=GREY))
    return d


def orchestration_diagram():
    d = Drawing(17 * cm, 6.2 * cm)
    steps = [("1. Incident card", "via MCP get_incident", "#E1E8FA"), ("2. Team Former", "chooses team (dynamic)", "#DDF3E4"),
             ("3. Round 1 (parallel)", "specialists + A2A verify", "#DDF3E4"), ("4. Asks", "recruit + answer + revise", "#DDF3E4"),
             ("5. Response", "decision + guardrail", "#DDF3E4"), ("6. Reality check", "facts + rules (V2)", "#EDE3FA"),
             ("7. Alert", "MCP create_alert", "#FFF1CC"), ("8. Report", "+ reality-check section", "#E1E8FA")]
    for i, (a, b, c) in enumerate(steps):
        row, col = divmod(i, 4)
        x, y = 4 + col * 120, 110 - row * 70
        _box(d, x, y, 104, 46, [a, b], colors.HexColor(c))
        if col:
            _arrow(d, x - 16, y + 23, x, y + 23)
    _arrow(d, 4 + 3 * 120 + 52, 110, 56, 86)
    return d


def bar_chart(rows, title):
    """Grouped horizontal bars: accuracy / real caught / false rejected per mode."""
    d = Drawing(17 * cm, 6.2 * cm)
    metrics = [("accuracy", "#1F3A5F"), ("acc_real", "#2A7F8F"), ("acc_false_alarm", "#E39B3A")]
    names = {"accuracy": "overall accuracy", "acc_real": "real incidents caught", "acc_false_alarm": "false alarms rejected"}
    x0, y = 120, 150
    d.add(String(4, 168, title, fontName="Arial-Bold", fontSize=8.5, fillColor=NAVY))
    for r in rows:
        d.add(String(4, y - 14, r["label"], fontName="Arial", fontSize=7.6))
        for j, (m, c) in enumerate(metrics):
            v = float(r[m] or 0)
            d.add(Rect(x0, y - 6 - j * 8, 300 * v, 6.5, fillColor=colors.HexColor(c), strokeColor=None))
            d.add(String(x0 + 300 * v + 3, y - 5.5 - j * 8, f"{v:.2f}", fontName="Arial", fontSize=6.4))
        y -= 30
    lx = 120
    for m, c in metrics:
        d.add(Rect(lx, 4, 8, 6, fillColor=colors.HexColor(c), strokeColor=None))
        d.add(String(lx + 11, 4.5, names[m], fontName="Arial", fontSize=6.8))
        lx += 110
    return d


# ---------------------------------------------------------------- data
def read_csv(p):
    with open(p, encoding="utf-8") as f:
        return list(csv.DictReader(f))


det = json.loads((V2 / "eval/results/detector_metrics.json").read_text(encoding="utf-8"))
cv_rows = read_csv(V1 / "eval/results/incident_eval.csv")
cv_sum = read_csv(V1 / "eval/results/incident_eval_summary.csv")[0]
v1_sum = {r["mode"]: r for r in read_csv(V1 / "eval/results/agent_eval_summary.csv")}
v2_sum = {r["mode"]: r for r in read_csv(V2 / "eval/results/agent_eval_summary.csv")}
v2_rows = read_csv(V2 / "eval/results/agent_eval.csv")
v1_rows = read_csv(V1 / "eval/results/agent_eval.csv")
v2_progress = [json.loads(l) for l in (V2 / "eval/results/progress_partB.jsonl").read_text(encoding="utf-8").splitlines()]
rc_checks = sum(r.get("rc_checks") or 0 for r in v2_progress)
rc_issues = sum(r.get("rc_issues") or 0 for r in v2_progress)
rc_fixes = sum(r.get("rc_corrections") or 0 for r in v2_progress)
# issue types as listed in the reports' "Reality check" sections
import collections  # noqa: E402
import re  # noqa: E402

rc_types = collections.Counter()
for f in (V2 / "eval/results/runs").glob("*.json"):
    rep = json.loads(f.read_text(encoding="utf-8")).get("report", "")
    if "### Reality check" in rep:
        rc_types.update(m.group(1) for m in re.finditer(r'- \*\*\w+\*\* \((\w+)\):', rep.split("### Reality check")[-1]))
n_real_inc = sum(1 for r in v2_rows if r["mode"] == "fixed" and r["incident_is_real"] == "1")
n_false_inc = sum(1 for r in v2_rows if r["mode"] == "fixed" and r["incident_is_real"] == "0")


def f2(x):
    try:
        return f"{float(x):.2f}"
    except (TypeError, ValueError):
        return "-"


def k(x):
    try:
        return f"{float(x) / 1000:.1f}k"
    except (TypeError, ValueError):
        return "-"


def clipname(c):
    return c.split("/")[-1]


# ================================================================= COVER
story.append(Spacer(1, 4.2 * cm))
story.append(Paragraph("AURA-V and AURA-V2", ST["title"]))
story.append(Spacer(1, 0.4 * cm))
story.append(Paragraph("Autonomous Visual Incident Reasoning &amp; Response Network", ST["subtitle"]))
story.append(Spacer(1, 0.25 * cm))
story.append(Paragraph("An MCP- and A2A-based multi-agent architecture for visual incident reasoning and response",
                       ParagraphStyle("s2", parent=ST["subtitle"], fontSize=11.5, textColor=TEAL)))
story.append(Spacer(1, 2.2 * cm))
cover = Table([[Paragraph("<b>Project report</b> - what was built, how every component works, how it was evaluated, "
                          "and what changed from AURA-V to AURA-V2.", ST["callout"])]], colWidths=[13 * cm])
cover.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("BOX", (0, 0), (-1, -1), 0.6, RULE),
                           ("LEFTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, -1), 10),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 10)]))
cover.hAlign = "CENTER"
story.append(cover)
story.append(Spacer(1, 3 * cm))
meta = [["Courses", "CS3235 Working with Large Language Models  +  Computer Vision"],
        ["Institution", "RV University, Semester 7"],
        ["Author", "Harsha"],
        ["Date", date(2026, 10, 30).strftime("%d %B %Y")],
        ["Code", "Projects\\AURA-V  (version 1)<br/>Projects\\AURA-V2  (version 2, final)"]]
mt = Table([[Paragraph(f"<b>{a}</b>", ST["cell"]), Paragraph(b, ST["cell"])] for a, b in meta], colWidths=[3 * cm, 11 * cm])
mt.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, RULE), ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
mt.hAlign = "CENTER"
story.append(mt)
story.append(PageBreak())

# ================================================================= TOC
from reportlab.platypus.doctemplate import NextPageTemplate  # noqa: E402

story.insert(len(story) - 1, NextPageTemplate("body"))
story.append(Paragraph("Contents", ST["h1"]))
toc = TableOfContents()
toc.levelStyles = [ST["toc0"], ST["toc1"]]
toc.dotsMinLevel = 0
story.append(toc)
story.append(PageBreak())

# ================================================================= 1. SUMMARY
H1("Executive summary")
P("AURA-V is a multi-agent AI system that watches video (recorded clips or a live webcam), detects incidents - "
  "<b>fire/smoke, falls, guns, knives and vehicle accidents</b> - and has a team of specialised LLM agents investigate, "
  "verify and respond to each incident, ending in an evidence-grounded report and an alert. It combines a computer-"
  "vision pipeline (a YOLO11s detector fine-tuned on the six incident classes, ByteTrack object tracking and a pose-"
  "based fall check, all running in real time on a CPU) with an agent layer in which agents reach every tool through "
  "the <b>Model Context Protocol (MCP)</b> and the verification agent is a separate service reached over the "
  "<b>Agent-to-Agent (A2A) protocol</b>.")
P("The project was built in one day under strict constraints: no GPU, a budget of zero (only free model APIs), and "
  "one person building it. It exists in two versions kept side by side: <b>AURA-V</b> (version 1, the first complete "
  "system) and <b>AURA-V2</b> (version 2, the final system), whose changes were driven by a full evaluation of version 1.")
B(["<b>Computer vision</b>: the detector reaches mAP@50 " + f"{det['overall']['map50']:.3f}" + " on validation and runs at "
   "~24 FPS on CPU after OpenVINO export. On 18 test clips it opened the correct incident type in "
   f"{float(cv_sum['detection_rate']) * 100:.0f}% of real emergencies, usually within a second for fire and smoke.",
   "<b>Agents</b>: three team designs were compared on the same incidents - a single all-in-one agent, a fixed "
   "pipeline (every specialist always runs) and a dynamic team (a Team Former agent picks specialists per incident).",
   f"<b>Final result (AURA-V2)</b>: the dynamic team reaches {f2(v2_sum['dynamic']['accuracy'])} decision accuracy - "
   f"the same as the fixed pipeline ({f2(v2_sum['fixed']['accuracy'])}) - while using "
   f"{(1 - float(v2_sum['dynamic']['total_tokens']) / float(v2_sum['fixed']['total_tokens'])) * 100:.0f}% fewer tokens "
   f"and {(1 - float(v2_sum['dynamic']['wall_s']) / float(v2_sum['fixed']['wall_s'])) * 100:.0f}% less time. The single "
   "agent catches every real incident but raises an alarm on every harmless one.",
   f"<b>Reality check (AURA-V2)</b>: a deterministic checker ran {rc_checks:,} checks on agent claims and decisions. "
   f"Its {rc_fixes} decision corrections were all genuine; its citation checks mostly caught real mislabelled evidence "
   "references, while its number and logic checks also produced false positives (section 8.3)."])
CALLOUT("In one sentence",
        "AURA-V turns raw video into structured incidents, lets a dynamically formed team of LLM agents investigate them "
        "with standard protocols (MCP for tools, A2A between agents), double-checks their claims, and produces an "
        "explainable decision - and AURA-V2 is the evaluated, corrected version of that system.")

# ================================================================= 2. PROBLEM
H1("Problem, goals and constraints")
H2("Problem statement")
P("Traditional video surveillance is detection-oriented: it can draw a box around an object but does not understand an "
  "incident as a sequence of related events, does not investigate conflicting evidence, and cannot explain its "
  "decisions. Sending a whole video to an LLM is not a solution either: the model lacks precise temporal information, "
  "evidence retrieval, tool access and any mechanism for verification.")
P("<b>The question this project answers:</b> can autonomous AI agents form teams dynamically, communicate, acquire "
  "evidence through tools, resolve disagreements, recover from failures and collaboratively investigate events seen in "
  "the physical world - and does a dynamic organisation of agents work better than a fixed pipeline or a single agent?")
H2("Goals")
B(["Detect five incident types in video: fire/smoke, falls, guns, knives and vehicle accidents.",
   "Investigate each incident with specialised agents that use tools through MCP and talk to each other (A2A).",
   "Form the team dynamically per incident, and compare dynamic vs fixed vs single-agent organisations.",
   "Produce explainable, evidence-grounded reports, with uncertainty, and raise alerts according to safety policies.",
   "Split the work equally between the LLM part (course CS3235) and the computer-vision part.",
   "Provide a clean demo for a teammate and the professor, and an honest evaluation."])
H2("Constraints and the decisions they forced")
TABLE([["Constraint", "Decision"],
       ["Deadline: one day", "Reuse the already-trained detector instead of retraining; pick the lowest-risk tools; "
                             "keep a fallback path for every networked component."],
       ["No GPU (AMD Ryzen AI 7 350 laptop, 20 GB RAM)", "Export models to OpenVINO for CPU speed; run the pose model on "
                                                         "every other frame; call large models through free cloud APIs."],
       ["Budget: zero", "NVIDIA NIM free API as the main provider, a second NIM model and Gemini's free tier as backups."],
       ["Five incident types, clips and webcam", "One 6-class detector (fire, smoke, accident, fall, gun, knife) plus "
                                                  "a pose-based fall check; a pipeline that accepts files or a camera."],
       ["Agent framework", "Langflow Desktop for the visual agent flows (the user's choice), with a direct Python "
                           "backend that uses the same prompts as an automatic fallback."],
       ["A2A depth", "Hybrid: an internal message bus that uses the A2A message format for all agents, and a real A2A "
                     "service (a2a-sdk) for the Verification agent."],
       ["Demo", "A Streamlit dashboard with live video, the agent conversation, reports and evaluation."]],
      [5.2, 11.8])

# ================================================================= 3. ARCHITECTURE
H1("System architecture")
P("The system is a pipeline from pixels to decisions. The computer-vision layer turns video into detections and "
  "tracks; the Incident Manager turns those into incidents with evidence; the orchestrator forms an agent team for "
  "each incident; agents gather evidence through the MCP tool server and the Verification agent re-checks the incident "
  "independently over A2A; the reality check (AURA-V2) validates claims and decisions; the Response agent raises an "
  "alert and the Report agent writes the report. Everything is stored in SQLite and shown in the dashboard.")
story.append(architecture_diagram())
story.append(Paragraph("Figure 1 - AURA-V2 architecture. Red dashed arrow: A2A protocol; teal: MCP tool calls; dotted: "
                       "model API calls.", ST["caption"]))
H2("Design principles")
B(["<b>Tools only through MCP.</b> Agents never read the database or files directly; every evidence access is an MCP "
   "tool call, which is logged and can be served to any MCP client (Langflow, Python, Claude Desktop).",
   "<b>Independent verification.</b> The Verification agent is a separate process with its own Agent Card, reached over "
   "the A2A protocol - it cannot be influenced by the other agents' internal state, only by what it is asked.",
   "<b>One prompt, two runtimes.</b> Every agent's behaviour lives in a prompt file; Langflow flows and the direct Python "
   "backend both use it, so switching runtime never changes behaviour.",
   "<b>Graceful degradation.</b> Every external dependency has a fallback: NIM -> second NIM model -> Gemini; Langflow -> "
   "direct; A2A -> in-process verification; MCP over HTTP -> in-process MCP; a failing agent never stops the team.",
   "<b>Everything is auditable.</b> Every message, tool call, model call and alert is stored, so any decision can be "
   "replayed in the Agent Room."])
H2("Technology stack")
TABLE([["Layer", "Technology", "Why"],
       ["Detection", "Ultralytics YOLO11s, fine-tuned on Kaggle (6 classes), OpenVINO export", "Accurate small model; "
        "OpenVINO gives ~24 FPS on CPU"],
       ["Tracking", "ByteTrack (built into Ultralytics)", "Stable track IDs without extra models"],
       ["Pose / falls", "YOLO11n-pose (17 COCO keypoints), OpenVINO", "Independent second signal for falls"],
       ["LLM", "NVIDIA NIM nvidia/nemotron-3.5-lightning-30b-a3b (reasoning off)", "Free, 0.5 s per call, reliable JSON"],
       ["Vision-language model", "NVIDIA NIM nvidia/nemotron-3.5-super-vl-120b-a12b", "Free, describes and checks frames"],
       ["Backups", "openai/gpt-oss-20b on NIM (V2), Gemini 3.5 Flash", "Used automatically when the main model is slow"],
       ["Tool protocol", "MCP Python SDK 2.x (MCPServer, streamable HTTP)", "Standard tool access for any agent runtime"],
       ["Agent protocol", "a2a-sdk 1.x (JSON-RPC binding, Agent Card)", "Real A2A for the Verification agent"],
       ["Agent runtime", "Langflow Desktop 1.12.6 + direct Python backend", "Visual flows for the demo; robust fallback"],
       ["Storage", "SQLite (WAL mode)", "Zero setup; shared by all processes"],
       ["UI", "Streamlit 1.66", "Pure Python dashboard, fastest to build"]],
      [3.0, 7.6, 6.4])

# ================================================================= 4. CV
H1("Computer-vision components")
H2("Incident detector (cv/detector.py)")
P("<b>What it does:</b> finds incident-relevant objects in every processed frame and gives each one a persistent track "
  "ID. <b>How it works:</b> the detector is a YOLO11s model that was fine-tuned on Kaggle on a combined dataset with six "
  "classes. Its checkpoint (<font face='Consolas'>aura_v_y11s_800_e100_best.pt</font>) was inspected without executing "
  "it (by reading the pickle opcodes) to confirm its classes and training metrics before it was trusted.")
TABLE([["Property", "Value"],
       ["Base model", det["training"]["base"] + " (YOLO11 small, 9.4 M parameters, 21.4 GFLOPs)"],
       ["Classes", ", ".join(det["classes"])],
       ["Training", f"{det['training']['epochs']} epochs (early-stopping patience {det['training']['patience']}), image size "
                    f"{det['training']['imgsz']}, batch {det['training']['batch']}, {det['training']['platform']}"],
       ["Validation precision / recall", f"{det['overall']['precision']:.3f} / {det['overall']['recall']:.3f}"],
       ["mAP@50 / mAP@50-95", f"{det['overall']['map50']:.3f} / {det['overall']['map50_95']:.3f}"]], [5, 12])
P("Each frame goes through <font face='Consolas'>model.track(..., tracker='bytetrack.yaml', persist=True)</font>. "
  "ByteTrack associates boxes between frames using both high- and low-confidence detections, so an object keeps the same "
  "ID while it moves. A second model, YOLO11n-pose, finds people and their 17 body keypoints; it runs on every second "
  "processed frame (people do not change posture in 1/10 s) and its last result is reused in between.")
H3("CPU speed (AMD Ryzen AI 7 350)")
TABLE([["Backend", "Image size", "ms / frame", "FPS"]] +
      [[r["backend"], r["imgsz"], r["ms_per_frame"], r["fps"]] for r in det["cpu_inference"]] +
      [["Pose model (OpenVINO)", "640", "27", "37"]], [5, 3, 4, 5])
P("OpenVINO at 640 px was chosen for live use. With tracking, pose, evidence saving and database writes the full "
  "pipeline processes 7-15 frames per second, which is enough because incidents last seconds.")

H2("Pose-based fall monitor (cv/pose_fall.py)")
P("<b>What it does:</b> provides a second, independent fall signal next to the detector's <i>fall</i> class. "
  "<b>How it works:</b> for each tracked person it computes the angle of the torso (the line from the midpoint of the "
  "shoulders to the midpoint of the hips) from vertical. A person counts as <i>down</i> when the torso is more than 60 "
  "degrees from vertical or the body box is more than 1.3 times wider than tall. The monitor keeps a short history per "
  "track: <i>down_frames</i> counts how long the person has stayed down and <i>sudden</i> is true when the same person "
  "was upright shortly before - the signature of a fall rather than lying down on purpose. A person must stay down for "
  "6 processed frames to count.")

H2("Incident Manager (cv/incident_manager.py)")
P("<b>What it does:</b> turns noisy per-frame detections into incidents with a lifecycle and saved evidence. "
  "<b>How it works:</b> detections are grouped into <i>families</i>, and a family must be present persistently before an "
  "incident opens, which removes one-frame false positives.")
story.append(lifecycle_diagram())
story.append(Paragraph("Figure 2 - Incident lifecycle.", ST["caption"]))
TABLE([["Rule", "Value", "Purpose"],
       ["Per-class confidence", "gun/knife 0.45, fire/smoke 0.35, fall/accident 0.40", "Weapons need more certainty"],
       ["Open", "family present in 4 of the last 10 processed frames", "Persistence instead of single frames"],
       ["Ready", "3 evidence frames saved, or 20 frames since opening", "Enough evidence for the agents"],
       ["Close", "family absent for 40 processed frames", "End of the event"],
       ["Evidence", "annotated JPEG every 5 frames, at most 8 per incident", "Frames the agents and the VLM look at"],
       ["Back-fill", "events from the trigger window are stored when an incident opens", "Keeps the onset"]],
      [3.4, 7.4, 6.2])
B(["<b>Fire family:</b> fire and smoke boxes feed one incident. It starts as <i>smoke</i> and is <b>upgraded to fire</b> "
   "as soon as flames are seen - an evolving incident rather than two unrelated alerts.",
   "<b>Fall family:</b> detector <i>fall</i> boxes OR pose-based <i>person down</i> signals.",
   "<b>Gun, knife, accident:</b> their own detector class.",
   "Every event (class, confidence, track ID, box, evidence path) is written to SQLite together with the people in the "
   "frame, which later powers the crowd-density tool."])

H2("Video pipeline (cv/pipeline.py)")
P("Reads a file or a webcam with OpenCV, processes every N-th frame (the <i>stride</i>), runs the detector, the fall "
  "monitor and the Incident Manager, and yields for each frame: the annotated image, the raw frame, detections, number of "
  "people, incident changes (opened / ready / upgraded / closed) and the processing speed. The same generator is used "
  "by the dashboard, the command line and the evaluation. In evaluation the stride adapts to the clip's frame rate so "
  "that about 12 frames per second of video are analysed.")

H2("Scene captioning (cv/captioner.py)")
P("Uses the vision-language model to describe a frame in one or two sentences (place, people, objects and anything "
  "unsafe). <b>Describe scene</b> captions the last frame shown or a fresh webcam frame; <b>Live captions</b> describe the "
  "scene every few seconds in a background thread, so the video never pauses (only one request runs at a time).")

# ================================================================= 5. DATA + LLM
H1("Data and model-access layer")
H2("SQLite store (core/db.py)")
TABLE([["Table", "Contents", "Used by"],
       ["events", "every detection: frame, class, confidence, track ID, box, evidence path, incident", "CV, MCP tools"],
       ["incidents", "type, status, source, frame span, peak confidence, CV signals, team, severity, report", "all"],
       ["messages", "every agent message in an A2A-style envelope (sender, receiver, kind, parts)", "orchestrator, UI"],
       ["tool_calls", "every MCP tool call with its arguments and result size", "evaluation"],
       ["alerts", "alerts raised through the create_alert tool", "Response agent, UI"],
       ["llm_usage", "every model call: provider, model, latency, tokens, process, incident (V2)", "cost metrics"]],
      [2.6, 10, 4.4])
P("All processes (dashboard, MCP server, A2A verifier, evaluation) share one database file in WAL mode, which allows "
  "concurrent readers and a writer.")
H2("LLM and VLM client (core/llm.py)")
P("<b>What it does:</b> one function for text (<font face='Consolas'>chat</font>) and one for images "
  "(<font face='Consolas'>vlm</font>) that hide which provider answered. <b>How it works:</b>")
B(["Calls NVIDIA NIM through its OpenAI-compatible API. Nemotron 3.5 reasons before answering by default (15-30 s per "
   "call); the client turns this off with <font face='Consolas'>chat_template_kwargs={'enable_thinking': False}</font>, "
   "which gave the same JSON answers in about 0.5 s.",
   "Each call has a timeout (V2: 45 s for text, 90 s for vision) and no automatic retries, so a slow free-tier queue "
   "falls through to the next provider instead of stalling the demo.",
   "Fallback chain (V2): Nemotron -> gpt-oss-20b on NIM (same free key) -> Gemini 3.5 Flash. If every provider fails "
   "(for example a short network drop), the whole chain is retried once after 8 seconds.",
   "An empty answer counts as a failure. The NIM vision model reasons before answering and, with an 800-token limit, "
   "sometimes used all tokens on reasoning and returned nothing; the limit was raised to 3,000 and empty answers now "
   "trigger the fallback.",
   "Every call is logged (provider, model, latency, tokens) to the shared llm_usage table, and in V2 tagged with the "
   "incident it serves, so the cost of an investigation is measured exactly even when other processes run."])
H3("How the models were chosen (measured on the free API)")
TABLE([["Model", "Result", "Decision"],
       ["meta/llama-3.3-70b-instruct", "retired (410/404)", "-"],
       ["nvidia/cosmos-reason2-8b", "listed but not served (404)", "-"],
       ["nvidia/nemotron-3.5-lightning-30b-a3b", "15-30 s with reasoning; 0.5 s with reasoning off, valid JSON",
        "main LLM"],
       ["nvidia/nemotron-3.5-super-vl-120b-a12b", "3-13 s, good image descriptions", "main VLM"],
       ["meta/llama-3.2-90b-vision-instruct", "30 s", "-"],
       ["openai/gpt-oss-20b", "2-6 s, valid JSON", "backup LLM (V2)"],
       ["gemini-3.8-flash", "51-105 s (heavy thinking)", "-"],
       ["gemini-3.5-flash (thinking LOW)", "1.9 s text, 2.3 s vision; free tier only 20 requests per day", "last backup"]],
      [5.8, 7.2, 4])

# ================================================================= 6. MCP
H1("MCP tool server (mcp_server/server.py)")
P("<b>What it does:</b> exposes every capability the agents need as standard MCP tools. <b>How it works:</b> it is "
  "built with the MCP Python SDK 2.x (<font face='Consolas'>MCPServer</font> - in version 2 the former FastMCP class was "
  "renamed, which was checked in the installed source before writing the server) and served over streamable HTTP at "
  "<font face='Consolas'>http://127.0.0.1:8100/mcp</font> (V2: port 8200). Langflow's MCP Tools component and the "
  "Python agents connect to the same server. Every call is logged to the tool_calls table.")
TABLE([["Tool", "What it returns", "Typical user"],
       ["get_incident", "type, status, source, frame span, peak confidence, CV signals, detections per class", "everyone"],
       ["get_events", "detection events, evenly sampled across the whole incident", "Analysis, Evidence"],
       ["get_evidence_frames", "best evidence frames with path; V2 adds resolution, box size and % of frame", "Evidence, Verification"],
       ["check_persistence", "V2: overall ratio, best 10-frame window and last window (falls count pose signals)",
        "Evidence, Verification"],
       ["get_track_history", "trajectory of one tracked object and its average speed", "Evidence"],
       ["crowd_density", "people per frame and whether the crowd grew or dispersed", "Analysis, Risk"],
       ["vlm_describe", "the vision-language model's answer to a question about the evidence frames", "Analysis, Verification"],
       ["query_past_incidents", "earlier investigated incidents of the same type and their severity", "Risk"],
       ["get_policy", "safety policy: default severity, escalation rules, required actions, alert channel", "Risk, Response"],
       ["create_alert", "raises an alert (low ... critical, or needs_human_review)", "Response"]],
      [3.4, 9.6, 4])
P("If the HTTP server is not running, the agents' MCP client connects to the same server object in-process - still "
  "through the MCP protocol - so tool calls never fail just because a process is down.")
H2("Safety policies (data/policies.json)")
P("One policy per incident type with a default severity (fire high, smoke medium, fall medium, gun critical, knife high, "
  "accident high), escalation rules (e.g. fire persists more than 5 s, people nearby), required actions (fire alarm and "
  "101; medical help 108; police 112) and an alert channel. A general rule requires verification for critical alerts and "
  "that every finding cites evidence.")

# ================================================================= 7. AGENTS
H1("The agent team")
H2("Agent roles")
TABLE([["Agent", "Job", "Tools it receives (MCP)", "Output"],
       ["Team Former", "reads the incident, chooses which specialists to involve and gives each a question",
        "incident card", "team, reason, questions"],
       ["Analysis", "timeline and narrative of what happened; must not invent collisions or injuries",
        "get_events, crowd_density, vlm_describe", "summary, timeline, findings, asks"],
       ["Evidence", "strength of evidence: persistence, best frames, tracks, gaps",
        "get_evidence_frames, check_persistence, get_events, get_track_history", "strength, best frames, findings, gaps"],
       ["Risk", "severity from policy, crowd and past incidents, with confidence",
        "get_policy, query_past_incidents, crowd_density", "severity, confidence, factors"],
       ["Verification", "independent sceptical re-check - separate A2A service",
        "get_incident, get_evidence_frames, check_persistence, vlm_describe", "verdict, confidence, reasons"],
       ["Response", "final severity, alert level, channel and actions according to policy", "get_policy",
        "decision"],
       ["Report", "Markdown report for an operator and an auditor, with citations", "everything above", "report"],
       ["Single agent", "baseline: does everything alone from all tool results", "all", "verdict + decision + report"]],
      [2.4, 5.6, 5.0, 4.0], font_size=8.2)
H2("Prompts and output contracts (prompts/)")
P("Every agent is defined by one Markdown prompt plus shared rules: only state what the tool results support, cite "
  "evidence as event IDs or frames, give confidence from 0 to 1, ask another agent at most two questions, and reply with "
  "one JSON object that matches the role's schema (the Report agent writes Markdown). Example (Verification, V2):")
CODE('{"verdict": "confirmed | refuted | uncertain",\n "confidence": 0.0,\n "visibility": "good | limited | poor",\n'
     ' "reasons": ["..."],\n "alternative_explanation": "the clearly visible harmless explanation, else null",\n'
     ' "evidence": ["event 12", "frame 40"]}')
H2("Agent backends (agents/backends.py)")
B(["<b>Langflow backend:</b> each agent is a Langflow flow named <i>AURA-V &lt;Role&gt;</i> (V2: <i>AURA-V2 &lt;Role&gt;</i>), "
   "run through Langflow's REST API (<font face='Consolas'>POST /api/v1/run/{flow_id}</font> with an API key). In these "
   "flows the Agent component is connected to the MCP Tools component, so the agent can call tools itself.",
   "<b>Direct backend:</b> the same prompt is sent straight to the LLM client from Python.",
   "If Langflow is not running, a flow is missing or the output is unusable, the call falls back to direct and the "
   "fallback is recorded.",
   "JSON robustness: the reply is parsed; if it is not valid JSON a repair call asks for a complete, shorter JSON object; "
   "if that also fails, the raw text is passed on flagged as <i>parse_error</i> instead of crashing the team.",
   "V2: the Verification agent runs at temperature 0 so the same evidence always gets the same verdict."])
H2("Langflow integration (scripts/langflow_setup.py)")
P("One template flow, <i>AURA-V Agent Template</i>, was built by hand in Langflow Desktop: Chat Input -> Agent "
  "(NVIDIA model) -> Chat Output, with an MCP Tools component (server <i>aura-v-tools</i>, streamable HTTP) connected to "
  "the Agent's tools. The setup script reads this template through the API and clones it into eight flows, changing only "
  "the Agent's system prompt (from prompts/), and exports every flow to langflow/*.json as a backup. The Langflow API key "
  "was created through Langflow Desktop's auto-login endpoint. A full investigation through Langflow reached the same "
  "decision as the direct backend but took about 160 s instead of about 45 s, because each Langflow agent calls tools "
  "itself; the evaluation therefore uses the direct backend.")

# ================================================================= 8. ORCHESTRATION
H1("Orchestration, A2A and the reality check")
H2("Orchestrator (agents/orchestrator.py)")
P("<b>What it does:</b> coordinates one investigation from the incident card to the report. It has three modes that "
  "are compared in the evaluation:")
B(["<b>dynamic</b> - the Team Former chooses the specialists; agents can ask each other questions; an agent that was not "
   "picked can be recruited to answer; askers revise their output once with the answers.",
   "<b>fixed</b> - every specialist always runs once and agents do not question each other (a classic pipeline).",
   "<b>single</b> - one agent receives all tool results and does everything alone (the baseline)."])
story.append(orchestration_diagram())
story.append(Paragraph("Figure 3 - Steps of a dynamic investigation (fixed mode skips steps 2 and 4).", ST["caption"]))
B(["<b>Round 1 runs in parallel</b> (thread pool): the chosen specialists and, at the same time, the verification "
   "request over A2A.",
   "<b>Asks:</b> each agent may ask up to two questions; at most three are routed per investigation. A question to the "
   "Verification agent is sent over A2A.",
   "<b>Guardrail:</b> no alert goes out unverified. In V1 this applied to high/critical alerts; in V2.1 to every alert of "
   "medium or above - if the Team Former left verification out, the orchestrator recruits it and the Response agent "
   "decides again.",
   "<b>Failure recovery:</b> an agent that crashes is logged as <i>agent_failed</i> and the team continues without it; "
   "an unanswerable question or a failed revision keeps the previous output.",
   "<b>Message envelope:</b> every message is stored in an A2A-style envelope (protocol, messageId, contextId, role, "
   "parts with text and data), so the whole conversation can be replayed.",
   "<b>Metrics:</b> wall time, LLM and VLM calls, tokens, tool calls, A2A calls, agent failures and (V2) reality-check "
   "counts are stored with every run."])
H2("Verification agent as an A2A service (agents/verifier_a2a.py)")
P("<b>What it does:</b> independently decides whether an incident is real - confirmed, refuted or uncertain. "
  "<b>How it works:</b> it runs as its own process built with a2a-sdk 1.x (protobuf types, "
  "<font face='Consolas'>DefaultRequestHandlerV2</font>, JSON-RPC route) on port 9001 (V2: 9101) and publishes an "
  "<b>Agent Card</b> at <font face='Consolas'>/.well-known/agent-card.json</font> describing its skill "
  "<i>verify_incident</i>. Other agents send a JSON message <font face='Consolas'>{incident_id, claim, requested_by}</font>; "
  "the service gathers evidence through MCP, asks the vision model a type-specific sceptical question (e.g. 'Is it an "
  "uncontrolled fire, or a fireplace, candle or stove?', 'Is it a real firearm, or a phone, tool or toy?') and runs the "
  "Verification prompt over everything. If the service is down, the client verifies in-process and records the fallback.")
H2("Reality check (AURA-V2, agents/reality_check.py)")
P("<b>What it does:</b> a deterministic checker - no LLM - placed between the agents and the outside world. LLM agents "
  "can cite evidence that does not exist, misstate numbers or break the rules they were given; the reality check "
  "compares every claim with the incident data in SQLite and every decision with the policy rules before an alert goes out.")
TABLE([["Check", "What is compared", "Real example from the evaluation"],
       ["Citations", "every 'event N' / 'frame N' must be evidence of this incident", "Risk agent citing the incident "
        "number as 'event 102' (incident #102); event IDs written as 'frames 6691'"],
       ["Numbers", "peak confidence, detection counts, box sizes, frame ranges", "'peak confidence 0.827' (actual "
        "0.878)"],
       ["Logic", "stated comparisons must be true", "'confidence ranges 0.638-0.69, below the 0.5 threshold'"],
       ["Decision rules", "refuted + alarm -> human review; uncertain + dismissed -> human review; unverified alert -> "
        "human review; confirmed below policy default -> raised to the policy level", "confirmed fall with no alert "
        "raised to medium; confirmed fire raised from low to high; confirmed gun raised to critical"],
       ["Report", "the report's stated severity and verdict must match the decision", "-"]],
      [2.4, 7.4, 7.2])
P("Corrections only ever move towards safety: an alert for a possible weapon or fire is never silently lowered. Issues "
  "appear in the Agent Room and in a 'Reality check' section at the end of every report. A unit test "
  "(scripts/test_reality_check.py, 14 cases) checks that planted mistakes are caught and true claims are not flagged.")
H3("How precise are the checks? (manual review of every flag)")
TABLE([["Check", "Flags in V2 reports", "Review"],
       ["Decision rules", str(rc_types.get("rule", 0)), "all genuine - the only checks that change decisions"],
       ["Citations", str(rc_types.get("citation", 0)), "mostly genuine: incident numbers cited as events, event IDs "
        "called frames"],
       ["Numbers", str(rc_types.get("number", 0)), "mixed: some real misstatements, but also false positives - a track's "
        "peak compared with the incident's peak, '8/10 fire detections' read as a count of 10, approximate box sizes"],
       ["Logic", str(rc_types.get("logic", 0)), "mostly false positives - 'over' used as a preposition ('0.793 over 3 "
        "frames', 'takes over'), a frame number taken as the compared value"],
       ["Report consistency", str(rc_types.get("consistency", 0)), "likely false positives - 'verification confirmed the "
        "fire is contained' uses 'confirmed' as an ordinary verb while the verdict was 'refuted'"]], [3, 3, 11])
P("Because only the rule check corrects decisions, the false positives never changed an outcome; they add noise to the "
  "'Reality check' section of some reports. Tightening the number and logic patterns (prepositions, track-level vs "
  "incident-level values, 'N/M' ratios) is listed as future work.")

# ================================================================= 9. UI + OPS
H1("Dashboard and operations")
H2("Streamlit dashboard (app/streamlit_app.py)")
TABLE([["Tab", "What it shows"],
       ["Sidebar", "live status of the MCP server, A2A verifier, Langflow and API keys; agent-backend switch; Agent Card "
                   "link; reset button"],
       ["Overview", "architecture diagram and what each layer does"],
       ["Live", "clip or webcam playback with boxes and tracks, incident log, the agent conversation updating live, "
                "Describe scene and Live captions; auto-investigate starts the team when an incident is ready"],
       ["Agent Room", "per incident: graph of the team that formed (A2A edges in red), verification verdict, decision, "
                      "metrics and the full conversation; investigate again in any mode"],
       ["Report", "the report, evidence frames with event IDs, alerts and CV signals"],
       ["Evaluation", "detector metrics, incident-detection table and the comparison of agent organisations"]], [3, 14])
P("The dashboard was tested headlessly with Streamlit's AppTest: every tab renders without exceptions, a clip plays to "
  "the end at about 15 FPS, and the Describe-scene button returns a caption.")
H2("Running the system")
CODE(r"""cd C:\Harsha\Academics\RVU\Sem-7\Projects\AURA-V2
.\run_demo.ps1                       # MCP :8200, A2A verifier :9101, dashboard localhost:8502
.\scripts\services.ps1 status        # start | stop | restart | status of the background services
.\.venv\Scripts\python.exe -m agents.orchestrator --incident 35 --mode dynamic
.\.venv\Scripts\python.exe -m eval.run_eval --resume     # evaluation, continue after a pause
.\.venv\Scripts\python.exe scripts\test_reality_check.py""")
P("AURA-V (v1) uses ports 8100 / 9001 / 8501 and AURA-V2 uses 8200 / 9101 / 8502, with separate Python environments, "
  "databases and Langflow flow names, so both can run at the same time. Each service script only stops processes that "
  "belong to its own project.")

# ================================================================= 10. EVALUATION METHOD
H1("Evaluation method")
H2("Test data")
P(f"18 clips: two from Wikimedia Commons (a fireplace and a dashcam crash) and 16 collected by the user (guns, knives, "
  f"car accidents, fires, falls, smoke). Each clip has a ground-truth label in eval/clips/labels.csv. Labels were checked "
  f"by looking at frames: four clips that look dangerous turned out not to be emergencies - the fireplace, steam from a "
  f"power-plant cooling tower, a forensic investigator bagging a knife as evidence, and a roped rock climber - and were "
  f"labelled as non-emergencies. After the CV step, {n_real_inc} investigated incidents are real and {n_false_inc} are false.")
IMAGE(IMG / "relabel_check.jpg", 16.5, "Figure 4 - Frames that changed the labels: cooling-tower steam (top), forensic knife "
                                       "bagging (middle), rock climber (bottom). The verifier's refutations were correct.")
H2("Two parts")
B(["<b>Part A - incident detection (CV):</b> each clip runs through the pipeline; recorded are the incidents opened, "
   "whether the expected type opened, time to first detection, wrong-type incidents and processing speed.",
   "<b>Part B - agent organisation (LLM):</b> each clip's main incident is investigated three times - single, fixed and "
   "dynamic - with the direct backend."])
H2("Metrics")
TABLE([["Metric", "Definition"],
       ["Decision score", "1 if an alert (medium or above) was raised exactly when the incident is real; 0.5 for "
                          "needs_human_review; 0 otherwise"],
       ["Real incidents caught", "mean decision score over real incidents (recall-like)"],
       ["False alarms rejected", "mean decision score over false incidents"],
       ["Fair scoring", "an incident of the wrong type (e.g. 'smoke' opened in a gun clip) is a false alarm to reject; "
                        "the missed gun counts against the CV, not the agents"],
       ["Evidence grounding", "share of event/frame citations in the report that point to real evidence of the incident"],
       ["Cost", "LLM and VLM calls, tokens, wall time per investigation (tagged by incident in V2)"],
       ["Reality check", "checks run, issues found and decisions corrected (V2)"]], [4, 13])
H2("Engineering of the evaluation")
B(["Checkpoints after every clip and every investigation; <font face='Consolas'>--resume</font> continues a paused run.",
   "<font face='Consolas'>--retry-failed</font> re-runs investigations hit by network drops; "
   "<font face='Consolas'>--rescore</font> rebuilds all tables from saved results with the current labels and scoring "
   "rules without calling any model.",
   "Per-investigation records (team, every message, decision, report, metrics) are saved in eval/results/runs/."])

# ================================================================= 11. RESULTS
H1("Results")
H2("Part A - incident detection")
rows = [["Clip", "Expected", "Real", "Detected", "First detection (s)", "Wrong-type incidents", "FPS"]]
for r in cv_rows:
    rows.append([clipname(r["clip"]), r["expected"], "yes" if r["is_real"] == "1" else "no",
                 "yes" if r["detected_expected"] == "1" else "no", r["detection_delay_s"] or "-", r["wrong_incidents"],
                 r["processing_fps"]])
TABLE(rows, [4.4, 2, 1.3, 1.7, 2.6, 2.8, 1.4], font_size=8)
P(f"<b>Summary:</b> the expected incident type opened in {float(cv_sum['detection_rate']) * 100:.0f}% of the real "
  f"emergencies (the gun in gun_1 was never boxed). Fire and smoke open within 0.3-1.5 s, knives within 1.5-3 s, falls "
  f"at 0.7-10 s, accidents only after 13-19 s. The detector also opened {cv_sum['wrong_type_incidents']} wrong-type "
  f"incidents, and all {cv_sum['non_emergency_clips_alarmed_by_cv']} non-emergency clips triggered it - exactly the "
  f"noise the agent team must filter. Average speed {cv_sum['mean_fps']} FPS (4K clips are slowest).")
IMAGE(IMG / "fireplace_evidence.jpg", 9, "Figure 5 - Evidence frame of the fireplace clip: tracked fire boxes with IDs. "
                                          "The detector is right that there is fire; the agents must decide that it is harmless.")
H2("Part B - AURA-V (version 1)")
TABLE([["Mode", "Accuracy", "Real caught", "False rejected", "Grounding", "Tokens", "Time (s)"]] +
      [[m, f2(v1_sum[m]["accuracy"]), f2(v1_sum[m]["acc_real"]), f2(v1_sum[m]["acc_false_alarm"]),
        f2(v1_sum[m]["grounding"]), k(v1_sum[m]["total_tokens"]), f"{float(v1_sum[m]['wall_s']):.0f}"]
       for m in ("single", "fixed", "dynamic")], [3, 2.2, 2.4, 2.6, 2.2, 2.2, 2.4])
P("Version 1 showed a clear trade-off: the single agent caught almost every real incident but alarmed on most harmless "
  "ones; the teams rejected false alarms (fixed: all of them) but missed about a third of the real incidents. The review "
  "of every refutation found why: three bugs (pose-based fall events stored with confidence 0; persistence ignoring "
  "pose-based falls; persistence only looking at an incident's last frames), the vision model sometimes returning an "
  "empty answer, an over-confident verifier on tiny objects, and inconsistent verdicts between runs.")
IMAGE(IMG / "gun2_evidence.jpg", 8, "Figure 6 - gun_2: a 320x240 CCTV frame with a 46x34 px 'gun' box. Version 1's verifier "
                                     "refuted it with 0.95 confidence; version 2 answers 'uncertain' and the alert stays.")
H2("Part B - AURA-V2 (version 2.1, final)")
TABLE([["Mode", "Accuracy", "Real caught", "False rejected", "Grounding", "LLM calls", "Tokens", "Time (s)"]] +
      [[m, f2(v2_sum[m]["accuracy"]), f2(v2_sum[m]["acc_real"]), f2(v2_sum[m]["acc_false_alarm"]),
        f2(v2_sum[m]["grounding"]), f"{float(v2_sum[m]['llm_calls']):.1f}", k(v2_sum[m]["total_tokens"]),
        f"{float(v2_sum[m]['wall_s']):.0f}"]
       for m in ("single", "fixed", "dynamic")], [2.6, 2, 2.2, 2.4, 2, 2, 1.9, 1.9])
story.append(bar_chart([{"label": f"V1 {m}", **v1_sum[m]} for m in ("fixed", "dynamic")] +
                       [{"label": f"V2.1 {m}", **v2_sum[m]} for m in ("fixed", "dynamic")],
                       "Team modes: version 1 vs version 2.1"))
story.append(Paragraph("Figure 7 - Accuracy, real incidents caught and false alarms rejected for the two team modes.",
                       ST["caption"]))
rows = [["Clip", "Real", "Single", "Fixed", "Dynamic"]]
by = {}
for r in v2_rows:
    by.setdefault(clipname(r["clip"]), {})[r["mode"]] = r
for clip, modes in by.items():
    def cell(m):
        r = modes.get(m, {})
        return f"{r.get('verdict', '-')} / {r.get('alert_level', '-')} ({f2(r.get('decision_score'))})"
    rows.append([clip, "yes" if modes["fixed"]["incident_is_real"] == "1" else "no", cell("single"), cell("fixed"),
                 cell("dynamic")])
TABLE(rows, [3.6, 1.1, 4.1, 4.1, 4.1], font_size=7.4)
P("Each cell shows verdict / alert level (decision score).")
H2("Findings")
B([f"<b>The dynamic team matches the fixed pipeline</b> ({f2(v2_sum['dynamic']['accuracy'])} vs "
   f"{f2(v2_sum['fixed']['accuracy'])}) <b>with fewer tokens and less time</b> "
   f"({k(v2_sum['dynamic']['total_tokens'])} vs {k(v2_sum['fixed']['total_tokens'])} tokens, "
   f"{float(v2_sum['dynamic']['wall_s']):.0f} s vs {float(v2_sum['fixed']['wall_s']):.0f} s). Dynamic organisation pays off "
   "once a guardrail guarantees verification for every alert.",
   f"<b>Verification is what separates real from harmless.</b> The single agent caught "
   f"{float(v2_sum['single']['acc_real']) * 100:.0f}% of real incidents but rejected "
   f"{float(v2_sum['single']['acc_false_alarm']) * 100:.0f}% of the false ones; the verified teams rejected "
   f"{float(v2_sum['fixed']['acc_false_alarm']) * 100:.0f}%.",
   "<b>Version 2 traded a little false-alarm rejection for recall:</b> teams catch "
   f"{float(v2_sum['fixed']['acc_real']) * 100:.0f}% of real incidents instead of 62-65%, but the more cautious verifier "
   "now confirms the forensic-knife scene.",
   "<b>Consistency:</b> with the verifier at temperature 0, both team modes now agree on fire_3 (version 1 gave opposite "
   "verdicts on the same incident).",
   f"<b>Grounding stays high</b> ({f2(v2_sum['dynamic']['grounding'])}-{f2(v2_sum['fixed']['grounding'])}): almost every "
   "event or frame cited in a report exists.",
   f"<b>The reality check:</b> {rc_checks:,} checks; {rc_fixes} genuine decision corrections (confirmed incidents raised "
   "to the policy level); citation checks caught real evidence mislabels, while number and logic checks also raised "
   "false positives that did not affect any decision.",
   "<b>Remaining misses come from the CV timing:</b> two accidents were boxed only after the collision, so the evidence "
   "frames show no crash and the verifier correctly says none is visible."])
IMAGE(IMG / "crash_grid.jpg", 16.5, "Figure 8 - The dashcam clip: the car hits the train at about 6 s (dust cloud); the "
                                     "detector fired only at 19 s on a pedestrian, so the evidence frames show the aftermath.")

# ================================================================= 12. JOURNEY
H1("What we did - development log")
P("The project was built in one day. This chapter records the steps in order, including the problems found and how "
  "each was fixed, because many design decisions came from those problems.")
steps = [
    ("Understanding and planning", "Read the project brief and the idea document; agreed the constraints (one day, no "
     "GPU, zero budget, five incident types, clips and webcam, no paper) and chose the stack through a short set of "
     "questions: Langflow Desktop, NVIDIA NIM with a Gemini backup, hybrid A2A and a Streamlit dashboard."),
    ("Reusing the trained detector", "Found the user's checkpoint and read its metadata without executing it. It already "
     "had the six required classes and solid metrics, so retraining (hours of GPU time) was not needed."),
    ("Phase 1 - setup", "Created the Python environment with CPU-only PyTorch, exported the detector and the pose model to "
     "OpenVINO, measured CPU speed (24 FPS), tested the webcam, wrote the configuration, SQLite store, safety policies and "
     "the MCP server. The installed MCP SDK was version 2, where FastMCP had been renamed MCPServer - checked in the "
     "source before writing code."),
    ("Keys and models", "The NVIDIA and Gemini keys were added; the default model names had been retired, so every "
     "candidate was probed. Nemotron's reasoning was switched off (25 times faster). The Langflow API key was created "
     "through Langflow Desktop's auto-login endpoint."),
    ("Computer-vision pipeline", "Built tracking, the pose fall monitor, the Incident Manager and the pipeline; tested on "
     "Wikimedia clips. A fireplace opened a fire incident in 0.2 s; a crash clip produced a doubtful accident incident. "
     "Profiling showed the pose model was the bottleneck; it was exported to OpenVINO and run every second frame."),
    ("Agent layer", "Wrote the prompts, the MCP client, the agent backends, the A2A verification service (a2a-sdk 1.x had "
     "a new protobuf-based API, read from the installed package) and the orchestrator. First run: Risk said HIGH, the "
     "verifier over A2A said REFUTED - a fireplace - and Response decided LOW. Fixes: cost metrics counted across "
     "processes, event sampling over the whole incident, readable summaries, a 30 s timeout with fallback, and a "
     "guardrail after a high alert went out unverified."),
    ("Dashboard and evaluation", "Built the five-tab dashboard (tested headlessly), the detector-metrics file and the "
     "evaluation runner; checked the crash clip's ground truth with a contact sheet."),
    ("Robustness", "A truncated JSON reply crashed a run (Gemini's thinking tokens count against the output limit): "
     "output limits were raised, JSON repair made non-fatal, and failed agents no longer stop the team."),
    ("Langflow", "The user built the template flow; the setup script cloned it into eight flows; a full investigation "
     "through Langflow reached the correct decision."),
    ("Scene captioning", "Added Describe scene and non-blocking Live captions to the Live tab."),
    ("Full evaluation of version 1", "Ran 18 clips x 3 modes. Added checkpoints and resume after a pause request; found "
     "that output was buffered, that stopping a task had killed the services, and that network drops failed some agents "
     "(added a retry and --retry-failed). Reviewed every refutation, relabelled four clips after viewing their frames, "
     "found three bugs, and introduced fair scoring and --rescore."),
    ("AURA-V2", "Created a separate copy with its own ports, environment and flow names. Added the cautious verifier, "
     "visibility facts and temperature 0; found and fixed empty answers from the vision model (in both versions); added "
     "gpt-oss-20b as a second backup after Gemini's free quota (20 requests per day) ran out; added the reality check at "
     "the user's request and fixed its one false positive."),
    ("Version 2.1", "Extended the guardrail to every alert of medium or above and added the 'confirmed incidents cannot go "
     "below the policy default' rule; re-ran only the six affected investigations. A dashboard running at the same time "
     "contaminated cost figures, so every model call is now tagged with its incident and the six runs were repeated."),
]
TABLE([["Step", "What was done"]] + [[a, b] for a, b in steps], [3.6, 13.4])

# ================================================================= 13. LIMITATIONS
H1("Limitations and future work")
B(["<b>Frame-level detection timing.</b> If the detector boxes an event late, the evidence frames miss it. Future work: "
   "keep a short buffer of frames from before the incident and give them to the verifier; add a temporal action model.",
   "<b>Weak classes.</b> The accident class fires on people near vehicles; the gun class misses small or partly hidden "
   "guns. More training data and per-class thresholds tuned on validation would help.",
   "<b>Small evaluation set.</b> 18 clips (13 real and 5 false incidents after the CV step) show the method and the trends, "
   "not statistically strong results.",
   "<b>Free API limits.</b> NIM's free tier queues requests under load; Gemini's free tier allows 20 requests per day "
   "for the flash model. The fallback chain keeps the system running but latency varies.",
   "<b>LLM variance.</b> The single agent's results changed between runs; the verifier is now deterministic, the other "
   "agents are not.",
   "<b>Reality-check precision.</b> The number and logic checks use text patterns and produce false positives (e.g. "
   "'over 3 frames', track-level peaks); they need tighter patterns or structured claims from the agents.",
   "<b>Human review.</b> Incidents marked needs_human_review are alerts today; a review queue in the dashboard would "
   "close the loop and feed past decisions back as history."])

# ================================================================= 14. V1 vs V2
H1("What is AURA-V and what is AURA-V2")
H2("AURA-V (version 1)")
P("AURA-V is the first complete system, in <font face='Consolas'>Projects\\AURA-V</font>. It contains everything "
  "described in chapters 3-9 except the reality check: the fine-tuned detector with tracking and the pose fall check, "
  "the Incident Manager, the MCP tool server, the agent team with dynamic, fixed and single modes, the Verification "
  "agent as an A2A service, the Langflow flows (AURA-V &lt;Role&gt;), the dashboard with captioning and the evaluation "
  "framework. Its evaluation exposed the problems that version 2 fixes. It runs on ports 8100 (MCP), 9001 (A2A) and "
  "8501 (dashboard). After its evaluation it received only the fixes needed to keep its demo working (the bug fixes in "
  "the CV/MCP code and the empty-answer fix for the vision model); its saved results were produced before those fixes.")
H2("AURA-V2 (version 2, final)")
P("AURA-V2 is the evaluated, corrected system, in <font face='Consolas'>Projects\\AURA-V2</font>, and the one to "
  "present. It keeps the whole AURA-V architecture and adds the changes below, each motivated by version 1's evaluation. "
  "It runs on ports 8200 (MCP), 9101 (A2A) and 8502 (dashboard) with its own environment, database, results and "
  "Langflow flow names (AURA-V2 &lt;Role&gt;), so both versions can run side by side.")
TABLE([["Area", "AURA-V (v1)", "AURA-V2 (v2.1)", "Why it changed"],
       ["Verifier rule", "refute when the VLM sees no incident", "refute only when a harmless explanation is clearly "
        "visible; small/blurry -> uncertain", "v1 refuted a possible gun at 320x240 with 0.95 confidence"],
       ["Visibility facts", "-", "frame resolution, box size, % of frame given to the verifier", "lets the verifier "
        "judge whether it can see anything"],
       ["Consistency", "verifier at normal temperature", "verifier and VLM at temperature 0", "opposite verdicts on "
        "the same fire"],
       ["Reality check", "-", "deterministic fact and rule checker before every alert", "agents mislabel evidence, "
        "misstate numbers and break decision rules"],
       ["Guardrail", "verification required for high/critical alerts", "required for every alert of medium or above",
        "unverified medium alerts let a climber and steam through"],
       ["Policy floor", "-", "a confirmed incident cannot go below the policy default", "a confirmed fall went out with "
        "no alert"],
       ["Persistence tool", "last 10 frames; pose falls ignored", "overall, best window and last window; pose falls count",
        "misled the verifier on falls and fires"],
       ["Fallback models", "NIM -> Gemini", "NIM -> gpt-oss-20b on NIM -> Gemini", "Gemini's free quota ran out"],
       ["Cost measurement", "time window", "every model call tagged with its incident", "a running dashboard "
        "contaminated the numbers"],
       ["Result: dynamic team", f"accuracy {f2(v1_sum['dynamic']['accuracy'])}, real {f2(v1_sum['dynamic']['acc_real'])}, "
        f"false {f2(v1_sum['dynamic']['acc_false_alarm'])}", f"accuracy {f2(v2_sum['dynamic']['accuracy'])}, real "
        f"{f2(v2_sum['dynamic']['acc_real'])}, false {f2(v2_sum['dynamic']['acc_false_alarm'])}", "-"],
       ["Result: fixed pipeline", f"accuracy {f2(v1_sum['fixed']['accuracy'])}, real {f2(v1_sum['fixed']['acc_real'])}, "
        f"false {f2(v1_sum['fixed']['acc_false_alarm'])}", f"accuracy {f2(v2_sum['fixed']['accuracy'])}, real "
        f"{f2(v2_sum['fixed']['acc_real'])}, false {f2(v2_sum['fixed']['acc_false_alarm'])}", "-"]],
      [2.6, 4.2, 5.2, 5.0], font_size=8)
CALLOUT("Summary",
        "AURA-V proved the architecture works end to end and, through its evaluation, showed where LLM agents go wrong. "
        "AURA-V2 is the same system made safer and more reliable: a cautious, deterministic verifier, a reality check on "
        "every claim, verification for every alert, and exact cost measurement - which made the dynamic team as accurate "
        "as the fixed pipeline at lower cost.")

# ================================================================= APPENDIX
H1("Appendix")
H2("Glossary")
TABLE([["Term", "Meaning"],
       ["MCP (Model Context Protocol)", "open standard for exposing tools and data to AI agents; any MCP client can call "
                                        "any MCP server"],
       ["A2A (Agent-to-Agent protocol)", "open standard for agents to discover each other (Agent Card) and exchange "
                                          "messages and tasks (here over JSON-RPC)"],
       ["Agent Card", "JSON document at /.well-known/agent-card.json describing an agent's skills and endpoint"],
       ["VLM", "vision-language model: answers questions about images"],
       ["YOLO11", "real-time object detector; 's' = small, 'n' = nano"],
       ["ByteTrack", "multi-object tracker that keeps an ID per object across frames"],
       ["OpenVINO", "Intel toolkit that runs neural networks efficiently on CPUs"],
       ["mAP@50", "mean average precision at 50% box overlap - the standard detection accuracy metric"],
       ["Persistence", "share of recent frames in which an object was detected"],
       ["Grounding", "share of cited evidence that actually exists"],
       ["Guardrail", "hard rule enforced in code regardless of what the agents say"],
       ["NIM", "NVIDIA Inference Microservices - NVIDIA's hosted model API (free developer tier)"]], [5, 12])
H2("Project structure (AURA-V2)")
CODE(r"""AURA-V2\
  cv\           detector.py  pose_fall.py  incident_manager.py  pipeline.py  captioner.py
  mcp_server\   server.py                    MCP tool server (10 tools)
  agents\       orchestrator.py  backends.py  mcp_tools.py  verifier_a2a.py  reality_check.py
  prompts\      team_former analysis evidence risk verification response report
                single_agent _rules           (one .md prompt per agent)
  core\         config.py  db.py  llm.py
  app\          streamlit_app.py             dashboard
  eval\         run_eval.py   clips\ (+ labels.csv)   results\ (CSVs, checkpoints, runs\)
  langflow\     exported flows               scripts\  setup, checks, unit test, services.ps1
  models\       aura_v_y11s_800_e100_best (.pt + OpenVINO)   yolo11n-pose (.pt + OpenVINO)
  data\         aura.db  evidence\  policies.json
  docs\         build_report.py  img\        this report
  run_demo.ps1  README.md  requirements.txt  .env (keys, not shared)""")
H2("Ports and services")
TABLE([["Service", "AURA-V", "AURA-V2"],
       ["MCP tool server", "127.0.0.1:8100/mcp", "127.0.0.1:8200/mcp"],
       ["A2A Verification agent", "127.0.0.1:9001", "127.0.0.1:9101"],
       ["Dashboard", "localhost:8501", "localhost:8502"],
       ["Langflow Desktop (shared)", "127.0.0.1:7860", "127.0.0.1:7860"],
       ["Langflow flows", "AURA-V &lt;Role&gt;", "AURA-V2 &lt;Role&gt;"]], [5, 6, 6])

# ---------------------------------------------------------------- build
doc = ReportDoc(OUT)
doc.multiBuild(story)
print(f"written {OUT}  ({OUT.stat().st_size / 1024:.0f} KB)")
