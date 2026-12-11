# =============================================================================
# docxkit.py - small helper layer on top of python-docx for the project's Word
#              documents (User_Manual.docx and DESIGN.docx)
# =============================================================================
#
# Gives both documents the same look as the SandelinsEarPressure documents:
# teal (#0A6C74) headings, Segoe UI body text, tables with a teal header row,
# "Tip"/"Note"/"Warning" boxes with a coloured bar on the left, numbered
# lists that restart at 1, figures with captions, a table of contents and a
# footer with the page number.
#
# The table of contents and page numbers are Word FIELDS: python-docx can
# insert them but not compute them. Word fills them in when the document is
# opened and the fields are updated; build scripts do that automatically
# through Word (COM) with update_fields_with_word(), if Word is installed.
#
# Needs: pip install python-docx
# =============================================================================

import copy
import re
import subprocess
from pathlib import Path

import docx
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

# ---- Colours and fonts (same as the web page and the slides) ----------------
TEAL = RGBColor(0x0A, 0x6C, 0x74)
INK = RGBColor(0x18, 0x22, 0x2A)
MUTED = RGBColor(0x56, 0x66, 0x70)
RED = RGBColor(0xC9, 0x2D, 0x25)
FONT = 'Segoe UI'
# Hex strings for XML attributes (shading / borders want "RRGGBB" text).
HEX_TEAL, HEX_RED, HEX_AMBER, HEX_LIGHT = '0A6C74', 'C92D25', 'D89A00', 'EEF4F5'


def new_document():
    """Create a document with A4 pages, 2 cm margins and the project's styles."""
    d = docx.Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)      # A4 portrait
    sec.orientation = WD_ORIENT.PORTRAIT
    for side in ('left_margin', 'right_margin', 'top_margin', 'bottom_margin'):
        setattr(sec, side, Cm(2.0))
    # Body text: Segoe UI 10 pt, dark ink, a little space after each paragraph.
    normal = d.styles['Normal']
    normal.font.name = FONT
    normal.font.size = Pt(10)
    normal.font.color.rgb = INK
    # East-Asian font name must be set too, or Word may substitute the font.
    normal.element.rPr.rFonts.set(qn('w:eastAsia'), FONT)
    normal.paragraph_format.space_after = Pt(6)
    # Headings: teal, bold, Segoe UI; level 1 larger with space above.
    for name, size, before in (('Heading 1', 16, 18), ('Heading 2', 12.5, 12), ('Heading 3', 11, 10)):
        st = d.styles[name]
        st.font.name = FONT
        st.font.size = Pt(size)
        st.font.bold = True
        st.font.color.rgb = TEAL
        st.element.rPr.rFonts.set(qn('w:eastAsia'), FONT)
        st.paragraph_format.space_before = Pt(before)
        st.paragraph_format.space_after = Pt(6)
    # List paragraphs use the body font as well.
    for name in ('List Number', 'List Bullet'):
        d.styles[name].font.name = FONT
        d.styles[name].font.size = Pt(10)
    return d


def runs(p, md, size=None, color=None):
    """Add text to paragraph p. **text** is bold, `text` is monospace (Consolas)."""
    for part in re.split(r'(\*\*[^*]+\*\*|`[^`]+`)', md):
        if not part:
            continue
        if part.startswith('**'):
            r = p.add_run(part[2:-2])
            r.bold = True
        elif part.startswith('`'):
            r = p.add_run(part[1:-1])
            r.font.name = 'Consolas'
        else:
            r = p.add_run(part)
        if size:
            r.font.size = Pt(size)
        if color is not None:
            r.font.color.rgb = color
    return p


def para(d, md='', size=None, color=None, align=None, after=None, before=None):
    """Body paragraph with **bold** / `code` markup."""
    p = d.add_paragraph()
    runs(p, md, size, color)
    if align:
        p.alignment = align
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    if before is not None:
        p.paragraph_format.space_before = Pt(before)
    return p


def heading(d, text, level=1):
    """Heading (numbers are written into the text, e.g. "3.1 USB driver")."""
    return d.add_heading(text, level)


def page_break(d):
    d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


def _restart_numbering(d):
    """Create a new numbering instance for "List Number" that starts at 1.

    python-docx's "List Number" style shares ONE list across the whole
    document, so a second list would continue 6, 7, 8... This adds a new
    <w:num> pointing at the same abstract list definition, with a start
    override of 1, and returns its id for the paragraphs of the new list.
    """
    numbering = d.part.numbering_part.element
    # numId used by the "List Number" style itself
    style_num = d.styles['List Number'].element.pPr.numPr.numId.val
    old = next(n for n in numbering.findall(qn('w:num')) if n.get(qn('w:numId')) == str(style_num))
    nid = max(int(n.get(qn('w:numId'))) for n in numbering.findall(qn('w:num'))) + 1
    num = OxmlElement('w:num')
    num.set(qn('w:numId'), str(nid))
    a = OxmlElement('w:abstractNumId')
    a.set(qn('w:val'), old.find(qn('w:abstractNumId')).get(qn('w:val')))
    num.append(a)
    ov = OxmlElement('w:lvlOverride')
    ov.set(qn('w:ilvl'), '0')
    so = OxmlElement('w:startOverride')
    so.set(qn('w:val'), '1')
    ov.append(so)
    num.append(ov)
    numbering.append(num)
    return nid


def numbered(d, items):
    """Numbered list (1, 2, 3 ...) that always restarts at 1."""
    nid = _restart_numbering(d)
    for md in items:
        p = d.add_paragraph(style='List Number')
        runs(p, md)
        p.paragraph_format.space_after = Pt(3)
        # Point this paragraph at the new numbering instance.
        pPr = p._p.get_or_add_pPr()
        numPr = OxmlElement('w:numPr')
        ilvl = OxmlElement('w:ilvl')
        ilvl.set(qn('w:val'), '0')
        numId = OxmlElement('w:numId')
        numId.set(qn('w:val'), str(nid))
        numPr.append(ilvl)
        numPr.append(numId)
        pPr.append(numPr)


def bullets(d, items):
    """Bulleted list."""
    for md in items:
        p = d.add_paragraph(style='List Bullet')
        runs(p, md)
        p.paragraph_format.space_after = Pt(3)


def callout(d, kind, md):
    """Tip / Note / Warning box: bold coloured label + text, coloured bar on the left."""
    color = {'Tip': HEX_TEAL, 'Note': HEX_AMBER, 'Warning': HEX_RED, 'Important': HEX_RED}[kind]
    p = d.add_paragraph()
    r = p.add_run(kind + '  ')
    r.bold = True
    r.font.color.rgb = RGBColor.from_string(color)
    runs(p, md)
    pPr = p._p.get_or_add_pPr()
    bdr = OxmlElement('w:pBdr')
    left = OxmlElement('w:left')
    for k, v in (('val', 'single'), ('sz', '18'), ('space', '8'), ('color', color)):
        left.set(qn('w:' + k), v)
    bdr.append(left)
    pPr.append(bdr)
    p.paragraph_format.left_indent = Cm(0.35)
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(8)
    return p


def _shade(cell, hex_fill):
    """Background colour of a table cell."""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), hex_fill)
    tcPr.append(shd)


def table(d, header, rows, widths_cm, size=9.5):
    """Table with a teal header row and light banded rows.

    header: list of column titles; rows: list of lists of markup strings;
    widths_cm: column widths in cm (should add up to the 17 cm text width).
    """
    t = d.add_table(rows=1 + len(rows), cols=len(header))
    t.style = d.styles['Table Grid']                # thin grid lines
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    t.autofit = False
    for ri, vals in enumerate([header] + rows):
        for ci, val in enumerate(vals):
            cell = t.cell(ri, ci)
            cell.width = Cm(widths_cm[ci])
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            runs(p, val, size=size, color=RGBColor(0xFF, 0xFF, 0xFF) if ri == 0 else None)
            if ri == 0:
                for r in p.runs:
                    r.bold = True
                _shade(cell, HEX_TEAL)
            elif ri % 2 == 0:
                _shade(cell, HEX_LIGHT)
    d.add_paragraph().paragraph_format.space_after = Pt(2)   # breathing space after the table
    return t


def figure(d, image_path, width_cm, caption):
    """Centred picture with an italic grey caption below."""
    d.add_picture(str(image_path), width=Cm(width_cm))
    d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = para(d, caption, size=9, color=MUTED, align=WD_ALIGN_PARAGRAPH.CENTER, after=10)
    for r in p.runs:
        r.italic = True


def _field(p, instr):
    """Insert a Word field (e.g. 'PAGE' or a TOC) into paragraph p."""
    r = p.add_run()
    b = OxmlElement('w:fldChar')
    b.set(qn('w:fldCharType'), 'begin')
    r._r.append(b)
    r = p.add_run()
    t = OxmlElement('w:instrText')
    t.set(qn('xml:space'), 'preserve')
    t.text = ' ' + instr + ' '
    r._r.append(t)
    r = p.add_run()
    s = OxmlElement('w:fldChar')
    s.set(qn('w:fldCharType'), 'separate')
    r._r.append(s)
    # Placeholder text, replaced when Word updates the field.
    p.add_run('(right-click and choose Update Field)' if instr.startswith('TOC') else '1')
    r = p.add_run()
    e = OxmlElement('w:fldChar')
    e.set(qn('w:fldCharType'), 'end')
    r._r.append(e)


def toc(d, title='Contents'):
    """'Contents' heading (not itself listed) followed by a TOC field for levels 1-2."""
    p = para(d, '**' + title + '**', size=16, color=TEAL, after=8)
    p = d.add_paragraph()
    _field(p, 'TOC \\o "1-2" \\h \\z \\u')


def footer(d, text):
    """Centred grey footer: '<text> · page N' on every page."""
    p = d.sections[0].footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text + ' · page ')
    r.font.size = Pt(8)
    r.font.color.rgb = MUTED
    _field(p, 'PAGE')
    for r in p.runs:
        r.font.size = Pt(8)
        r.font.color.rgb = MUTED


def update_fields_with_word(path, pdf_path=None):
    """Open the .docx in Word (COM, via PowerShell), update TOC and page fields,
    save, and optionally export a PDF for checking. Returns the page count,
    or None if Word is not available (the document is then still valid; Word
    asks to update the fields when it is opened)."""
    path = str(Path(path).resolve())
    ps = ("$w = New-Object -ComObject Word.Application; $w.Visible = $false; "
          f"$d = $w.Documents.Open('{path}'); "
          "foreach($t in $d.TablesOfContents){ $t.Update() }; $d.Fields.Update() | Out-Null; $d.Save(); "
          + (f"$d.ExportAsFixedFormat('{Path(pdf_path).resolve()}', 17); " if pdf_path else '')
          + "$n = $d.ComputeStatistics(2); $d.Close(); $w.Quit(); $n")
    try:
        out = subprocess.run(['powershell.exe', '-NoProfile', '-Command', ps],
                             capture_output=True, text=True, timeout=180)
        return int(out.stdout.strip().splitlines()[-1])
    except Exception:
        return None
