#!/usr/bin/env python3
r"""插图整理：清单 + 缩略图总览 + 去重（inventory），以及按映射表转换与规范命名（convert）。

用法：
    python3 -I prepare_figures.py inventory <目录或文件...> --out <build>/figures_work
    python3 -I prepare_figures.py convert <figure_map.json> --out <build>/overleaf/figures [--flatten-alpha]
    python3 -I prepare_figures.py suggest-crop <figure_map.json>   # 自动裁白边建议；照片提示人工取景
    python3 -I prepare_figures.py suggest-crop <figure_map.json>   # 白边自动给 crop；照片提示人工取景

figure_map.json 示例：
    [{"src": "/abs/a.jpg", "name": "fig01_framework", "width": "double|single",
      "crop": [x0, y0, x1, y1],   # 可选。位图：按正确方向显示时的像素坐标（左上原点）；PDF/幻灯片：pt，左下原点
      "page": 3,                  # 可选。PDF 或 PPT 的页码（1 起）
      "format": "png|jpg|pdf",    # 可选。一般不要填：填了可能导致有损
      "flatten_alpha": false, "source": "S05 slide4"}]

默认无损（每张图在 figures_manifest.json 中记录 fidelity）：
- PNG/JPEG 无需改动 → 逐字节复制原文件
- JPEG 需裁剪 → 原文件不动，生成 \includegraphics[trim=..., clip] 写法；JPEG 带 EXIF 旋转 → 只改 2 字节方向标记 + angle=
- PNG/TIFF/BMP/GIF/WebP/HEIC/JPEG2000 需裁剪或 LaTeX 不支持 → 按原色彩模式存 PNG，并逐像素比对
- PDF → 单页原样或只改裁剪框（矢量无损）；PPT 某页 → LibreOffice 导出矢量 PDF 再取页
- 不插值放大；分辨率不足只警告；铺白、转 JPEG、CMYK 位图转 RGB 等都会被标为 modified/lossy
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

Image.MAX_IMAGE_PIXELS = 400_000_000

RASTER = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".gif", ".webp", ".heic", ".heif"}
VECTOR = {".pdf", ".svg", ".eps", ".emf", ".wmf"}
COL_IN = {"single": 3.5, "double": 7.16, "full": 7.16}
NAME_RE = re.compile(r"^fig\d{2}[a-z]?_[a-z0-9_]+$")


def sips_convert(src, dst_png):
    """macOS 自带 sips：HEIC/PDF 首页 → PNG。"""
    if not shutil.which("sips"):
        return False
    r = subprocess.run(["sips", "-s", "format", "png", str(src), "--out", str(dst_png)], capture_output=True, timeout=120)
    return r.returncode == 0 and Path(dst_png).exists()


def open_raster(path, tmpdir):
    ext = path.suffix.lower()
    if ext in (".heic", ".heif"):
        try:
            import pillow_heif  # noqa
            pillow_heif.register_heif_opener()
        except ImportError:
            tmp = Path(tmpdir) / (path.stem + ".png")
            if sips_convert(path, tmp):
                return Image.open(tmp)
            raise RuntimeError("HEIC 需要 pillow-heif 或 macOS sips")
    im = Image.open(path)
    return ImageOps.exif_transpose(im)


def pdf_thumb(path, tmpdir):
    try:
        import pypdfium2 as pdfium
        page = pdfium.PdfDocument(str(path))[0]
        return page.render(scale=1.5).to_pil()
    except Exception:
        pass
    tmp = Path(tmpdir) / (path.stem + "_thumb.png")
    if sips_convert(path, tmp):
        return Image.open(tmp)
    return None


def ahash(im):
    g = im.convert("L").resize((8, 8), Image.LANCZOS)
    px = list(g.tobytes())
    avg = sum(px) / 64
    return sum(1 << i for i, p in enumerate(px) if p > avg)


def collect(paths):
    out = []
    for p in paths:
        p = Path(p).expanduser().resolve()
        if p.is_file():
            out.append(p)
        elif p.is_dir():
            for root, dirs, fs in os.walk(p):
                dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__MACOSX" and not d.endswith("_paper_build")]
                for f in sorted(fs):
                    fp = Path(root) / f
                    if not f.startswith(".") and fp.suffix.lower() in RASTER | VECTOR:
                        out.append(fp)
    return out


def cmd_inventory(args):
    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    files = collect(args.paths)
    items, thumbs = [], []
    with tempfile.TemporaryDirectory() as td:
        for idx, f in enumerate(files, 1):
            ext = f.suffix.lower()
            it = {"idx": idx, "path": str(f), "ext": ext, "bytes": f.stat().st_size, "warnings": []}
            it["sha1"] = hashlib.sha1(f.read_bytes()).hexdigest()
            im = None
            try:
                if ext in RASTER:
                    im = open_raster(f, td)
                    dpi = im.info.get("dpi"); it.update(w=im.width, h=im.height, mode=im.mode, dpi=[round(float(v), 1) for v in dpi] if dpi else None)
                    it["max_width_in_at_300dpi"] = round(im.width / 300, 2)
                    it["ok_single"] = im.width >= 1050
                    it["ok_double"] = im.width >= 2150
                    if im.mode in ("CMYK", "I;16", "I", "F"):
                        it["warnings"].append(f"色彩模式 {im.mode}，转换时改为 8 位 RGB")
                    if "A" in im.getbands() or (im.mode == "P" and "transparency" in im.info):
                        it["warnings"].append("含透明通道")
                    if im.width < 600:
                        it["warnings"].append("分辨率低，仅适合小图或需作者提供原图")
                elif ext == ".pdf":
                    it["vector"] = True
                    try:
                        from pypdf import PdfReader
                        it["pages"] = len(PdfReader(str(f)).pages)
                        if it["pages"] > 3:
                            it["warnings"].append("多页 PDF，可能是文档而非插图")
                    except Exception:
                        pass
                    im = pdf_thumb(f, td)
                else:
                    it["vector"] = True
                    it["warnings"].append(f"{ext} 需转换为 PDF（见 convert）")
                if im is not None:
                    it["ahash"] = ahash(im)
                    t = im.convert("RGB")
                    t.thumbnail((240, 180))
                    thumbs.append((idx, f.name, t.copy()))
            except Exception as e:
                it["warnings"].append(f"无法读取：{e}")
            items.append(it)

    # 去重分组
    groups = {}
    for it in items:
        groups.setdefault(it["sha1"], []).append(it["idx"])
    exact = [g for g in groups.values() if len(g) > 1]
    near = []
    hashed = [it for it in items if "ahash" in it]
    for i in range(len(hashed)):
        for j in range(i + 1, len(hashed)):
            a, b = hashed[i], hashed[j]
            if a["sha1"] != b["sha1"] and bin(a["ahash"] ^ b["ahash"]).count("1") <= 5:
                near.append((a["idx"], b["idx"]))

    # 缩略图总览
    cols, rows, cw, ch = 5, 6, 260, 215
    sheets = []
    for s in range(0, len(thumbs), cols * rows):
        batch = thumbs[s: s + cols * rows]
        r = (len(batch) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cw, r * ch), "white")
        d = ImageDraw.Draw(sheet)
        for k, (idx, name, t) in enumerate(batch):
            x, y = (k % cols) * cw, (k // cols) * ch
            sheet.paste(t, (x + (cw - t.width) // 2, y + 4))
            d.rectangle([x + 2, y + 2, x + cw - 3, y + ch - 3], outline=(200, 200, 200))
            d.text((x + 6, y + ch - 28), f"#{idx}", fill=(200, 0, 0))
            d.text((x + 40, y + ch - 28), name[:30], fill=(0, 0, 0))
        fn = out / f"contact_sheet_{len(sheets)+1:02d}.png"
        sheet.save(fn)
        sheets.append(fn.name)

    for it in items:
        it.pop("ahash", None)
    (out / "inventory.json").write_text(json.dumps(items, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    lines = ["# 图片清单", "", f"共 {len(items)} 个文件；缩略图总览：{', '.join(sheets) or '无'}", "",
             "单栏 3.5 in 需宽 ≥ 1050 px，通栏 7.16 in 需宽 ≥ 2150 px（按 300 DPI）。", "",
             "| # | 文件 | 尺寸 | 单栏 | 通栏 | 提示 |", "|---|---|---|---|---|---|"]
    for it in items:
        size = f"{it.get('w','?')}×{it.get('h','?')}" if "w" in it else ("矢量" if it.get("vector") else "?")
        ok1 = "矢量" if it.get("vector") else ("✓" if it.get("ok_single") else "✗")
        ok2 = "矢量" if it.get("vector") else ("✓" if it.get("ok_double") else "✗")
        lines.append(f"| {it['idx']} | {it['path']} | {size} | {ok1} | {ok2} | {'；'.join(it['warnings'])} |")
    if exact:
        lines += ["", "## 完全重复", ""] + [f"- {g}" for g in exact]
    if near:
        lines += ["", "## 近似重复（感知哈希距离 ≤ 5）", ""] + [f"- #{a} ≈ #{b}" for a, b in near]
    (out / "inventory.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"清单：{out/'inventory.md'}；缩略图总览 {len(sheets)} 张；完全重复 {len(exact)} 组，近似重复 {len(near)} 对")


# ---------------- 无损转换 ----------------
LATEX_OK = {".png", ".jpg", ".jpeg", ".pdf"}
PNG_MODES = {"1", "L", "LA", "I;16", "P", "RGB", "RGBA"}
ROT_ANGLE = {3: 180, 6: -90, 8: 90}  # EXIF 方向 → graphicx angle（逆时针为正）


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def jpeg_set_orientation(data, value=1):
    """在 JPEG 的 EXIF(APP1) 中把方向标记改为 value，只改 2 个字节，压缩数据不动。返回 (新字节, 原方向)。"""
    b = bytearray(data)
    if b[:2] != b"\xff\xd8":
        return bytes(b), 1
    i = 2
    while i + 4 <= len(b):
        if b[i] != 0xFF:
            break
        marker = b[i + 1]
        if marker in (0xD9, 0xDA):  # EOI / SOS
            break
        seglen = int.from_bytes(b[i + 2:i + 4], "big")
        if marker == 0xE1 and b[i + 4:i + 10] == b"Exif\x00\x00":
            t = i + 10
            bo = "little" if b[t:t + 2] == b"II" else "big"
            ifd = t + int.from_bytes(b[t + 4:t + 8], bo)
            n = int.from_bytes(b[ifd:ifd + 2], bo)
            for k in range(n):
                e = ifd + 2 + 12 * k
                if int.from_bytes(b[e:e + 2], bo) == 0x0112:
                    old = int.from_bytes(b[e + 8:e + 10], bo)
                    b[e + 8:e + 10] = value.to_bytes(2, bo)
                    return bytes(b), old
        i += 2 + seglen
    return bytes(b), 1


def stored_crop(crop, orient, ws, hs):
    """把“按正确方向显示时”的裁剪框换算到 JPEG 存储方向的像素坐标。"""
    x0, y0, x1, y1 = crop
    if orient == 6:
        return (y0, hs - x1, y1, hs - x0)
    if orient == 8:
        return (ws - y1, x0, ws - y0, x1)
    if orient == 3:
        return (ws - x1, hs - y1, ws - x0, hs - y0)
    return (x0, y0, x1, y1)


def bp_per_px(im):
    dpi = im.info.get("dpi")
    d = float(dpi[0]) if dpi and dpi[0] and float(dpi[0]) >= 10 else 72.0  # pdfTeX 无有效分辨率时按 72 dpi
    return 72.0 / d


def pixels_equal(a, b):
    return a.mode == b.mode and a.size == b.size and a.tobytes() == b.tobytes()


def save_png_lossless(im, dst, icc=None):
    """按原色彩模式写 PNG（无损）；返回 (是否无损, 原因)。"""
    reason = None
    if im.mode not in PNG_MODES:
        if im.mode in ("I;16B", "I;16L", "I"):
            im = im.convert("I;16") if im.mode != "I" else im.point(lambda v: v).convert("I;16")
        elif im.mode == "CMYK":
            im, reason = im.convert("RGB"), "CMYK 转 RGB（色彩空间换算，非无损）"
        elif im.mode == "F":
            im, reason = im.convert("L"), "浮点图降为 8 位（非无损）"
        else:
            im, reason = im.convert("RGBA" if "A" in im.getbands() else "RGB"), f"{im.mode} 转 RGB（非无损）"
    kw = {"optimize": True}
    if icc:
        kw["icc_profile"] = icc
    if "transparency" in im.info:
        kw["transparency"] = im.info["transparency"]
    im.save(dst, "PNG", **kw)
    return im, reason


def to_pdf_vector(src, dst):
    ext = src.suffix.lower()
    tools = []
    if ext == ".svg":
        try:
            import cairosvg
            cairosvg.svg2pdf(url=str(src), write_to=str(dst))
            return "cairosvg"
        except ImportError:
            pass
        tools = [["rsvg-convert", "-f", "pdf", "-o", str(dst), str(src)],
                 ["inkscape", str(src), "--export-type=pdf", f"--export-filename={dst}"]]
    elif ext == ".eps":
        tools = [["gs", "-q", "-dNOPAUSE", "-dBATCH", "-dSAFER", "-dEPSCrop", "-sDEVICE=pdfwrite", f"-sOutputFile={dst}", str(src)],
                 ["epstopdf", f"--outfile={dst}", str(src)],
                 ["inkscape", str(src), "--export-type=pdf", f"--export-filename={dst}"]]
    elif ext in (".emf", ".wmf"):
        tools = [["inkscape", str(src), "--export-type=pdf", f"--export-filename={dst}"]]
    so = shutil.which("soffice") or shutil.which("libreoffice")
    if so and ext in (".emf", ".wmf", ".pptx", ".ppt", ".odp", ".key"):
        tools.append([so, "--headless", "--convert-to", "pdf", "--outdir", str(dst.parent), str(src)])
    side = dst.parent / (src.stem + ".pdf")
    for cmd in tools:
        if not shutil.which(cmd[0]) and not os.path.isabs(cmd[0]):
            continue
        for old in (dst, side):  # 删掉上次运行留下的同名文件，避免把旧文件当成本次结果
            if old.exists() and old != src:
                old.unlink()
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=300)
        except Exception:
            continue
        if r.returncode != 0:
            continue
        produced = dst if dst.exists() else side
        if produced.exists():
            if produced != dst:
                produced.rename(dst)
            return Path(cmd[0]).name
    return None


def pdf_page(src, dst, page_no, crop_pt=None):
    """取 PDF 单页（矢量原样拷贝），可选按 PDF 坐标（pt，左下角原点）设置裁剪框。"""
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import RectangleObject
    rd = PdfReader(str(src))
    if page_no >= len(rd.pages):
        raise RuntimeError(f"PDF 只有 {len(rd.pages)} 页")
    if len(rd.pages) == 1 and not crop_pt:
        shutil.copyfile(src, dst)
        return "byte-identical"
    w = PdfWriter()
    w.add_page(rd.pages[page_no])
    pg = w.pages[0]
    if crop_pt:
        box = RectangleObject([float(v) for v in crop_pt])
        pg.mediabox = box
        pg.cropbox = box
        pg.trimbox = box
        pg.bleedbox = box
        pg.artbox = box
    with open(dst, "wb") as fh:
        w.write(fh)
    return "vector-lossless"


def convert_one(e, out, td, flatten_default, no_trim=False):
    src = Path(e["src"]).expanduser()
    name = e["name"]
    ext = src.suffix.lower()
    fmt = (e.get("format") or "").lower().lstrip(".")
    width_in = COL_IN.get(e.get("width", "single"), 3.5)
    width_tex = "\\textwidth" if e.get("width") in ("double", "full") else "\\linewidth"
    flatten = e.get("flatten_alpha", flatten_default)
    crop = e.get("crop")
    rec = {"name": name, "src": str(src), "source": e.get("source", ""), "warnings": [], "opts": []}

    # ---------- 矢量 / 幻灯片 ----------
    if ext in VECTOR | {".pptx", ".ppt", ".odp", ".key"} and fmt in ("", "pdf", "eps"):
        page_no = int(e.get("page", 1)) - 1
        dst = out / f"{name}.pdf"
        if ext == ".pdf":
            rec["fidelity"] = pdf_page(src, dst, page_no, crop)
        elif ext in (".pptx", ".ppt", ".odp", ".key"):
            tmp = Path(td) / f"{name}_deck.pdf"
            if not to_pdf_vector(src, tmp):
                raise RuntimeError("无 LibreOffice，无法把幻灯片导出为矢量 PDF：请在 PowerPoint/WPS 中“导出为 PDF”，"
                                   "再把该 PDF 作为 src 并指定 page（必要时加 crop，单位 pt）")
            pdf_page(tmp, dst, page_no, crop)
            rec["fidelity"] = "vector-lossless"
            rec["warnings"].append("经 LibreOffice 导出，字体/特效可能与 PowerPoint 略有差异，请目视核对；不满意就用 PowerPoint 自带导出 PDF")
        elif ext == ".eps" and not shutil.which("gs") and not shutil.which("epstopdf") and not shutil.which("inkscape"):
            dst = out / f"{name}.eps"
            shutil.copyfile(src, dst)
            rec["fidelity"] = "byte-identical"
            rec["warnings"].append("保留 .eps 原件（Overleaf 编译时 epstopdf 会自动转 PDF）")
        else:
            tool = to_pdf_vector(src, dst)
            if not tool:
                raise RuntimeError(f"缺少 {ext}→PDF 的矢量转换工具（cairosvg / rsvg-convert / inkscape / LibreOffice），请安装或请作者导出 PDF")
            rec["fidelity"] = "vector-converted"
            rec["warnings"].append(f"{ext} 经 {tool} 转为矢量 PDF，几何不变，字体渲染请目视核对")
        rec["out"] = dst.name
        rec["opts"].append(f"width={width_tex}")
        return rec

    # ---------- 位图 ----------
    raw = src.read_bytes()
    probe = Image.open(src) if ext not in (".heic", ".heif") else None

    # JPEG：原样保留压缩数据
    if ext in (".jpg", ".jpeg") and fmt in ("", "jpg", "jpeg") and not (crop and no_trim):
        data, orient = jpeg_set_orientation(raw, 1)
        if orient not in range(1, 9):
            orient = 1  # 0 或其他非法值：视为正常方向
        ws, hs = probe.size
        if orient in (2, 4, 5, 7):  # 镜像方向：graphicx 无法无损表达，退回像素无损 PNG
            im = ImageOps.exif_transpose(probe)
            if crop:
                im = im.crop(tuple(int(v) for v in crop))
            dst = out / f"{name}.png"
            save_png_lossless(im, dst, probe.info.get("icc_profile"))
            rec["fidelity"] = "pixel-identical" if pixels_equal(im, Image.open(dst)) else "lossy"
            rec["warnings"].append("JPEG 带镜像方向标记，已按解码像素无损存为 PNG（文件会变大）")
            disp_w = im.width
        else:
            dst = out / f"{name}.jpg"
            dst.write_bytes(data)
            if orient != 1:
                rec["fidelity"] = "image-data-identical"
                rec["warnings"].append(f"仅把 EXIF 方向标记 {orient}→1（2 字节），压缩数据未动；旋转由 LaTeX angle={ROT_ANGLE[orient]} 完成")
            else:
                rec["fidelity"] = "byte-identical"
            if crop:
                x0, y0, x1, y1 = stored_crop([int(v) for v in crop], orient, ws, hs)
                f = bp_per_px(probe)
                rec["opts"] += [f"trim={x0*f:.2f} {(hs-y1)*f:.2f} {(ws-x1)*f:.2f} {y0*f:.2f}", "clip"]
                rec["warnings"].append("JPEG 裁剪不重新编码：原图原样放入，用 \\includegraphics 的 trim/clip 裁出显示区域")
            if orient in ROT_ANGLE:
                rec["opts"].append(f"angle={ROT_ANGLE[orient]}")
            disp_w = (int(crop[2]) - int(crop[0])) if crop else (hs if orient in (6, 8) else ws)
            if probe.mode == "CMYK":
                rec["warnings"].append("CMYK JPEG 已原样保留（pdfLaTeX 可直接嵌入）；屏幕显示色彩可能偏差，期刊若要求 RGB 再单独处理")
    else:
        # PNG 且无需任何改动：逐字节复制
        has_alpha = probe is not None and ("A" in probe.getbands() or "transparency" in probe.info)
        if ext == ".png" and fmt in ("", "png") and not crop and not (flatten and has_alpha):
            dst = out / f"{name}.png"
            dst.write_bytes(raw)
            rec["fidelity"] = "byte-identical"
            disp_w = probe.width
        else:
            if probe is None:
                im = open_raster(src, td)
            else:
                im = ImageOps.exif_transpose(probe)
            icc = im.info.get("icc_profile") or (probe.info.get("icc_profile") if probe else None)
            if getattr(im, "n_frames", 1) > 1:
                rec["warnings"].append("多帧图像（GIF/TIFF），只取第一帧")
            if crop:
                im = im.crop(tuple(int(v) for v in crop))
            reason = None
            if flatten and ("A" in im.getbands() or "transparency" in im.info):
                bg = Image.new("RGB", im.size, "white")
                bg.paste(im, mask=im.convert("RGBA").split()[-1])
                im, reason = bg, "按要求把透明背景铺白（有意修改）"
            if fmt in ("jpg", "jpeg"):
                dst = out / f"{name}.jpg"
                im.convert("RGB").save(dst, quality=100, subsampling=0, icc_profile=icc)
                rec["fidelity"] = "lossy"
                rec["warnings"].append("按要求转为 JPEG：有损压缩（quality=100）。如无特殊要求，删掉 format 字段即可无损")
            else:
                dst = out / f"{name}.png"
                if ext == ".png" and raw[12:16] == b"IHDR" and raw[24] == 16 and raw[25] in (2, 4, 6):
                    reason = reason or "16 位彩色 PNG 被 Pillow 读为 8 位（非无损）；不需要裁剪时请去掉 crop 以逐字节复制原图"
                if im.mode == "I":
                    reason = reason or "32 位整数图像被截断为 16 位（非无损）"
                if ext == ".tif" or ext == ".tiff":
                    bps = probe.tag_v2.get(258) if probe is not None and hasattr(probe, "tag_v2") else None
                    if bps and isinstance(bps, tuple) and len(bps) >= 3 and max(bps) > 8:
                        reason = reason or "16 位 RGB TIFF 被 Pillow 读为 8 位（非无损）；需保留 16 位请让作者导出 16 位 PNG"
                saved, r2 = save_png_lossless(im, dst, icc)
                reason = reason or r2
                ok = pixels_equal(saved, Image.open(dst))
                rec["fidelity"] = "pixel-identical" if ok and not reason else ("modified" if ok else "lossy")
                same = "，像素逐一一致" if rec["fidelity"] == "pixel-identical" else ""
                if ext not in LATEX_OK:
                    rec["warnings"].append(f"{ext} 转为 PNG（LaTeX 不支持 {ext}）{same}")
                elif ext != ".png":
                    rec["warnings"].append(f"{ext} 裁剪后存为 PNG（避免 JPEG 重新压缩）{same}")
            if reason:
                rec["warnings"].append(reason)
            disp_w = im.width
    rec["out"] = dst.name
    eff_dpi = disp_w / width_in
    rec["eff_dpi"] = round(eff_dpi)
    if eff_dpi < 300:
        rec["warnings"].append(f"按 {e.get('width','single')} 栏宽有效分辨率约 {eff_dpi:.0f} DPI（< 300），未插值放大；需更高清原图或缩小版面")
    rec["opts"].append(f"width={width_tex}")
    return rec


def cmd_convert(args):
    entries = json.loads(Path(args.map).read_text(encoding="utf-8"))
    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    manifest, errors, names = [], 0, set()
    with tempfile.TemporaryDirectory() as td:
        for e in entries:
            name = e.get("name", "")
            src = Path(e.get("src", "")).expanduser()
            err = None
            if not NAME_RE.match(name):
                err = "文件名需形如 fig01_framework（小写字母/数字/下划线）"
            elif name in names:
                err = "重名"
            elif not src.exists():
                err = "源文件不存在"
            if err:
                rec = {"name": name, "src": str(src), "error": err}
            else:
                names.add(name)
                try:
                    rec = convert_one(e, out, td, args.flatten_alpha, args.no_trim)
                    # 选项顺序有意义：trim/clip 作用于原图，angle 再旋转，最后按栏宽缩放
                    rec["includegraphics"] = f"\\includegraphics[{', '.join(rec.pop('opts'))}]{{{Path(rec['out']).stem}}}"
                    size_mb = (out / rec["out"]).stat().st_size / 1e6
                    if size_mb > 15:
                        rec["warnings"].append(f"文件 {size_mb:.1f} MB，Overleaf 编译会变慢（无损的代价）；可接受时保持原样")
                except Exception as ex:
                    rec = {"name": name, "src": str(src), "error": str(ex)}
            if "error" in rec:
                errors += 1
            manifest.append(rec)
            tag = "ERROR" if "error" in rec else rec["fidelity"]
            print(f"[{tag}] {name} ← {src.name} → {rec.get('out','')}")
            if "includegraphics" in rec:
                print(f"    {rec['includegraphics']}")
            for w in rec.get("warnings", []):
                print(f"    · {w}")
            if "error" in rec:
                print(f"    · {rec['error']}")
    mf = Path(args.map).expanduser().resolve().parent / "figures_manifest.json"  # 写在映射表旁，不污染 overleaf 工程
    mf.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    fid = {}
    for r in manifest:
        k = r.get("fidelity", "error")
        fid[k] = fid.get(k, 0) + 1
    print(f"\n保真度统计：{fid}")
    print("说明：byte-identical=原文件逐字节一致；image-data-identical=仅改 EXIF 方向标记；pixel-identical=像素逐一一致的无损格式转换；"
          "vector-lossless=矢量原样（单页/裁剪框）；vector-converted=矢量格式转换；modified=有意修改（如铺白）；lossy=有损")
    print(f"记录：{mf}（正文中请使用其中的 includegraphics 写法，尤其是带 trim/angle 的图）")
    return 1 if errors else 0


def content_bbox(im, thresh=12):
    """白底/纯色底图片的内容外框（按显示方向的像素坐标）。背景色取四角众数。"""
    from PIL import ImageChops
    rgba = im.convert("RGBA")
    rgb = Image.alpha_composite(Image.new("RGBA", rgba.size, (255, 255, 255, 255)), rgba).convert("RGB")
    w, h = rgb.size
    corners = [rgb.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    bg = max(set(corners), key=corners.count)
    diff = ImageChops.difference(rgb, Image.new("RGB", rgb.size, bg)).convert("L")
    return diff.point(lambda v: 255 if v > thresh else 0).getbbox()


def looks_like_photo(im, src):
    """粗判照片：带相机 EXIF，或是颜色很多的 JPEG/HEIC。渐变底的示意图、PNG 图表不算照片。"""
    try:
        if im.getexif().get(0x010F):  # Make
            return True
    except Exception:
        pass
    if src.suffix.lower() not in (".jpg", ".jpeg", ".heic", ".heif"):
        return False
    colors = im.convert("RGB").resize((96, 96)).getcolors(96 * 96) or []
    return len(colors) > 3000


def cmd_suggest_crop(args):
    """读 figure_map.json，为每张位图建议 crop，写到 <map>.suggested.json（原映射表不动）。"""
    src_map = Path(args.map).expanduser().resolve()
    entries = json.loads(src_map.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as td:
        for e in entries:
            src = Path(e.get("src", "")).expanduser()
            if src.suffix.lower() not in RASTER or "crop" in e or not src.exists():
                continue
            im = open_raster(src, td)
            w, h = im.size
            if looks_like_photo(im, src):
                e["_crop_note"] = (f"照片（{w}×{h}）：不要照搬原图。看图后手动写 crop，裁掉桌面、手、标签纸、"
                                   "暗角等与主体无关的部分，主体居中并取合适的宽高比（如 4:3、1:1）")
                print(f"[照片] {e.get('name')}：{e['_crop_note']}")
                continue
            box = content_bbox(im)
            if not box:
                continue
            p = args.pad
            x0, y0, x1, y1 = max(0, box[0] - p), max(0, box[1] - p), min(w, box[2] + p), min(h, box[3] + p)
            cut = 1 - (x1 - x0) * (y1 - y0) / (w * h)
            if cut >= args.min_cut:
                e["crop"] = [x0, y0, x1, y1]
                print(f"[裁白边] {e.get('name')}：{w}×{h} → {x1 - x0}×{y1 - y0}（去掉 {cut:.0%} 空白）")
            else:
                print(f"[保持] {e.get('name')}：空白仅 {cut:.0%}")
    out = src_map.with_suffix(".suggested.json")
    out.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n已写出：{out}\n人工确认（尤其是照片的 crop）后作为映射表运行 convert。")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("inventory")
    a.add_argument("paths", nargs="+")
    a.add_argument("--out", required=True)
    b = sub.add_parser("convert")
    b.add_argument("map")
    b.add_argument("--out", required=True)
    b.add_argument("--no-trim", action="store_true", help="目标会议禁止 trim/clip（如 AAAI）：JPEG 裁剪改为输出像素无损的 PNG")
    b.add_argument("--flatten-alpha", action="store_true", help="把透明背景铺白（有意修改，非无损；默认保留透明）")
    c = sub.add_parser("suggest-crop", help="检测白边给出 crop 建议；照片提示人工取景")
    c.add_argument("map")
    c.add_argument("--pad", type=int, default=8, help="内容外框外保留的像素")
    c.add_argument("--min-cut", type=float, default=0.03, help="空白占比低于此值不裁")
    args = ap.parse_args()
    sys.exit({"inventory": cmd_inventory, "convert": cmd_convert, "suggest-crop": cmd_suggest_crop}[args.cmd](args))


if __name__ == "__main__":
    main()
