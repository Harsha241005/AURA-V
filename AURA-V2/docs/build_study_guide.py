"""Build "AURA-V: Project Report and Presentation Guide"  ->  Projects/AURA-V_Report.pdf

Every result number is read from the repository's files at build time. Anything not in the repo is written as
"NOT FOUND IN REPO: ..." via NF(), which also collects it for the Gaps section. Facts that were observed while
building the system but never saved to a file are marked with SESSION() and also listed as gaps.
Run (from AURA-V2):  .venv\Scripts\python.exe docs\build_study_guide.py
"""
import collections
import csv
import json
import re
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

import cv2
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
from reportlab.platypus.doctemplate import NextPageTemplate
from reportlab.platypus.tableofcontents import TableOfContents

V2 = Path(__file__).resolve().parents[1]
PROJ = V2.parent
V1 = PROJ / "AURA-V"
IMG = V2 / "docs" / "img"
OUT = PROJ / "AURA-V_Report.pdf"

# ================================================================ fonts / styles
FONTS = Path("C:/Windows/Fonts")
for name, file in (("Arial", "arial.ttf"), ("Arial-Bold", "arialbd.ttf"), ("Arial-Italic", "ariali.ttf"),
                   ("Consolas", "consola.ttf"), ("Consolas-Bold", "consolab.ttf")):
    pdfmetrics.registerFont(TTFont(name, str(FONTS / file)))
pdfmetrics.registerFontFamily("Arial", normal="Arial", bold="Arial-Bold", italic="Arial-Italic", boldItalic="Arial-Bold")
pdfmetrics.registerFontFamily("Consolas", normal="Consolas", bold="Consolas-Bold", italic="Consolas",
                              boldItalic="Consolas-Bold")
NAVY, TEAL, GREY = colors.HexColor("#1F3A5F"), colors.HexColor("#2A7F8F"), colors.HexColor("#5A6270")
LIGHT, RULE, RED = colors.HexColor("#F2F5F8"), colors.HexColor("#C9D2DC"), colors.HexColor("#B03A2E")
CV_C, AG_C, PR_C = colors.HexColor("#FDE2E2"), colors.HexColor("#DDF3E4"), colors.HexColor("#E1E8FA")
LLM_C, RC_C = colors.HexColor("#FFF1CC"), colors.HexColor("#EDE3FA")
ST = {
    "title": ParagraphStyle("t", fontName="Arial-Bold", fontSize=27, leading=33, textColor=NAVY, alignment=TA_CENTER),
    "sub": ParagraphStyle("s", fontName="Arial", fontSize=13, leading=18, textColor=GREY, alignment=TA_CENTER),
    "h1": ParagraphStyle("h1", fontName="Arial-Bold", fontSize=17, leading=22, textColor=NAVY, spaceBefore=4, spaceAfter=8),
    "h2": ParagraphStyle("h2", fontName="Arial-Bold", fontSize=12.8, leading=17, textColor=NAVY, spaceBefore=10,
                         spaceAfter=5),
    "h3": ParagraphStyle("h3", fontName="Arial-Bold", fontSize=10.6, leading=14, textColor=TEAL, spaceBefore=7, spaceAfter=3),
    "body": ParagraphStyle("b", fontName="Arial", fontSize=9.7, leading=14, spaceAfter=5),
    "bullet": ParagraphStyle("bl", fontName="Arial", fontSize=9.7, leading=13.6, leftIndent=14, bulletIndent=4, spaceAfter=2),
    "cell": ParagraphStyle("c", fontName="Arial", fontSize=8.3, leading=10.6),
    "cellb": ParagraphStyle("cb", fontName="Arial-Bold", fontSize=8.3, leading=10.6, textColor=colors.white),
    "cap": ParagraphStyle("cap", fontName="Arial-Italic", fontSize=8.4, leading=10.8, textColor=GREY, alignment=TA_CENTER,
                          spaceAfter=9),
    "code": ParagraphStyle("code", fontName="Consolas", fontSize=7.9, leading=10.2),
    "call": ParagraphStyle("call", fontName="Arial", fontSize=9.3, leading=13),
    "toc0": ParagraphStyle("toc0", fontName="Arial-Bold", fontSize=10, leading=15),
    "toc1": ParagraphStyle("toc1", fontName="Arial", fontSize=8.8, leading=12, leftIndent=14),
}


class Doc(BaseDocTemplate):
    def __init__(self, path):
        super().__init__(str(path), pagesize=A4, leftMargin=1.9 * cm, rightMargin=1.9 * cm, topMargin=2 * cm,
                         bottomMargin=1.9 * cm, title="AURA-V: Project Report and Presentation Guide", author="Harsha",
                         subject="MCP and A2A-Based Multi-Agent Architecture for Visual Incident Reasoning and Response")
        f = Frame(self.leftMargin, self.bottomMargin, self.width, self.height, id="f")
        self.addPageTemplates([PageTemplate("cover", [f], onPage=lambda c, d: None),
                               PageTemplate("body", [f], onPage=self._deco)])
        self.n = 0

    def beforeDocument(self):
        self.n = 0

    def _deco(self, c, d):
        c.saveState()
        c.setFont("Arial", 7.8)
        c.setFillColor(GREY)
        c.drawString(self.leftMargin, A4[1] - 1.25 * cm, "AURA-V: Project Report and Presentation Guide")
        c.drawRightString(A4[0] - self.rightMargin, A4[1] - 1.25 * cm, "CS3235 Working with LLMs  |  Computer Vision")
        c.setStrokeColor(RULE)
        c.line(self.leftMargin, A4[1] - 1.4 * cm, A4[0] - self.rightMargin, A4[1] - 1.4 * cm)
        c.drawCentredString(A4[0] / 2, 1.05 * cm, f"Page {d.page}")
        c.restoreState()

    def afterFlowable(self, fl):
        lvl = getattr(fl, "toc_level", None)
        if lvl is not None:
            key = f"k{self.n}"
            self.n += 1
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(fl.getPlainText(), key, level=lvl, closed=lvl > 0)
            self.notify("TOCEntry", (lvl, fl.getPlainText(), self.page, key))


story, GAPS, UNSURE = [], [], []


def NF(what):
    """NOT FOUND IN REPO marker (collected for the Gaps section)."""
    if what not in GAPS:
        GAPS.append(what)
    return f"<font color='#B03A2E'><b>NOT FOUND IN REPO:</b> {what}</font>"


def SESSION(what, label=None):
    """Observed while building the system, but not saved to any file in the repo."""
    entry = f"{label}: {what}" if label else what
    if entry not in UNSURE:
        UNSURE.append(entry)
    return f"{what} <font color='#8A5A00'><i>(observed during the build session; not stored in the repo)</i></font>"


def H1(t, num=True):
    story.append(CondPageBreak(5 * cm))
    p = Paragraph(t, ST["h1"])
    p.toc_level = 0
    story.append(p)


def H2(t):
    story.append(CondPageBreak(3 * cm))
    p = Paragraph(t, ST["h2"])
    p.toc_level = 1
    story.append(p)


def H3(t):
    story.append(Paragraph(t, ST["h3"]))


def P(t):
    story.append(Paragraph(t, ST["body"]))


def B(items):
    for i in items:
        story.append(Paragraph(i, ST["bullet"], bulletText="•"))
    story.append(Spacer(1, 3))


def CODE(t, width=17.2):
    tb = Table([[Preformatted(t.strip("\n"), ST["code"])]], colWidths=[width * cm])
    tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("BOX", (0, 0), (-1, -1), 0.5, RULE),
                            ("LEFTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 5),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
    story.append(tb)
    story.append(Spacer(1, 7))


def BOX(title, text, color=TEAL, bg="#EEF6F7"):
    tb = Table([[Paragraph(f"<b>{title}</b><br/>{text}", ST["call"])]], colWidths=[17.2 * cm])
    tb.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)), ("LINEBEFORE", (0, 0), (0, -1), 3, color),
                            ("LEFTPADDING", (0, 0), (-1, -1), 9), ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    story.append(tb)
    story.append(Spacer(1, 7))


def TABLE(rows, widths, fs=None, header=True):
    stl = ST["cell"] if fs is None else ParagraphStyle("x", parent=ST["cell"], fontSize=fs, leading=fs + 2.4)
    hdr = ST["cellb"] if fs is None else ParagraphStyle("y", parent=ST["cellb"], fontSize=fs, leading=fs + 2.4)
    data = [[c if not isinstance(c, str) else Paragraph(c, hdr if header and i == 0 else stl) for c in r]
            for i, r in enumerate(rows)]
    t = Table(data, colWidths=[w * cm for w in widths], repeatRows=1 if header else 0)
    cmd = [("GRID", (0, 0), (-1, -1), 0.4, RULE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
           ("LEFTPADDING", (0, 0), (-1, -1), 3.5), ("RIGHTPADDING", (0, 0), (-1, -1), 3.5),
           ("TOPPADDING", (0, 0), (-1, -1), 2.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.6)]
    if header:
        cmd.append(("BACKGROUND", (0, 0), (-1, 0), NAVY))
    cmd += [("BACKGROUND", (0, i), (-1, i), LIGHT) for i in range(2 if header else 1, len(data), 2)]
    t.setStyle(TableStyle(cmd))
    story.append(t)
    story.append(Spacer(1, 7))


def IMAGE(path, w_cm, caption):
    if not Path(path).exists():
        P(NF(f"image {Path(path).name}"))
        return
    iw, ih = ImageReader(str(path)).getSize()
    story.append(KeepTogether([Image(str(path), width=w_cm * cm, height=w_cm * cm * ih / iw), Spacer(1, 2),
                               Paragraph(caption, ST["cap"])]))


def FIG(drawing, caption):
    story.append(KeepTogether([drawing, Paragraph(caption, ST["cap"])]))


# ================================================================ diagram helpers
def box(d, x, y, w, h, lines, fill, size=7.4, bold=True):
    d.add(Rect(x, y, w, h, rx=5, ry=5, fillColor=fill, strokeColor=GREY, strokeWidth=0.7))
    n = len(lines)
    for i, ln in enumerate(lines):
        d.add(String(x + w / 2, y + h / 2 + (n / 2 - i - 0.75) * (size + 2.1), ln,
                     fontName="Arial-Bold" if (i == 0 and bold) else "Arial", fontSize=size, textAnchor="middle"))


def arrow(d, x1, y1, x2, y2, color=GREY, dash=None, label=None, w=1, lx=3, ly=3):
    import math
    d.add(Line(x1, y1, x2, y2, strokeColor=color, strokeWidth=w, strokeDashArray=dash))
    a = math.atan2(y2 - y1, x2 - x1)
    d.add(Polygon([x2, y2, x2 - 5 * math.cos(a - 0.4), y2 - 5 * math.sin(a - 0.4), x2 - 5 * math.cos(a + 0.4),
                   y2 - 5 * math.sin(a + 0.4)], fillColor=color, strokeColor=color))
    if label:
        d.add(String((x1 + x2) / 2 + lx, (y1 + y2) / 2 + ly, label, fontName="Arial-Bold", fontSize=6.6, fillColor=color))


def poly(d, pts, color=GREY, dash=None):
    for (a, b), (c, e) in zip(pts, pts[1:]):
        d.add(Line(a, b, c, e, strokeColor=color, strokeWidth=1, strokeDashArray=dash))


def architecture():
    d = Drawing(17.2 * cm, 11.3 * cm)
    box(d, 4, 252, 78, 50, ["Camera / clip", "webcam, mp4, webm"], CV_C)
    box(d, 100, 246, 122, 62, ["CV pipeline  [CV]", "YOLO11s fine-tuned (6 classes)", "ByteTrack tracking",
                               "YOLO11n-pose fall check", "OpenVINO on CPU"], CV_C)
    box(d, 240, 246, 114, 62, ["Incident Manager  [CV]", "persistence rules", "fire+smoke / pose fusion",
                               "evidence frames", "open > ready > closed"], CV_C)
    box(d, 372, 252, 110, 50, ["SQLite store", "events, incidents, messages,", "alerts, tool calls, usage"], PR_C)
    arrow(d, 82, 277, 100, 277)
    arrow(d, 222, 277, 240, 277)
    arrow(d, 354, 277, 372, 277)
    box(d, 120, 160, 142, 58, ["Orchestrator  [LLM]", "dynamic | fixed | single", "A2A-style message bus",
                               "guardrail + failure recovery"], AG_C)
    arrow(d, 296, 246, 212, 218, label="incident ready")
    box(d, 4, 160, 100, 58, ["Team Former [LLM]", "picks specialists", "+ one question each"], AG_C)
    arrow(d, 120, 189, 104, 189)
    box(d, 278, 160, 96, 58, ["Reality check", "deterministic fact +", "rule checker"], RC_C)
    arrow(d, 262, 189, 278, 189)
    box(d, 390, 160, 92, 58, ["Response -> Alert", "Report agent", "report + citations"], AG_C)
    arrow(d, 374, 189, 390, 189)
    box(d, 4, 70, 128, 56, ["Specialist agents [LLM]", "Analysis  Evidence  Risk", "(Langflow flows or direct)"], AG_C)
    box(d, 146, 70, 110, 56, ["Verification agent", "separate A2A service", "JSON-RPC + Agent Card"], AG_C)
    box(d, 270, 70, 108, 56, ["MCP tool server", "10 tools: frames, tracks,", "persistence, VLM, policy..."], PR_C)
    box(d, 392, 70, 90, 56, ["NVIDIA NIM API", "Nemotron 3.5 LLM", "+ Nemotron VL", "backup: gpt-oss,", "Gemini"],
        LLM_C, size=6.4)
    arrow(d, 150, 160, 80, 126)
    arrow(d, 201, 160, 201, 126, color=RED, dash=[3, 2], label="A2A", w=1.4)
    poly(d, [(68, 70), (68, 57), (302, 57)], color=TEAL)
    arrow(d, 302, 57, 302, 70, color=TEAL)
    d.add(String(170, 59.5, "MCP tool calls", fontName="Arial-Bold", fontSize=6.6, fillColor=TEAL))
    arrow(d, 256, 98, 270, 98, color=TEAL)
    arrow(d, 378, 98, 392, 98, dash=[1, 2])
    poly(d, [(383, 252), (383, 136)], dash=[2, 2])
    arrow(d, 383, 136, 374, 126, dash=[2, 2])
    box(d, 4, 4, 478, 40, ["Streamlit dashboard (app/streamlit_app.py)",
                           "Overview | Live (video, incidents, live agent chat, captions) | Agent Room (team graph + A2A chat)"
                           " | Report | Evaluation"], colors.HexColor("#F4F4F4"), size=7)
    return d


def workflow():
    d = Drawing(17.2 * cm, 7.6 * cm)
    steps = [("1 Read frame", "OpenCV, stride N", CV_C), ("2 Detect + track", "YOLO11s + ByteTrack", CV_C),
             ("3 Pose fall check", "YOLO11n-pose", CV_C), ("4 Incident Manager", "open / ready / close", CV_C),
             ("5 Team Former", "chooses specialists", AG_C), ("6 Round 1 (parallel)", "specialists + A2A verify", AG_C),
             ("7 Questions", "recruit, answer, revise", AG_C), ("8 Response", "decision + guardrail", AG_C),
             ("9 Reality check", "facts + rules", RC_C), ("10 Alert", "MCP create_alert", LLM_C),
             ("11 Report agent", "Markdown + citations", AG_C), ("12 Dashboard", "Agent Room, Report", PR_C)]
    for i, (a, b, c) in enumerate(steps):
        row, col = divmod(i, 4)
        x = 4 + col * 121 if row % 2 == 0 else 4 + (3 - col) * 121
        y = 160 - row * 70
        box(d, x, y, 105, 44, [a, b], c)
        if col:
            if row % 2 == 0:
                arrow(d, x - 16, y + 22, x, y + 22)
            else:
                arrow(d, x + 121, y + 22, x + 105, y + 22)
    arrow(d, 4 + 3 * 121 + 52, 160, 4 + 3 * 121 + 52, 134)
    arrow(d, 56, 90, 56, 64)
    d.add(String(4, 210, "CV side (red) produces the incident; LLM side (green) investigates it.", fontName="Arial-Italic",
                 fontSize=7.2, fillColor=GREY))
    return d


def dataflow():
    d = Drawing(17.2 * cm, 6.4 * cm)
    box(d, 4, 120, 92, 50, ["Video frames", "pixels"], CV_C)
    box(d, 120, 120, 104, 50, ["events table", "class, conf, track,", "box, evidence path"], PR_C)
    box(d, 248, 120, 104, 50, ["incidents table", "type, status, signals,", "team, severity, report"], PR_C)
    box(d, 376, 120, 106, 50, ["data/evidence/", "annotated JPEGs", "(VLM input)"], PR_C)
    arrow(d, 96, 145, 120, 145, label="detector")
    arrow(d, 224, 145, 248, 145, label="rules")
    poly(d, [(172, 170), (172, 180), (429, 180)], color=GREY)
    arrow(d, 429, 180, 429, 170)
    box(d, 120, 36, 104, 50, ["MCP tools", "read events, frames,", "policies; write alerts"], PR_C)
    box(d, 248, 36, 104, 50, ["Agents", "JSON findings,", "decision, report"], AG_C)
    box(d, 376, 36, 106, 50, ["messages / alerts /", "llm_usage / tool_calls", "tables"], PR_C)
    box(d, 4, 36, 92, 50, ["policies.json", "safety rules"], LLM_C)
    arrow(d, 172, 120, 172, 86)
    arrow(d, 300, 120, 300, 86)
    arrow(d, 224, 61, 248, 61, label="tool results")
    arrow(d, 352, 61, 376, 61, label="log")
    arrow(d, 96, 61, 120, 61)
    d.add(String(4, 12, "Everything is one SQLite file (data/aura.db, WAL mode) shared by the dashboard, the MCP server, "
                        "the A2A verifier and the evaluation.", fontName="Arial-Italic", fontSize=7.2, fillColor=GREY))
    return d


def lifecycle():
    d = Drawing(17.2 * cm, 3.3 * cm)
    x = 4
    for i, (s, c) in enumerate([("no incident", "#EEEEEE"), ("open", "#FDE2E2"), ("ready", "#FFF1CC"),
                                ("investigating", "#DDF3E4"), ("investigated", "#E1E8FA")]):
        box(d, x, 40, 84, 32, [s], colors.HexColor(c))
        if i:
            arrow(d, x - 14, 56, x, 56)
        x += 98
    for j, (a, b) in enumerate([("in 4 of last 10", "frames"), ("3 evidence frames", "or 20 frames"),
                                ("orchestrator", "starts team"), ("report + alert", "stored")]):
        d.add(String(90 + j * 98, 26, a, fontName="Arial", fontSize=6.5, textAnchor="middle", fillColor=GREY))
        d.add(String(90 + j * 98, 17, b, fontName="Arial", fontSize=6.5, textAnchor="middle", fillColor=GREY))
    d.add(String(120, 82, "closed = family absent for 40 processed frames (any time after 'open')",
                 fontName="Arial-Italic", fontSize=7, fillColor=GREY))
    return d


def bars(rows, title):
    d = Drawing(17.2 * cm, 6.1 * cm)
    ms = [("accuracy", "#1F3A5F", "overall accuracy"), ("acc_real", "#2A7F8F", "real incidents caught"),
          ("acc_false_alarm", "#E39B3A", "false alarms rejected")]
    d.add(String(4, 164, title, fontName="Arial-Bold", fontSize=8.3, fillColor=NAVY))
    y = 146
    for r in rows:
        d.add(String(4, y - 14, r["label"], fontName="Arial", fontSize=7.4))
        for j, (m, c, _) in enumerate(ms):
            v = float(r[m] or 0)
            d.add(Rect(120, y - 6 - j * 8, 300 * v, 6.4, fillColor=colors.HexColor(c), strokeColor=None))
            d.add(String(123 + 300 * v, y - 5.5 - j * 8, f"{v:.2f}", fontName="Arial", fontSize=6.3))
        y -= 31
    for k_, (m, c, n) in enumerate(ms):
        d.add(Rect(120 + k_ * 112, 4, 8, 6, fillColor=colors.HexColor(c), strokeColor=None))
        d.add(String(131 + k_ * 112, 4.5, n, fontName="Arial", fontSize=6.7))
    return d


# ================================================================ data from the repo
def rcsv(p):
    with open(p, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def jl(p):
    return [json.loads(x) for x in Path(p).read_text(encoding="utf-8").splitlines() if x.strip()]


def f2(x):
    try:
        return f"{float(x):.2f}"
    except (TypeError, ValueError):
        return "-"


def kt(x):
    try:
        return f"{float(x) / 1000:.1f}k"
    except (TypeError, ValueError):
        return "-"


RES2 = V2 / "eval/results"
det = json.loads((RES2 / "detector_metrics.json").read_text(encoding="utf-8"))
ck = json.loads((V2 / "docs/checkpoint_record.json").read_text(encoding="utf-8"))
ta, tm, tr = ck["train_args"], ck["train_metrics"], ck["train_results"]
best_i = max(range(len(tr["epoch"])), key=tr["metrics/mAP50-95(B)"].__getitem__)
best_ep, n_ep, train_h = int(tr["epoch"][best_i]), len(tr["epoch"]), tr["time"][-1] / 3600
labels = rcsv(V2 / "eval/clips/labels.csv")
cv_rows, cv_sum = rcsv(RES2 / "incident_eval.csv"), rcsv(RES2 / "incident_eval_summary.csv")[0]
v1s = {r["mode"]: r for r in rcsv(V1 / "eval/results/agent_eval_summary.csv")}
v2s = {r["mode"]: r for r in rcsv(RES2 / "agent_eval_summary.csv")}
v2rows = rcsv(RES2 / "agent_eval.csv")
partA = jl(RES2 / "progress_partA.jsonl")
partB = jl(RES2 / "progress_partB.jsonl")
rc_checks = sum(r.get("rc_checks") or 0 for r in partB)
rc_fixes = sum(r.get("rc_corrections") or 0 for r in partB)
rc_types = collections.Counter()
for f in (RES2 / "runs").glob("*.json"):
    rep = json.loads(f.read_text(encoding="utf-8")).get("report", "")
    if "### Reality check" in rep:
        rc_types.update(m.group(1) for m in re.finditer(r"- \*\*\w+\*\* \((\w+)\):", rep.split("### Reality check")[-1]))
policies = json.loads((V2 / "data/policies.json").read_text(encoding="utf-8"))
n_real = sum(1 for r in v2rows if r["mode"] == "fixed" and r["incident_is_real"] == "1")
n_false = sum(1 for r in v2rows if r["mode"] == "fixed" and r["incident_is_real"] == "0")
ex_a = next(r for r in partA if "fall_2" in r["clip"])
ex = json.loads((RES2 / "runs" / f"inc{ex_a['main_incident']}_dynamic.json").read_text(encoding="utf-8"))


def ver(pkg):
    try:
        return version(pkg)
    except PackageNotFoundError:
        return "?"


# original filenames of the user clips (matched by exact byte size against test_clips.zip; saved in docs/)
orig = {k: v for k, v in json.loads((V2 / "docs/clip_sources.json").read_text(encoding="utf-8")).items()
        if not k.startswith("_")}
clipinfo = {}
for p in sorted((V2 / "eval/clips").rglob("*")):
    if p.is_file() and p.suffix.lower() in (".mp4", ".webm", ".ogv"):
        c = cv2.VideoCapture(str(p))
        fps, n = c.get(cv2.CAP_PROP_FPS) or 0, c.get(cv2.CAP_PROP_FRAME_COUNT)
        clipinfo[p.relative_to(V2 / "eval/clips").as_posix()] = (
            f"{int(c.get(3))}x{int(c.get(4))}", f"{n / fps:.0f}" if fps and n > 0 else "?", f"{fps:.0f}" if fps else "?")
        c.release()
evaluated = {r["clip"] for r in cv_rows}


def source_of(clip):
    if clip.startswith("commons/"):
        return "Wikimedia Commons (downloaded during the build)"
    o = orig.get(clip) or ""
    if o.startswith("mixkit-"):
        return "name suggests Mixkit"
    if re.match(r"^\d+-uhd_", o):
        return "name pattern typical of Pexels"
    return "title-style name (Wikimedia-Commons-like)" if o else "unknown"


# ================================================================ COVER + TOC
story.append(Spacer(1, 3.6 * cm))
story.append(Paragraph("AURA-V", ST["title"]))
story.append(Spacer(1, 0.2 * cm))
story.append(Paragraph("Project Report and Presentation Guide", ParagraphStyle("t2", parent=ST["title"], fontSize=19,
                                                                               leading=24)))
story.append(Spacer(1, 0.5 * cm))
story.append(Paragraph("MCP and A2A-Based Multi-Agent Architecture for Visual Incident Reasoning and Response", ST["sub"]))
story.append(Spacer(1, 1.6 * cm))
cv_ = Table([[Paragraph("A study report written from the repository itself: every number comes from a file in the repo. "
                        "Anything that is not in the repo is marked <font color='#B03A2E'><b>NOT FOUND IN REPO</b></font> "
                        "and collected in the last section.", ST["call"])]], colWidths=[13.5 * cm])
cv_.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("BOX", (0, 0), (-1, -1), 0.6, RULE),
                         ("LEFTPADDING", (0, 0), (-1, -1), 11), ("TOPPADDING", (0, 0), (-1, -1), 9),
                         ("BOTTOMPADDING", (0, 0), (-1, -1), 9)]))
cv_.hAlign = "CENTER"
story.append(cv_)
story.append(Spacer(1, 2.4 * cm))
mt = Table([[Paragraph(f"<b>{a}</b>", ST["cell"]), Paragraph(b, ST["cell"])] for a, b in [
    ("Courses", "CS3235 Working with Large Language Models  +  Computer Vision"),
    ("Author", "Harsha"), ("Final code", "Projects\\AURA-V2 (version 2, used in this guide)<br/>"
                                         "Projects\\AURA-V (version 1, kept for comparison)"),
    ("Report file", "Projects\\AURA-V_Report.pdf (built by AURA-V2\\docs\\build_study_guide.py)")]],
           colWidths=[3 * cm, 11.5 * cm])
mt.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, RULE), ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
mt.hAlign = "CENTER"
story.append(mt)
story.append(NextPageTemplate("body"))
story.append(PageBreak())
story.append(Paragraph("Contents", ST["h1"]))
toc = TableOfContents()
toc.levelStyles = [ST["toc0"], ST["toc1"]]
story.append(toc)
story.append(PageBreak())

# ================================================================ 1 OVERVIEW
H1("1. Project overview")
H2("1.1 The problem and the motivation")
P("CCTV systems today mostly <i>detect</i>: they draw a box around a gun or a flame. They do not understand an incident "
  "as a sequence of events, they do not check whether a detection is a false alarm (a fireplace is also 'fire'), and they "
  "cannot explain a decision. Sending a whole video to a chatbot is not reliable either, because a <b>large language model "
  "(LLM)</b> - an AI model that reads and writes text - has no precise timing, no way to fetch evidence and no way to verify "
  "itself.")
H2("1.2 The objective")
P("Build a system that watches video, detects five kinds of incident - <b>fire/smoke, falls, guns, knives and vehicle "
  "accidents</b> - and then lets a <b>team of AI agents</b> investigate each incident, check it, decide on a response and "
  "write an evidence-based report. Also measure whether a <i>dynamically formed</i> team works better than a fixed "
  "pipeline or a single agent.")
H2("1.3 The idea in simple words")
P("Think of a control room. A camera operator (the <b>computer-vision</b> part) notices something and opens a case. A "
  "supervisor (the <b>Team Former</b>) decides who should look at it. An analyst describes what happened, an evidence "
  "officer checks how solid the footage is, a risk officer judges how dangerous it is, and an independent inspector (the "
  "<b>Verification agent</b>) looks again to catch false alarms. A response officer decides the alert, and a clerk writes "
  "the report. In AURA-V each of these people is an <b>agent</b> - an LLM given a role, instructions and tools.")
H2("1.4 Why multi-agent, MCP and A2A")
B(["<b>Why several agents?</b> Each agent has a small, focused job and prompt, so it is easier to control and test; agents "
   "can disagree and question each other, which exposes mistakes; and a team can be sized to the incident (fewer agents = "
   "fewer tokens).",
   "<b>MCP - Model Context Protocol</b> is an open standard for giving AI agents access to <i>tools</i> (functions that "
   "fetch data or do actions). AURA-V puts every tool (evidence frames, tracks, policies, alerts...) behind one MCP server, "
   "so any agent runtime - Python or Langflow - uses the same tools the same way, and every call is logged.",
   "<b>A2A - Agent-to-Agent protocol</b> is an open standard for <i>agents talking to other agents</i>: an agent publishes "
   "an 'Agent Card' describing its skills, and others send it messages. AURA-V runs the Verification agent as a separate "
   "A2A service, so it is independent of the team it checks.",
   "<b>In one line:</b> MCP = agent-to-tool, A2A = agent-to-agent."])
H2("1.5 Which parts belong to which course")
TABLE([["Course", "Components", "Files"],
       ["<b>Computer Vision</b>", "fine-tuned YOLO11s detector (6 classes), training on Kaggle, ByteTrack tracking, pose-based "
        "fall detection, OpenVINO CPU optimisation, Incident Manager (persistence rules, fusion, evidence frames), video "
        "pipeline, scene captioning input, detection evaluation (Part A)", "cv/*, models/*, scripts/phase1_check.py, "
        "eval/run_eval.py (Part A)"],
       ["<b>CS3235 LLMs</b>", "LLM/VLM client and model selection, 7 agent prompts, orchestrator (dynamic/fixed/single), "
        "MCP tool server, A2A verification service, Langflow flows, reality check, agent evaluation (Part B)",
        "core/llm.py, agents/*, prompts/*, mcp_server/*, langflow/*, eval/run_eval.py (Part B)"],
       ["<b>Shared</b>", "SQLite store, configuration, Streamlit dashboard, vision-language model (images in, text out)",
        "core/db.py, core/config.py, app/*, cv/captioner.py"]], [3, 9.2, 5])
H2("1.6 Two versions")
P("<b>AURA-V</b> (folder AURA-V) is the first complete system. Its evaluation showed specific problems, which "
  "<b>AURA-V2</b> (folder AURA-V2) fixes: a more careful verifier, a deterministic 'reality check' on agent claims, "
  "verification required for every alert, and exact cost measurement. AURA-V2 is the final version and the subject of this "
  "guide; differences are pointed out where they matter. Both can run at the same time (different ports).")

# ================================================================ 2 STACK
H1("2. Technology stack")
H2("2.1 Libraries and frameworks (versions from the AURA-V2 environment)")
TABLE([["Library", "Version", "Used for", "Side"],
       ["Python", "3.11.0", "language", "both"],
       ["ultralytics", ver("ultralytics"), "YOLO11 detector, pose model, ByteTrack, training/export", "CV"],
       ["torch / torchvision", f"{ver('torch')} / {ver('torchvision')}", "neural-network runtime (CPU build)", "CV"],
       ["openvino", ver("openvino"), "fast CPU inference of the exported models", "CV"],
       ["opencv-python", ver("opencv-python"), "reading video/webcam, drawing boxes, saving JPEGs", "CV"],
       ["lap", ver("lap"), "assignment solver used by ByteTrack", "CV"],
       ["supervision", ver("supervision"), "installed (listed in requirements) but not imported by the final code", "CV"],
       ["openai", ver("openai"), "client for NVIDIA NIM (OpenAI-compatible API)", "LLM"],
       ["google-genai", ver("google-genai"), "client for the Gemini backup", "LLM"],
       ["mcp", ver("mcp"), "MCP server (MCPServer) and client", "LLM"],
       ["a2a-sdk", ver("a2a-sdk"), "A2A server (Agent Card, JSON-RPC) and client", "LLM"],
       ["httpx", ver("httpx"), "HTTP calls to Langflow's REST API", "LLM"],
       ["streamlit", ver("streamlit"), "dashboard", "shared"],
       ["pandas / plotly", f"{ver('pandas')} / {ver('plotly')}", "evaluation tables (plotly unused by the final code)", "shared"],
       ["python-dotenv", ver("python-dotenv"), "loads settings and keys from .env", "shared"],
       ["Langflow Desktop", SESSION("1.12.6", "Langflow Desktop version (read from its API during the build)"),
        "visual agent flows (separate desktop app)", "LLM"]],
      [3.4, 3.5, 8.3, 2])
H2("2.2 Models")
TABLE([["Model", "What it is", "Where it runs", "Used by"],
       ["aura_v_y11s_800_e100_best.pt", "YOLO11s fine-tuned on 6 classes (section 4)", "local CPU, OpenVINO (free)",
        "Detector"],
       ["yolo11n-pose.pt", "pretrained Ultralytics pose model, 17 body keypoints", "local CPU, OpenVINO (free)",
        "fall monitor"],
       ["ByteTrack", "tracking algorithm (no weights)", "local", "Detector"],
       [f"{'nvidia/nemotron-3.5-lightning-30b-a3b'}", "main LLM for every agent; 'thinking' switched off",
        "NVIDIA NIM cloud API, free tier - needs NVIDIA_API_KEY", "all agents"],
       ["nvidia/nemotron-3.5-super-vl-120b-a12b", "vision-language model (VLM): answers questions about images",
        "NVIDIA NIM, needs NVIDIA_API_KEY", "vlm_describe tool, captions"],
       ["openai/gpt-oss-20b", "backup LLM when Nemotron is slow (V2 only)", "NVIDIA NIM, same key", "all agents (fallback)"],
       ["gemini-3.5-flash", "last-resort backup LLM and VLM", "Google Gemini API, free tier - needs GEMINI_API_KEY",
        "fallback"]], [5, 5.2, 4.5, 2.5])
P("The model names come from AURA-V2's <font face='Consolas'>.env</font> and <font face='Consolas'>core/config.py</font> "
  "(NIM_LLM_MODEL, NIM_VLM_MODEL, NIM_BACKUP_LLM_MODEL, GEMINI_MODEL). Every agent uses the same LLM chain; there is no "
  "per-agent model. The Verification agent is the only one run at temperature 0 (fully deterministic).")
H2("2.3 Free vs keyed, local vs cloud")
TABLE([["Setting (.env)", "Purpose", "Needed?"],
       ["NVIDIA_API_KEY", "NVIDIA NIM free developer key (LLM, VLM, backup LLM)", "yes - for all agents"],
       ["GEMINI_API_KEY", "Gemini free tier, last fallback", "optional"],
       ["LANGFLOW_API_KEY", "local key created in Langflow Desktop", "only for the Langflow backend"],
       ["NIM_LLM_MODEL, NIM_VLM_MODEL, GEMINI_MODEL", "model names", "defaults in config.py"],
       ["AGENT_BACKEND, LANGFLOW_URL, FLOW_PREFIX", "direct or Langflow agents; flow names 'AURA-V2 &lt;Role&gt;'", "defaults"],
       ["MCP_PORT, A2A_VERIFIER_PORT, STREAMLIT_PORT", "8200 / 9101 / 8502 for AURA-V2", "defaults"],
       ["DETECT_IMGSZ, DETECT_CONF", "detector input size 640, base confidence 0.35", "defaults"]], [5.6, 8.2, 3.4])
P("Everything on the computer-vision side is free and runs locally without internet. The agents need internet and the "
  "NVIDIA key. Keys live only in <font face='Consolas'>.env</font>, which must never be shared.")

# ================================================================ 3 DATASET
H1("3. Dataset")
H2("3.1 Training dataset (detector)")
P("The detector was trained on Kaggle. The only record of the training data in the repo is what the model checkpoint "
  "stores: the class list, the dataset path <font face='Consolas'>" + ta["data"] + "</font> and the training arguments.")
TABLE([["Item", "What the repo shows"],
       ["Final classes and IDs", "0 fire, 1 smoke, 2 accident, 3 fall, 4 gun, 5 knife (from the checkpoint)"],
       ["Source datasets (names, links, licences)", NF("source dataset names, links and licences (Kaggle notebook and "
                                                       "data.yaml are not in the repo)")],
       ["Image and instance counts", NF("number of images and labelled objects, overall and per source")],
       ["Original classes and class mapping", NF("original class names of each source and how they were mapped to the "
                                                 "6 classes") + " (the run used <font face='Consolas'>cls_remap="
                                                 + ta["cls_remap"] + "</font>)"],
       ["Merging and cleaning", NF("how the sources were merged, de-duplicated and cleaned")],
       ["Split (train / val / test)", "training used split <font face='Consolas'>" + ta["split"] + "</font> for "
        "validation; " + NF("train / validation / test image counts")],
       ["Per-class instance counts and balancing", NF("per-class counts and any class-imbalance handling")],
       ["Known data issues", NF("data-quality notes from the dataset preparation")]], [5.2, 12])
H3("Augmentation (recorded in the checkpoint's training arguments)")
P("<b>Augmentation</b> means randomly changing training images so the model sees more variety. Values used:")
TABLE([["Setting", "Value", "Meaning"],
       ["hsv_h / hsv_s / hsv_v", f"{ta['hsv_h']} / {ta['hsv_s']} / {ta['hsv_v']}", "random hue, saturation, brightness changes"],
       ["translate / scale", f"{ta['translate']} / {ta['scale']}", "shift the image up to 10%, zoom in/out up to 50%"],
       ["fliplr / flipud", f"{ta['fliplr']} / {ta['flipud']}", "mirror left-right half the time; never upside-down"],
       ["mosaic, close_mosaic", f"{ta['mosaic']}, last {ta['close_mosaic']} epochs off",
        "combine 4 images into one; switched off for the final 10 epochs"],
       ["mixup / cutmix / copy_paste", f"{ta['mixup']} / {ta['cutmix']} / {ta['copy_paste']}", "not used"],
       ["degrees / shear / perspective", f"{ta['degrees']} / {ta['shear']} / {ta['perspective']}", "no rotation or warping"],
       ["auto_augment, erasing", f"{ta['auto_augment']}, {ta['erasing']}", "RandAugment policy; randomly erase patches "
                                                                         "(mainly a classification setting)"]],
      [4.2, 3.6, 9.4])
H2("3.2 Evaluation clips (end-to-end testing)")
P(f"<font face='Consolas'>eval/clips/</font> holds {len(clipinfo)} video files; {len(evaluated)} were evaluated. The 16 "
  "user-collected clips were renamed; their original names were recovered from <font face='Consolas'>test_clips.zip</font> "
  "by matching exact file sizes (saved in <font face='Consolas'>docs/clip_sources.json</font>; the zip itself has since been "
  "removed from the folder). Ground truth is in <font face='Consolas'>eval/clips/labels.csv</font> (real emergency = 1).")
rows = [["Clip (renamed)", "Original file name", "Source", "Size, length", "Label", "Real"]]
lab = {r["clip"]: r for r in labels}
for clip, (res, dur, fps) in clipinfo.items():
    o = "(downloaded directly)" if clip.startswith("commons/") else (orig.get(clip) or "-")
    lb = lab.get(clip, {})
    rows.append([clip.split("/")[-1] + ("" if clip in evaluated else " <b>(not evaluated)</b>"), o.replace("_", " "),
                 source_of(clip), f"{res}, {dur} s", lb.get("expected_type", "-"),
                 {"1": "yes", "0": "<b>no</b>"}.get(lb.get("is_real", ""), "-")])
TABLE(rows, [3.3, 5.6, 3.2, 2.5, 1.5, 1.1], fs=7.2)
B(["<b>Licences:</b> " + NF("licence and download link of each user-collected clip (only the file names are known)"),
   "<b>Four 'dangerous-looking' clips are not emergencies</b> - checked by viewing their frames: the home fireplace, "
   "steam from a cooling tower (smoke_2), a forensic investigator bagging a knife (knife_2) and a roped rock climber "
   "(fall_2). They test whether the system can reject false alarms.",
   "<b>fire_4.ogv and fire_5.ogv were never evaluated</b>: eval/run_eval.py only accepts .mp4 .webm .avi .mov .mkv.",
   "<b>Event start times</b> for user clips are not labelled (0 s), so 'delay' for them means time to first detection.",
   "User-clip labels other than the four above were taken from the folder/file names and not checked frame by frame."])

# ================================================================ 4 TRAINING
H1("4. Training process")
H2("4.1 Model and platform")
TABLE([["Item", "Value (from the checkpoint)"],
       ["Base model", f"{ta['model']} - YOLO11 'small', pretrained on COCO, then fine-tuned (pretrained={ta['pretrained']})"],
       ["Run name", ta["name"] + "  (YOLO11s, 800 px, 100 epochs)"],
       ["Platform", f"Kaggle (paths /kaggle/working/...), device '{ta['device']}' = first GPU, mixed precision amp={ta['amp']}"],
       ["GPU model", NF("which GPU Kaggle provided")],
       ["Training date", ck["date"][:10]],
       ["Ultralytics version", ck["version"]],
       ["Training time", f"{train_h:.2f} hours for {n_ep} epochs (last 'time' value in the history)"]], [4, 13.2])
H2("4.2 Hyperparameters")
TABLE([["Hyperparameter", "Value", "Plain meaning"],
       ["epochs / patience", f"{ta['epochs']} / {ta['patience']}", "max passes over the data; stop if no improvement for "
                                                                    "25 epochs (early stopping)"],
       ["imgsz", ta["imgsz"], "images resized to 800 px for training (live inference uses 640 for speed)"],
       ["batch", ta["batch"], "images per training step"],
       ["optimizer", ta["optimizer"], "the weight-update method recorded by Ultralytics ('MuSGD'; see gaps for its details)"],
       ["lr0 / lrf", f"{ta['lr0']} / {ta['lrf']}", "start learning rate, final = lr0 x lrf (linear decay; cos_lr="
                                                   f"{ta['cos_lr']})"],
       ["momentum / weight_decay", f"{ta['momentum']} / {ta['weight_decay']}", "smoothing of updates / penalty on large weights"],
       ["warmup_epochs", ta["warmup_epochs"], "learning rate ramps up during the first 3 epochs"],
       ["box / cls / dfl loss weights", f"{ta['box']} / {ta['cls']} / {ta['dfl']}", "how much box position, class and "
                                                                                 "box-edge errors count"],
       ["seed / deterministic", f"{ta['seed']} / {ta['deterministic']}", "repeatable training"],
       ["save_period", ta["save_period"], "checkpoint every 5 epochs"]], [4, 2.8, 10.4])
H2("4.3 Runs")
P(f"The repo contains <b>one</b> trained model, from run <font face='Consolas'>{ta['name']}</font>. It ran {n_ep} of 100 "
  f"epochs: the best validation score was at epoch {best_ep}, and training stopped {ta['patience']} epochs later ({best_ep} + "
  f"{ta['patience']} = {best_ep + int(ta['patience'])}), exactly as early stopping is meant to work. The saved "
  "<font face='Consolas'>best.pt</font> is the epoch-" + str(best_ep) + " model. " +
  NF("any other training runs, what was changed between them and why"))
P("After training, the model was exported to OpenVINO at 640 px for the CPU (scripts/phase1_check.py). It is used at "
  "640 px although it was trained at 800 px - a speed choice (24 FPS on CPU); its accuracy at 640 px was not measured.")

# ================================================================ 5 METRICS
H1("5. Metrics and results")
H2("5.1 What the metrics mean")
TABLE([["Metric", "Plain-language meaning"],
       ["IoU (intersection over union)", "how much a predicted box overlaps the true box (0 = no overlap, 1 = perfect)"],
       ["Precision", "of everything the model flagged, how much was right (few false alarms = high precision)"],
       ["Recall", "of everything that was really there, how much the model found (few misses = high recall)"],
       ["AP (average precision)", "the area under the precision-recall curve for one class: one number for 'how good'"],
       ["mAP@50", "AP averaged over classes, counting a box as correct if IoU is at least 0.5 (loose boxes allowed)"],
       ["mAP@50-95", "the same averaged over IoU thresholds 0.50 to 0.95 - rewards tight, precise boxes; always lower"]],
      [4.6, 12.6])
H2("5.2 Detector results (validation set, best epoch)")
TABLE([["Precision", "Recall", "mAP@50", "mAP@50-95", "val box / cls / dfl loss"],
       [f"{tm['metrics/precision(B)']:.4f}", f"{tm['metrics/recall(B)']:.4f}", f"{tm['metrics/mAP50(B)']:.4f}",
        f"{tm['metrics/mAP50-95(B)']:.4f}", f"{tm['val/box_loss']:.3f} / {tm['val/cls_loss']:.3f} / {tm['val/dfl_loss']:.3f}"]],
      [3, 3, 3, 3, 5.2])
P("In words: about 3 out of 4 detections are correct, the model finds about 7 out of 10 objects, and its boxes are "
  "good at the loose 0.5 overlap level but less precise at strict levels.")
P("<b>Per-class results:</b> " + NF("per-class precision, recall and mAP (Kaggle validation output)") +
  " <b>Confusion matrix and PR curves:</b> " + NF("confusion_matrix.png, PR/F1 curves, results.csv from the Kaggle run") +
  " <b>Test-set results:</b> " + NF("results on a held-out test split"))
IMAGE(IMG / "training_metrics.png", 17, f"Figure 1 - Real training history stored in the checkpoint ({n_ep} epochs). "
                                          f"Scores dip during warm-up, rise until about epoch 60 and plateau; best epoch {best_ep}.")
IMAGE(IMG / "training_losses.png", 17, "Figure 2 - Training (blue) vs validation (red) losses. Training loss keeps "
                                         "falling while validation loss flattens: more epochs would mostly overfit.")
H2("5.3 CPU speed (eval/results/detector_metrics.json)")
TABLE([["Backend", "Image size", "ms per frame", "FPS"]] +
      [[r["backend"], str(r["imgsz"]), str(r["ms_per_frame"]), str(r["fps"])] for r in det["cpu_inference"]], [5, 3, 4, 5.2])
H2("5.4 End-to-end incident detection on the clips (Part A)")
rows = [["Clip", "Expected", "Real", "Right type opened", "First detection (s)", "Wrong-type incidents", "FPS"]]
for r in cv_rows:
    rows.append([r["clip"].split("/")[-1], r["expected"], "yes" if r["is_real"] == "1" else "no",
                 "yes" if r["detected_expected"] == "1" else "no", r["detection_delay_s"] or "-", r["wrong_incidents"],
                 r["processing_fps"]])
TABLE(rows, [4.4, 2, 1.3, 2.5, 2.6, 2.6, 1.8], fs=7.6)
P(f"Summary (incident_eval_summary.csv): right type opened in {float(cv_sum['detection_rate']) * 100:.0f}% of real "
  f"emergencies; {cv_sum['wrong_type_incidents']} wrong-type incidents; all {cv_sum['non_emergency_clips_alarmed_by_cv']} "
  f"non-emergency clips triggered the detector; average {cv_sum['mean_fps']} FPS.")
H3("Failure cases and weak classes")
B(["<b>Accidents are detected late:</b> 13.8 s, 16.1 s and 19.4 s after the start. On the dashcam clip the car hits the "
   "train at about 6 s but the box appeared at 19 s, on a pedestrian - so the evidence frames show only the aftermath. "
   "Likely reason: the 'accident' class covers many visual situations and frame-by-frame detection has no notion of motion.",
   "<b>The gun in gun_1 was never boxed</b> (smoke and fall incidents opened instead). gun_2 is 320x240 CCTV where the gun "
   "box is only 46x34 px. Small, partly hidden objects are hard for a detector.",
   "<b>Many wrong-type incidents</b> (e.g. knife incidents in the climber clip): the detector is tuned for recall, and the "
   "agents are the second line that must reject them.",
   "<b>Harmless look-alikes</b> (fireplace, cooling-tower steam, forensic knife, climber) are all detected: a detector "
   "cannot know context - this is what the Verification agent is for.",
   "<b>Pose-only fall incidents show peak confidence 0.00</b> on the incident card: the Incident Manager only updates "
   "peak confidence from detector boxes, not from pose signals (a known quirk)."])
IMAGE(IMG / "crash_grid.jpg", 17, "Figure 3 - Dashcam clip: collision at about 6 s (dust cloud); the detector fired at 19 s.")
H2("5.5 LLM-side and end-to-end evaluation (Part B)")
P(f"Each clip's main incident was investigated three times: <b>single</b> agent, <b>fixed</b> pipeline (all specialists) "
  f"and <b>dynamic</b> team. Scoring: 1 if an alert of medium or above was raised exactly when the incident is real, 0.5 for "
  f"'needs human review', else 0. An incident of the wrong type counts as a false alarm to reject. {n_real} incidents are "
  f"real and {n_false} false.")
TABLE([["Mode", "Version", "Accuracy", "Real caught", "False rejected", "Grounding", "Tokens", "Time (s)"]] +
      [[m, "V1", f2(v1s[m]["accuracy"]), f2(v1s[m]["acc_real"]), f2(v1s[m]["acc_false_alarm"]), f2(v1s[m]["grounding"]),
        kt(v1s[m]["total_tokens"]), f"{float(v1s[m]['wall_s']):.0f}"] for m in ("single", "fixed", "dynamic")] +
      [[m, "<b>V2</b>", f2(v2s[m]["accuracy"]), f2(v2s[m]["acc_real"]), f2(v2s[m]["acc_false_alarm"]),
        f2(v2s[m]["grounding"]), kt(v2s[m]["total_tokens"]), f"{float(v2s[m]['wall_s']):.0f}"]
       for m in ("single", "fixed", "dynamic")], [2.2, 1.6, 2, 2.2, 2.4, 2.2, 2.2, 2.4])
FIG(bars([{"label": f"V1 {m}", **v1s[m]} for m in ("fixed", "dynamic")] +
         [{"label": f"V2 {m}", **v2s[m]} for m in ("fixed", "dynamic")], "Team modes, version 1 vs version 2"),
    "Figure 4 - Source: AURA-V and AURA-V2 eval/results/agent_eval_summary.csv.")
B([f"<b>Dynamic = fixed accuracy at lower cost</b> in V2 ({f2(v2s['dynamic']['accuracy'])} vs "
   f"{f2(v2s['fixed']['accuracy'])}; {kt(v2s['dynamic']['total_tokens'])} vs {kt(v2s['fixed']['total_tokens'])} tokens; "
   f"{float(v2s['dynamic']['wall_s']):.0f} s vs {float(v2s['fixed']['wall_s']):.0f} s).",
   f"<b>The single agent catches every real incident ({f2(v2s['single']['acc_real'])}) but rejects no false one "
   f"({f2(v2s['single']['acc_false_alarm'])})</b> - it has no independent verifier.",
   "<b>Grounding</b> = share of 'event N' / 'frame N' citations in reports that point to real evidence: 0.97-0.98.",
   f"<b>Reality check (V2):</b> {rc_checks:,} automatic checks, {rc_fixes} decision corrections. Flags by type in the "
   f"reports: citation {rc_types.get('citation', 0)}, number {rc_types.get('number', 0)}, logic "
   f"{rc_types.get('logic', 0)}, report consistency {rc_types.get('consistency', 0)}, rule {rc_types.get('rule', 0)}. A "
   "manual review found the citation and rule flags mostly genuine, but many number/logic/consistency flags are false "
   "positives (e.g. 'over 3 frames' read as a comparison). They never changed a decision.",
   f"<b>Small sample:</b> {n_real} real + {n_false} false incidents - the trends are useful, not statistically strong."])
IMAGE(IMG / "relabel_check.jpg", 16.5, "Figure 5 - The three user clips relabelled as non-emergencies after checking frames: "
                                        "cooling-tower steam, forensic knife bagging, roped climber.")

# ================================================================ 6 REPO
H1("6. Repository walkthrough")
H2("6.1 Folder tree (AURA-V2; AURA-V has the same layout minus the V2-only files)")
CODE(r"""Projects\
|- AURA-V2\                       FINAL VERSION (used in this guide)
|  |- core\        config.py  db.py  llm.py
|  |- cv\          detector.py  pose_fall.py  incident_manager.py  pipeline.py  captioner.py
|  |- mcp_server\  server.py
|  |- agents\      orchestrator.py  backends.py  mcp_tools.py  verifier_a2a.py  reality_check.py
|  |- prompts\     _rules  team_former  analysis  evidence  risk  verification  response  report  single_agent (.md)
|  |- app\         streamlit_app.py
|  |- eval\        run_eval.py   clips\ (20 videos + labels.csv)   results\ (CSV, JSONL, runs\*.json)
|  |- langflow\    8 exported flow JSONs        models\  detector + pose (.pt and OpenVINO folders)
|  |- data\        aura.db  policies.json  evidence\ (JPEGs)  captions\  langflow_all.json  *.log
|  |- scripts\     services.ps1, checks, tests, setup and analysis helpers (31 files)
|  |- docs\        build_report.py  build_study_guide.py  plot_training.py  checkpoint_record.json  img\
|  |- run_demo.ps1  README.md  requirements.txt  .env.example  .env (secret)  .gitignore
|- AURA-V\                        VERSION 1 (same layout, no reality_check.py / docs\)
|- aura_v_y11s_800_e100_best.pt   trained detector (original download)
|- AURA-V_project_brief.md, CV and LLM.txt      project brief and idea document
|- AURA-V_Project_Report.pdf      earlier summary report     Chat-Claude-code-aura-v.txt  build conversation log""")
H2("6.2 What every file does  (*** = most important to understand)")
F = [
    ("core/config.py ***", "All settings: paths, model names, ports, timeouts, thresholds - read from .env.", "-",
     "imported by every module"),
    ("core/db.py ***", "SQLite schema (6 tables) and helpers.", "init_db, rows, execute, executemany, log_message, "
                                                              "log_tool_call", "used by CV, MCP, agents, UI, eval"),
    ("core/llm.py ***", "Model client with fallback chain, retries, usage logging.", "chat, chat_json, parse_json, vlm, "
                                                                                    "_chat_nim, _vlm_nim, _record",
     "agents/backends, mcp_server (VLM), captioner"),
    ("cv/detector.py ***", "Runs detector + ByteTrack and the pose model.", "Detection, Detector.__call__", "pipeline"),
    ("cv/pose_fall.py", "Decides if a tracked person is down / fell.", "torso_angle, is_down, FallMonitor.update", "pipeline"),
    ("cv/incident_manager.py ***", "Turns detections into incidents, saves evidence.", "IncidentManager.update, "
                                                                                       "_open_incident, _record, annotate",
     "pipeline -> db"),
    ("cv/pipeline.py ***", "Video loop used by UI, CLI and eval.", "Pipeline.frames, main", "app, eval"),
    ("cv/captioner.py", "Describe-scene and live captions.", "describe, LiveCaptioner", "app -> core/llm.vlm"),
    ("mcp_server/server.py ***", "MCP tool server with 10 tools.", "get_incident ... create_alert, logged", "db, core/llm"),
    ("agents/mcp_tools.py", "MCP client used by agents (HTTP, in-process fallback).", "call_tools, call_tool",
     "orchestrator, verifier"),
    ("agents/backends.py ***", "Runs one agent turn in Langflow or directly.", "run_agent, system_prompt, _run_langflow",
     "prompts, core/llm, Langflow API"),
    ("agents/orchestrator.py ***", "Coordinates an investigation (3 modes).", "Investigation.run, _run_team, _handle_asks, "
                                                                             "_decide, _reality_check_decision, investigate",
     "backends, mcp_tools, verifier_a2a, reality_check, db"),
    ("agents/verifier_a2a.py ***", "Verification agent as an A2A service + client.", "verify, build_app, VerifierExecutor, "
                                                                                     "ask_verifier", "orchestrator"),
    ("agents/reality_check.py *** (V2)", "Deterministic fact and rule checker.", "Facts, check_claims, check_decision, "
                                                                               "check_report", "orchestrator, db, policies"),
    ("prompts/*.md", "One prompt per agent + shared rules.", "-", "backends, langflow_setup"),
    ("app/streamlit_app.py ***", "The dashboard (section 10b).", "start_investigation, team_graph, render_conversation",
     "pipeline, orchestrator, db"),
    ("eval/run_eval.py ***", "Evaluation Part A + B, checkpoints, rescoring.", "eval_clip, eval_agents, write_tables, "
                                                                               "rescore, grounding, decision_score",
     "pipeline, orchestrator"),
    ("eval/clips/labels.csv", "Ground truth per clip.", "-", "run_eval"),
    ("eval/results/*", "Evaluation outputs (CSV, JSONL checkpoints, runs/*.json per investigation).", "-", "UI, this report"),
    ("data/policies.json", "Safety policy per incident type.", "-", "get_policy, reality_check"),
    ("data/aura.db", "The live database (incidents, events, messages...).", "-", "everything"),
    ("langflow/*.json", "Exported Langflow flows (named 'AURA-V &lt;Role&gt;', copied from V1).", "-", "backup"),
    ("run_demo.ps1 ***", "Starts services + dashboard on port 8502.", "-", "services.ps1, app"),
    ("scripts/services.ps1 ***", "start / stop / restart / status of MCP + A2A services.", "-", "run_demo"),
    ("scripts/langflow_setup.py", "Clones the hand-built template into 8 agent flows.", "main", "Langflow API"),
    ("scripts/test_reality_check.py", "Unit test of the reality check (14 cases).", "-", "reality_check"),
    ("scripts/check_llm.py, check_chain.py", "Test API keys and the fallback chain.", "-", "core/llm"),
    ("scripts/check_mcp.py", "Tests the MCP server over HTTP with a fake incident.", "-", "mcp_server"),
    ("scripts/check_app.py, check_app_live.py, check_captions.py", "Headless tests of the dashboard.", "-", "app"),
    ("scripts/reset_db.py", "Wipes incidents and evidence (do not run before the demo, see 10).", "-", "db"),
    ("scripts/phase1_check.py", "Loads the detector, exports OpenVINO, measures CPU speed.", "-", "models"),
    ("scripts/probe_models.py, probe_backup_models.py, list_models.py, debug_vlm.py", "Model probing during the build.",
     "-", "core/llm"),
    ("scripts/langflow_inspect.py, langflow_components.py", "Read Langflow flows / component catalogue.", "-", "Langflow"),
    ("scripts/clip_info.py", "Duration, resolution, fps of clips.", "-", "-"),
    ("scripts/prepare_v2_eval.py, drop_runs.py, relocate_paths.py", "Evaluation housekeeping for V2.", "-", "eval"),
    ("scripts/rc_impact.py, rc_issue_types.py, rc_context.py, verifier_review.py", "Analyse results and reality-check "
                                                                                     "flags.", "-", "eval/results"),
    ("scripts/backfill_pose_conf.py", "One-off fix of stored pose confidences.", "-", "db"),
    ("docs/*", "Report builders, training plots, checkpoint record, images.", "-", "this report"),
]
TABLE([["File", "What it does", "Key functions / classes", "Connects to"]] + [list(r) for r in F], [4.6, 5, 4.4, 3.2],
      fs=7.4)

# ================================================================ 7 WORKFLOW
H1("7. System workflow")
H2("7.1 From video to report")
FIG(workflow(), "Figure 6 - The 12 steps from a frame to a report.")
FIG(architecture(), "Figure 7 - Architecture. Red dashed: A2A; teal: MCP tool calls; dotted: model API calls.")
FIG(dataflow(), "Figure 8 - Data flow through the SQLite store.")
FIG(lifecycle(), "Figure 9 - Incident lifecycle (cv/incident_manager.py).")
TABLE([["Step", "What happens", "Code"],
       ["1-2", "A frame is read; the detector finds boxes; ByteTrack gives each object an ID.", "pipeline.frames, Detector"],
       ["3", "Every 2nd processed frame the pose model finds people; FallMonitor marks people who are down.",
        "Detector, FallMonitor.update"],
       ["4", "Boxes below the class threshold (gun/knife 0.45, fire/smoke 0.35, fall/accident 0.40) are dropped. An incident "
             "opens when its family is present in 4 of the last 10 frames; evidence JPEGs are saved every 5 frames (max 8); "
             "'ready' after 3 evidence frames or 20 frames.", "IncidentManager.update"],
       ["5", "The orchestrator reads the incident card via MCP; the Team Former picks specialists (dynamic mode).",
        "Investigation._run_team"],
       ["6", "Specialists run in parallel with their MCP tool results; verification goes to the A2A service.",
        "_specialist, verify"],
       ["7", "Up to 3 questions between agents; a missing agent can be recruited; askers revise once.", "_handle_asks"],
       ["8", "Response decides; guardrail: an alert of medium or above without verification triggers A2A verification "
             "and a new decision.", "_decide"],
       ["9", "Reality check validates claims and rules; may escalate to human review or raise to the policy level.",
        "_reality_check_decision"],
       ["10-12", "Alert via MCP create_alert; Report agent writes Markdown; reality-check section appended; all stored.",
        "_raise_alert, _reality_check_report"]], [1.4, 11.8, 4])
H2("7.2 Worked example - the rock climber (real messages)")
P(f"Clip <font face='Consolas'>fall_2.mp4</font> (a roped rock climber - not an emergency). Part A opened "
  f"{ex_a['incidents']}. The main incident #{ex_a['main_incident']} was investigated in dynamic mode. Below are the real "
  f"messages from <font face='Consolas'>eval/results/runs/inc{ex_a['main_incident']}_dynamic.json</font> (shortened):")
TABLE([["#", "From -> to", "Kind", "Message (real, shortened)"]] +
      [[str(i + 1), f"{m['sender']} -> {m['receiver']}", m["kind"], m["text"][:190].replace("<", "&lt;").replace(">", "&gt;")]
       for i, m in enumerate(ex["messages"])], [0.7, 4.2, 2.2, 10.1], fs=7.3)
v = ex["verification"]
P(f"<b>What happened:</b> the Team Former chose only Evidence and Risk. Response decided MEDIUM. Because no verification "
  f"had run, the <b>guardrail</b> recruited the Verification agent over A2A. It answered <b>{v['verdict']}</b> "
  f"(confidence {v['confidence']}): <i>\"{v['alternative_explanation']}\"</i>. Response decided again: alert "
  f"<b>{ex['alert_level']}</b>. The reality check ran {ex['metrics']['rc_checks']} checks in total (the ones before the "
  f"alert, shown in message 14, plus the report check). Cost: "
  f"{ex['metrics']['llm_calls']} LLM + {ex['metrics']['vlm_calls']} VLM calls, "
  f"{ex['metrics']['prompt_tokens'] + ex['metrics']['completion_tokens']:,} tokens, {ex['metrics']['wall_s']} s.")
CODE("A2A reply from the Verification agent (real, from the run file):\n" +
     json.dumps({k: v[k] for k in ("verdict", "confidence", "visibility", "reasons", "alternative_explanation")},
                indent=1)[:1100])
IMAGE(IMG / "climber_evidence.jpg", 11, "Figure 10 - An evidence frame of this incident (pose model marks the climber as "
                                         "'down'; the detector also produced knife boxes on this clip).")

# ================================================================ 8 AGENTS
H1("8. Agents")
P("There are <b>7 team agents</b> plus <b>1 baseline agent</b> (single agent, used only for comparison). All use the same "
  "LLM chain (Nemotron 3.5 Lightning -> gpt-oss-20b -> Gemini 3.5 Flash). Each answers in JSON (Report: Markdown). The "
  "orchestrator, Incident Manager and reality check are <i>not</i> agents - they are ordinary code.")
TABLE([["Agent", "Role", "Prompt summary", "Tools (via MCP)", "Input -> output", "Talks to"],
       ["Team Former", "picks the team", "choose a small team; include verification when a false alarm would be costly or "
        "confidence &lt; 0.6", "none (incident card)", "incident -> team, reason, questions", "orchestrator"],
       ["Analysis", "story of what happened", "timeline; labels are detector guesses; never invent collisions/injuries",
        "get_events, crowd_density, vlm_describe", "question + tools -> summary, timeline, findings, asks",
        "orchestrator; may ask others"],
       ["Evidence", "how strong is the evidence", "persistence, confidence, tracks, gaps", "get_evidence_frames, "
        "check_persistence, get_events, get_track_history", "-> strength, best frames, findings, gaps, asks",
        "orchestrator; may ask"],
       ["Risk", "how severe", "start from policy default, escalate by rules, crowd, past incidents", "get_policy, "
        "query_past_incidents, crowd_density", "-> severity, confidence, factors, asks", "orchestrator; may ask"],
       ["Verification", "is it real? (A2A service)", "refute only if a harmless explanation is clearly visible; small/blurry "
        "-> uncertain", "get_incident, get_evidence_frames, check_persistence, vlm_describe",
        "claim -> verdict, confidence, visibility, reasons", "anyone over A2A"],
       ["Response", "decide the response", "follow policy; refuted -> no alarm; uncertain -> human review", "get_policy, "
        "create_alert (by orchestrator)", "all findings -> severity, alert level, channel, actions", "orchestrator"],
       ["Report", "write the report", "Markdown sections with citations; no invented facts", "none (gets everything)",
        "-> Markdown report", "orchestrator"],
       ["Single agent", "baseline", "does everything alone", "all tool results", "-> verdict, decision, report",
        "orchestrator"]], [2.2, 2.4, 4.2, 3.4, 3.2, 1.8], fs=7.2)
H3("Shared rules for every agent (prompts/_rules.md)")
B(["Only state what tool results support; cite evidence as 'event N' or 'frame N'.",
   "Lower confidence (0-1) when evidence is missing; never invent detections, people or damage.",
   "Ask another agent at most 2 questions; reply with one valid JSON object."])
H3("Safety policies (data/policies.json) used by Risk, Response and the reality check")
TABLE([["Type", "Default severity", "Alert channel", "First required action"]] +
      [[k, v["default_severity"], v["alert_channel"], v["actions"][0]] for k, v in policies.items() if k != "general"],
      [2.5, 3, 3, 8.7])

# ================================================================ 9 MCP + A2A
H1("9. MCP and A2A")
H2("9.1 MCP - Model Context Protocol")
P("MCP is an open standard (like a USB port for AI tools): a <b>server</b> lists tools with names and typed inputs, and "
  "any <b>client</b> can call them. AURA-V has <b>one MCP server</b>, named <font face='Consolas'>aura-v-tools</font> "
  "(mcp_server/server.py), served over 'streamable HTTP' at http://127.0.0.1:8200/mcp (V1: 8100). Every call is "
  "written to the tool_calls table.")
TABLE([["Tool", "Input", "Output", "What it does"],
       ["get_incident", "incident_id", "dict", "type, status, frames, peak confidence, CV signals, detections per class"],
       ["get_events", "incident_id, cls='', limit=30", "list", "detections, sampled evenly across the incident"],
       ["get_evidence_frames", "incident_id, max_frames=4", "list", "best frames with path, resolution, box size, % of frame"],
       ["check_persistence", "incident_id, cls, window=10", "dict", "overall ratio, best window, last window (falls count "
                                                                   "pose signals)"],
       ["get_track_history", "incident_id, track_id", "dict", "trajectory points and average speed of one object"],
       ["crowd_density", "incident_id", "dict", "people per frame: max, start, end, trend"],
       ["vlm_describe", "incident_id, question", "dict", "asks the VLM a question about the top 3 evidence frames"],
       ["query_past_incidents", "incident_type, limit=5", "list", "earlier investigated incidents and their severity"],
       ["get_policy", "incident_type", "dict", "policy for that type + the general rules"],
       ["create_alert", "incident_id, level, channel, text", "dict", "stores an alert (levels incl. needs_human_review)"]],
      [3.2, 4, 1.4, 8.6])
B(["<b>Python agents</b> call tools through agents/mcp_tools.py: one MCP client session (mcp.Client) per batch of calls. If "
   "the HTTP server is down it connects to the same server object in-process - still MCP.",
   "<b>Langflow agents</b> use Langflow's 'MCP Tools' component pointing at the same URL and may call tools themselves.",
   "In the direct backend the orchestrator calls each agent's tools first and passes the results in the prompt."])
H2("9.2 A2A - Agent-to-Agent protocol")
B(["<b>Discovery:</b> the Verification service publishes an <b>Agent Card</b> (JSON) at "
   "http://127.0.0.1:9101/.well-known/agent-card.json (V1: 9001) with its name, description, skill 'verify_incident', "
   "input/output modes and the JSON-RPC endpoint.",
   "<b>Hand-off:</b> a2a.client.create_client reads the card and sends a JSON-RPC message containing "
   "{incident_id, claim, requested_by}. The service's VerifierExecutor runs verify() and returns a message with the "
   "verdict JSON.",
   "<b>Fallback:</b> if the service is down, ask_verifier() runs verify() in-process and records 'in-process fallback'.",
   "<b>Honest scope:</b> only the Verification agent is a real A2A service. The other agents talk through the "
   "orchestrator's in-process message bus, which stores every message in an A2A-style envelope (protocol, messageId, "
   "contextId, parts) - same shape, not the network protocol (the 'hybrid' design chosen for time reasons)."])
H2("9.3 Dynamic team formation")
B(["<b>Team Former</b> chooses specialists per incident (e.g. evidence + risk + verification for a fire).",
   "<b>Recruitment by question:</b> an agent may ask an agent that is not on the team; the orchestrator recruits it.",
   "<b>Recruitment by guardrail:</b> any alert of medium or above without verification recruits the Verification agent "
   "over A2A (the worked example in 7.2).",
   "Compared with <b>fixed</b> mode (all specialists, no questions) and <b>single</b> mode in section 5.5."])

# ================================================================ 10 DEMO
H1("10. Demo guide")
H2("10.1 Prerequisites (check tonight)")
B(["Windows laptop with the repo at C:\\Harsha\\Academics\\RVU\\Sem-7\\Projects; AURA-V2\\.venv already installed.",
   "AURA-V2\\.env contains NVIDIA_API_KEY (and optionally GEMINI_API_KEY, LANGFLOW_API_KEY). Internet for the agents.",
   "Optional: Langflow Desktop running (only to show the canvas; the demo uses the 'direct' backend).",
   "Close Teams/Zoom if you want to use the webcam.",
   "<b>Do NOT press 'Reset all incidents' and do NOT run run_demo.ps1 -Reset</b>: the database holds the 54 evaluation "
   "investigations, which are your backup if the internet fails."])
H2("10.2 Start everything")
CODE(r"""cd C:\Harsha\Academics\RVU\Sem-7\Projects\AURA-V2
.\run_demo.ps1
#   expected:  mcp_server.server      port 8200: UP
#              agents.verifier_a2a    port 9101: UP
#              browser opens  http://localhost:8502
# if a service is DOWN:   .\scripts\services.ps1 restart     (logs: data\mcp.log, data\verifier.log)""")
H2("10.3 Script (about 10 minutes)")
TABLE([["Time", "Show", "Say", "Expected"],
       ["0:00-1:00", "Overview tab", "Problem, idea, CV vs LLM split, MCP = tools, A2A = agents.",
        "architecture diagram"],
       ["1:00-3:00", "Live: source commons/ABOedit2015-Video-Fire.webm, Auto-investigate on, mode dynamic, Start",
        "Detector + tracker on CPU; incident opens; team forms.", "fire boxes with IDs; incident opens ~0.2 s; chat fills"],
       ["3:00-5:00", "Agent Room: select the fire incident", "Team graph; red dashed = A2A; Risk says high, verifier "
                                                            "refutes - a fireplace; decision low/none.",
        "verdict REFUTED, decision LOW"],
       ["5:00-6:00", "Report tab", "Evidence-grounded report, citations, reality-check section, evidence frames.",
        "Markdown report + frames"],
       ["6:00-7:00", "Agent Room: the fall_2 incident (pre-computed)", "Guardrail recruited verification; climber "
                                                                       "refuted (section 7.2).", "REFUTED / none"],
       ["7:00-8:00", "Live: Describe scene, or webcam + Live captions", "VLM describes the scene in plain words.",
        "1-2 sentence caption in ~5-15 s"],
       ["8:00-9:30", "Evaluation tab", "Detector mAP; Part A table; single vs fixed vs dynamic; trade-off.",
        "tables from eval/results"],
       ["9:30-10:00", "(optional) Langflow Desktop", "Same prompts as Langflow flows with the MCP Tools component.",
        "flow canvas"]], [2, 5.2, 6.4, 3.6], fs=7.6)
H3("Sample inputs")
B(["<b>commons/ABOedit2015-Video-Fire.webm</b> - 7 s, opens in 0.2 s, refuted as a fireplace (best live demo).",
   "<b>Armed robbery - Knives/knife_1.mp4</b> - 8 s, confirmed knife, HIGH alert in all modes.",
   "<b>Fire/fire_3.webm</b> - real fire, confirmed HIGH (longer clip, 1080p).",
   "Avoid 4K clips live (fall_1, fall_2, smoke_2, smoke_4 run at about 4-5 FPS); show them from the Agent Room instead."])
H2("10.4 Troubleshooting and backup")
TABLE([["Problem", "What to do"],
       ["Sidebar shows MCP or A2A red", ".\\scripts\\services.ps1 restart; check data\\mcp.log / data\\verifier.log"],
       ["Agents slow / timeouts", "automatic fallback to gpt-oss-20b then Gemini; wait, or show a pre-computed incident"],
       ["Gemini 429 'quota exceeded'", "ignore - free tier is 20 requests/day; NVIDIA models are used first"],
       ["No internet", "CV still runs (detection, tracking, incidents). Show investigations already in Agent Room / Report; "
                       "use this PDF and the evaluation tables"],
       ["Langflow not running", "keep sidebar backend on 'direct' (default); agents fall back automatically anyway"],
       ["Webcam does not open", "close other camera apps, or use a clip"],
       ["Port 8502 busy", "a dashboard is already open - use that tab, or close the old PowerShell window"],
       ["Video stutters", "use a small clip or increase Frame stride to 3"]], [5, 12.2])
BOX("Backup plan", "1) Agent Room and Report tabs work offline for the 54 saved investigations. 2) This PDF has the worked "
                   "example with real messages. 3) Record a 3-minute screen video of the live demo tonight as a final fallback.",
    color=RED, bg="#FBEFEE")

H2("10b. The demo web page, component by component")
TABLE([["Where", "Component", "What it shows / does", "Powered by", "What to say"],
       ["Sidebar", "System status", "green/red for MCP server, A2A verifier, Langflow, NVIDIA key, Gemini key",
        "port_up(), config keys", "all services are separate processes"],
       ["Sidebar", "Agent backend radio", "'direct' or 'langflow'", "config.AGENT_BACKEND -> backends.run_agent",
        "same prompts, two runtimes"],
       ["Sidebar", "A2A Agent Card link", "opens the verifier's Agent Card JSON", "verifier_a2a.build_app",
        "this is how agents discover each other"],
       ["Sidebar", "Reset all incidents", "deletes all incidents and evidence", "db DELETE", "<b>do not press in the demo</b>"],
       ["Overview", "Diagram + 3 columns", "architecture, CV / agents / protocols", "graphviz chart", "the big picture"],
       ["Live", "Source, Frame stride", "clip list from eval/clips or webcam; process every Nth frame", "cv.pipeline.Pipeline",
        "no upload widget - clips are picked from the folder"],
       ["Live", "Auto-investigate, Team mode", "start the team when an incident is 'ready'; dynamic/fixed/single",
        "start_investigation -> orchestrator.investigate (thread)", "the agents start by themselves"],
       ["Live", "Start / Stop", "play / stop (Stop reruns the page)", "Pipeline.frames loop", "-"],
       ["Live", "Describe scene", "captions the last frame (or grabs one)", "captioner.describe -> llm.vlm", "VLM in action"],
       ["Live", "Live captions + every (s)", "caption every N s in the background", "captioner.LiveCaptioner",
        "video never pauses"],
       ["Live", "Video panel + stats line", "boxes, track IDs, 'person DOWN', incident banner; frame, FPS, people",
        "incident_manager.annotate", "real-time CV on CPU"],
       ["Live", "Incidents / Agent conversation", "opened / ready / closed events; last 8 agent messages live",
        "pipeline changes; messages table", "agents talking, live"],
       ["Agent Room", "Incident select, Investigate, mode, Refresh", "pick an incident, (re)run a mode",
        "start_investigation", "compare modes on the same incident"],
       ["Agent Room", "Team graph", "agents in/out of the team; red dashed = A2A; purple = questions",
        "team_graph() (graphviz)", "the team formed dynamically"],
       ["Agent Room", "Verification + Decision", "verdict, confidence, alternative explanation, severity, alert",
        "messages a2a_response / decision", "independent check"],
       ["Agent Room", "Conversation", "every message with kind and protocol, expandable details",
        "render_conversation()", "fully auditable"],
       ["Report", "Report, evidence, alerts, CV signals", "Markdown report, evidence frames with event IDs, alerts, signals",
        "incidents.report, events, alerts", "evidence-grounded"],
       ["Evaluation", "Metrics and tables", "detector metrics; Part A; agent comparison + bar chart",
        "eval/results/*.csv, detector_metrics.json", "honest evaluation and trade-offs"]],
      [1.8, 3, 4.6, 4, 3.8], fs=7)

# ================================================================ 11 LIMITATIONS
H1("11. Limitations, risks and future work")
TABLE([["Limitation", "Why it matters", "Realistic improvement"],
       ["Training data undocumented in repo", "cannot explain dataset composition or per-class quality",
        "add the Kaggle notebook, data.yaml, results.csv and confusion matrix to the repo"],
       ["Frame-by-frame detection", "late or misplaced accident boxes; evidence misses the event",
        "keep a pre-incident frame buffer; add a temporal action model"],
       ["Weak classes (accident, small guns)", "missed gun in gun_1; false accident boxes", "more data, per-class "
                                                                                          "thresholds, larger input"],
       ["Trained at 800 px, run at 640 px", "possibly lower accuracy on small objects", "measure 800 vs 640 on validation"],
       ["Small evaluation (13 + 5 incidents)", "trends, not statistics", "more clips, especially non-emergencies"],
       ["Free API limits and latency", "NIM queues under load; Gemini 20 requests/day", "local LLM on a GPU or a paid tier"],
       ["LLM variance", "single agent changes between runs", "temperature 0 for all agents; repeated runs"],
       ["Reality-check false positives", "noisy 'Reality check' sections", "structured numeric claims instead of regex"],
       ["Only the verifier is real A2A", "other agents use an in-process bus", "serve each agent as an A2A service"],
       ["No human-review queue", "needs_human_review is only an alert", "review panel in the dashboard"],
       ["2 .ogv clips skipped", "evaluation covers 18 of 20 clips", "add '.ogv' to the evaluation's video list"]],
      [4.4, 5.6, 7.2], fs=7.6)

# ================================================================ 12 Q&A
H1("12. Likely examiner questions")
QA = [
    ("What problem does AURA-V solve?", "It turns video into incidents and lets a team of LLM agents investigate, verify and "
                                        "respond with an explainable, evidence-based report - instead of only drawing boxes."),
    ("Which parts are CV and which are LLM?", "CV: detector training, tracking, pose fall check, Incident Manager, OpenVINO. "
                                              "LLM: agents, prompts, orchestrator, MCP server, A2A verifier, reality check."),
    ("What dataset did you train on?", "Six classes (fire, smoke, accident, fall, gun, knife) prepared on Kaggle. The source "
                                       "datasets and counts are not in the repo - see section 15; say so honestly."),
    ("Why YOLO11s?", "A small, fast, accurate detector: 9.4 M parameters, 24 FPS on a laptop CPU with OpenVINO, mAP@50 "
                     f"{tm['metrics/mAP50(B)']:.3f}."),
    ("Why 800 px for training but 640 px live?", "800 px helps small objects during training; 640 px gives real-time speed "
                                                 "on CPU. Accuracy at 640 was not measured - a known gap."),
    ("What are precision and recall here?", f"Precision {tm['metrics/precision(B)']:.2f}: 76% of detections are right. Recall "
                                            f"{tm['metrics/recall(B)']:.2f}: 69% of objects are found."),
    ("mAP@50 vs mAP@50-95?", "@50 accepts a box overlapping the truth by half; @50-95 averages strict overlaps too, so it "
                             "measures box precision and is always lower."),
    ("How did you pick the final model?", f"The best epoch ({best_ep}) by validation mAP@50-95; early stopping ended training "
                                          f"at epoch {n_ep} after 25 epochs without improvement."),
    ("Is the model overfitting?", "Training loss keeps falling while validation loss flattens after about epoch 60 - early "
                                  "stopping and best-epoch selection limit it."),
    ("Why track objects?", "ByteTrack keeps an ID per object, so incidents use persistence and trajectories, not single "
                           "frames."),
    ("How is a fall detected?", "Two signals: the detector's 'fall' class, and the pose model (torso more than 60 degrees from "
                                "vertical or box wider than tall, for 6 frames)."),
    ("Why not alert on every detection?", "One-frame boxes are noisy; an incident needs 4 of the last 10 frames and enough "
                                          "evidence before the agents start."),
    ("What is MCP?", "A standard for agents to call tools. We expose 10 tools (frames, persistence, VLM, policy, alert...) on "
                     "one MCP server so Python and Langflow agents use the same tools, and every call is logged."),
    ("What is A2A?", "A standard for agents to talk to agents: Agent Card for discovery and JSON-RPC messages. Our "
                     "Verification agent is an A2A service."),
    ("MCP vs A2A in one line?", "MCP connects an agent to tools; A2A connects an agent to another agent."),
    ("Why is only the verifier a real A2A service?", "Time: the hybrid design puts the agent that must be independent behind "
                                                     "A2A and keeps the others on an in-process bus with the same message "
                                                     "format."),
    ("Why multiple agents and not one?", f"The single agent caught every real incident but rejected "
                                         f"{f2(v2s['single']['acc_false_alarm'])} of false ones; teams with a verifier "
                                         f"rejected {f2(v2s['fixed']['acc_false_alarm'])}."),
    ("Is dynamic better than fixed?", f"In V2 it matches accuracy ({f2(v2s['dynamic']['accuracy'])}) with "
                                      f"{kt(v2s['dynamic']['total_tokens'])} vs {kt(v2s['fixed']['total_tokens'])} tokens - "
                                      "after we required verification for every alert."),
    ("Why NVIDIA Nemotron?", "Free API, fast (thinking switched off), reliable JSON; a 30B mixture-of-experts model good "
                             "enough for structured reasoning."),
    ("What does the VLM do?", "It answers questions about evidence frames (e.g. 'fireplace or uncontrolled fire?') and "
                              "writes captions; agents cannot see images otherwise."),
    ("How do you prevent hallucinations?", "Tools only via MCP, citation rules in prompts, an independent verifier, a "
                                           "deterministic reality check, and grounding measured at 0.97-0.98."),
    ("What is the reality check?", "Code that compares agent claims with the database and decisions with policy rules; it "
                                   f"made {rc_fixes} genuine decision corrections. Its text-pattern checks also give false "
                                   "positives - stated openly."),
    ("What happens if the API is down?", "Fallback chain NIM -> second NIM model -> Gemini, retry after 8 s; failed agents "
                                         "are skipped; Langflow, A2A and MCP each have an in-process fallback."),
    ("Why didn't you fine-tune the LLM?", "No GPU and one day; prompting with tools and verification was enough to show the "
                                          "architecture, and fine-tuning would not fix missing evidence."),
    ("Why didn't you use a video model instead of frames?", "Real-time on CPU was required; frame detection + tracking is "
                                                            "fast. The accident misses show the cost - future work."),
    ("Why didn't you retrain the detector?", "The trained checkpoint already had all six classes and solid metrics; "
                                             "retraining would cost hours of GPU time."),
    ("How did you evaluate end to end?", f"{len(evaluated)} labelled clips; Part A measures detection, Part B compares three "
                                         "agent organisations on the same incidents with fair scoring."),
    ("Biggest weakness?", "Detection timing for accidents and missing dataset documentation; and a small evaluation set."),
    ("What changed from V1 to V2 and why?", "Cautious verifier, visibility facts, temperature 0, reality check, guardrail "
                                            "for every alert, exact cost measurement - all motivated by V1's evaluation."),
    ("Is the system safe to deploy?", "No - it is a prototype: small evaluation, free APIs, no human-review workflow, and "
                                      "privacy/legal questions for CCTV are not addressed."),
]
TABLE([["#", "Question", "Model answer"]] + [[str(i + 1), q, a] for i, (q, a) in enumerate(QA)], [0.7, 5, 11.5], fs=7.6)

# ================================================================ 13 CHEAT SHEET
H1("13. One-page cheat sheet")
TABLE([["Key numbers", ""],
       ["Detector", f"YOLO11s, 6 classes, P {tm['metrics/precision(B)']:.2f}, R {tm['metrics/recall(B)']:.2f}, mAP@50 "
                    f"{tm['metrics/mAP50(B)']:.3f}, mAP@50-95 {tm['metrics/mAP50-95(B)']:.3f}"],
       ["Training", f"Kaggle GPU, 800 px, batch 16, {n_ep}/100 epochs, best epoch {best_ep}, {train_h:.1f} h, early stop 25"],
       ["Speed", "OpenVINO 640 px: 24 FPS detector on CPU; full pipeline about 5-18 FPS on clips"],
       ["Clips", f"{len(clipinfo)} in folder, {len(evaluated)} evaluated; right type found in "
                 f"{float(cv_sum['detection_rate']) * 100:.0f}% of real ones"],
       ["Agents (V2)", f"dynamic {f2(v2s['dynamic']['accuracy'])} = fixed {f2(v2s['fixed']['accuracy'])} accuracy; dynamic "
                       f"{kt(v2s['dynamic']['total_tokens'])} vs {kt(v2s['fixed']['total_tokens'])} tokens; single "
                       f"rejects {f2(v2s['single']['acc_false_alarm'])} of false alarms"],
       ["Ports (V2)", "MCP 8200, A2A 9101, dashboard 8502 (V1: 8100 / 9001 / 8501)"]], [3, 14.2], fs=8.2)
H3("Architecture in 5 lines")
CODE("1. Video -> YOLO11s + ByteTrack + pose -> detections with track IDs              [CV]\n"
     "2. Incident Manager: persistence rules -> incidents + evidence frames (SQLite)    [CV]\n"
     "3. Orchestrator + Team Former -> specialists (Analysis, Evidence, Risk)           [LLM]\n"
     "4. Tools via MCP server (10 tools); Verification agent via A2A (Agent Card)       [LLM]\n"
     "5. Response + guardrail + reality check -> alert + evidence-grounded report       [LLM]")
H3("Agents")
P("Team Former, Analysis, Evidence, Risk, Verification (A2A), Response, Report - plus the Single agent baseline.")
H3("10 things to remember")
B(["MCP = agent-to-tool; A2A = agent-to-agent.", "Only the Verification agent is a real A2A service (hybrid design).",
   "The detector was trained on Kaggle; the dataset details are not in the repo - say so.",
   f"Best epoch {best_ep}, early stopping at {n_ep}; mAP@50 {tm['metrics/mAP50(B)']:.2f}.",
   "Incidents need persistence (4 of 10 frames) - not single frames.",
   "Verification catches look-alikes: fireplace, steam, forensic knife, climber.",
   "Guardrail: no alert of medium+ without verification.",
   "Dynamic team = fixed accuracy, fewer tokens and less time (V2).",
   "Biggest weakness: accident timing (evidence after the crash).",
   "Fallbacks everywhere: NIM -> gpt-oss -> Gemini; Langflow -> direct; A2A/MCP -> in-process."])

# ================================================================ 14 GLOSSARY
H1("14. Glossary")
TABLE([["Term", "Meaning"]] + [list(x) for x in [
    ("Agent", "an LLM given a role, instructions and tools, producing structured output"),
    ("LLM", "large language model: reads and writes text"),
    ("VLM", "vision-language model: answers questions about images"),
    ("MCP", "Model Context Protocol: open standard for exposing tools to AI agents"),
    ("A2A", "Agent-to-Agent protocol: open standard for agents to discover and message each other"),
    ("Agent Card", "JSON file at /.well-known/agent-card.json describing an A2A agent's skills and endpoint"),
    ("JSON-RPC", "a simple way to call a function on another program by sending JSON"),
    ("Orchestrator", "the code that runs an investigation and routes messages"),
    ("Guardrail", "a hard rule enforced in code regardless of what agents say"),
    ("Reality check", "AURA-V2's deterministic checker of agent claims and decisions"),
    ("YOLO11", "a family of real-time object detectors (s = small, n = nano)"),
    ("Fine-tuning", "continuing to train a pretrained model on new classes"),
    ("ByteTrack", "a multi-object tracker that keeps one ID per object across frames"),
    ("Pose estimation", "finding body keypoints (shoulders, hips...) of each person"),
    ("OpenVINO", "Intel toolkit that runs neural networks fast on CPUs"),
    ("Epoch", "one pass over the whole training set"),
    ("Early stopping", "stop training when validation stops improving (patience = how many epochs to wait)"),
    ("Augmentation", "random changes to training images to improve generalisation"),
    ("IoU, precision, recall, mAP", "see section 5.1"),
    ("Persistence", "share of recent frames in which an object was detected"),
    ("Grounding", "share of cited evidence that really exists"),
    ("Token", "a piece of text (about 3/4 of a word) that LLMs read and write; used to measure cost"),
    ("Temperature", "randomness of an LLM's output; 0 = always the same answer"),
    ("NIM", "NVIDIA Inference Microservices - NVIDIA's hosted model API"),
    ("Langflow", "visual tool for building LLM flows; used for the agent flows"),
    ("Streamlit", "Python library for building web dashboards"),
    ("SQLite / WAL", "a single-file database; WAL lets several programs read while one writes")]], [4, 13.2], fs=7.8)

# ================================================================ 15 GAPS
H1("15. Gaps and unknowns")
H2("15.1 NOT FOUND IN REPO")
GAPS += ["the meaning of the 'MuSGD' optimizer and the 'cls_remap' option in this Ultralytics version (only the names are "
         "recorded)", "Langflow flows for AURA-V2 (the langflow/ folder contains V1's 'AURA-V &lt;Role&gt;' exports; "
                      "'AURA-V2 &lt;Role&gt;' flows were never created)"]
B([f"<font color='#B03A2E'>{g}</font>" for g in GAPS])
H2("15.2 Unsure or session-only facts")
B([f"{u} - observed while building; not stored in a file" for u in UNSURE] + [
    "Model latencies quoted in the README (e.g. Nemotron 0.5 s with thinking off, Gemini 3.8 Flash 51-105 s, Langflow "
    "investigation about 160 s) come from console output during the build, not from saved logs.",
    "Gemini's free-tier limit of 20 requests/day comes from an API error message seen during the build.",
    "Source of user clips is inferred from file names (Mixkit, Pexels-style numbers, Commons-style titles), not verified.",
    "Per-run LLM cost figures in AURA-V (version 1) were measured by time window; another process running at the same "
    "time could have inflated them (fixed in V2 by tagging calls with their incident)."])
BOX("Before the presentation", "Fill in from the Kaggle notebook if you can: dataset sources, links and licences; image and "
                               "instance counts per class; the train/val/test split; per-class mAP; the confusion matrix; "
                               "the GPU type. If you cannot, say clearly that the detector was trained earlier on Kaggle and "
                               "the training logs were not kept.", color=RED, bg="#FBEFEE")

doc = Doc(OUT)
doc.multiBuild(story)
print(f"written {OUT} ({OUT.stat().st_size / 1024:.0f} KB); gaps: {len(GAPS)}, session-only: {len(UNSURE)}")
