"""rapor_nihai.py'nin ürettiği sınırlı HTML'i .docx'e çevirir (ek kütüphane gerektirmez).
Desteklenen: h1-h3, p, ul/li, table (td.win / td.lose), figure (img veya svg), figcaption, div.page/warn/box, b, i, span."""
import struct
import subprocess
import tempfile
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse
from xml.sax.saxutils import escape

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PAGE_W, PAGE_H, MARGIN = 11906, 16838, 1020          # A4, 1,8 cm
TEXT_W = PAGE_W - 2 * MARGIN                          # dxa
EMU_PER_DXA = 635


# ------------------------------------------------------------------ HTML ağacı
class Node:
    def __init__(self, tag, attrs=None):
        self.tag, self.attrs, self.kids = tag, attrs or {}, []


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root"); self.stack = [self.root]

    def handle_starttag(self, tag, attrs):
        n = Node(tag, dict(attrs)); self.stack[-1].kids.append(n)
        if tag not in ("img", "br"):
            self.stack.append(n)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]; break

    def handle_data(self, data):
        self.stack[-1].kids.append(data)


# ------------------------------------------------------------------ metin
def runs(node, bold=False, italic=False, size=None, shade=None):
    out = []
    for k in node.kids:
        if isinstance(k, str):
            if not k:
                continue
            rpr = ("<w:b/>" if bold else "") + ("<w:i/>" if italic else "")
            if size:
                rpr += f"<w:sz w:val='{size}'/><w:szCs w:val='{size}'/>"
            if shade:
                rpr += f"<w:shd w:val='clear' w:color='auto' w:fill='{shade}'/>"
            out.append(f"<w:r><w:rPr>{rpr}</w:rPr><w:t xml:space='preserve'>{escape(k)}</w:t></w:r>")
        elif k.tag == "br":
            out.append("<w:r><w:br/></w:r>")
        else:
            cls = k.attrs.get("class", "")
            sh = "D9EFDC" if cls == "win" else "F6CCCC" if cls == "lose" else shade
            out.append(runs(k, bold or k.tag == "b", italic or k.tag == "i", size, sh))
    return "".join(out)


def para(content, style=None, extra=""):
    ppr = (f"<w:pStyle w:val='{style}'/>" if style else "") + extra
    return f"<w:p><w:pPr>{ppr}</w:pPr>{content}</w:p>"


def callout(node, fill, line):
    ppr = (f"<w:pBdr>" + "".join(f"<w:{s} w:val='single' w:sz='6' w:space='4' w:color='{line}'/>" for s in ("top", "left", "bottom", "right")) +
           f"</w:pBdr><w:shd w:val='clear' w:color='auto' w:fill='{fill}'/><w:ind w:left='100' w:right='100'/>")
    out, inline = [], Node("span")

    def flush():
        if inline.kids:
            out.append(para(runs(inline), extra=ppr)); inline.kids = []
    for k in node.kids:
        if not isinstance(k, str) and k.tag == "ul":
            flush()
            for li in k.kids:
                if not isinstance(li, str):
                    out.append(para("<w:r><w:t xml:space='preserve'>• </w:t></w:r>" + runs(li), extra=ppr))
        else:
            inline.kids.append(k)
    flush()
    return "".join(out) + para("", extra="<w:spacing w:after='0' w:line='120' w:lineRule='auto'/>")


# ------------------------------------------------------------------ tablo
def find_all(node, tag):
    for k in node.kids:
        if not isinstance(k, str):
            if k.tag == tag:
                yield k
            else:
                yield from find_all(k, tag)


def plain(node):
    return "".join(k if isinstance(k, str) else plain(k) for k in node.kids)


def table_xml(node):
    rows = [[c for c in tr.kids if not isinstance(c, str)] for tr in find_all(node, "tr")]
    n = max(len(r) for r in rows)
    # sütun genişliği: en uzun metne göre, alt ve üst sınırlı
    weight = [max(min(max(len(plain(r[i])) for r in rows if i < len(r)), 60), 7) for i in range(n)]
    widths = [int(TEXT_W * w / sum(weight)) for w in weight]
    widths[-1] += TEXT_W - sum(widths)
    size = 14 if n >= 7 else 16
    border = "".join(f"<w:{s} w:val='single' w:sz='4' w:space='0' w:color='999999'/>" for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    x = [f"<w:tbl><w:tblPr><w:tblW w:w='{TEXT_W}' w:type='dxa'/><w:tblBorders>{border}</w:tblBorders><w:tblLayout w:type='fixed'/>"
         "<w:tblCellMar><w:left w:w='60' w:type='dxa'/><w:right w:w='60' w:type='dxa'/></w:tblCellMar></w:tblPr><w:tblGrid>"]
    x += [f"<w:gridCol w:w='{w}'/>" for w in widths]
    x.append("</w:tblGrid>")
    for ri, r in enumerate(rows):
        head = r[0].tag == "th"
        x.append("<w:tr><w:trPr><w:cantSplit/>" + ("<w:tblHeader/>" if head else "") + "</w:trPr>")
        for i, c in enumerate(r):
            cls = c.attrs.get("class", "")
            fill = "EEEEEE" if head else "D9EFDC" if cls == "win" else "F6CCCC" if cls == "lose" else None
            shd = f"<w:shd w:val='clear' w:color='auto' w:fill='{fill}'/>" if fill else ""
            x.append(f"<w:tc><w:tcPr><w:tcW w:w='{widths[i]}' w:type='dxa'/>{shd}</w:tcPr>" +
                     para(runs(c, bold=head, size=size), "TabloMetni", "<w:keepNext/>" if len(rows) <= 20 and ri < len(rows) - 1 else "") + "</w:tc>")
        x.append("</w:tr>")
    x.append("</w:tbl>")
    return "".join(x) + para("", extra="<w:spacing w:after='0' w:line='160' w:lineRule='auto'/>")


# ------------------------------------------------------------------ görsel
def png_size(path):
    with open(path, "rb") as f:
        return struct.unpack(">II", f.read(24)[16:24])


def svg_to_png(svg_text, w, h, out):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp) / "s.html"
        page.write_text(f"<!DOCTYPE html><meta charset='utf-8'><body style='margin:0;width:{w}px'>{svg_text}</body>", encoding="utf-8")
        shot = Path(tmp) / "s.png"
        subprocess.run([EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2.5", f"--window-size={w},{h}",
                        f"--user-data-dir={Path(tmp) / 'edge'}", f"--screenshot={shot}", page.as_uri()], check=True, timeout=120)
        assert shot.exists()
        out.write_bytes(shot.read_bytes())


class Doc:
    def __init__(self, workdir):
        self.images, self.workdir, self.svg_n = [], Path(workdir), 0

    def drawing(self, path, width_frac, max_h=TEXT_W * 1.38):
        pw, ph = png_size(path)
        cx = int(TEXT_W * width_frac); cy = int(cx * ph / pw)
        if cy > max_h:
            cx, cy = int(cx * max_h / cy), int(max_h)
        self.images.append(Path(path)); i = len(self.images)
        ex, ey = cx * EMU_PER_DXA, cy * EMU_PER_DXA
        return para(f"<w:r><w:drawing><wp:inline><wp:extent cx='{ex}' cy='{ey}'/><wp:docPr id='{i}' name='Sekil {i}'/>"
                    "<a:graphic><a:graphicData uri='http://schemas.openxmlformats.org/drawingml/2006/picture'><pic:pic>"
                    f"<pic:nvPicPr><pic:cNvPr id='{i}' name='s{i}.png'/><pic:cNvPicPr/></pic:nvPicPr>"
                    f"<pic:blipFill><a:blip r:embed='img{i}'/><a:stretch><a:fillRect/></a:stretch></pic:blipFill>"
                    f"<pic:spPr><a:xfrm><a:off x='0' y='0'/><a:ext cx='{ex}' cy='{ey}'/></a:xfrm><a:prstGeom prst='rect'><a:avLst/></a:prstGeom></pic:spPr>"
                    "</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>", extra="<w:keepNext/><w:jc w:val='center'/>")

    def figure(self, node, raw_svgs):
        out = []
        for k in node.kids:
            if isinstance(k, str):
                continue
            if k.tag == "img":
                path = Path(unquote(urlparse(k.attrs["src"]).path).lstrip("/"))
                frac = float(k.attrs.get("style", "width:100%").split(":")[1].rstrip("%; ")) / 100
                out.append(self.drawing(path, frac))
            elif k.tag == "svg":
                svg = raw_svgs[self.svg_n]; self.svg_n += 1
                vb = svg.split("viewBox='")[1].split("'")[0].split()
                w, h = int(float(vb[2])), int(float(vb[3]))
                png = self.workdir / f"akis{self.svg_n}.png"
                svg_to_png(svg, w, h + 4, png)
                out.append(self.drawing(png, 1.0))
            elif k.tag == "figcaption":
                out.append(para(runs(k), "SekilAltiYazi"))
        return "".join(out)


# ------------------------------------------------------------------ paket
NS = ("xmlns:w='http://schemas.openxmlformats.org/wordprocessingml/2006/main' "
      "xmlns:r='http://schemas.openxmlformats.org/officeDocument/2006/relationships' "
      "xmlns:wp='http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing' "
      "xmlns:a='http://schemas.openxmlformats.org/drawingml/2006/main' "
      "xmlns:pic='http://schemas.openxmlformats.org/drawingml/2006/picture'")


def style(sid, name, size, bold=False, before=0, after=80, keep=False, outline=None, color=None):
    ppr = ("<w:keepNext/>" if keep else "") + f"<w:spacing w:before='{before}' w:after='{after}'/>" + (f"<w:outlineLvl w:val='{outline}'/>" if outline is not None else "")
    rpr = ("<w:b/>" if bold else "") + (f"<w:color w:val='{color}'/>" if color else "") + f"<w:sz w:val='{size}'/><w:szCs w:val='{size}'/>"
    based = "<w:basedOn w:val='Normal'/><w:next w:val='Normal'/>" if sid != "Normal" else ""
    dflt = " w:default='1'" if sid == "Normal" else ""
    return f"<w:style w:type='paragraph' w:styleId='{sid}'{dflt}><w:name w:val='{name}'/>{based}<w:qFormat/><w:pPr>{ppr}</w:pPr><w:rPr>{rpr}</w:rPr></w:style>"


STYLES = (f"<?xml version='1.0' encoding='UTF-8'?><w:styles {NS}><w:docDefaults><w:rPrDefault><w:rPr>"
          "<w:rFonts w:ascii='Calibri' w:hAnsi='Calibri' w:cs='Calibri' w:eastAsia='Calibri'/><w:lang w:val='tr-TR'/></w:rPr></w:rPrDefault></w:docDefaults>" +
          style("Normal", "Normal", 21) + style("Title", "Title", 32, True, 0, 160, True) +
          style("Heading1", "heading 1", 28, True, 240, 120, True, 0, "1F3864") + style("Heading2", "heading 2", 23, True, 160, 80, True, 1, "1F3864") +
          style("ListeMadde", "List Bullet", 21, after=40).replace("<w:pPr>", "<w:pPr><w:numPr><w:numId w:val='1'/></w:numPr>") +
          style("TabloMetni", "Tablo Metni", 16, after=0) + style("SekilAltiYazi", "caption", 17, after=160, color="444444") + "</w:styles>")

NUMBERING = (f"<?xml version='1.0' encoding='UTF-8'?><w:numbering {NS}><w:abstractNum w:abstractNumId='0'><w:lvl w:ilvl='0'><w:start w:val='1'/>"
             "<w:numFmt w:val='bullet'/><w:lvlText w:val='•'/><w:lvlJc w:val='left'/><w:pPr><w:ind w:left='357' w:hanging='238'/></w:pPr></w:lvl></w:abstractNum>"
             "<w:num w:numId='1'><w:abstractNumId w:val='0'/></w:num></w:numbering>")


def build(body_html, out, workdir):
    raw_svgs, rest = [], body_html
    while "<svg" in rest:
        i = rest.index("<svg"); j = rest.index("</svg>", i) + 6
        raw_svgs.append(rest[i:j]); rest = rest[j:]
    t = Tree(); t.feed(body_html)
    doc = Doc(workdir); x = []
    pending_break = False

    def emit(node):
        nonlocal pending_break
        if isinstance(node, str):
            return
        tag, cls = node.tag, node.attrs.get("class", "")
        if tag == "div" and cls == "page":
            pending_break = True; return
        if tag in ("h1", "h2", "h3"):
            extra = "<w:pageBreakBefore/>" if pending_break else ""
            pending_break = False
            x.append(para(runs(node), {"h1": "Title", "h2": "Heading1", "h3": "Heading2"}[tag], extra))
        elif tag == "p" and cls == "cap":                      # tablo başlığı: tabloyla aynı sayfada kalır
            x.append(para(runs(node), "SekilAltiYazi", "<w:keepNext/><w:spacing w:before='80' w:after='60'/>"))
        elif tag == "p":
            x.append(para(runs(node)))
        elif tag == "ul":
            x.extend(para(runs(li), "ListeMadde") for li in node.kids if not isinstance(li, str))
        elif tag == "table":
            x.append(table_xml(node))
        elif tag == "figure":
            x.append(doc.figure(node, raw_svgs))
        elif tag == "div" and cls in ("warn", "box"):
            x.append(callout(node, "FDF0F0" if cls == "warn" else "F1FAF3", "CC4444" if cls == "warn" else "55BB88"))
        else:
            for k in node.kids:
                emit(k)

    for k in t.root.kids:
        emit(k)
    sect = (f"<w:sectPr><w:footerReference w:type='default' r:id='ftr'/><w:pgSz w:w='{PAGE_W}' w:h='{PAGE_H}'/>"
            f"<w:pgMar w:top='{MARGIN}' w:right='{MARGIN}' w:bottom='{MARGIN}' w:left='{MARGIN}' w:header='567' w:footer='567' w:gutter='0'/></w:sectPr>")
    document = f"<?xml version='1.0' encoding='UTF-8'?><w:document {NS}><w:body>{''.join(x)}{sect}</w:body></w:document>"
    footer = (f"<?xml version='1.0' encoding='UTF-8'?><w:ftr {NS}><w:p><w:pPr><w:jc w:val='center'/></w:pPr>"
              "<w:fldSimple w:instr=' PAGE '><w:r><w:t>1</w:t></w:r></w:fldSimple></w:p></w:ftr>")
    rt = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
    rels = (f"<?xml version='1.0' encoding='UTF-8'?><Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
            f"<Relationship Id='sty' Type='{rt}styles' Target='styles.xml'/><Relationship Id='num' Type='{rt}numbering' Target='numbering.xml'/>"
            f"<Relationship Id='ftr' Type='{rt}footer' Target='footer1.xml'/>" +
            "".join(f"<Relationship Id='img{i}' Type='{rt}image' Target='media/s{i}.png'/>" for i in range(1, len(doc.images) + 1)) + "</Relationships>")
    wm = "application/vnd.openxmlformats-officedocument.wordprocessingml."
    types = ("<?xml version='1.0' encoding='UTF-8'?><Types xmlns='http://schemas.openxmlformats.org/package/2006/content-types'>"
             "<Default Extension='rels' ContentType='application/vnd.openxmlformats-package.relationships+xml'/><Default Extension='xml' ContentType='application/xml'/>"
             "<Default Extension='png' ContentType='image/png'/>"
             f"<Override PartName='/word/document.xml' ContentType='{wm}document.main+xml'/><Override PartName='/word/styles.xml' ContentType='{wm}styles+xml'/>"
             f"<Override PartName='/word/numbering.xml' ContentType='{wm}numbering+xml'/><Override PartName='/word/footer1.xml' ContentType='{wm}footer+xml'/></Types>")
    root_rels = ("<?xml version='1.0' encoding='UTF-8'?><Relationships xmlns='http://schemas.openxmlformats.org/package/2006/relationships'>"
                 f"<Relationship Id='doc' Type='{rt}officeDocument' Target='word/document.xml'/></Relationships>")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in [("[Content_Types].xml", types), ("_rels/.rels", root_rels), ("word/document.xml", document), ("word/styles.xml", STYLES),
                           ("word/numbering.xml", NUMBERING), ("word/footer1.xml", footer), ("word/_rels/document.xml.rels", rels)]:
            z.writestr(name, data)
        for i, p in enumerate(doc.images, 1):
            z.write(p, f"word/media/s{i}.png")
