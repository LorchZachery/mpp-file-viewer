"""A small Excel (.xlsx) writer: several sheets, real dates and numbers, header filter, outline groups."""
import datetime as dt
import re
import zipfile
from xml.sax.saxutils import escape

_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
# cell styles, by position in cellXfs below
PLAIN, HEAD, DATE, BOLD, BOLD_DATE, WRAP = range(6)


def _col(n):
    s = ""
    while n >= 0:
        s = chr(65 + n % 26) + s
        n = n // 26 - 1
    return s


def _cell(ref, v, bold, wrap):
    if v is None or v == "" or v is False:
        return ""
    if v is True:
        v = "Yes"
    if isinstance(v, dt.datetime):
        serial = (v - dt.datetime(1899, 12, 30)).total_seconds() / 86400
        return '<c r="%s" s="%d"><v>%.10f</v></c>' % (ref, BOLD_DATE if bold else DATE, serial)
    if isinstance(v, (int, float)):
        return '<c r="%s" s="%d"><v>%r</v></c>' % (ref, BOLD if bold else PLAIN, v)
    text = escape(_BAD.sub("", str(v))[:32767])
    style = WRAP if wrap else BOLD if bold else PLAIN
    return '<c r="%s" s="%d" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, style, text)


def _sheet(heads, rows, levels, bold):
    widths = []
    for i, h in enumerate(heads):
        longest = max([len(h) + 3] + [16 if isinstance(r[i], dt.datetime) else len(str(r[i] or "")) for r in rows[:500]])
        widths.append(min(max(longest + 1, 6), 60))
    deepest = min(max(levels or [0]), 7)
    out = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<worksheet xmlns="http://schemas.openxmlformats.org/'
           'spreadsheetml/2006/main"><sheetPr><outlinePr summaryBelow="0"/></sheetPr><sheetViews><sheetView '
           'workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView>'
           '</sheetViews><sheetFormatPr defaultRowHeight="15"%s/><cols>' % (
               ' outlineLevelRow="%d"' % deepest if deepest else "")]
    out += ['<col min="%d" max="%d" width="%d" customWidth="1"/>' % (i + 1, i + 1, w) for i, w in enumerate(widths)]
    out.append('</cols><sheetData><row r="1">')
    out += ['<c r="%s1" s="%d" t="inlineStr"><is><t>%s</t></is></c>' % (_col(i), HEAD, escape(_BAD.sub("", h)))
            for i, h in enumerate(heads)]
    out.append("</row>")
    for n, r in enumerate(rows):
        lv = min(levels[n], 7) if levels else 0
        out.append('<row r="%d"%s>' % (n + 2, ' outlineLevel="%d"' % lv if lv else ""))
        b = bool(bold and bold[n])
        out += [_cell(_col(i) + str(n + 2), v, b, heads[i] == "Notes") for i, v in enumerate(r)]
        out.append("</row>")
    out.append("</sheetData>")
    if rows:
        out.append('<autoFilter ref="A1:%s%d"/>' % (_col(len(heads) - 1), len(rows) + 1))
    out.append("</worksheet>")
    return "".join(out)


def write(path, sheets):
    """sheets: [(name, headers, rows, outline levels or None, bold flags or None)]"""
    ns = "http://schemas.openxmlformats.org/"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="%spackage/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" '
                   'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                   'spreadsheetml.styles+xml"/>%s</Types>' % (ns, "".join(
                       '<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-'
                       'officedocument.spreadsheetml.worksheet+xml"/>' % (i + 1) for i in range(len(sheets)))))
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="%spackage/2006/relationships">'
                   '<Relationship Id="rId1" Type="%sofficeDocument/2006/relationships/officeDocument" '
                   'Target="xl/workbook.xml"/></Relationships>' % (ns, ns))
        z.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="%sspreadsheetml/2006/main" '
                   'xmlns:r="%sofficeDocument/2006/relationships"><sheets>%s</sheets></workbook>' % (ns, ns, "".join(
                       '<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (escape(s[0]), i + 1, i + 1)
                       for i, s in enumerate(sheets))))
        z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="%spackage/2006/'
                   'relationships">%s<Relationship Id="rId%d" Type="%sofficeDocument/2006/relationships/styles" '
                   'Target="styles.xml"/></Relationships>' % (ns, "".join(
                       '<Relationship Id="rId%d" Type="%sofficeDocument/2006/relationships/worksheet" '
                       'Target="worksheets/sheet%d.xml"/>' % (i + 1, ns, i + 1) for i in range(len(sheets))),
                       len(sheets) + 1, ns))
        z.writestr("xl/styles.xml", '<?xml version="1.0" encoding="UTF-8"?><styleSheet xmlns="%sspreadsheetml/2006/main">'
                   '<numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy\\-mm\\-dd\\ hh:mm"/></numFmts>'
                   '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/>'
                   '<name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill>'
                   '<fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor '
                   'rgb="FFE4EAF1"/></patternFill></fill></fills><borders count="1"><border/></borders>'
                   '<cellStyleXfs count="1"><xf/></cellStyleXfs><cellXfs count="6"><xf/>'
                   '<xf fontId="1" fillId="2" applyFont="1" applyFill="1"/><xf numFmtId="164" applyNumberFormat="1"/>'
                   '<xf fontId="1" applyFont="1"/><xf numFmtId="164" fontId="1" applyNumberFormat="1" applyFont="1"/>'
                   '<xf applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>' % ns)
        for i, (_name, heads, rows, levels, bold) in enumerate(sheets):
            z.writestr("xl/worksheets/sheet%d.xml" % (i + 1), _sheet(heads, rows, levels, bold))
