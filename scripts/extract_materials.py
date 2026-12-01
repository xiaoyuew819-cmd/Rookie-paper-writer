#!/usr/bin/env python3
"""多源资料解析：遍历资料夹，抽取 PPT/PDF/Word/Excel/CSV/文本中的文字、表格、图表数据与内嵌图片。

用法：
    python3 -I extract_materials.py <资料夹> --out <build>/materials [--max-chars 60000]

输出：
    materials.json   每个文件的元数据、状态、抽出的表格与图片
    digest.md        带来源锚点（[S03 p5] / [S07 slide12] / [S09 sheet:Main]）的文字汇编
    text/Sxx.txt     每个文件的全文
    tables/*.csv     所有表格（含 PPT/Word 图表的缓存数据）
    media/*          内嵌图片，文件名前缀为来源锚点

只依赖标准库；装了 pdfplumber/pypdf/openpyxl 时使用它们以获得更好效果。原始资料只读。
"""
import argparse
import csv
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}
R_ID = "{%s}id" % NS["r"]
R_EMBED = "{%s}embed" % NS["r"]

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp", ".svg", ".eps", ".emf", ".wmf", ".heic", ".pdf_image"}
TEXT_EXT = {".txt", ".md", ".tex", ".bib", ".json", ".yaml", ".yml", ".log", ".rst", ".py", ".m", ".ipynb"}
LEGACY = {".ppt": "pptx", ".doc": "docx", ".xls": "xlsx", ".rtf": "docx", ".odt": "docx", ".odp": "pptx", ".ods": "xlsx", ".pps": "pptx", ".wps": "docx", ".dps": "pptx", ".et": "xlsx"}
MAX_MEMBER = 300 * 1024 * 1024  # 单个 zip 成员上限，防压缩炸弹


def slug(s, n=40):
    s = re.sub(r"[^\w]+", "_", s).strip("_").lower()  # 中间文件，保留中文
    return s[:n] or "x"


def read_member(z, name):
    info = z.getinfo(name)
    if info.file_size > MAX_MEMBER:
        raise ValueError(f"zip 成员过大：{name}")
    return z.read(name)


def parse_xml(z, name):
    return ET.fromstring(read_member(z, name))


def rels_of(z, part):
    """返回 part 的关系表 {rId: (type, target_abs)}。"""
    d, base = os.path.split(part)
    rp = f"{d}/_rels/{base}.rels"
    out = {}
    if rp not in z.namelist():
        return out
    root = parse_xml(z, rp)
    for rel in root.findall("rel:Relationship", NS):
        tgt = rel.get("Target", "")
        if rel.get("TargetMode") == "External":
            continue
        absn = os.path.normpath(os.path.join(d, tgt)).replace("\\", "/") if not tgt.startswith("/") else tgt.lstrip("/")
        out[rel.get("Id")] = (rel.get("Type", "").rsplit("/", 1)[-1], absn)
    return out


def decode_text(raw):
    """返回 (文本, 编码)。顺序：BOM → UTF-8 → GB18030（仅当解出的非 ASCII 字符大多是汉字）→ cp1252 → latin-1。"""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16"), "utf-16"
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    # GBK 中文文本的双字节几乎都落在 GB2312 区（两个字节都 ≥ 0xA1）；
    # cp1252 的 µ ° 等后面常跟 ASCII 字母（第二字节 < 0x80），能被 GB18030 误解成汉字（如 µs → 祍）
    pairs = gb2312 = 0
    i = 0
    while i < len(raw) - 1:
        if raw[i] >= 0x81:
            pairs += 1
            if raw[i] >= 0xA1 and raw[i + 1] >= 0xA1:
                gb2312 += 1
            i += 2
        else:
            i += 1
    if pairs and gb2312 / pairs >= 0.9:
        try:
            return raw.decode("gb18030"), "gb18030"
        except UnicodeDecodeError:
            pass
    try:
        return raw.decode("cp1252"), "cp1252"
    except UnicodeDecodeError:
        return raw.decode("latin-1"), "latin-1"


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(rows)


def md_preview(rows, max_rows=25, max_cols=12):
    rows = [[("" if c is None else str(c)).replace("\n", " ").replace("|", "\\|")[:40] for c in r[:max_cols]] for r in rows[:max_rows]]
    if not rows:
        return ""
    w = max(len(r) for r in rows)
    rows = [r + [""] * (w - len(r)) for r in rows]
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * w]
    lines += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(lines)


def para_text(el, tag_t):
    return "".join(t.text or "" for t in el.iter(tag_t))


# ---------------- 图表（PPT/Word 中的原生 chart，含缓存数据） ----------------
def parse_chart(z, part):
    root = parse_xml(z, part)
    title = " ".join(t.text or "" for t in root.iter("{%s}t" % NS["a"]))[:80]
    series, scatter = [], False
    for ser in root.iter("{%s}ser" % NS["c"]):
        name_el = ser.find("c:tx", NS)
        name = " ".join(v.text or "" for v in name_el.iter("{%s}v" % NS["c"])) if name_el is not None else ""
        cats, vals = [], []
        cat = ser.find("c:cat", NS)
        if cat is None:
            cat = ser.find("c:xVal", NS)
            if cat is not None:
                scatter = True
        if cat is not None:
            cats = [pt.findtext("c:v", default="", namespaces=NS) for pt in cat.iter("{%s}pt" % NS["c"])]
        val = ser.find("c:val", NS)
        if val is None:
            val = ser.find("c:yVal", NS)
        if val is not None:
            vals = [pt.findtext("c:v", default="", namespaces=NS) for pt in val.iter("{%s}pt" % NS["c"])]
        series.append((name, cats, vals))
    if not series:
        return title, []
    if scatter:  # 散点图各系列 x 值不同：输出长表（series, x, y），避免把 y 配到别的系列的 x 上
        rows = [["series", "x", "y"]]
        for i, (name, xs, ys) in enumerate(series):
            for j, y in enumerate(ys):
                rows.append([name or f"series{i+1}", xs[j] if j < len(xs) else "", y])
        return title, rows
    cats = max((s[1] for s in series), key=len)
    rows = [["category"] + [s[0] or f"series{i+1}" for i, s in enumerate(series)]]
    n = max(len(cats), max(len(s[2]) for s in series))
    for i in range(n):
        rows.append([cats[i] if i < len(cats) else str(i)] + [s[2][i] if i < len(s[2]) else "" for s in series])
    return title, rows


# ---------------- PPTX ----------------
def handle_pptx(path, sid, out, rec):
    z = zipfile.ZipFile(path)
    names = z.namelist()
    slides = sorted([n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)], key=lambda n: int(re.findall(r"\d+", n)[-1]))
    # 按 presentation.xml 的顺序排（隐藏/重排过的幻灯片）
    try:
        pres_rels = rels_of(z, "ppt/presentation.xml")
        order = [pres_rels[e.get(R_ID)][1] for e in parse_xml(z, "ppt/presentation.xml").iter("{%s}sldId" % NS["p"]) if e.get(R_ID) in pres_rels]
        if order:
            slides = [s for s in order if s in names]
    except Exception:
        pass
    chunks = []
    for idx, sp in enumerate(slides, 1):
        root = parse_xml(z, sp)
        anchor = f"[{sid} slide{idx}]"
        texts = []
        in_tbl = {id(p) for tbl in root.iter("{%s}tbl" % NS["a"]) for p in tbl.iter("{%s}p" % NS["a"])}
        for p in root.iter("{%s}p" % NS["a"]):
            if id(p) in in_tbl:
                continue
            t = para_text(p, "{%s}t" % NS["a"]).strip()
            if t:
                texts.append(t)
        rels = rels_of(z, sp)
        # 表格
        for ti, tbl in enumerate(root.iter("{%s}tbl" % NS["a"]), 1):
            rows = [[para_text(tc, "{%s}t" % NS["a"]).strip() for tc in tr.findall("a:tc", NS)] for tr in tbl.findall("a:tr", NS)]
            fn = out / "tables" / f"{sid}_slide{idx:02d}_table{ti}.csv"
            write_csv(fn, rows)
            rec["tables"].append(str(fn.relative_to(out)))
            texts.append(f"(表格 → {fn.name})\n" + md_preview(rows))
        # 图片与图表
        img_i = 0
        for el in root.iter():
            rid = el.get(R_EMBED) or (el.get(R_ID) if el.tag.endswith("}chart") else None)
            if not rid or rid not in rels:
                continue
            rtype, target = rels[rid]
            if rtype == "image" and target in names:
                img_i += 1
                ext = os.path.splitext(target)[1].lower()
                fn = out / "media" / f"{sid}_slide{idx:02d}_img{img_i}{ext}"
                fn.write_bytes(read_member(z, target))
                rec["media"].append(str(fn.relative_to(out)))
            elif rtype == "chart" and target in names:
                title, rows = parse_chart(z, target)
                if rows:
                    fn = out / "tables" / f"{sid}_slide{idx:02d}_chart_{slug(title, 20)}.csv"
                    write_csv(fn, rows)
                    rec["tables"].append(str(fn.relative_to(out)))
                    texts.append(f"(原生图表数据「{title}」→ {fn.name})\n" + md_preview(rows))
        # 备注
        for rid, (rtype, target) in rels.items():
            if rtype == "notesSlide" and target in names:
                nroot = parse_xml(z, target)
                notes = [para_text(p, "{%s}t" % NS["a"]).strip() for p in nroot.iter("{%s}p" % NS["a"])]
                notes = [n for n in notes if n and not n.isdigit()]
                if notes:
                    texts.append("备注：" + " ".join(notes))
        if texts:
            chunks.append(f"### {anchor}\n" + "\n".join(texts))
    rec["pages"] = len(slides)
    return "\n\n".join(chunks)


# ---------------- DOCX ----------------
def handle_docx(path, sid, out, rec):
    z = zipfile.ZipFile(path)
    names = z.namelist()
    root = parse_xml(z, "word/document.xml")
    body = root.find("w:body", NS)
    W = "{%s}" % NS["w"]
    lines, ti, para_no = [], 0, 0

    def blocks(el):  # 展开内容控件（w:sdt/w:sdtContent），按文档顺序给出段落和表格
        for ch in list(el):
            if ch.tag == W + "sdt":
                sc = ch.find("w:sdtContent", NS)
                if sc is not None:
                    yield from blocks(sc)
            else:
                yield ch

    for child in blocks(body):
        if child.tag == W + "p":
            t = para_text(child, W + "t").strip()
            if not t:
                continue
            para_no += 1
            style = child.find("w:pPr/w:pStyle", NS)
            sval = style.get(W + "val", "") if style is not None else ""
            if re.search(r"heading|标题|title", sval, re.I):
                lines.append(f"\n#### {t}  [{sid} para{para_no}]")
            else:
                lines.append(f"{t}  [{sid} para{para_no}]")
        elif child.tag == W + "tbl":
            ti += 1
            rows = []
            for tr in child.iter(W + "tr"):
                rows.append([" ".join(para_text(p, W + "t") for p in tc.iter(W + "p")).strip() for tc in tr.findall("w:tc", NS)])
            fn = out / "tables" / f"{sid}_table{ti}.csv"
            write_csv(fn, rows)
            rec["tables"].append(str(fn.relative_to(out)))
            lines.append(f"(表格 [{sid} table{ti}] → {fn.name})\n" + md_preview(rows))
    for n in names:
        if n.startswith("word/media/"):
            fn = out / "media" / f"{sid}_{slug(os.path.splitext(os.path.basename(n))[0], 20)}{os.path.splitext(n)[1].lower()}"
            fn.write_bytes(read_member(z, n))
            rec["media"].append(str(fn.relative_to(out)))
        elif re.match(r"word/charts/chart\d+\.xml$", n):
            title, rows = parse_chart(z, n)
            if rows:
                fn = out / "tables" / f"{sid}_{os.path.basename(n)[:-4]}_{slug(title, 20)}.csv"
                write_csv(fn, rows)
                rec["tables"].append(str(fn.relative_to(out)))
                lines.append(f"(原生图表数据「{title}」→ {fn.name})\n" + md_preview(rows))
    rec["pages"] = para_no
    return "\n".join(lines)


# ---------------- XLSX ----------------
def col_index(ref):
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


def xlsx_sheets_builtin(path):
    z = zipfile.ZipFile(path)
    names = z.namelist()
    shared = []
    if "xl/sharedStrings.xml" in names:
        for si in parse_xml(z, "xl/sharedStrings.xml").findall("s:si", NS):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["s"])))
    wb_rels = rels_of(z, "xl/workbook.xml")
    for sh in parse_xml(z, "xl/workbook.xml").iter("{%s}sheet" % NS["s"]):
        rid = sh.get(R_ID)
        if rid not in wb_rels:
            continue
        part = wb_rels[rid][1]
        if part not in names:
            continue
        grid = {}
        for c in parse_xml(z, part).iter("{%s}c" % NS["s"]):
            ref, t = c.get("r", ""), c.get("t")
            v = c.findtext("s:v", default=None, namespaces=NS)
            if t == "s" and v is not None:
                v = shared[int(v)] if int(v) < len(shared) else v
            elif t == "inlineStr":
                v = "".join(x.text or "" for x in c.iter("{%s}t" % NS["s"]))
            if v is None or not ref:
                continue
            if t in (None, "n") and re.fullmatch(r"-?\d+(\.\d+)?([eE][-+]?\d+)?", v):
                fv = float(v)  # 内置解析器读到的是二进制浮点原文（如 32.409999999999997），按 Excel 显示精度还原
                v = str(int(fv)) if fv.is_integer() and "e" not in v.lower() else f"{fv:.15g}"
            row = int(re.findall(r"\d+", ref)[0]) - 1
            grid[(row, col_index(ref))] = v
        if not grid:
            yield sh.get("name"), []
            continue
        nr = max(k[0] for k in grid) + 1
        nc = max(k[1] for k in grid) + 1
        yield sh.get("name"), [[grid.get((r, c), "") for c in range(nc)] for r in range(nr)]


def handle_xlsx(path, sid, out, rec):
    try:
        import openpyxl  # noqa
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        sheets = [(ws.title, [["" if v is None else v for v in row] for row in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]
    except ImportError:
        sheets = list(xlsx_sheets_builtin(path))
    chunks = []
    for name, rows in sheets:
        while rows and not any(str(c).strip() for c in rows[-1]):
            rows.pop()  # 只去掉末尾空行：CSV 第 n 行 = Excel 第 n 行，锚点 sheet:Main!B4 才对得上
        if not any(any(str(c).strip() for c in r) for r in rows):
            continue
        fn = out / "tables" / f"{sid}_sheet_{slug(name, 24)}.csv"
        write_csv(fn, rows)
        rec["tables"].append(str(fn.relative_to(out)))
        chunks.append(f"### [{sid} sheet:{name}] （{len(rows)} 行，CSV 行号 = Excel 行号 → {fn.name}）\n" + md_preview(rows))
    rec["pages"] = len(sheets)
    return "\n\n".join(chunks)


def handle_csv(path, sid, out, rec):
    raw = Path(path).read_bytes()
    text, enc = decode_text(raw)
    if enc not in ("utf-8", "utf-8-sig"):
        rec["notes"].append(f"按 {enc} 解码，请抽查特殊字符（如 µ °）是否正确")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel_tab if path.suffix.lower() == ".tsv" else csv.excel
    rows = list(csv.reader(io.StringIO(text), dialect))
    fn = out / "tables" / f"{sid}_{slug(path.stem, 30)}.csv"
    write_csv(fn, rows)
    rec["tables"].append(str(fn.relative_to(out)))
    rec["pages"] = 1
    return f"### [{sid} csv] （{len(rows)} 行 → {fn.name}）\n" + md_preview(rows)


# ---------------- PDF ----------------
def handle_pdf(path, sid, out, rec):
    chunks, total = [], 0
    n_pages = 0
    try:
        import pdfplumber
        with pdfplumber.open(str(path)) as pdf:
            n_pages = len(pdf.pages)
            for i, page in enumerate(pdf.pages, 1):
                t = (page.extract_text() or "").strip()
                total += len(t)
                if t:
                    chunks.append(f"### [{sid} p{i}]\n{t}")
                try:
                    for ti, tb in enumerate(page.extract_tables() or [], 1):
                        if len(tb) >= 2 and max(len(r) for r in tb) >= 2:
                            fn = out / "tables" / f"{sid}_p{i:03d}_table{ti}.csv"
                            write_csv(fn, tb)
                            rec["tables"].append(str(fn.relative_to(out)))
                except Exception:
                    pass
    except ImportError:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        n_pages = len(reader.pages)
        for i, page in enumerate(reader.pages, 1):
            t = (page.extract_text() or "").strip()
            total += len(t)
            if t:
                chunks.append(f"### [{sid} p{i}]\n{t}")
    # 内嵌图片（无损）：DCT(JPEG)/JPX(JPEG2000) 直接写 PDF 里的原始字节流；
    # 其他无损编码（Flate 等）交给 pypdf 解码后存 PNG（像素不变）。pypdf 的 .data 会重编码 JPEG，故不用它处理 DCT。
    try:
        from pypdf import PdfReader
        reader = PdfReader(str(path))
        seen = set()

        def walk(res, depth=0):
            if not res or depth > 4 or "/XObject" not in res:
                return
            xo = res["/XObject"].get_object()
            for nm in xo:
                o = xo[nm].get_object()
                st = o.get("/Subtype")
                if st == "/Form":
                    walk(o.get("/Resources"), depth + 1)
                elif st == "/Image":
                    yield_list.append((nm, o))

        for i, page in enumerate(reader.pages, 1):
            yield_list = []
            done_names = set()
            walk(page.get("/Resources"))
            k = 0
            for nm, o in yield_list:
                if id(o) in seen:
                    continue
                seen.add(id(o))
                w, h = int(o.get("/Width", 0)), int(o.get("/Height", 0))
                if w < 120 or h < 120:
                    continue
                flt = o.get("/Filter")
                flt = [f for f in (flt if isinstance(flt, list) else [flt]) if f]
                try:
                    if flt and flt[-1] in ("/DCTDecode", "/JPXDecode"):
                        data = o._data if len(flt) == 1 else o.get_data()  # 多重滤镜时先解前置的 Flate 等
                        ext = ".jpg" if flt[-1] == "/DCTDecode" else ".jp2"
                        k += 1
                        fn = out / "media" / f"{sid}_p{i:03d}_img{k}{ext}"
                        fn.write_bytes(data)
                        if "/SMask" in o:
                            rec["notes"].append(f"{fn.name}：PDF 中另有透明蒙版（SMask），原始 JPEG 不含透明度")
                        if ext == ".jp2":
                            rec["notes"].append(f"{fn.name} 为 JPEG2000，LaTeX 不支持，convert 时会无损转为 PNG")
                    elif o.get("/ColorSpace") is not None and isinstance(o["/ColorSpace"], list) and o["/ColorSpace"][0] == "/Indexed" \
                            and int(o.get("/BitsPerComponent", 8)) == 8:
                        # 调色板图：pypdf 对部分编码解码有误，这里按“索引 + 调色板”原样重建为 P 模式 PNG
                        from PIL import Image as _I
                        cs = o["/ColorSpace"]
                        base = cs[1].get_object() if hasattr(cs[1], "get_object") else cs[1]
                        nch = {"/DeviceRGB": 3, "/DeviceGray": 1}.get(base if isinstance(base, str) else str(base))
                        lut = cs[3].get_object()
                        lut = lut.get_data() if hasattr(lut, "get_data") else (lut.original_bytes if hasattr(lut, "original_bytes") else bytes(lut))
                        idx = o.get_data()
                        if nch is None or len(idx) < w * h:
                            continue
                        pim = _I.frombytes("P", (w, h), idx[: w * h])
                        pal = bytes(lut)
                        if nch == 1:
                            pal = b"".join(bytes([v, v, v]) for v in pal)
                        pim.putpalette(pal[: 768])
                        k += 1
                        fn = out / "media" / f"{sid}_p{i:03d}_img{k}.png"
                        pim.save(fn, "PNG")
                        done_names.add(nm)
                    else:
                        continue  # 其余无损编码的图片在下面统一处理
                    rec["media"].append(str(fn.relative_to(out)))
                except Exception:
                    continue
            # 非 JPEG 类（Flate 等无损编码）：用 pypdf 解码，按原像素存 PNG
            try:
                imgs = list(page.images)
            except Exception:
                imgs = []
            for im in imgs:
                if os.path.splitext(im.name)[1].lower() in (".jpg", ".jpeg", ".jp2", ".jpx"):
                    continue
                if "/" + os.path.splitext(im.name)[0].split("/")[-1] in done_names:
                    continue
                try:
                    pil = im.image
                    if pil is None or pil.width < 120 or pil.height < 120:
                        continue
                    k += 1
                    if pil.mode in ("1", "L", "LA", "I;16", "P", "RGB", "RGBA"):
                        fn = out / "media" / f"{sid}_p{i:03d}_img{k}.png"
                        pil.save(fn, "PNG")
                    else:  # CMYK 等 PNG 不支持的模式：存无损 TIFF，convert 时再处理
                        fn = out / "media" / f"{sid}_p{i:03d}_img{k}.tif"
                        pil.save(fn, "TIFF", compression="tiff_lzw")
                        rec["notes"].append(f"{fn.name}：{pil.mode} 图像，已存为无损 TIFF")
                    rec["media"].append(str(fn.relative_to(out)))
                except Exception as ex:
                    rec["notes"].append(f"第 {i} 页图片 {im.name} 抽取失败：{ex}")
                    continue
    except Exception as e:
        rec["notes"].append(f"图片抽取失败：{e}")
    rec["pages"] = n_pages
    if n_pages and total / n_pages < 80:
        rec["status"] = "LOW_TEXT"
        rec["notes"].append("每页文字很少，可能是扫描件或纯图 PDF：请用 pdf-reading skill 光栅化后目视/OCR 读取")
    return "\n\n".join(chunks)


def handle_text(path, sid, out, rec):
    raw = Path(path).read_bytes()
    t, enc = decode_text(raw)
    if enc not in ("utf-8", "utf-8-sig"):
        rec["notes"].append(f"按 {enc} 解码，请抽查特殊字符是否正确")
    if path.suffix.lower() == ".ipynb":
        try:
            nb = json.loads(t)
            t = "\n\n".join("".join(c.get("source", [])) for c in nb.get("cells", []))
        except Exception:
            pass
    if path.suffix.lower() == ".bib":
        rec["notes"].append("用户自带 .bib：所有条目仍须经 ref_tool.py verify 核验")
    rec["pages"] = 1
    return f"### [{sid} text]\n{t}"


def convert_legacy(path, target_ext, workdir):
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return None
    workdir.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run([soffice, "--headless", "--convert-to", target_ext, "--outdir", str(workdir), str(path)],
                       capture_output=True, timeout=180)
    except Exception:
        return None
    cand = workdir / (path.stem + "." + target_ext)
    return cand if cand.exists() else None


HANDLERS = {".pptx": handle_pptx, ".ppsx": handle_pptx, ".docx": handle_docx, ".xlsx": handle_xlsx, ".xlsm": handle_xlsx,
            ".csv": handle_csv, ".tsv": handle_csv, ".pdf": handle_pdf}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", help="资料夹")
    ap.add_argument("--out", required=True, help="输出目录（建议 <build>/materials）")
    ap.add_argument("--max-chars", type=int, default=60000, help="digest 中每个文件最多保留的字符数（全文在 text/ 下）")
    args = ap.parse_args()

    src = Path(args.src).expanduser().resolve()
    out = Path(args.out).expanduser().resolve()
    if not src.is_dir():
        sys.exit(f"资料夹不存在：{src}")
    for sub in ("tables", "media", "text"):
        (out / sub).mkdir(parents=True, exist_ok=True)

    files = []
    for root, dirs, fs in os.walk(src):
        rp = Path(root)
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__MACOSX" and (rp / d).resolve() != out
                         and not str((rp / d).resolve()).startswith(str(out)) and not d.endswith("_paper_build"))
        for f in sorted(fs):
            if f.startswith(".") or f.startswith("~$"):
                continue
            files.append(rp / f)

    records, digest = [], [f"# 资料汇编\n\n来源目录：`{src}`\n\n锚点格式：`[Sxx p页]` PDF、`[Sxx slide页]` PPT、`[Sxx para段]` Word、`[Sxx sheet:表名]` Excel。\n"]
    index_lines = ["| ID | 文件 | 类型 | 状态 | 页/张/段 | 表格 | 图片 |", "|---|---|---|---|---|---|---|"]
    conv_dir = out / "_converted"
    for i, f in enumerate(files, 1):
        sid = f"S{i:02d}"
        ext = f.suffix.lower()
        rec = {"id": sid, "path": str(f), "rel": str(f.relative_to(src)), "type": ext.lstrip("."), "status": "OK",
               "pages": 0, "chars": 0, "tables": [], "media": [], "notes": []}
        text = ""
        try:
            target = f
            if ext in LEGACY:
                conv = convert_legacy(f, LEGACY[ext], conv_dir)
                if conv is None:
                    rec["status"] = "NEEDS_CONVERSION"
                    rec["notes"].append(f"旧格式 {ext}：未找到 LibreOffice，请用户另存为 .{LEGACY[ext]}")
                    target = None
                else:
                    target, ext = conv, conv.suffix.lower()
                    rec["notes"].append(f"已用 LibreOffice 转换为 {conv.name}")
            if target is None:
                pass
            elif ext in HANDLERS:
                text = HANDLERS[ext](target, sid, out, rec)
            elif ext in TEXT_EXT:
                text = handle_text(target, sid, out, rec)
            elif ext in IMAGE_EXT:
                rec["status"] = "IMAGE"
                try:
                    from PIL import Image
                    with Image.open(f) as im:
                        rec["notes"].append(f"{im.width}x{im.height} {im.mode}")
                except Exception:
                    pass
            else:
                rec["status"] = "SKIPPED"
                rec["notes"].append("不支持的类型")
        except zipfile.BadZipFile:
            rec["status"] = "ERROR"
            rec["notes"].append("文件损坏或加密（不是有效的 Office zip 包）")
        except Exception as e:
            rec["status"] = "ERROR"
            rec["notes"].append(f"{type(e).__name__}: {e}")
        rec["chars"] = len(text)
        if text:
            (out / "text" / f"{sid}.txt").write_text(text, encoding="utf-8")
            shown = text if len(text) <= args.max_chars else text[: args.max_chars] + f"\n\n…（截断，全文见 text/{sid}.txt，共 {len(text)} 字符）"
            digest.append(f"\n\n## {sid} · {rec['rel']}\n\n{shown}")
        records.append(rec)
        index_lines.append(f"| {sid} | {rec['rel']} | {rec['type']} | {rec['status']} | {rec['pages']} | {len(rec['tables'])} | {len(rec['media'])} |")

    digest.insert(1, "\n## 文件索引\n\n" + "\n".join(index_lines) + "\n")
    (out / "digest.md").write_text("\n".join(digest), encoding="utf-8")
    (out / "materials.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    stat = {}
    for r in records:
        stat[r["status"]] = stat.get(r["status"], 0) + 1
    print(f"处理 {len(records)} 个文件：{stat}")
    print(f"表格 {sum(len(r['tables']) for r in records)} 个，内嵌图片 {sum(len(r['media']) for r in records)} 张")
    for r in records:
        if r["status"] in ("ERROR", "NEEDS_CONVERSION", "LOW_TEXT"):
            print(f"  [{r['status']}] {r['id']} {r['rel']}：{'; '.join(r['notes'])}")
    print(f"输出：{out/'digest.md'}")


if __name__ == "__main__":
    main()
