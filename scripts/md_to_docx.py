"""Convert a learning-guide Markdown file into a .docx with only the Python standard library.

Usage: python scripts/md_to_docx.py docs/learning/CH08.md   -> docs/learning/CH08.docx
Supports: # / ## / ### headings, paragraphs, "- " bullets, "1. " numbered items, pipe tables,
**bold** and `code` inline spans. The Markdown file stays the source of truth.
"""

import re
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>"""

RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""


def _style(sid, name, size, bold=False, color="000000", based="Normal"):
    b = "<w:b/>" if bold else ""
    return (f'<w:style w:type="paragraph" w:styleId="{sid}"><w:name w:val="{name}"/><w:basedOn w:val="{based}"/>'
            f'<w:pPr><w:keepNext/><w:spacing w:before="240" w:after="120"/></w:pPr>'
            f'<w:rPr>{b}<w:color w:val="{color}"/><w:sz w:val="{size}"/></w:rPr></w:style>')


STYLES = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
          '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/>'
          '<w:pPr><w:spacing w:after="120" w:line="276" w:lineRule="auto"/></w:pPr>'
          '<w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:sz w:val="22"/></w:rPr></w:style>'
          + _style("Title", "Title", 44, True, "1F3864")
          + _style("Heading1", "heading 1", 32, True, "1F3864")
          + _style("Heading2", "heading 2", 26, True, "2E74B5")
          + _style("Heading3", "heading 3", 23, True, "2E74B5")
          + '<w:style w:type="table" w:styleId="Grid"><w:name w:val="Table Grid"/><w:tblPr><w:tblBorders>'
          + "".join(f'<w:{s} w:val="single" w:sz="4" w:color="A6A6A6"/>'
                    for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
          + '</w:tblBorders></w:tblPr></w:style></w:styles>')


def runs(text, bold_all=False):
    """Turn **bold** and `code` spans into Word runs."""
    out = []
    for part in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
        if not part:
            continue
        props = ""
        if part.startswith("**") and part.endswith("**"):
            part, props = part[2:-2], "<w:b/>"
        elif part.startswith("`") and part.endswith("`"):
            part, props = part[1:-1], '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/><w:color w:val="C7254E"/>'
        if bold_all:
            props += "<w:b/>"
        out.append(f'<w:r><w:rPr>{props}</w:rPr><w:t xml:space="preserve">{escape(part)}</w:t></w:r>')
    return "".join(out)


def para(text, style=None, prefix=""):
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    if prefix:
        ppr = '<w:pPr><w:ind w:left="360" w:hanging="360"/></w:pPr>'
        text = prefix + text
    return f"<w:p>{ppr}{runs(text)}</w:p>"


def table(rows):
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    cells = [r for r in cells if not all(re.fullmatch(r":?-{2,}:?", c) for c in r)]
    xml = ['<w:tbl><w:tblPr><w:tblStyle w:val="Grid"/><w:tblW w:w="5000" w:type="pct"/></w:tblPr>']
    for i, row in enumerate(cells):
        xml.append("<w:tr>")
        for c in row:
            shade = '<w:tcPr><w:shd w:val="clear" w:fill="DEEAF6"/></w:tcPr>' if i == 0 else ""
            xml.append(f"<w:tc>{shade}<w:p>{runs(c, bold_all=(i == 0))}</w:p></w:tc>")
        xml.append("</w:tr>")
    xml.append("</w:tbl><w:p/>")
    return "".join(xml)


def convert(md_text):
    body, lines, i = [], md_text.splitlines(), 0
    first_heading = True
    while i < len(lines):
        line = lines[i].rstrip()
        if line.startswith("|"):
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append(lines[i])
                i += 1
            body.append(table(block))
            continue
        if line.startswith("```"):
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                body.append(f'<w:p><w:r><w:rPr><w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/><w:sz w:val="18"/>'
                            f'</w:rPr><w:t xml:space="preserve">{escape(lines[i])}</w:t></w:r></w:p>')
                i += 1
        elif m := re.match(r"^(#{1,3}) (.*)", line):
            level = len(m.group(1))
            style = "Title" if level == 1 and first_heading else f"Heading{level}"
            first_heading = False
            body.append(para(m.group(2), style))
        elif m := re.match(r"^\s*[-*] (.*)", line):
            body.append(para(m.group(1), prefix="\u2022  "))
        elif m := re.match(r"^\s*(\d+)\. (.*)", line):
            body.append(para(m.group(2), prefix=f"{m.group(1)}.  "))
        elif line.strip() and not line.startswith("<!--"):
            body.append(para(line))
        i += 1
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
            + "".join(body)
            + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
              '<w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134"/></w:sectPr></w:body></w:document>')


def main(path):
    src = Path(path)
    out = src.with_suffix(".docx")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", CONTENT_TYPES)
        z.writestr("_rels/.rels", RELS)
        z.writestr("word/_rels/document.xml.rels", DOC_RELS)
        z.writestr("word/styles.xml", STYLES)
        z.writestr("word/document.xml", convert(src.read_text(encoding="utf-8")))
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1])
