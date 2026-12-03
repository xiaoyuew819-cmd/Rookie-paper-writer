#!/usr/bin/env python3
"""Overleaf 兼容性检查：静态检查 + 可选本地编译与日志解析。

用法：
    check_project.py <overleaf工程目录> [--engine auto|pdflatex|xelatex|lualatex]
                     [--compile auto|latexmk|docker|tectonic|none] [--anonymous] [--report reports/check_report.md]

退出码：0 = 无 ERROR；1 = 有 ERROR。可被 package_overleaf.py 作为模块调用（run_checks）。
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

TL_CLASSES = {"article", "report", "book", "letter", "IEEEtran", "elsarticle", "acmart", "llncs", "ctexart", "ctexrep", "ctexbook",
              "ctexbeamer", "revtex4-1", "revtex4-2", "amsart", "amsbook", "memoir", "scrartcl", "scrreprt", "scrbook", "beamer",
              "svjour3", "cas-sc", "cas-dc", "aastex631", "aastex701", "mnras", "achemso", "elsart", "standalone", "jss", "IEEEconf"}
TL_BST = {"plain", "unsrt", "abbrv", "alpha", "ieeetr", "IEEEtran", "IEEEtranN", "IEEEtranS", "IEEEtranSA", "IEEEtranSN",
          "elsarticle-num", "elsarticle-harv", "elsarticle-num-names", "model1-num-names", "ACM-Reference-Format", "splncs04",
          "plainnat", "unsrtnat", "abbrvnat", "gbt7714-numerical", "gbt7714-author-year", "gbt7714-plain", "gbt7714-unsrt",
          "apalike", "siam", "naturemag", "acm", "apsrev4-2", "spmpsci", "spbasic", "spphys", "cas-model2-names", "chicago", "ieeenat_fullname"}
COMMON_PKG = set("""amsmath amssymb amsfonts amsthm mathtools bm graphicx graphics xcolor color booktabs multirow multicol array tabularx
longtable threeparttable makecell diagbox subcaption caption subfig float wrapfig hyperref url cite natbib biblatex algorithm algorithmic
algorithmicx algpseudocode algorithm2e listings xspace enumitem geometry fancyhdr times mathptmx newtxtext newtxmath lmodern fontenc
inputenc textcomp siunitx tikz pgfplots pgf soul ulem microtype balance stfloats placeins etoolbox calc ifthen xparse kvoptions
ctex xeCJK fontspec gbt7714 cleveref comment lipsum bbm dsfont pifont colortbl hhline dcolumn rotating pdflscape lineno authblk
titlesec titletoc tocloft appendix csquotes babel polyglossia setspace footmisc nicefrac xfrac upgreek eucal mathrsfs stmaryrd
cancel physics tcolorbox mdframed framed adjustbox trimclip epstopdf grffile svg import standalone xr xr-hyperref bookmark
""".split())
SAFE_PUNCT = set("‐–—‘’‚“”„†‡•…‰‹›€™°×±µ²³¹·§¶©®¼½¾¿¡«»")
AUX_EXT = {".aux", ".log", ".out", ".toc", ".lof", ".lot", ".bbl", ".blg", ".fls", ".fdb_latexmk", ".synctex.gz", ".synctex", ".xdv", ".nav", ".snm", ".run.xml", ".bcf", ".brf", ".idx", ".ilg", ".ind"}
GRAPHIC_EXT = {"pdflatex": [".pdf", ".png", ".jpg", ".jpeg", ".eps", ".PDF", ".PNG", ".JPG"], "xelatex": [".pdf", ".png", ".jpg", ".jpeg", ".eps", ".bmp"],
               "lualatex": [".pdf", ".png", ".jpg", ".jpeg", ".eps"]}


class Report:
    def __init__(self):
        self.items = []

    def add(self, level, where, msg):
        self.items.append((level, where, msg))

    def count(self, level):
        return sum(1 for i in self.items if i[0] == level)


def read(p):
    b = p.read_bytes()
    try:
        return b.decode("utf-8"), None
    except UnicodeDecodeError as e:
        return b.decode("latin-1"), f"非 UTF-8 编码（{e.reason} @ byte {e.start}）"


def uncomment(s):
    return "\n".join(re.sub(r"(?<!\\)%.*", "", ln) for ln in s.split("\n"))


def line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def exact_case_exists(root, rel):
    """在区分大小写的文件系统语义下判断 rel 是否存在（macOS 默认不区分大小写，Overleaf 区分）。"""
    cur = root
    for part in Path(rel).parts:
        if part in (".", ""):
            continue
        if part == "..":
            cur = cur.parent
            continue
        try:
            entries = os.listdir(cur)
        except (NotADirectoryError, FileNotFoundError):
            return False, None
        if part in entries:
            cur = cur / part
            continue
        low = [e for e in entries if e.lower() == part.lower()]
        return False, (str((cur / low[0]).relative_to(root)) if low else None)
    return cur.exists(), None


def kpsewhich(name):
    if not shutil.which("kpsewhich"):
        return None
    r = subprocess.run(["kpsewhich", name], capture_output=True, text=True)
    return bool(r.stdout.strip())


MAIN_NAMES = ("main", "graduate", "thesis", "master", "phd", "doctor", "bachelor", "paper", "manuscript")


def _input_closure(root, f, seen=None, depth=0):
    """沿 \\input/\\include 展开（相对工程根目录），返回涉及的文件集合。"""
    seen = seen if seen is not None else set()
    if f in seen or depth > 20:
        return seen
    seen.add(f)
    try:
        u = uncomment(read(f)[0])
    except Exception:
        return seen
    for m in re.finditer(r"\\(?:input|include|subfile)\{([^}#]+)\}", u):
        n = m.group(1).strip()
        p = root / (n if n.endswith(".tex") else n + ".tex")
        if p.exists():
            _input_closure(root, p, seen, depth + 1)
    return seen


def find_main(root):
    """主文件 = 含 \\documentclass、且沿 \\input 展开后含 \\begin{document} 的文件。
    学位论文模板常把 \\begin{document} 放在被 \\input 的 thesis-body.tex 里。"""
    cands = []
    for p in root.rglob("*.tex"):
        t, _ = read(p)
        if not re.search(r"\\documentclass", uncomment(t)):
            continue
        closure = _input_closure(root, p)
        if any("\\begin{document}" in uncomment(read(f)[0]) for f in closure):
            cands.append((p, len(closure)))
    # 优先：根目录 + 常见主文件名；其次：\input 树更大的（真正的论文，而不是大纲、示例）
    cands.sort(key=lambda c: (c[0].parent != root, c[0].stem.lower() not in MAIN_NAMES, -c[1], c[0].name))
    return [c[0] for c in cands]


def resolve_tex(root, base_dir, name):
    """TeX 从编译目录（Overleaf 上是工程根目录）解析 \\input，而不是从当前文件所在目录。"""
    name = name.strip()
    rel = name if name.endswith(".tex") else name + ".tex"
    p = root / rel
    return (p, rel) if p.exists() else (None, rel)


def run_checks(root, engine="auto", anonymous=False):
    root = Path(root).resolve()
    R = Report()
    all_files = [p for p in root.rglob("*") if p.is_file()]
    rel = lambda p: str(p.relative_to(root))

    # ---------- 文件层面 ----------
    total = 0
    for p in all_files:
        r = rel(p)
        total += p.stat().st_size
        if p.stat().st_size > 50 * 1024 * 1024:
            R.add("ERROR", r, "单个文件超过 50 MB，Overleaf 无法上传")
        if any(r.endswith(e) for e in AUX_EXT) or p.name in (".DS_Store", "Thumbs.db") or "__MACOSX" in r:
            R.add("WARN", r, "编译中间文件/系统文件，打包时会被清理")
        if re.search(r"[^A-Za-z0-9._\-/]", r):
            R.add("WARN", r, "路径含空格、中文或特殊字符；若被引用会在 Overleaf 上出问题，建议改名")
    if total > 45 * 1024 * 1024:
        R.add("ERROR", ".", f"工程总大小 {total/1e6:.1f} MB，超过 Overleaf 上传上限（约 50 MB），压缩图片")
    if len(all_files) > 1800:
        R.add("WARN", ".", f"文件数 {len(all_files)}，接近 Overleaf 上限 2000")

    # ---------- 主文件 ----------
    mains = find_main(root)
    if not mains:
        R.add("ERROR", ".", "没有找到含 \\documentclass 与 \\begin{document} 的主文件")
        return R, {}
    main = mains[0]
    if len(mains) > 1:
        R.add("WARN", ".", f"多个主文件候选：{[rel(m) for m in mains]}；Overleaf 将以 {rel(main)} 为准时需在 Menu 中设置 Main document，建议删除模板示例文件")
    if main.parent != root:
        R.add("WARN", rel(main), "主文件不在根目录，Overleaf 需手动指定 Main document")
    elif main.name != "main.tex":
        R.add("INFO", rel(main), "主文件不叫 main.tex；Overleaf 会自动识别，但建议重命名为 main.tex")

    # ---------- 收集被使用的 tex 文件 ----------
    used, queue, texts = [], [main], {}
    while queue:
        f = queue.pop(0)
        if f in used:
            continue
        used.append(f)
        t, enc_err = read(f)
        if enc_err:
            R.add("ERROR", rel(f), enc_err)
        if t.startswith("\ufeff"):
            R.add("WARN", rel(f), "文件带 UTF-8 BOM，建议去掉")
        texts[f] = t
        u = uncomment(t)
        for m in re.finditer(r"\\(input|include|subfile)\{([^}]+)\}", u):
            name = m.group(2)
            if "#" in name:
                continue  # 宏定义里的参数
            if name.startswith("/") or re.match(r"[A-Za-z]:\\", name) or ".." in Path(name).parts:
                R.add("ERROR", f"{rel(f)}:{line_of(u, m.start())}", f"\\{m.group(1)}{{{name}}} 使用了绝对路径或 ..，Overleaf 上无法解析")
                continue
            p, r = resolve_tex(root, f.parent, name)
            if p is None:
                if (root / name).exists():
                    continue  # 非 tex 文件（如 .tikz）
                R.add("ERROR", f"{rel(f)}:{line_of(u, m.start())}", f"\\{m.group(1)}{{{name}}} 找不到文件（路径按工程根目录解析，不是按当前文件所在目录）")
                continue
            ok, alt = exact_case_exists(root, r)
            if not ok:
                R.add("ERROR", f"{rel(f)}:{line_of(u, m.start())}", f"\\{m.group(1)}{{{name}}} 大小写与实际文件 {alt} 不一致（Overleaf 区分大小写）")
                if alt:
                    p = root / alt
            queue.append(p)
    used_text = {f: uncomment(t) for f, t in texts.items()}
    joined = "\n".join(used_text.values())

    # ---------- 引擎 ----------
    has_cjk = bool(re.search(r"[一-鿿]", joined))
    needs_xe = bool(re.search(r"\\documentclass(\[[^\]]*\])?\{ctex|\\usepackage(\[[^\]]*\])?\{[^}]*(ctex|xeCJK|fontspec|unicode-math)", joined))
    rc = root / "latexmkrc"
    rc_text = rc.read_text(encoding="utf-8", errors="ignore") if rc.exists() else (root / ".latexmkrc").read_text(errors="ignore") if (root / ".latexmkrc").exists() else ""
    if engine == "auto":
        engine = "xelatex" if (needs_xe or has_cjk or "xelatex" in rc_text) else ("lualatex" if "lualatex" in rc_text else "pdflatex")
    if (has_cjk or needs_xe) and engine == "pdflatex":
        R.add("ERROR", rel(main), "正文含中文或使用 ctex/fontspec，但引擎为 pdfLaTeX；改用 XeLaTeX")
    if engine == "xelatex" and "xelatex" not in rc_text:
        R.add("WARN", ".", "需要 XeLaTeX：请放入 latexmkrc（见 assets/latexmkrc.xelatex），并提醒用户在 Overleaf Menu 中把 Compiler 设为 XeLaTeX")
    if re.search(r"\\setCJK\w*font\{(?!Fandol)|\\setmainfont\{(?!(TeX Gyre|Latin Modern|Libertinus|STIX))", joined):
        R.add("WARN", rel(main), "指定了系统字体名；Overleaf 上可能不存在该字体（ctex 默认 fandol 最稳妥）")

    # ---------- 文档类、宏包、bst ----------
    m = re.search(r"\\documentclass(?:\[[^\]]*\])?\{([^}]+)\}", used_text[main])
    if m:
        cls = m.group(1).strip()
        if not exact_case_exists(root, f"{cls}.cls")[0] and cls not in TL_CLASSES and kpsewhich(f"{cls}.cls") is not True:
            R.add("ERROR", rel(main), f"文档类 {cls}.cls 不在工程中，且不确定 TeX Live 是否自带；把模板的 .cls 放入工程根目录")
    pkgs = set()
    for mm in re.finditer(r"\\(?:usepackage|RequirePackage)(?:\[[^\]]*\])?\{([^}]+)\}", joined):
        pkgs.update(x.strip() for x in mm.group(1).split(",") if x.strip())
    for pk in sorted(pkgs):
        if exact_case_exists(root, f"{pk}.sty")[0] or pk in COMMON_PKG:
            continue
        k = kpsewhich(f"{pk}.sty")
        if k is False:
            R.add("ERROR", ".", f"宏包 {pk}.sty 不在 TeX Live 中，也不在工程里")
        elif k is None:
            if re.search(r"\d{4}|_|cvpr|iccv|eccv|wacv|neurips|icml|iclr|aaai|ijcai|acl|emnlp|naacl|spconf|llncs|sn-|svjour|acmart", pk, re.I):
                R.add("ERROR", ".", f"宏包 {pk} 看起来是会议/期刊模板的样式文件，但工程里没有 {pk}.sty（Overleaf 上会 File not found）")
            else:
                R.add("WARN", ".", f"宏包 {pk} 无法离线确认是否在 TeX Live 中（无 kpsewhich）；若来自模板，请把 .sty 拷进工程")
    if "cleveref" in pkgs and "hyperref" in pkgs:
        order = [mm.group(1) for mm in re.finditer(r"\\usepackage(?:\[[^\]]*\])?\{([^}]+)\}", joined)]
        flat = [x.strip() for o in order for x in o.split(",")]
        if flat.index("cleveref") < flat.index("hyperref"):
            R.add("ERROR", ".", "cleveref 必须在 hyperref 之后加载")
    for a_, b_ in (("subfig", "subcaption"), ("subfigure", "subcaption"), ("algorithmic", "algpseudocode")):
        if a_ in pkgs and b_ in pkgs:
            R.add("ERROR", ".", f"{a_} 与 {b_} 同时加载会冲突")
    for mm in re.finditer(r"\\bibliographystyle\{([^}]+)\}", joined):
        bst = mm.group(1).strip()
        if not exact_case_exists(root, f"{bst}.bst")[0] and bst not in TL_BST and kpsewhich(f"{bst}.bst") is not True:
            R.add("ERROR", ".", f"参考文献样式 {bst}.bst 不在工程中，且不确定 TeX Live 自带；从模板拷入")

    # ---------- 参考文献 ----------
    bibfiles = []
    for mm in re.finditer(r"\\bibliography\{([^}]+)\}", joined):
        bibfiles += [b.strip() + ("" if b.strip().endswith(".bib") else ".bib") for b in mm.group(1).split(",")]
    for mm in re.finditer(r"\\addbibresource(?:\[[^\]]*\])?\{([^}]+)\}", joined):
        bibfiles.append(mm.group(1).strip())
    bib_keys = Counter()
    bib_text_all = ""
    for b in bibfiles:
        ok, alt = exact_case_exists(root, b)
        if not ok:
            R.add("ERROR", ".", f"参考文献文件 {b} 不存在" + (f"（大小写应为 {alt}）" if alt else ""))
            continue
        bt, enc = read(root / b)
        if enc:
            R.add("ERROR", b, enc)
        bib_text_all += bt
        for fm in re.finditer(r"^\s*(\w+)\s*=\s*[{\"](.*)$", bt, re.M):
            fname, val = fm.group(1).lower(), fm.group(2)
            if fname in ("url", "doi", "eprint", "file"):
                continue  # 这些字段由 url/doi 宏原样处理
            bad_ch = re.findall(r"(?<!\\)[&%#]", val)
            if bad_ch:
                R.add("ERROR", f"{b}:{line_of(bt, fm.start())}", f"字段 {fname} 中有未转义的 {''.join(sorted(set(bad_ch)))}（应写成 \\& \\% \\#），否则编译报错")
        for km in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", bt):
            if km.group(1).lower() not in ("comment", "string", "preamble"):
                bib_keys[km.group(2)] += 1
    for k, n in bib_keys.items():
        if n > 1:
            R.add("ERROR", ",".join(bibfiles), f"bib key 重复：{k}")
    cites = Counter()
    cite_pos = {}
    for f, u in used_text.items():
        for mm in re.finditer(r"\\(?:no|paren|text|auto|foot|full|smart|super)?[cC]ite[a-zA-Z]*\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}", u):
            for k in mm.group(1).split(","):
                k = k.strip()
                if k and k != "*" and "#" not in k:
                    cites[k] += 1
                    cite_pos.setdefault(k, f"{rel(f)}:{line_of(u, mm.start())}")
    if cites and not bibfiles and "thebibliography" not in joined:
        R.add("ERROR", rel(main), "有 \\cite 但没有 \\bibliography / \\addbibresource")
    for k in cites:
        if bibfiles and k not in bib_keys:
            R.add("ERROR", cite_pos[k], f"\\cite{{{k}}} 在 .bib 中不存在")
    unused = [k for k in bib_keys if k not in cites]
    if unused and "\\nocite{*}" not in joined:
        R.add("INFO", ",".join(bibfiles), f"{len(unused)} 条文献未被引用（BibTeX 不会列出）：{', '.join(unused[:10])}")

    # ---------- 标签与交叉引用 ----------
    labels = defaultdict(list)
    refs = Counter()
    for f, u in used_text.items():
        for mm in re.finditer(r"\\label\{([^}]+)\}", u):
            labels[mm.group(1)].append(f"{rel(f)}:{line_of(u, mm.start())}")
        for mm in re.finditer(r"\\(?:ref|eqref|autoref|pageref|cref|Cref|subref|nameref)\*?\{([^}]+)\}", u):
            for k in mm.group(1).split(","):
                refs[k.strip()] += 1
                if k.strip() not in labels:
                    cite_pos.setdefault("ref:" + k.strip(), f"{rel(f)}:{line_of(u, mm.start())}")
        for env in re.finditer(r"\\begin\{(figure|table|figure\*|table\*|subfigure)\}(.*?)\\end\{\1\}", u, re.S):
            body = env.group(2)
            cap = -1
            mc = re.search(r"\\(?:bi)?caption\b", body)  # bicaption（中英双语题注，学位论文模板常用）也算题注
            if mc:
                cap = mc.start()
            lab = body.find("\\label")
            if lab != -1 and (cap == -1 or lab < cap):
                R.add("ERROR", f"{rel(f)}:{line_of(u, env.start())}", f"{env.group(1)} 中 \\label 在 \\caption 之前（或缺 caption），编号会出错")
            if cap == -1 and env.group(1) in ("figure", "table", "figure*", "table*") and "subfigure" not in body:
                R.add("WARN", f"{rel(f)}:{line_of(u, env.start())}", f"{env.group(1)} 没有 \\caption")
            if re.search(r"\\begin\{(figure|table)\*?\}\[[^\]]*H", u[env.start(): env.start() + 40]):
                R.add("WARN", f"{rel(f)}:{line_of(u, env.start())}", "使用了 [H] 浮动位置，多数期刊不允许，改为 [t] 或 [!t]")
            if env.group(1).startswith("table") and re.search(r"\\begin\{tabular\}\{[^}]*\|", body):
                R.add("WARN", f"{rel(f)}:{line_of(u, env.start())}", "表格含竖线，三线表规范不用竖线")
            if env.group(1).startswith("table") and "\\hline" in body:
                R.add("WARN", f"{rel(f)}:{line_of(u, env.start())}", "表格用了 \\hline，改为 booktabs 的 \\toprule/\\midrule/\\bottomrule")
    # 单栏表格宽度估算（双栏版式中最常见的排版事故：表格溢出到另一栏）
    two_col = re.search(r"\\documentclass\[[^\]]*(twocolumn|journal|conference)|aaai\d{4}|\{cvpr\}|sigconf|IEEEtran", joined)
    if two_col:
        col_pt = 238.0
        for f, u in used_text.items():
            for env in re.finditer(r"\\begin\{table\}(?:\[[^\]]*\])?(.*?)\\end\{table\}", u, re.S):
                body = env.group(1)
                sep_m = re.search(r"\\tabcolsep\}\{([\d.]+)pt\}", body)
                sep = float(sep_m.group(1)) if sep_m else 6.0
                tab = re.search(r"\\begin\{tabular\}\{([^}]*)\}(.*?)\\end\{tabular\}", body, re.S)
                if not tab:
                    continue
                ncol = len(re.findall(r"[lcrpX]", tab.group(1)))
                widths = [0.0] * max(ncol, 1)
                for row in re.split(r"\\\\", tab.group(2)):
                    row = re.sub(r"\\(toprule|midrule|bottomrule|hline|cmidrule)(\([^)]*\))?(\{[^}]*\})?", "", row)
                    if "\\multicolumn" in row:
                        continue
                    for i, cell in enumerate(row.split("&")[:ncol]):
                        c = re.sub(r"\$\\(uparrow|downarrow|pm|times|to)\$", "x", cell)
                        c = re.sub(r"\\PENDING\{\}", "xx", c)
                        c = re.sub(r"\\PENDING\{[^}]*\}", "x" * 30, c)
                        c = re.sub(r"\\(textbf|underline|emph|textit)\{([^}]*)\}", r"\2", c)
                        c = re.sub(r"\\quad", "xx", c)
                        c = re.sub(r"\\[a-zA-Z]+\{\}|\\[a-zA-Z]+|[{}$]", "", c).strip()
                        widths[i] = max(widths[i], len(c) * 5.0)  # 10pt Times 平均字宽约 5pt
                est = sum(widths) + 2 * sep * ncol
                if est > col_pt:
                    R.add("WARN", f"{rel(f)}:{line_of(u, env.start())}", f"单栏表格估算宽度约 {est:.0f}pt，可能超出栏宽（约 {col_pt:.0f}pt）：缩短行名/表头、减小 \\tabcolsep，或改用 table*")
    for k, locs in labels.items():
        if len(locs) > 1:
            R.add("ERROR", locs[1], f"\\label{{{k}}} 重复定义（另见 {locs[0]}）")
    for k in refs:
        if k not in labels and "#" not in k:
            R.add("ERROR", cite_pos.get("ref:" + k, "?"), f"\\ref{{{k}}} 没有对应的 \\label")
    for k, locs in labels.items():
        if re.match(r"(fig|tab|tbl)[:_]", k) and k not in refs:
            R.add("WARN", locs[0], f"图表 {k} 在正文中没有被引用")

    # ---------- 图片 ----------
    gpaths = [""]
    # \graphicspath 可能写在正文，也可能写在模板的 .cls/.sty/.def 里（学位论文模板常见）
    style_text = "\n".join(uncomment(read(p)[0]) for p in all_files if p.suffix in (".cls", ".sty", ".def"))
    for gm in re.finditer(r"\\graphicspath\s*\{((?:\s*\{[^}]*\})+)\s*\}", joined + "\n" + style_text):
        gpaths += re.findall(r"\{([^}]*)\}", gm.group(1))
    exts = GRAPHIC_EXT.get(engine, GRAPHIC_EXT["pdflatex"])
    for f, u in used_text.items():
        for mm in re.finditer(r"\\includegraphics\*?(?:\[[^\]]*\])?\{([^}]+)\}", u):
            name = mm.group(1).strip()
            where = f"{rel(f)}:{line_of(u, mm.start())}"
            if "#" in name:
                continue  # 宏定义里的参数
            if name.startswith("/") or ".." in name:
                R.add("ERROR", where, f"图片路径 {name} 是绝对路径或含 ..")
                continue
            found, case_alt = False, None
            cand_names = [name] if Path(name).suffix else [name + e for e in exts]
            for gp in gpaths:
                for c in cand_names:
                    r_ = os.path.normpath(os.path.join(gp, c))
                    ok, alt = exact_case_exists(root, r_)
                    if ok:
                        found = True
                        break
                    case_alt = case_alt or alt
                if found:
                    break
            if not found:
                R.add("ERROR", where, f"\\includegraphics{{{name}}} 找不到文件" + (f"（大小写应为 {case_alt}）" if case_alt else ""))
            elif re.search(r"[^A-Za-z0-9._\-/]", name):
                R.add("WARN", where, f"图片名 {name} 含特殊字符，建议改为 figNN_slug")
            if Path(name).suffix.lower() in (".svg", ".tif", ".tiff", ".gif", ".webp", ".bmp", ".emf"):
                R.add("ERROR", where, f"{Path(name).suffix} 不能被 LaTeX 直接插入，转为 PDF/PNG/JPG")

    # ---------- 语法：括号与环境配对 ----------
    for f, t in texts.items():
        u = uncomment(t)
        u_nv = re.sub(r"\\begin\{(verbatim|lstlisting|minted)\}.*?\\end\{\1\}", "", u, flags=re.S)
        u_nv = re.sub(r"\\verb(.).*?\1", "", u_nv)
        depth, first_neg = 0, None
        clean = re.sub(r"\\[{}]", "", u_nv)
        for i, ch in enumerate(clean):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth < 0 and first_neg is None:
                    first_neg = line_of(clean, i)
        if depth != 0 or first_neg:
            R.add("ERROR", rel(f) + (f":{first_neg}" if first_neg else ""), f"花括号不配对（净差 {depth}）")
        stack = []
        for mm in re.finditer(r"\\(begin|end)\{([^}]+)\}", u_nv):
            kind, env = mm.groups()
            if kind == "begin":
                stack.append((env, line_of(u_nv, mm.start())))
            else:
                if not stack:
                    R.add("ERROR", f"{rel(f)}:{line_of(u_nv, mm.start())}", f"\\end{{{env}}} 没有对应的 \\begin")
                elif stack[-1][0] != env:
                    R.add("ERROR", f"{rel(f)}:{line_of(u_nv, mm.start())}", f"\\end{{{env}}} 与 \\begin{{{stack[-1][0]}}}（第 {stack[-1][1]} 行）不匹配")
                    stack.pop()
                else:
                    stack.pop()
        for env, ln in stack:
            if env != "document" or f == main:
                R.add("ERROR", f"{rel(f)}:{ln}", f"\\begin{{{env}}} 没有闭合")
        dollars = len(re.findall(r"(?<!\\)\$", re.sub(r"\$\$", "", u_nv)))
        if dollars % 2:
            R.add("ERROR", rel(f), "行内公式 $ 数量为奇数，存在未闭合的公式")

    # ---------- 字符 ----------
    if engine == "pdflatex":
        bad = Counter()
        where = {}
        for f, u in list(used_text.items()) + ([(root / bibfiles[0], bib_text_all)] if bibfiles else []):
            for i, ch in enumerate(u):
                o = ord(ch)
                if o < 128 or (0xA0 <= o <= 0x17F and unicodedata.category(ch).startswith("L")) or ch in SAFE_PUNCT or ch in "\u00a0":
                    continue
                bad[ch] += 1
                where.setdefault(ch, f"{rel(f) if f.exists() else f}:{line_of(u, i)}")
        for ch, n in bad.most_common(30):
            R.add("ERROR", where[ch], f"pdfLaTeX 不支持的 Unicode 字符 “{ch}” (U+{ord(ch):04X}) ×{n}；改用 LaTeX 命令（见 latex_conventions.md）")
    for f, u in used_text.items():
        for ch in ("\u200b", "\u200c", "\u200d", "\ufeff", "\u2028"):
            if ch in u:
                R.add("WARN", rel(f), f"含不可见字符 U+{ord(ch):04X}，建议删除")

    # ---------- 残留与模板示例 ----------
    for f, u in used_text.items():
        if f.name == "macros.tex":
            continue
        for mm in re.finditer(r"(?<!footnotesize )\bTODO\b|\bTBD\b|\bXXX\b|\?\?|Lorem ipsum|Michael Shell|bare_jrnl|bare_conf|Your Name|Firstname Lastname|Author Name", u):
            R.add("WARN", f"{rel(f)}:{line_of(u, mm.start())}", f"残留占位/模板示例文字：{mm.group(0)}")
        if "macros" in f.name:
            continue
        n_p = len(re.findall(r"\\PENDING\{", u)) + len(re.findall(r"\\todo\{", u)) + len(re.findall(r"\\figph\b", u))
        n_t = len(re.findall(r"\\tbd\b", u))
        if n_p or n_t:
            R.add("INFO", rel(f), f"{n_p} 处待补内容/占位图、{n_t} 个待补表格单元格（\\PENDING/\\todo/\\figph/\\tbd，定稿前必须消除）")

    # ---------- 匿名 ----------
    if anonymous:
        if re.search(r"\\section\*?\{Acknowledg", joined, re.I):
            R.add("WARN", ".", "双盲稿中出现致谢节")
        if re.search(r"\b(our|we) (previous|prior|earlier) (work|paper|study)\b", joined, re.I):
            R.add("WARN", ".", "双盲稿中以第一人称提及自己的前期工作，改为第三人称")
        if re.search(r"github\.com/(?!anonymous)", joined, re.I):
            R.add("WARN", ".", "双盲稿中含非匿名 GitHub 链接")

    meta = {"main": rel(main), "engine": engine, "used_tex": [rel(f) for f in used], "bib": bibfiles,
            "n_cites": len(cites), "n_bib": len(bib_keys), "n_labels": len(labels)}
    return R, meta


# ---------------- 编译 ----------------
def compile_project(root, main, engine, mode):
    flag = {"pdflatex": "-pdf", "xelatex": "-xelatex", "lualatex": "-lualatex"}[engine]
    tmp = Path(tempfile.mkdtemp(prefix="rpw_build_"))
    shutil.copytree(root, tmp / "p")
    work = tmp / "p"
    cmd = None
    used = None
    if mode in ("auto", "latexmk") and shutil.which("latexmk"):
        cmd, used = ["latexmk", flag, "-interaction=nonstopmode", "-file-line-error", "-f", main], "latexmk"
    elif mode in ("auto", "docker") and shutil.which("docker") and subprocess.run(["docker", "info"], capture_output=True).returncode == 0:
        cmd = ["docker", "run", "--rm", "-v", f"{work}:/work", "-w", "/work", "texlive/texlive:latest",
               "latexmk", flag, "-interaction=nonstopmode", "-file-line-error", "-f", main]
        used = "docker texlive/texlive"
    elif mode in ("auto", "tectonic") and shutil.which("tectonic"):
        cmd, used = ["tectonic", "--keep-logs", "--keep-intermediates", main], "tectonic（XeTeX 内核，仅供参考）"
    if not cmd:
        return None
    try:
        r = subprocess.run(cmd, cwd=work, capture_output=True, text=True, timeout=900)
        out = r.stdout + r.stderr
    except subprocess.TimeoutExpired:
        return {"tool": used, "ok": False, "errors": ["编译超时（>900s）"], "warnings": [], "pages": None, "dir": str(work)}
    log_p = work / (Path(main).stem + ".log")
    log = log_p.read_text(errors="ignore") if log_p.exists() else out
    errors, warnings = [], []
    for m in re.finditer(r"^(?:\S+:\d+: |! )(.+)$", log, re.M):
        errors.append(m.group(0)[:200])
    for m in re.finditer(r"LaTeX Warning: (Reference|Citation) [`']([^']+)' .*?undefined", log):
        errors.append(f"未定义的 {m.group(1)}：{m.group(2)}")
    for m in re.finditer(r"Missing character: There is no (.+?) in font", log):
        warnings.append(f"字体缺字：{m.group(1)}")
    for m in re.finditer(r"Overfull \\hbox \(([\d.]+)pt too wide\)[^\n]*lines? (\d+)", log):
        if float(m.group(1)) > 10:
            warnings.append(f"Overfull hbox {m.group(1)}pt（第 {m.group(2)} 行附近）")
    blg = work / (Path(main).stem + ".blg")
    if blg.exists():
        for m in re.finditer(r"^(Warning--.+|I couldn't open .+|Repeated entry.+)$", blg.read_text(errors="ignore"), re.M):
            warnings.append("BibTeX " + m.group(1))
    pm = re.search(r"Output written on .*?\((\d+) pages?", log)
    pdf = work / (Path(main).stem + ".pdf")
    return {"tool": used, "ok": pdf.exists() and not errors, "errors": list(dict.fromkeys(errors))[:50],
            "warnings": list(dict.fromkeys(warnings))[:50], "pages": int(pm.group(1)) if pm else None, "dir": str(work),
            "pdf": str(pdf) if pdf.exists() else None}


def render(R, meta, comp, compile_mode):
    lines = ["# Overleaf 工程检查报告", "",
             f"- 主文件：`{meta.get('main')}`；引擎：**{meta.get('engine')}**（Overleaf Menu → Compiler 选同名项）",
             f"- 参与编译的 tex：{len(meta.get('used_tex', []))} 个；bib：{meta.get('bib')}；引用 key {meta.get('n_cites')} 个，bib 条目 {meta.get('n_bib')} 条，label {meta.get('n_labels')} 个",
             f"- 结果：ERROR {R.count('ERROR')}，WARN {R.count('WARN')}，INFO {R.count('INFO')}", ""]
    if comp is None:
        lines.append("- 编译：未执行" + ("（本机无 latexmk/docker/tectonic）" if compile_mode != "none" else "") + "。**未经本地编译，仅通过静态检查。**")
    else:
        lines.append(f"- 编译：{comp['tool']} → {'成功' if comp['ok'] else '失败'}；页数 {comp.get('pages')}；PDF：{comp.get('pdf')}")
        for e in comp["errors"]:
            lines.append(f"  - [编译错误] {e}")
        for w in comp["warnings"]:
            lines.append(f"  - [编译警告] {w}")
    for lvl in ("ERROR", "WARN", "INFO"):
        its = [i for i in R.items if i[0] == lvl]
        if its:
            lines += ["", f"## {lvl}（{len(its)}）", ""] + [f"- `{w}` {m}" for _, w, m in its]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root")
    ap.add_argument("--engine", default="auto", choices=["auto", "pdflatex", "xelatex", "lualatex"])
    ap.add_argument("--compile", default="none", choices=["auto", "latexmk", "docker", "tectonic", "none"])
    ap.add_argument("--anonymous", action="store_true")
    ap.add_argument("--report")
    a = ap.parse_args()
    R, meta = run_checks(a.root, a.engine, a.anonymous)
    comp = None
    if a.compile != "none" and meta and R.count("ERROR") == 0:
        comp = compile_project(Path(a.root).resolve(), meta["main"], meta["engine"], a.compile)
        if comp and not comp["ok"]:
            R.add("ERROR", meta["main"], f"编译失败（{comp['tool']}），见编译错误列表")
    elif a.compile != "none" and R.count("ERROR"):
        R.add("INFO", ".", "存在静态 ERROR，未尝试编译")
    text = render(R, meta, comp, a.compile)
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(text, encoding="utf-8")
        print(f"报告：{a.report}")
    print(text if len(text) < 6000 else text[:6000] + "\n…（完整内容见报告）")
    return 0 if R.count("ERROR") == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
