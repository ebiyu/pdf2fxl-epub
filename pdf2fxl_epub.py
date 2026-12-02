"""PDF を固定レイアウト EPUB3 に変換する（1ページ目を表紙に設定）。

必要: pip install pymupdf

使い方:
    python pdf2fxl_epub.py input.pdf
    python pdf2fxl_epub.py input.pdf -o out.epub --title "書名" --author "著者" --dpi 200 --dir ltr
"""

import argparse
import datetime
import uuid
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

try:
    import pymupdf as fitz  # PyMuPDF
except ImportError:
    import fitz  # 古い PyMuPDF


def render_pages(doc, dpi, fmt, quality):
    """各ページを画像化して (page, bytes, width, height) を返す。"""
    zoom = dpi / 72
    mat = fitz.Matrix(zoom, zoom)
    for page in doc:
        pix = page.get_pixmap(matrix=mat, alpha=False)
        if fmt == "jpeg":
            data = pix.tobytes("jpeg", jpg_quality=quality)
        else:
            data = pix.tobytes("png")
        yield page, data, pix.width, pix.height


def text_layer(page, zoom):
    """PDF の文字を1文字ずつ、画像上の同じ位置に透明テキストとして配置する HTML を返す。"""
    # 画像化と同じ座標系（回転・CropBox 反映後）に合わせる
    to_px = page.rotation_matrix * fitz.Matrix(zoom, zoom)
    out = []
    raw = page.get_text("rawdict", flags=fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_MEDIABOX_CLIP)
    for block in raw["blocks"]:
        if block["type"] != 0:
            continue
        for line in block["lines"]:
            for span in line["spans"]:
                fs = span["size"] * zoom
                bold = ' class="b"' if span["flags"] & 16 else ""
                for ch in span["chars"]:
                    c = ch["c"]
                    if not c or (not c.isprintable() and c != " "):
                        continue
                    r = fitz.Rect(ch["bbox"]) * to_px
                    if r.is_empty or r.width < 0.5:
                        continue
                    out.append(
                        f'<span{bold} style="left:{r.x0:.1f}px;top:{r.y0:.1f}px;'
                        f'width:{r.width:.1f}px;height:{r.height:.1f}px;'
                        f'font-size:{fs:.1f}px;line-height:{r.height:.1f}px">{escape(c)}</span>'
                    )
            out.append("\n")  # 行の区切り（検索・コピー時の改行）
    return "".join(out)


def page_xhtml(title, lang, img_href, w, h, text_html="", debug=False):
    color = "rgba(255,0,0,.45)" if debug else "transparent"
    layer = f'<div class="t">{text_html}</div>' if text_html else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{lang}" xml:lang="{lang}">
<head>
<meta charset="UTF-8"/>
<title>{escape(title)}</title>
<meta name="viewport" content="width={w}, height={h}"/>
<style>
html,body{{margin:0;padding:0;width:{w}px;height:{h}px;overflow:hidden}}
img{{position:absolute;left:0;top:0;display:block;width:{w}px;height:{h}px}}
.t{{position:absolute;left:0;top:0;width:{w}px;height:{h}px;white-space:pre}}
.t span{{position:absolute;display:block;overflow:visible;color:{color};font-family:sans-serif;letter-spacing:0;text-align:left}}
.t .b{{font-weight:bold}}
</style>
</head>
<body><img src="{img_href}" alt=""/>{layer}</body>
</html>
"""


def nav_xhtml(title, toc, n_pages):
    items = []
    if toc:
        # PDF のしおり（最上位レベルのみ）を目次に
        for level, text, page in toc:
            if level == 1 and 1 <= page <= n_pages:
                items.append(f'<li><a href="xhtml/p{page:04d}.xhtml">{escape(text)}</a></li>')
    if not items:
        items.append('<li><a href="xhtml/p0001.xhtml">表紙</a></li>')
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">
<head><meta charset="UTF-8"/><title>{escape(title)}</title></head>
<body>
<nav epub:type="toc" id="toc"><h1>目次</h1><ol>
{chr(10).join(items)}
</ol></nav>
<nav epub:type="landmarks" hidden=""><ol>
<li><a epub:type="cover" href="xhtml/p0001.xhtml">表紙</a></li>
</ol></nav>
</body>
</html>
"""


def content_opf(title, author, lang, direction, ext, mime, n_pages):
    modified = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    manifest = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>']
    spine = []
    for i in range(1, n_pages + 1):
        img_props = ' properties="cover-image"' if i == 1 else ""
        manifest.append(f'<item id="img{i:04d}" href="images/p{i:04d}.{ext}" media-type="{mime}"{img_props}/>')
        manifest.append(f'<item id="p{i:04d}" href="xhtml/p{i:04d}.xhtml" media-type="application/xhtml+xml"/>')
        # 表紙は単独ページで表示
        spine_props = ' properties="rendition:page-spread-center"' if i == 1 else ""
        spine.append(f'<itemref idref="p{i:04d}"{spine_props}/>')
    author_xml = f"<dc:creator>{escape(author)}</dc:creator>" if author else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid"
         prefix="rendition: http://www.idpf.org/vocab/rendition/#">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="uid">urn:uuid:{uuid.uuid4()}</dc:identifier>
<dc:title>{escape(title)}</dc:title>
{author_xml}
<dc:language>{lang}</dc:language>
<meta property="dcterms:modified">{modified}</meta>
<meta property="rendition:layout">pre-paginated</meta>
<meta property="rendition:orientation">auto</meta>
<meta property="rendition:spread">landscape</meta>
<meta name="cover" content="img0001"/>
</metadata>
<manifest>
{chr(10).join(manifest)}
</manifest>
<spine page-progression-direction="{direction}">
{chr(10).join(spine)}
</spine>
</package>
"""


CONTAINER_XML = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles>
</container>
"""


def main():
    ap = argparse.ArgumentParser(description="PDF を固定レイアウト EPUB に変換（1ページ目が表紙）")
    ap.add_argument("pdf", type=Path)
    ap.add_argument("-o", "--output", type=Path, help="出力 EPUB（省略時は PDF と同名）")
    ap.add_argument("--title", help="書名（省略時は PDF のメタデータかファイル名）")
    ap.add_argument("--author", help="著者名")
    ap.add_argument("--lang", default="ja", help="言語コード（既定: ja）")
    ap.add_argument("--dir", choices=["rtl", "ltr"], default="rtl",
                    help="ページ送り方向。rtl=右綴じ（縦書き本）, ltr=左綴じ（既定: rtl）")
    ap.add_argument("--dpi", type=int, default=200, help="画像化の解像度（既定: 200）")
    ap.add_argument("--format", choices=["jpeg", "png"], default="jpeg", help="画像形式（既定: jpeg）")
    ap.add_argument("--quality", type=int, default=90, help="JPEG 品質（既定: 90）")
    ap.add_argument("--text-layer", action="store_true",
                    help="PDF の文字を透明テキストとして重ね、ハイライト・検索・コピーを可能にする")
    ap.add_argument("--debug-text", action="store_true",
                    help="（確認用）透明テキストを赤く表示して位置ずれを確認する")
    args = ap.parse_args()
    if args.debug_text:
        args.text_layer = True

    doc = fitz.open(args.pdf)
    title = args.title or (doc.metadata or {}).get("title") or args.pdf.stem
    author = args.author or (doc.metadata or {}).get("author") or ""
    out = args.output or args.pdf.with_suffix(".epub")
    ext, mime = ("jpg", "image/jpeg") if args.format == "jpeg" else ("png", "image/png")
    n = doc.page_count

    with zipfile.ZipFile(out, "w") as z:
        # mimetype は先頭・無圧縮
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        dz = zipfile.ZIP_DEFLATED
        z.writestr("META-INF/container.xml", CONTAINER_XML, compress_type=dz)
        zoom = args.dpi / 72
        for i, (page, data, w, h) in enumerate(render_pages(doc, args.dpi, args.format, args.quality), 1):
            z.writestr(f"OEBPS/images/p{i:04d}.{ext}", data, compress_type=zipfile.ZIP_STORED)
            text_html = text_layer(page, zoom) if args.text_layer else ""
            z.writestr(f"OEBPS/xhtml/p{i:04d}.xhtml",
                       page_xhtml(title, args.lang, f"../images/p{i:04d}.{ext}", w, h,
                                  text_html, args.debug_text),
                       compress_type=dz)
            print(f"\r{i}/{n} ページ", end="", flush=True)
        print()
        z.writestr("OEBPS/nav.xhtml", nav_xhtml(title, doc.get_toc(), n), compress_type=dz)
        z.writestr("OEBPS/content.opf",
                   content_opf(title, author, args.lang, args.dir, ext, mime, n), compress_type=dz)

    print(f"作成しました: {out}")


if __name__ == "__main__":
    main()
