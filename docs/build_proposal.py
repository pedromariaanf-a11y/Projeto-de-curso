"""Build SecondsMatter_TechnicalProposal.docx from docs/TECHNICAL_PROPOSAL.md.

The Markdown is the only file anyone edits. The .docx is generated and is not in Git.

    uv run --with python-docx python docs/build_proposal.py
    # then open the .docx in Word and save it as PDF, or, from PowerShell:
    #   $w = New-Object -ComObject Word.Application
    #   $d = $w.Documents.Open("<abs path>\\docs\\SecondsMatter_TechnicalProposal.docx")
    #   $d.ExportAsFixedFormat("<abs path>\\docs\\SecondsMatter_TechnicalProposal.pdf", 17)
    #   $d.Close(0); $w.Quit()

python-docx is pulled in for this one command instead of being a project dependency,
because the application does not use it.

Two details are deliberate. Only section 2 starts on a new page, so the cover stands
alone and the rest of the document flows: forcing a page break before every section is
what produced the blank page in the first version. And table columns are sized from
their contents, with a minimum width taken from the longest word, so Word does not
break words in half in a narrow column.

The figure is docs/images/architecture.png, which is the committed render of
docs/images/architecture.svg. Regenerate it after editing the SVG:

    & "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe" --headless `
        --disable-gpu --force-device-scale-factor=2 --window-size=1000,700 `
        --screenshot="docs\\images\\architecture.png" "file:///<abs path>/docs/images/architecture.svg"
"""
import pathlib
import sys

import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

DOCS = pathlib.Path(__file__).resolve().parent


def arg(n, default):
    return pathlib.Path(sys.argv[n]) if len(sys.argv) > n else default


SRC = arg(1, DOCS / "TECHNICAL_PROPOSAL.md")
OUT = arg(2, DOCS / "SecondsMatter_TechnicalProposal.docx")
FIGURE = arg(3, DOCS / "images" / "architecture.png")

BOLD = re.compile(r"\*\*(.+?)\*\*")


def add_runs(paragraph, text):
    """Write text into a paragraph, turning **...** into bold runs."""
    pos = 0
    for m in BOLD.finditer(text):
        if m.start() > pos:
            paragraph.add_run(text[pos:m.start()])
        paragraph.add_run(m.group(1)).bold = True
        pos = m.end()
    if pos < len(text):
        paragraph.add_run(text[pos:])


def set_cell(cell, text, bold=False, size=9.5):
    cell.text = ""
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.space_before = Pt(2)
    add_runs(p, text)
    for run in p.runs:
        run.font.size = Pt(size)
        if bold:
            run.bold = True


def fit_columns(table, rows, cols, total_cm=16.2):
    """Give each column a share of the page proportional to what it holds."""
    weights, minimums = [], []
    for j in range(cols):
        cells = [r[j] for r in rows if j < len(r)]
        avg = sum(len(c) for c in cells) / len(cells) if cells else 1
        weights.append(max(avg, 6) ** 0.75)   # damped, so one long column does not take over
        longest = max((len(w) for c in cells for w in c.split()), default=4)
        minimums.append(min(longest * 0.19 + 0.45, 5.0))   # no word broken in half

    if sum(minimums) >= total_cm:
        scale = total_cm / sum(minimums)
        widths = [m * scale for m in minimums]
    else:
        spare = total_cm - sum(minimums)
        share = sum(weights)
        widths = [m + spare * w / share for m, w in zip(minimums, weights)]

    table.autofit = False
    for j, width in enumerate(widths):
        for row in table.rows:
            row.cells[j].width = Cm(width)


def set_keep_next(p):
    """Tie a paragraph to whatever follows it. w:keepNext goes right after w:pStyle."""
    pPr = p.find(qn("w:pPr"))
    if pPr is None:
        pPr = OxmlElement("w:pPr")
        p.insert(0, pPr)
    if pPr.find(qn("w:keepNext")) is not None:
        return
    keep = OxmlElement("w:keepNext")
    style = pPr.find(qn("w:pStyle"))
    if style is None:
        pPr.insert(0, keep)
    else:
        style.addnext(keep)


def glue_tables(doc):
    """Never leave a table's lead-in line, or its header row, alone at the foot of a page.

    Headings already carry keep-with-next from their style, but a bold lead-in such as
    "What we changed, and why." is an ordinary paragraph and was being stranded.
    """
    for tbl in doc.element.body.findall(qn("w:tbl")):
        prev = tbl.getprevious()
        while prev is not None and prev.tag == qn("w:p"):
            set_keep_next(prev)
            if "".join(prev.itertext()).strip():   # stop at the first real line of text
                break
            prev = prev.getprevious()              # skip the blank spacer paragraphs
        rows = tbl.findall(qn("w:tr"))
        if rows:
            for p in rows[0].iter(qn("w:p")):      # the header stays with the first row
                set_keep_next(p)


def keep_rows_whole(table):
    """Stop a row breaking across a page, which splits one cell's text over two pages.

    w:cantSplit has to precede w:tblHeader inside w:trPr, hence the insert at the front.
    """
    for row in table.rows:
        trPr = row._tr.get_or_add_trPr()
        trPr.insert(0, OxmlElement("w:cantSplit"))


def repeat_header(table):
    tr = table.rows[0]._tr
    trPr = tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def page_number_footer(doc):
    p = doc.sections[0].footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    p._p.append(fld)
    for run in p.runs:
        run.font.size = Pt(9)


# ---------------------------------------------------------------- read the source

lines = SRC.read_text(encoding="utf-8").splitlines()

# ---------------------------------------------------------------- document setup

doc = Document()

section = doc.sections[0]
section.top_margin = Cm(2.2)
section.bottom_margin = Cm(2.2)
section.left_margin = Cm(2.4)
section.right_margin = Cm(2.4)

normal = doc.styles["Normal"]
normal.font.name = "Calibri"
normal.font.size = Pt(11)
normal.paragraph_format.space_after = Pt(7)
normal.paragraph_format.line_spacing = 1.08

for name, size, before, after in (
    ("Heading 1", 17, 0, 10),
    ("Heading 2", 13, 14, 6),
):
    st = doc.styles[name]
    st.font.name = "Calibri"
    st.font.size = Pt(size)
    st.font.color.rgb = None
    st.paragraph_format.space_before = Pt(before)
    st.paragraph_format.space_after = Pt(after)
    st.paragraph_format.keep_with_next = True

page_number_footer(doc)

# ---------------------------------------------------------------- walk the markdown

h2_seen = 0
in_source_note = False
i = 0
para_buffer: list[str] = []


def flush_paragraph():
    global para_buffer
    if not para_buffer:
        return
    text = " ".join(para_buffer).strip()
    para_buffer = []
    if not text:
        return
    if text.startswith("Figure 1.") or text.startswith("**Figure 1."):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(4)
        add_runs(p, text.replace("**", ""))
        for run in p.runs:
            run.font.size = Pt(9.5)
            run.italic = True
            run.bold = False
        return
    p = doc.add_paragraph()
    add_runs(p, text)


while i < len(lines):
    raw = lines[i]
    line = raw.rstrip()
    stripped = line.strip()

    # the note that belongs to the working source, not to the document
    if in_source_note:
        if stripped.endswith("_"):
            in_source_note = False
        i += 1
        continue
    if stripped.startswith("_"):
        flush_paragraph()
        in_source_note = not stripped.endswith("_") or stripped == "_"
        i += 1
        continue
    if stripped == "---":
        flush_paragraph()
        i += 1
        continue

    if not stripped:
        flush_paragraph()
        i += 1
        continue

    if stripped.startswith("# "):
        flush_paragraph()
        p = doc.add_paragraph(stripped[2:])
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(18)
        for run in p.runs:
            run.font.size = Pt(26)
            run.bold = True
        i += 1
        continue

    if stripped.startswith("## "):
        flush_paragraph()
        h = doc.add_heading(stripped[3:], level=1)
        h2_seen += 1
        # only the summary starts a new page, so the cover stands alone;
        # the rest flows, which is what keeps half-empty pages out
        if h2_seen == 2:
            h.paragraph_format.page_break_before = True
        i += 1
        continue

    if stripped.startswith("### "):
        flush_paragraph()
        doc.add_heading(stripped[4:], level=2)
        i += 1
        continue

    # figure
    if stripped.startswith("!["):
        flush_paragraph()
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(str(FIGURE), width=Cm(15.6))
        i += 1
        continue

    # table
    if stripped.startswith("|"):
        flush_paragraph()
        block = []
        while i < len(lines) and lines[i].strip().startswith("|"):
            block.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
            i += 1
        header, body = block[0], [r for r in block[2:]]
        cols = max(len(r) for r in block)
        table = doc.add_table(rows=0, cols=cols)
        table.style = "Table Grid"
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        row = table.add_row().cells
        for j in range(cols):
            set_cell(row[j], header[j] if j < len(header) else "", bold=True)
        for r in body:
            cells = table.add_row().cells
            for j in range(cols):
                set_cell(cells[j], r[j] if j < len(r) else "")
        keep_rows_whole(table)
        repeat_header(table)
        fit_columns(table, [header] + body, cols)
        doc.add_paragraph().paragraph_format.space_after = Pt(0)
        continue

    # list item, bullet or numbered, with its continuation lines
    m_bullet = re.match(r"^- (.*)", stripped)
    m_number = re.match(r"^(\d+)\. (.*)", stripped)
    if m_bullet or m_number:
        flush_paragraph()
        text = m_bullet.group(1) if m_bullet else m_number.group(2)
        i += 1
        while i < len(lines) and lines[i].startswith("  ") and lines[i].strip():
            text += " " + lines[i].strip()
            i += 1
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_after = Pt(4)
        pf.left_indent = Cm(0.9)
        pf.first_line_indent = Cm(-0.6)
        if m_number:
            add_runs(p, f"{m_number.group(1)}. {text}")
        else:
            add_runs(p, f"• {text}")
        continue

    para_buffer.append(stripped)
    i += 1

flush_paragraph()
glue_tables(doc)
doc.save(OUT)
print("saved", OUT)
