#!/usr/bin/env python3
"""rookie-paper-writer 自测：用合成数据检查各脚本的关键行为。

    python3 tests/selftest.py            # 离线测试（约 10 秒）
    python3 tests/selftest.py --network  # 追加联网测试：文献核验、模板下载

只依赖 Pillow、pypdf（与脚本相同）。所有临时文件写在系统临时目录，结束后删除。
"""
import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
RESULTS = []


def run(script, *args, check=None):
    r = subprocess.run([sys.executable, "-I", str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True, timeout=600)
    if check is not None and r.returncode != check:
        raise AssertionError(f"{script} 退出码 {r.returncode}（期望 {check}）\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
    return r


def case(name):
    def deco(fn):
        def wrapper(*a, **k):
            try:
                fn(*a, **k)
                RESULTS.append((name, True, ""))
                print(f"  [PASS] {name}")
            except Exception as e:  # noqa: BLE001
                RESULTS.append((name, False, str(e)))
                print(f"  [FAIL] {name}: {str(e)[:400]}")
        return wrapper
    return deco


def noise(w, h, mode="RGB", seed=0):
    import random
    rnd = random.Random(seed)
    n = {"RGB": 3, "RGBA": 4, "L": 1}[mode]
    return Image.frombytes(mode, (w, h), bytes(rnd.getrandbits(8) for _ in range(w * h * n)))


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def same_pixels(a, b):
    return a.mode == b.mode and a.size == b.size and a.tobytes() == b.tobytes()


# ---------------------------------------------------------------- 合成资料
def make_docx(path, png_bytes):
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    doc = f"""<?xml version="1.0" encoding="UTF-8"?>
<w:document xmlns:w="{W}"><w:body>
<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>实验设置</w:t></w:r></w:p>
<w:p><w:r><w:t>PSNR 为 32.41 dB。</w:t></w:r></w:p>
<w:tbl><w:tr><w:tc><w:p><w:r><w:t>lr</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>2e-4</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
</w:body></w:document>"""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", doc)
        z.writestr("word/media/image1.png", png_bytes)


def make_pptx(path, png_bytes):
    A = "http://schemas.openxmlformats.org/drawingml/2006/main"
    P = "http://schemas.openxmlformats.org/presentationml/2006/main"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    slide = f"""<?xml version="1.0" encoding="UTF-8"?>
<p:sld xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><p:cSld><p:spTree>
<p:sp><p:txBody><a:p><a:r><a:t>方法：可变形对齐</a:t></a:r></a:p></p:txBody></p:sp>
<p:pic><p:blipFill><a:blip r:embed="rId2"/></p:blipFill></p:pic>
<p:graphicFrame><a:graphic><a:graphicData><a:tbl><a:tr><a:tc><a:txBody><a:p><a:r><a:t>Method</a:t></a:r></a:p></a:txBody></a:tc><a:tc><a:txBody><a:p><a:r><a:t>PSNR</a:t></a:r></a:p></a:txBody></a:tc></a:tr></a:tbl></a:graphicData></a:graphic></p:graphicFrame>
</p:spTree></p:cSld></p:sld>"""
    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/image1.png"/>
</Relationships>"""
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("ppt/slides/slide1.xml", slide)
        z.writestr("ppt/slides/_rels/slide1.xml.rels", rels)
        z.writestr("ppt/media/image1.png", png_bytes)


def make_xlsx(path):
    S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    wb = f'<workbook xmlns="{S}" xmlns:r="{R}"><sheets><sheet name="消融" sheetId="1" r:id="rId1"/></sheets></workbook>'
    wbrels = ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
              '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>')
    ss = f'<sst xmlns="{S}"><si><t>Variant</t></si><si><t>PSNR</t></si><si><t>full</t></si></sst>'
    sheet = (f'<worksheet xmlns="{S}"><sheetData>'
             '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
             '<row r="2"><c r="A2" t="s"><v>2</v></c><c r="B2"><v>27.52</v></c></row>'
             '</sheetData></worksheet>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wbrels)
        z.writestr("xl/sharedStrings.xml", ss)
        z.writestr("xl/worksheets/sheet1.xml", sheet)


def pdf_image_streams(path, page):
    from pypdf import PdfReader
    xo = PdfReader(str(path)).pages[page]["/Resources"]["/XObject"]
    return [xo[k].get_object()._data for k in xo]


# ---------------------------------------------------------------- 测试
@case("extract_materials：DOCX/PPTX/XLSX/CSV 文字表格抽取，内嵌图片逐字节一致")
def t_extract(tmp):
    src = tmp / "资料"
    src.mkdir()
    png = io.BytesIO()
    noise(200, 150).save(png, "PNG")
    make_docx(src / "报告.docx", png.getvalue())
    make_pptx(src / "汇报.pptx", png.getvalue())
    make_xlsx(src / "results.xlsx")
    (src / "data.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (src / "~$临时.docx").write_text("x")
    out = tmp / "materials"
    run("extract_materials.py", src, "--out", out, check=0)
    digest = (out / "digest.md").read_text(encoding="utf-8")
    for s in ("实验设置", "32.41 dB", "方法：可变形对齐", "27.52", "消融"):
        assert s in digest, f"digest 缺少 {s}"
    assert digest.count("Method") == digest.count("| Method"), "PPT 表格文字在页面文字中重复"
    mats = json.loads((out / "materials.json").read_text(encoding="utf-8"))
    assert not any("临时" in m["rel"] for m in mats), "未跳过 Office 临时文件"
    media = sorted((out / "media").iterdir())
    assert len(media) == 2, f"应抽出 2 张图，实际 {len(media)}"
    for m in media:
        assert m.read_bytes() == png.getvalue(), f"{m.name} 与原图字节不一致"


@case("extract_materials：PDF 内嵌 JPEG 取原始数据流（逐字节一致）")
def t_pdf_jpeg(tmp):
    src = tmp / "pdfsrc"
    src.mkdir()
    noise(300, 200, seed=1).save(src / "fig.pdf")  # Pillow 以 DCTDecode 嵌入
    out = tmp / "m2"
    run("extract_materials.py", src, "--out", out, check=0)
    jpgs = list((out / "media").glob("*.jpg"))
    assert jpgs, "未抽出 JPEG"
    assert jpgs[0].read_bytes() == pdf_image_streams(src / "fig.pdf", 0)[0], "抽出的 JPEG 被重新编码"


@case("prepare_figures convert：默认无损（复制/EXIF/trim/16 位/TIFF/PDF 裁剪框）")
def t_convert(tmp):
    s = tmp / "img"
    s.mkdir()
    rgb = noise(400, 300, seed=2)
    ex = Image.Exif()
    ex[0x0112] = 6
    rgb.save(s / "rot6.jpg", quality=90, exif=ex, dpi=(300, 300))
    rgb.save(s / "plain.jpg", quality=85)
    a = rgb.convert("RGBA")
    a.putalpha(noise(400, 300, "L", seed=3))
    a.save(s / "alpha.png")
    g16 = Image.new("I;16", (120, 90))
    g16.putdata([(i * 37) % 65536 for i in range(120 * 90)])
    g16.save(s / "g16.png")
    rgb.save(s / "scan.tif")
    rgb.save(s / "two.pdf", save_all=True, append_images=[rgb.rotate(90, expand=True)])
    m = [
        {"src": str(s / "rot6.jpg"), "name": "fig01_rot", "crop": [0, 0, 300, 200]},
        {"src": str(s / "plain.jpg"), "name": "fig02_plain"},
        {"src": str(s / "plain.jpg"), "name": "fig03_crop", "crop": [50, 40, 350, 260]},
        {"src": str(s / "alpha.png"), "name": "fig04_alpha"},
        {"src": str(s / "g16.png"), "name": "fig05_g16", "crop": [0, 0, 60, 60]},
        {"src": str(s / "scan.tif"), "name": "fig06_tif"},
        {"src": str(s / "two.pdf"), "name": "fig07_page", "page": 2, "crop": [0, 0, 150, 150]},
    ]
    (tmp / "map.json").write_text(json.dumps(m), encoding="utf-8")
    out = tmp / "figs"
    run("prepare_figures.py", "convert", tmp / "map.json", "--out", out, check=0)
    mf = {r["name"]: r for r in json.loads((tmp / "figures_manifest.json").read_text(encoding="utf-8"))}
    # EXIF：只改方向标记，像素不变，并给出 trim + angle
    o, n = (s / "rot6.jpg").read_bytes(), (out / "fig01_rot.jpg").read_bytes()
    assert len(o) == len(n) and sum(x != y for x, y in zip(o, n)) <= 2, "EXIF 修改超出 2 字节"
    assert same_pixels(Image.open(s / "rot6.jpg"), Image.open(out / "fig01_rot.jpg"))
    assert "angle=-90" in mf["fig01_rot"]["includegraphics"] and "trim=" in mf["fig01_rot"]["includegraphics"]
    assert sha(out / "fig02_plain.jpg") == sha(s / "plain.jpg")
    assert sha(out / "fig03_crop.jpg") == sha(s / "plain.jpg") and "trim=50.00 40.00 50.00 40.00" in mf["fig03_crop"]["includegraphics"]
    assert sha(out / "fig04_alpha.png") == sha(s / "alpha.png"), "透明 PNG 未原样保留"
    g = Image.open(out / "fig05_g16.png")
    assert g.mode.startswith("I"), f"16 位灰度被降为 {g.mode}"
    assert g.tobytes() == Image.open(s / "g16.png").crop((0, 0, 60, 60)).tobytes(), "16 位裁剪像素不一致"
    assert same_pixels(Image.open(s / "scan.tif"), Image.open(out / "fig06_tif.png"))
    assert pdf_image_streams(s / "two.pdf", 1) == pdf_image_streams(out / "fig07_page.pdf", 0), "PDF 页图像流被改动"
    assert all(r.get("fidelity") != "lossy" for r in mf.values())


@case("prepare_figures convert --no-trim：JPEG 裁剪输出像素一致 PNG")
def t_no_trim(tmp):
    noise(320, 240, seed=4).save(tmp / "a.jpg", quality=90)
    (tmp / "map.json").write_text(json.dumps([{"src": str(tmp / "a.jpg"), "name": "fig01_c", "crop": [10, 20, 210, 220]}]))
    run("prepare_figures.py", "convert", tmp / "map.json", "--out", tmp / "f", "--no-trim", check=0)
    assert same_pixels(Image.open(tmp / "a.jpg").crop((10, 20, 210, 220)), Image.open(tmp / "f" / "fig01_c.png"))
    assert "trim" not in json.loads((tmp / "figures_manifest.json").read_text())[0]["includegraphics"]


@case("prepare_figures inventory：清单、缩略图、重复检测")
def t_inventory(tmp):
    d = tmp / "imgs"
    d.mkdir()
    noise(500, 400, seed=5).save(d / "a.png")
    shutil.copy(d / "a.png", d / "b.png")
    run("prepare_figures.py", "inventory", d, "--out", tmp / "w", check=0)
    inv = (tmp / "w" / "inventory.md").read_text(encoding="utf-8")
    assert "完全重复" in inv and (tmp / "w" / "contact_sheet_01.png").exists()


def write_project(p, broken):
    (p / "figures").mkdir(parents=True)
    noise(400, 300, seed=6).save(p / "figures" / "fig01_a.png")
    (p / "refs.bib").write_text("@article{a2020x,\n  title = {T},\n  author = {A, B},\n  year = {2020}\n}\n", encoding="utf-8")
    body = r"""\documentclass[journal]{IEEEtran}
\usepackage{graphicx}
\usepackage{booktabs}
\begin{document}
Text \cite{a2020x}. See Fig.~\ref{fig:a} and Table~\ref{tab:a}.
\begin{figure}[t]
\centering
\includegraphics[width=\linewidth]{figures/FIG01_A}
\label{fig:a}
\caption{Fig.}
\end{figure}
\begin{table}[t]
\caption{Tab.}\label{tab:a}
\begin{tabular}{l|c}
\hline
Very long method name with many words & 1 \\
\hline
\end{tabular}
\end{table}
Scale ≤ 4 and \cite{missing2020}.
\bibliographystyle{IEEEtran}
\bibliography{refs}
\end{document}
""" if broken else r"""\documentclass[journal]{IEEEtran}
\usepackage{graphicx}
\usepackage{booktabs}
\begin{document}
Text \cite{a2020x}. See Fig.~\ref{fig:a} and Table~\ref{tab:a}.
\begin{figure}[t]
\centering
\includegraphics[width=\linewidth]{figures/fig01_a}
\caption{Fig.}
\label{fig:a}
\end{figure}
\begin{table}[t]
\caption{Tab.}\label{tab:a}
\begin{tabular}{lc}
\toprule
Method & 1 \\
\bottomrule
\end{tabular}
\end{table}
Scale $\leq 4$.
\bibliographystyle{IEEEtran}
\bibliography{refs}
\end{document}
"""
    (p / "main.tex").write_text(body, encoding="utf-8")


@case("check_project：检出大小写/label 顺序/未定义 cite/Unicode/表格竖线")
def t_check_broken(tmp):
    p = tmp / "bad"
    write_project(p, broken=True)
    r = run("check_project.py", p, check=1)
    for s in ("大小写应为", "\\label 在 \\caption 之前", "missing2020", "U+2264", "竖线"):
        assert s in r.stdout, f"未检出：{s}"


@case("check_project：正确工程 0 ERROR")
def t_check_good(tmp):
    p = tmp / "good"
    write_project(p, broken=False)
    r = run("check_project.py", p, check=0)
    assert "ERROR 0" in r.stdout


@case("check_project：中文内容必须走 XeLaTeX")
def t_check_cjk(tmp):
    p = tmp / "zh"
    p.mkdir()
    (p / "main.tex").write_text("\\documentclass{ctexart}\n\\begin{document}\n中文\n\\end{document}\n", encoding="utf-8")
    r = run("check_project.py", p, "--engine", "pdflatex", check=1)
    assert "XeLaTeX" in r.stdout
    shutil.copy(ROOT / "assets" / "latexmkrc.xelatex", p / "latexmkrc")
    r = run("check_project.py", p, check=0)
    assert "xelatex" in r.stdout


@case("deai_lint：scan 检出黑名单，guard 检出数字被改")
def t_deai(tmp):
    d = tmp / "tex"
    d.mkdir()
    (d / "a.tex").write_text("In today's rapidly evolving world, we delve into tracking. It improves PSNR by 0.28 dB \\cite{x}.\n", encoding="utf-8")
    r = run("deai_lint.py", "scan", d, "--lang", "en", check=1)
    assert "delve" in r.stdout
    (d / "b.tex").write_text("We study tracking. It improves PSNR by 0.30 dB \\cite{x}.\n", encoding="utf-8")
    r = run("deai_lint.py", "guard", d / "a.tex", d / "b.tex", check=1)
    assert "0.28" in r.stdout and "0.30" in r.stdout


@case("package_overleaf：清理中间文件、回读校验、拒绝有 ERROR 的工程")
def t_package(tmp):
    p = tmp / "proj"
    write_project(p, broken=False)
    (p / "main.aux").write_text("x")
    (p / ".DS_Store").write_text("x")
    run("package_overleaf.py", p, "--out", tmp / "out.zip", check=0)
    names = zipfile.ZipFile(tmp / "out.zip").namelist()
    assert "main.tex" in names and "main.aux" not in names and ".DS_Store" not in names
    q = tmp / "proj_bad"
    write_project(q, broken=True)
    run("package_overleaf.py", q, "--out", tmp / "bad.zip", check=1)


@case("fetch_template：期刊名匹配（离线）")
def t_resolve(tmp):
    sys.path.insert(0, str(SCRIPTS))
    import fetch_template as ft
    reg = ft.load_registry()
    expect = {"IEEE TMM": "ieee-journal", "IEEE Transactions on Signal Processing": "ieee-journal", "CVPR": "cvpr",
              "Pattern Recognition": "elsevier", "ACM MM": "acm", "AAAI": "aaai", "计算机学报": "chinese-journal", "ICLR": "iclr"}
    for v, k in expect.items():
        got = ft.resolve(v, reg)[0][1]
        assert got == k, f"{v} → {got}（期望 {k}）"


@case("回归：ref_tool 作者精确比对、bib 解析容错、字段转义、中文标题、引用命令")
def t_reftool_offline(tmp):
    sys.path.insert(0, str(SCRIPTS))
    import ref_tool as r
    rec = {"title": "Deep Residual Learning for Image Recognition", "year": 2016, "authors": ["Kaiming He", "Xiangyu Zhang", "Shaoqing Ren", "Jian Sun"]}
    assert r.check_match({"title": rec["title"], "year": "2016", "author": "An, Fabricated"}, rec)[1], "伪造作者被放过"
    assert not r.check_match({"title": rec["title"], "year": "2016", "author": "He, Kaiming"}, rec)[1]
    e = r.parse_bib('@article{a1,\n title = {A (b},\n author = "M{\\"u}ller, Hans"}\n@article{a2, title={Second}}\n')
    assert [x["key"] for x in e] == ["a1", "a2"], f"条目丢失：{[x['key'] for x in e]}"
    assert e[0]["fields"]["author"].startswith("M{"), e[0]["fields"]["author"]
    f = r.clean_fields({"journal": "Computers &amp; Graphics", "title": "<i>In vivo</i> 50%"})
    assert f["journal"] == "Computers \\& Graphics" and "\\%" in f["title"] and "<i>" not in f["title"], f
    assert r.sim("基于深度学习的小鼠行为分析", "基于深度学习的小鼠行为分析") == 1.0
    import re as _re
    ks = [m.group(1) for m in _re.finditer(r.CITE_RE, r"\parencite{a} \textcite[p.~3]{b} \Citet{c}")]
    assert ks == ["a", "b", "c"], ks


@case("回归：check_project 的 \\input 根目录解析、缺失模板包、bib 裸 &、宏参数不误报")
def t_check_regress(tmp):
    p = tmp / "p"
    (p / "sections").mkdir(parents=True)
    (p / "main.tex").write_text("\\documentclass{article}\n\\usepackage{neurips_2026}\n\\newcommand{\\figref}[1]{Fig.~\\ref{#1}}\n"
                                "\\begin{document}\n\\input{sections/a}\n\\cite{x2020}\n\\bibliographystyle{plain}\n\\bibliography{refs}\n\\end{document}\n", encoding="utf-8")
    (p / "sections" / "a.tex").write_text("\\input{b}\n", encoding="utf-8")
    (p / "sections" / "b.tex").write_text("B\n", encoding="utf-8")
    (p / "refs.bib").write_text("@article{x2020,\n  journal = {Computers & Graphics},\n  url = {http://a.org/?x=1&y=2},\n  title = {T}, year = {2020}}\n", encoding="utf-8")
    out = run("check_project.py", p, check=1).stdout
    for sstr in ("\\input{b} 找不到文件", "neurips_2026", "未转义的 &"):
        assert sstr in out, f"未检出：{sstr}"
    assert "#1" not in out, "宏定义参数被误报"


@case("回归：guard 检测 \\(...\\) 行内公式改动")
def t_guard_inline(tmp):
    (tmp / "a.tex").write_text("Let \\(\\alpha=\\beta\\). Cost \\$5.\n", encoding="utf-8")
    (tmp / "b.tex").write_text("Let \\(\\alpha=\\gamma\\). Cost \\$5.\n", encoding="utf-8")
    out = run("deai_lint.py", "guard", tmp / "a.tex", tmp / "b.tex", check=1).stdout
    assert "\\gamma" in out


@case("回归：extract_materials 编码识别、Word 内容控件、散点图配对、Excel 行号")
def t_extract_regress(tmp):
    src = tmp / "src"
    src.mkdir()
    (src / "m.csv").write_bytes("latency (µs),temp (°C)\n1,2\n".encode("cp1252"))
    W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    with zipfile.ZipFile(src / "d.docx", "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body><w:sdt><w:sdtContent><w:p><w:r><w:t>PSNR is 32.41 dB inside control</w:t></w:r></w:p></w:sdtContent></w:sdt></w:body></w:document>')
    C, A = "http://schemas.openxmlformats.org/drawingml/2006/chart", "http://schemas.openxmlformats.org/drawingml/2006/main"
    def ser(name, xs, ys):
        pts = lambda vs: "".join(f'<c:pt idx="{i}"><c:v>{v}</c:v></c:pt>' for i, v in enumerate(vs))
        return (f'<c:ser><c:tx><c:v>{name}</c:v></c:tx><c:xVal><c:numLit>{pts(xs)}</c:numLit></c:xVal>'
                f'<c:yVal><c:numLit>{pts(ys)}</c:numLit></c:yVal></c:ser>')
    chart = f'<c:chartSpace xmlns:c="{C}" xmlns:a="{A}"><c:chart><c:plotArea><c:scatterChart>{ser("A", [10, 20], [1, 2])}{ser("Ours", [5, 15], [3, 4])}</c:scatterChart></c:plotArea></c:chart></c:chartSpace>'
    with zipfile.ZipFile(src / "c.docx", "w") as z:
        z.writestr("word/document.xml", f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>x</w:t></w:r></w:p></w:body></w:document>')
        z.writestr("word/charts/chart1.xml", chart)
    S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    with zipfile.ZipFile(src / "r.xlsx", "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook xmlns="{S}" xmlns:r="{R}"><sheets><sheet name="Main" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="x" Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{S}"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>h</t></is></c></row><row r="3"><c r="B3"><v>32.409999999999997</v></c></row></sheetData></worksheet>')
    out = tmp / "m"
    run("extract_materials.py", src, "--out", out, check=0)
    import csv as _csv
    tabs = {p.name: list(_csv.reader(open(p, encoding="utf-8"))) for p in (out / "tables").glob("*.csv")}
    csvm = next(v for k, v in tabs.items() if k.endswith("_m.csv"))
    assert csvm[0] == ["latency (µs)", "temp (°C)"], csvm[0]
    assert "32.41 dB inside control" in (out / "digest.md").read_text(encoding="utf-8"), "内容控件文字丢失"
    sc = next(v for k, v in tabs.items() if "chart" in k)
    assert ["Ours", "5", "3"] in sc and ["Ours", "15", "4"] in sc, sc
    xl = next(v for k, v in tabs.items() if "sheet" in k)
    assert len(xl) == 3 and xl[2][1] == "32.41", xl


def write_thesis(p):
    body = p / "content"
    (p / "figures").mkdir(parents=True)
    body.mkdir(parents=True)
    noise(300, 200, seed=7).save(p / "figures" / "ch3-framework.png")
    noise(300, 200, seed=8).save(p / "figures" / "ch4-results.png")
    (p / "graduate.tex").write_text("\\documentclass{ctexbook}\n\\usepackage{graphicx}\n\\usepackage{xcolor}\n\\graphicspath{{figures/}}\n\\input{content/thesis-body}\n", encoding="utf-8")
    (p / "content" / "thesis-body.tex").write_text(
        "\\input{content/draft-macros}\n\\begin{document}\n\\input{content/abstract}\n\\input{content/chapter1}\n\\input{content/chapter3}\n"
        "\\input{content/chapter4}\n\\bibliographystyle{plain}\n\\bibliography{content/refs}\n\\end{document}\n", encoding="utf-8")
    shutil.copy(ROOT / "assets" / "thesis" / "draft-macros.tex", p / "content" / "draft-macros.tex")
    (p / "content" / "abstract.tex").write_text("本文方法的 IDF1 为 81.6\\%。\n", encoding="utf-8")
    (p / "content" / "chapter1.tex").write_text(
        "\\chapter{绪论}\\label{chap:ch1}\n多目标跟踪中 IDF1 指标常用于衡量身份保持\\cite{a2020x}。本文用 PCK 评价姿态。\n"
        "身份追踪是核心问题。\\todo{补充国内文献 2--3 篇}\n", encoding="utf-8")
    (p / "content" / "chapter3.tex").write_text(
        "\\chapter{方法}\\label{chap:ch3}\n正确关键点比例（Percentage of Correct Keypoints，PCK）用于评价。\n"
        "\\begin{figure}[t]\\centering\\includegraphics[width=0.8\\linewidth]{ch4-results}\\caption{结果}\\label{fig:results}\\end{figure}\n"
        "如图~\\ref{fig:results} 所示，本文方法的 IDF1 为 81.6\\%。\\figph{框架图：三阶段流程}\n", encoding="utf-8")
    (p / "content" / "chapter4.tex").write_text(
        "\\chapter{实验}\\label{chap:ch4}\n本文方法的 IDF1 为 82.6\\%，身份跟踪更稳定\\cite{a2020x}。\n"
        "\\begin{table}[t]\\caption{结果}\\label{tab:ch4-main}\\begin{tabular}{lc}方法 & \\tbd \\\\ 基线 & \\tbd \\\\\\end{tabular}\\end{table}\n"
        "见表~\\ref{tab:ch4-main}。\n", encoding="utf-8")
    (p / "content" / "refs.bib").write_text("@article{a2020x,\n  title = {T},\n  author = {A, B},\n  year = {2020}\n}\n", encoding="utf-8")


@case("学位论文：主文件识别（\\begin{document} 在被 \\input 的文件里）与待补统计")
def t_thesis_check(tmp):
    p = tmp / "thesis"
    write_thesis(p)
    out = run("check_project.py", p, check=0).stdout
    assert "主文件：`graduate.tex`" in out and "xelatex" in out, out[:600]
    assert "待补表格单元格" in out


@case("学位论文：thesis_tools todo-list / stats / consistency / cite-audit")
def t_thesis_tools(tmp):
    p = tmp / "thesis"
    write_thesis(p)
    run("thesis_tools.py", "todo-list", p, "--out", tmp / "todo.md", check=0)
    todo = (tmp / "todo.md").read_text(encoding="utf-8")
    assert "文字待补 1 处，表格待补单元格 2 个，占位图 1 张" in todo, todo[:300]
    st = run("thesis_tools.py", "stats", p, check=0).stdout
    assert "chapter4.tex" in st and "正文" in st
    (tmp / "terms.md").write_text("| 标准写法 | 禁用变体 |\n|---|---|\n| 身份跟踪 | 身份追踪 |\n", encoding="utf-8")
    cons = run("thesis_tools.py", "consistency", p, "--terms", tmp / "terms.md", "--metrics", "IDF1", check=0).stdout
    assert "`PCK`：在 content/chapter1.tex" in cons, "未检出缩写先用后定义"
    assert "81.6" in cons and "82.6" in cons, "未列出前后矛盾的指标值"
    assert "身份追踪" in cons, "未检出术语变体"
    assert "ch4-results.png" in cons or "ch4-results" in cons, "未检出插图放错章"
    ca = run("thesis_tools.py", "cite-audit", p, "--out", tmp / "ca.md", check=0)
    assert "a2020x（2 处）" in (tmp / "ca.md").read_text(encoding="utf-8")


@case("fetch_template：学校名匹配学位论文模板（离线）")
def t_thesis_resolve(tmp):
    sys.path.insert(0, str(SCRIPTS))
    import fetch_template as ft
    reg = ft.load_registry()
    for v, k in {"西工大": "thesis-nwpu", "西北工业大学硕士学位论文": "thesis-nwpu", "清华大学": "thesis-thu", "上海交通大学": "thesis-sjtu",
                 "中科大": "thesis-ustc", "写毕业论文": "thesis-generic", "计算机学报": "chinese-journal"}.items():
        got = ft.resolve(v, reg)[0][1]
        assert got == k, f"{v} → {got}（期望 {k}）"


@case("ref_tool verify（联网）：真实文献 VERIFIED，伪造文献 NOT_FOUND")
def t_refs(tmp):
    bib = tmp / "r.bib"
    run("ref_tool.py", "fetch", "--doi", "10.1109/CVPR.2016.90", "--bib", bib, check=0)
    with open(bib, "a", encoding="utf-8") as f:
        f.write("\n@inproceedings{fake2023,\n  author = {Zhang, San},\n  title = {Hyper-Temporal Diffusion Transformers for Quantum Video Super-Resolution},\n  booktitle = {CVPR},\n  year = {2023}\n}\n")
    r = run("ref_tool.py", "verify", bib, check=1)
    assert "VERIFIED      he2016deep" in r.stdout, r.stdout
    assert "NOT_FOUND     fake2023" in r.stdout, r.stdout


@case("学位论文：bicaption 视为题注；clean_fields 去掉 month；compact-floats 存在")
def t_thesis_layout(tmp):
    p = tmp / "thesis"
    write_thesis(p)
    ch = p / "content" / "chapter3.tex"
    ch.write_text(ch.read_text(encoding="utf-8").replace("\\caption{结果}\\label{fig:results}",
                  "\\bicaption{结果}{Results}\\label{fig:results}"), encoding="utf-8")
    out = run("check_project.py", p, check=0).stdout
    assert "label 在 \\caption 之前" not in out, out[:800]
    sys.path.insert(0, str(SCRIPTS))
    import ref_tool as r
    assert "month" not in r.clean_fields({"title": "T", "month": "Sept"})
    cf = (ROOT / "assets" / "thesis" / "compact-floats.tex").read_text(encoding="utf-8")
    assert "\\intextsep" in cf and "\\textfloatsep" in cf


@case("prepare_figures suggest-crop：图表裁白边，照片提示人工取景")
def t_suggest_crop(tmp):
    chart = Image.new("RGB", (400, 300), "white")
    chart.paste(noise(200, 150, seed=3), (100, 80))
    chart.save(tmp / "chart.png")
    photo = noise(320, 240, seed=4)
    photo.save(tmp / "photo.jpg", quality=95)
    m = tmp / "figure_map.json"
    m.write_text(json.dumps([{"src": str(tmp / "chart.png"), "name": "fig01_chart"},
                             {"src": str(tmp / "photo.jpg"), "name": "fig02_photo"}]), encoding="utf-8")
    out = run("prepare_figures.py", "suggest-crop", m, "--pad", "0", check=0).stdout
    s = json.loads((tmp / "figure_map.suggested.json").read_text(encoding="utf-8"))
    assert s[0]["crop"] == [100, 80, 300, 230], s[0]
    assert "crop" not in s[1] and "_crop_note" in s[1], s[1]
    assert "[照片]" in out
    assert "crop" not in json.loads(m.read_text(encoding="utf-8"))[0], "原映射表被改动"


@case("fetch_template（联网）：下载 IEEEtran 与 AAAI 模板")
def t_fetch(tmp):
    for v in ("IEEE TMM", "AAAI"):
        o = tmp / v.replace(" ", "_")
        run("fetch_template.py", "--venue", v, "--out", o, check=0)
        info = json.loads((o / "template_info.json").read_text(encoding="utf-8"))
        assert info["main_candidates"], f"{v} 没找到主文件"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--network", action="store_true", help="追加联网测试")
    a = ap.parse_args()
    offline = [t_extract, t_pdf_jpeg, t_convert, t_no_trim, t_inventory, t_check_broken, t_check_good, t_check_cjk, t_deai, t_package, t_resolve,
               t_reftool_offline, t_check_regress, t_guard_inline, t_extract_regress,
               t_thesis_check, t_thesis_tools, t_thesis_resolve, t_thesis_layout, t_suggest_crop]
    online = [t_refs, t_fetch] if a.network else []
    print(f"rookie-paper-writer selftest（Python {sys.version.split()[0]}）")
    for t in offline + online:
        with tempfile.TemporaryDirectory(prefix="rpw_selftest_") as td:
            t(Path(td))
    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} 通过" + ("" if a.network else "（加 --network 运行联网测试）"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
