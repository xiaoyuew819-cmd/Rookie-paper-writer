#!/usr/bin/env python3
"""去 AI 味扫描（scan）与润色前后一致性核对（guard）。

用法：
    deai_lint.py scan <目录或 .tex...> [--lang auto|en|zh] [--report reports/deai_report.md] [--max-m 3.0]
    deai_lint.py guard <改写前.tex> <改写后.tex>

scan：按 references/ai_phrases_{en,zh}.txt 的黑名单逐行匹配，并统计句长均匀度、段首重复、三段式排比、
      破折号密度、段尾分词短语等文体指标。通过标准：H 级命中为 0，且 M 级每千词 ≤ --max-m。
guard：比较两版的数字、\\cite key、\\ref/\\label、公式、\\PENDING、\\includegraphics，任何增删都会列出。
这是写作辅助检查，不是 AI 检测器，也不承诺通过任何检测工具。
"""
import argparse
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

REF = Path(__file__).resolve().parent.parent / "references"
MATH_ENVS = r"equation|align|gather|multline|eqnarray|displaymath|math|split|cases|tabular|tabularx|algorithmic|algorithm|lstlisting|verbatim|thebibliography"


def load_rules(lang):
    rules = []
    for line in (REF / f"ai_phrases_{lang}.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        flags = re.I | re.M if lang == "en" else re.M
        rules.append((parts[0], re.compile(parts[1], flags), parts[2]))
    return rules


def strip_comments(s):
    return re.sub(r"(?<!\\)%.*", "", s)


def prose_lines(text):
    """逐行返回 (行号, 去掉公式/命令后的正文)。跳过数学、表格、算法等环境。"""
    out, skip = [], 0
    for no, raw in enumerate(text.splitlines(), 1):
        line = strip_comments(raw)
        if re.search(r"\\begin\{(" + MATH_ENVS + r")\*?\}", line):
            skip += 1
        if skip:
            if re.search(r"\\end\{(" + MATH_ENVS + r")\*?\}", line):
                skip = max(0, skip - 1)
            continue
        if re.match(r"\s*\\(documentclass|usepackage|newcommand|renewcommand|def|input|include|bibliography|label|includegraphics|graphicspath|providecommand|setlength|centering|vspace|hspace)\b", line):
            continue
        t = re.sub(r"\$\$.*?\$\$|\$[^$]*\$|\\\(.*?\\\)|\\\[.*?\\\]", " MATH ", line)
        t = re.sub(r"~?\\(cite[a-z]*|ref|eqref|autoref|cref|Cref|label|url|href)\*?(\[[^\]]*\])*\{[^}]*\}", "", t)
        t = re.sub(r"\\(textbf|textit|emph|underline|textsc|text|mathrm|caption|section|subsection|subsubsection|paragraph|footnote|title)\*?(\[[^\]]*\])?\{", "", t)
        t = re.sub(r"\\[a-zA-Z]+\*?(\[[^\]]*\])?", " ", t)
        t = t.replace("{", "").replace("}", "").replace("~", " ").replace("\\\\", " ")
        t = re.sub(r"``|''", '"', t)
        t = re.sub(r"(?<!-)---(?!-)", "—", t)
        t = re.sub(r"[ \t]+", " ", t).strip()
        out.append((no, t))
    return out


def detect_lang(text):
    cjk = len(re.findall(r"[一-鿿]", text))
    return "zh" if cjk > 0.15 * max(1, len(re.findall(r"[A-Za-z]+", text)) + cjk) else "en"


def word_count(text, lang):
    return len(re.findall(r"[一-鿿]", text)) / 1.6 + len(re.findall(r"[A-Za-z]+", text)) if lang == "zh" else len(re.findall(r"[A-Za-z]+(?:'[a-z]+)?", text))


def sentences(text, lang):
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z])" if lang == "en" else r"(?<=[。！？；])", text)
    return [p.strip() for p in parts if len(p.strip()) > 3]


def collect(paths):
    files = []
    for p in paths:
        p = Path(p)
        if p.is_dir():
            files += sorted(x for x in p.rglob("*.tex") if "template_src" not in x.parts)
        elif p.suffix == ".tex":
            files.append(p)
    return files


def cmd_scan(a):
    files = collect(a.paths)
    if not files:
        print("没有找到 .tex 文件")
        return 1
    alltext = "\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in files)
    lang = detect_lang(alltext) if a.lang == "auto" else a.lang
    rules = load_rules(lang)
    hits, paras, total_words = [], [], 0
    for f in files:
        lines = prose_lines(f.read_text(encoding="utf-8", errors="ignore"))
        cur = []
        for no, t in lines:
            if not t:
                if cur:
                    paras.append(cur)
                cur = []
                continue
            cur.append((f, no, t))
            total_words += word_count(t, lang)
            for sev, rx, tip in rules:
                for m in rx.finditer(t):
                    hits.append((sev, f, no, m.group(0), tip))
        if cur:
            paras.append(cur)
    total_words = max(total_words, 1)
    per_k = lambda n: n * 1000 / total_words

    # 文体指标
    style = []
    para_texts = [" ".join(t for _, _, t in p) for p in paras if sum(len(t) for _, _, t in p) > 80]
    sent_lens = [word_count(s, lang) for pt in para_texts for s in sentences(pt, lang)]
    if len(sent_lens) >= 15:
        mean = statistics.mean(sent_lens)
        cv = statistics.pstdev(sent_lens) / mean if mean else 0
        msg = f"句长均值 {mean:.1f}，变异系数 {cv:.2f}"
        if cv < 0.38:
            style.append(("M", msg + "（< 0.38，句长过于均匀；穿插短句陈述结论、长句解释机理）"))
        else:
            style.append(("OK", msg))
    openers = Counter()
    for p in paras:
        first = p[0][2]
        key = " ".join(first.split()[:2]).lower() if lang == "en" else first[:3]
        if len(first) > 20:
            openers[key] += 1
    for k, n in openers.items():
        if n >= 3 and k:
            style.append(("M", f"{n} 个段落以 “{k}” 开头，变换段首或直接删掉连接词"))
    if lang == "en":
        triads = sum(len(re.findall(r"\b[\w-]+, [\w-]+,? and [\w-]+\b", pt)) for pt in para_texts)
        dashes = sum(pt.count("—") for pt in para_texts)
        tails = [(p[-1][0], p[-1][1], m.group(0)) for p in paras for m in re.finditer(r", (highlighting|demonstrating|showcasing|underscoring|emphasizing|indicating|reflecting|paving|making it|enabling|ensuring)\b[^.]*\.\s*$", p[-1][2])]
    else:
        triads = sum(len(re.findall(r"[^，。、]{1,8}、[^，。、]{1,8}(、|和|与|及)[^，。、]{1,8}", pt)) for pt in para_texts)
        dashes = sum(pt.count("——") for pt in para_texts)
        tails = [(p[-1][0], p[-1][1], m.group(0)) for p in paras for m in re.finditer(r"(为|对)[^。]{0,30}(奠定|提供|开辟|具有)[^。]{0,20}。\s*$", p[-1][2])]
    style.append(("M" if per_k(triads) > 4 else "OK", f"三项并列 {triads} 处（每千词 {per_k(triads):.1f}，建议 ≤ 4）"))
    style.append(("M" if per_k(dashes) > 3 else "OK", f"破折号 {dashes} 处（每千词 {per_k(dashes):.1f}，建议 ≤ 3）"))
    for f, no, t in tails:
        hits.append(("M", f, no, t[:60], "段尾分词短语/拔高式总结：改为带数据的独立句，或删除"))

    cnt = Counter(h[0] for h in hits)
    m_density = per_k(cnt.get("M", 0) + sum(1 for s in style if s[0] == "M"))
    passed = cnt.get("H", 0) == 0 and m_density <= a.max_m
    lines = [f"# 去 AI 味扫描报告（{lang}）", "",
             f"文件 {len(files)} 个，正文约 {total_words:.0f} {'词' if lang == 'en' else '词（按汉字/1.6 折算）'}；"
             f"H {cnt.get('H',0)}，M {cnt.get('M',0)}，L {cnt.get('L',0)}；M 级每千词 {m_density:.2f}（阈值 {a.max_m}）",
             f"结论：{'通过' if passed else '未通过'}", "", "## 文体指标", ""]
    lines += [f"- [{s}] {m}" for s, m in style]
    for sev in ("H", "M", "L"):
        hs = [h for h in hits if h[0] == sev]
        if not hs:
            continue
        lines += ["", f"## {sev} 级命中（{len(hs)}）", "", "| 位置 | 命中 | 建议 |", "|---|---|---|"]
        for _, f, no, mt, tip in hs:
            lines.append(f"| {f.name}:{no} | {mt.strip()[:50].replace('|','/')} | {tip} |")
    freq = Counter(h[3].strip().lower() for h in hits)
    if freq:
        lines += ["", "## 高频命中", ""] + [f"- {k}: {v}" for k, v in freq.most_common(15)]
    report = "\n".join(lines)
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text(report, encoding="utf-8")
        print(f"报告：{a.report}")
    print("\n".join(lines[:4 + len(style) + 3]))
    for h in [h for h in hits if h[0] == "H"][:30]:
        print(f"  [H] {h[1].name}:{h[2]}  “{h[3].strip()[:40]}” → {h[4]}")
    return 0 if passed else 1


# ---------------- guard ----------------
def invariants(text):
    t = strip_comments(text)
    envs = r"equation|align|alignat|gather|multline|eqnarray|displaymath|math|flalign"
    maths = re.findall(r"(?<!\\)\$\$.*?(?<!\\)\$\$|(?<!\\)\$(?:\\\$|[^$])+?(?<!\\)\$|\\\[.*?\\\]|\\\(.*?\\\)"
                       r"|\\begin\{(?:" + envs + r")\*?\}.*?\\end\{(?:" + envs + r")\*?\}", t, re.S)
    no_math = t
    for m in maths:
        no_math = no_math.replace(m, " ")
    cites = [k.strip() for m in re.finditer(r"\\(?:no)?cite[a-zA-Z]*\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}", t) for k in m.group(1).split(",")]
    refs = re.findall(r"\\(?:ref|eqref|autoref|cref|Cref|pageref)\{([^}]*)\}", t)
    labels = re.findall(r"\\label\{([^}]*)\}", t)
    nums = re.findall(r"(?<![\w.])[-+]?\d+(?:[.,]\d+)*(?:\s*%|\\%)?", re.sub(r"\\(cite|ref|eqref|label|includegraphics|input)[^}]*\}|\\[a-zA-Z]+", " ", no_math))
    pend = re.findall(r"\\PENDING\{([^}]*)\}", t)
    graphics = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}", t)
    return {"数字": Counter(n.replace(" ", "") for n in nums), "引用 key": Counter(cites), "\\ref": Counter(refs),
            "\\label": Counter(labels), "公式": Counter(re.sub(r"\s+", "", m) for m in maths),
            "\\PENDING": Counter(pend), "\\includegraphics": Counter(graphics)}


def cmd_guard(a):
    A = invariants(Path(a.before).read_text(encoding="utf-8"))
    B = invariants(Path(a.after).read_text(encoding="utf-8"))
    bad = 0
    for k in A:
        removed = A[k] - B[k]
        added = B[k] - A[k]
        if removed or added:
            bad += 1
            print(f"[DIFF] {k}")
            if removed:
                print("   删除/减少：", ", ".join(f"{x}×{n}" if n > 1 else str(x) for x, n in list(removed.items())[:20]))
            if added:
                print("   新增/增多：", ", ".join(f"{x}×{n}" if n > 1 else str(x) for x, n in list(added.items())[:20]))
        else:
            print(f"[OK]   {k}（{sum(A[k].values())}）")
    print("结论：" + ("不变量一致" if not bad else f"{bad} 类不变量有差异，逐条确认是否有意修改，否则还原"))
    return 0 if not bad else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("paths", nargs="+")
    s.add_argument("--lang", choices=["auto", "en", "zh"], default="auto")
    s.add_argument("--report")
    s.add_argument("--max-m", type=float, default=3.0)
    g = sub.add_parser("guard")
    g.add_argument("before")
    g.add_argument("after")
    a = ap.parse_args()
    return cmd_scan(a) if a.cmd == "scan" else cmd_guard(a)


if __name__ == "__main__":
    sys.exit(main())
