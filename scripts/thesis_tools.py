#!/usr/bin/env python3
"""学位论文（长文）辅助工具：待补清单、篇幅统计、跨章一致性、引文审核工作表。

用法：
    thesis_tools.py todo-list   <工程目录> [--out 待补清单.md]
    thesis_tools.py stats       <工程目录> [--budget notes/budget.json]
    thesis_tools.py consistency <工程目录> [--terms notes/terms.md] [--metrics IDF1,MOTA,PCK] [--out reports/consistency.md]
    thesis_tools.py cite-audit  <工程目录> [--out notes/citation_audit_worklist.md]

约定（见 references/thesis_mode.md）：
- 占位宏三件套：\\todo{说明}（正文待补）、\\tbd（表格待补单元格）、\\figph[高度]{说明}（占位图），另兼容 \\PENDING{}。
- 章节文件名含 chapter<N>（如 chapter3.tex），label 前缀 sec:ch3-、fig:ch3-，插图文件名 ch3-xxx.png。
- terms.md 中术语行格式：`标准写法 | 禁用变体1, 禁用变体2`。
只读，不修改任何工程文件。
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_project as cp  # noqa: E402

CITE_RE = r"\\(?:no|paren|text|auto|foot|full|smart|super)?[cC]ite[a-zA-Z]*\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}"
FRONT = ("abstract", "摘要", "info", "committee", "acknowledg", "致谢", "accomplish", "appendix", "附录", "macros", "draft")


def body_files(root):
    """按编译顺序返回参与编译的 tex 文件。"""
    root = Path(root).resolve()
    mains = cp.find_main(root)
    if not mains:
        sys.exit("没有找到主文件")
    order, seen = [], set()

    def walk(f):
        if f in seen:
            return
        seen.add(f)
        order.append(f)
        u = cp.uncomment(cp.read(f)[0])
        for m in re.finditer(r"\\(?:input|include|subfile)\{([^}#]+)\}", u):
            n = m.group(1).strip()
            p = root / (n if n.endswith(".tex") else n + ".tex")
            if p.exists():
                walk(p)
    walk(mains[0])
    return root, order


def chapter_no(path):
    m = re.search(r"chap(?:ter)?[_-]?(\d+)", path.stem, re.I)
    return int(m.group(1)) if m else None


def strip_tex(s):
    s = cp.uncomment(s)
    s = re.sub(r"~?\\(?:[a-zA-Z]*cite[a-zA-Z]*|ref|eqref|autoref|cref|Cref|label|url|href|includegraphics|input)\*?(\[[^\]]*\])*\{[^}]*\}", " ", s)
    s = re.sub(r"\\begin\{(equation|align|gather|multline|eqnarray)\*?\}.*?\\end\{\1\*?\}", " ", s, flags=re.S)
    s = re.sub(r"\$\s*(\d+(?:\.\d+)?)\s*(\\%)?\s*\$", lambda m: m.group(1) + ("%" if m.group(2) else ""), s)  # $96.2\%$ → 96.2%
    s = re.sub(r"\$\$.*?\$\$|\$[^$]*\$|\\\[.*?\\\]|\\\(.*?\\\)", " ", s, flags=re.S)
    return s


def count_text(s):
    t = strip_tex(s)
    t2 = re.sub(r"\\[a-zA-Z@]+\*?(\[[^\]]*\])?", " ", t)
    return len(re.findall(r"[\u4e00-\u9fff]", t2)), len(re.findall(r"[A-Za-z]{2,}", t2))


# ---------------------------------------------------------------- todo-list
TODO_PATTERNS = [
    ("文字待补", re.compile(r"\\todo\{((?:[^{}]|\{[^{}]*\})*)\}")),
    ("文字待补", re.compile(r"\\PENDING\{((?:[^{}]|\{[^{}]*\})+)\}")),
    ("表格待补", re.compile(r"\\tbd\b|\\PENDING\{\}")),
    ("占位图", re.compile(r"\\figph(?:\[[^\]]*\])?\{((?:[^{}]|\{[^{}]*\})*)\}")),
]


def cmd_todo(a):
    root, files = body_files(a.root)
    lines = []
    totals = defaultdict(int)
    for f in files:
        if f.name.startswith("draft-macros") or "macros" in f.stem:
            continue
        rel = f.relative_to(root)
        items, cells, figs = [], 0, []
        for no, raw in enumerate(cp.read(f)[0].split("\n"), 1):
            line = re.sub(r"(?<!\\)%.*", "", raw)
            for kind, rx in TODO_PATTERNS:
                for m in rx.finditer(line):
                    if kind == "表格待补":
                        cells += 1
                    elif kind == "占位图":
                        figs.append((no, m.group(1).strip()))
                    else:
                        items.append((no, re.sub(r"\s+", " ", m.group(1)).strip()))
        if not (items or cells or figs):
            continue
        totals["文字"] += len(items)
        totals["表格"] += cells
        totals["占位图"] += len(figs)
        lines += [f"## {rel}", "", f"- 表格待补单元格 {cells} 个；占位图 {len(figs)} 张" + (f"（行 {', '.join(str(n) for n, _ in figs)}）" if figs else "")]
        lines += [f"- 第 {n} 行：{t}" for n, t in items]
        lines += [f"- 第 {n} 行（占位图）：{t}" for n, t in figs]
        lines.append("")
    head = [f"# 待补清单（自动生成）", "",
            f"合计：文字待补 {totals['文字']} 处，表格待补单元格 {totals['表格']} 个，占位图 {totals['占位图']} 张。", "",
            "正文 `\\todo{}`、表格 `\\tbd`、占位图 `\\figph{}`（兼容 `\\PENDING{}`）。全部补齐后删除 draft-macros 的 `\\input` 与该文件，"
            "编译不报“未定义命令”即说明没有遗漏。", ""]
    text = "\n".join(head + lines)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"已写入 {a.out}")
    print("\n".join(head[:3]))
    return 0


# ---------------------------------------------------------------- stats
def cmd_stats(a):
    root, files = body_files(a.root)
    budget = json.loads(Path(a.budget).read_text(encoding="utf-8")) if a.budget else {}
    rows, tot = [], 0
    for f in files:
        s = cp.read(f)[0]
        zh, en = count_text(s)
        if zh + en < 30 and chapter_no(f) is None:
            continue  # 只跳过非章节的短文件（info、宏定义等）
        u = cp.uncomment(s)
        n = lambda p: len(re.findall(p, u))
        key = f.stem
        b = budget.get(key) or budget.get(str(chapter_no(f) or ""))
        flag = ""
        if b:
            lo, hi = (b, b) if isinstance(b, (int, float)) else (b[0], b[1])
            if zh < lo * 0.85:
                flag = f"偏短（预算 {lo}–{hi}）"
            elif zh > hi * 1.15:
                flag = f"偏长（预算 {lo}–{hi}）"
        rows.append((str(f.relative_to(root)), zh, en, n(r"\\section\b"), n(r"\\subsection\b"), n(r"\\begin\{figure"), n(r"\\begin\{table"),
                     n(r"\\begin\{(equation|align)"), len(re.findall(CITE_RE, u)), n(r"\\todo\{") + n(r"\\PENDING\{.+?\}"), n(r"\\tbd\b"), n(r"\\figph"), flag))
        if not any(k in f.stem.lower() for k in FRONT):
            tot += zh
    print("| 文件 | 汉字 | 英文词 | 节 | 小节 | 图 | 表 | 公式 | 引用 | todo | tbd | figph | 篇幅 |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        print("| " + " | ".join(str(x) for x in r) + " |")
    print(f"\n正文（不含摘要/致谢/附录等）汉字合计：{tot}")
    print("参考：一篇专业型硕士论文正文常见 4–6 万字（以学校要求为准）；研究章通常每章 0.9–1.5 万字，绪论与理论基础各约 0.8–1 万字，总结与展望约 0.2–0.3 万字。")
    return 0


# ---------------------------------------------------------------- consistency
def cmd_consistency(a):
    root, files = body_files(a.root)
    out = ["# 跨章一致性检查", ""]
    texts = {f: cp.read(f)[0] for f in files}

    # 1. 缩写：首次定义位置与使用先后
    defs = defaultdict(list)   # ABBR -> [(file, line, 全称)]
    uses = defaultdict(list)   # ABBR -> [(file, line)]
    def_rx = re.compile(r"([\u4e00-\u9fffA-Za-z][^（(，。；]{0,40})[（(]\s*([A-Za-z][A-Za-z \-]{3,80}?)\s*[,，]\s*([A-Z][A-Za-z0-9\-]{1,12})\s*[)）]")
    for f, s in texts.items():
        for no, line in enumerate(cp.uncomment(s).split("\n"), 1):
            for m in def_rx.finditer(line):
                defs[m.group(3)].append((f, no, m.group(2).strip()))
            for m in re.finditer(r"(?<![A-Za-z\\{])([A-Z][A-Z0-9]{1,}[a-z]?[A-Z0-9]*)(?![A-Za-z}])", re.sub(r"\\[a-zA-Z]+\{[^}]*\}|\$[^$]*\$", " ", line)):
                uses[m.group(1)].append((f, no))
    order = {f: i for i, f in enumerate(files)}
    issues = []
    for ab, ds in defs.items():
        first_def = min(ds, key=lambda d: (order[d[0]], d[1]))
        early = [u for u in uses.get(ab, []) if (order[u[0]], u[1]) < (order[first_def[0]], first_def[1])]
        main_early = [u for u in early if not any(k in u[0].stem.lower() for k in FRONT)]
        if main_early:
            u = main_early[0]
            issues.append(f"- `{ab}`：在 {u[0].relative_to(root)}:{u[1]} 先使用，首次定义在 {first_def[0].relative_to(root)}:{first_def[1]}")
        fulls = {re.sub(r"\s+", " ", d[2]).lower() for d in ds}
        if len(fulls) > 1:
            issues.append(f"- `{ab}` 的英文全称不一致：" + "；".join(sorted(fulls)))
    undefined = sorted(ab for ab, us in uses.items() if ab not in defs and len(us) >= 3 and len(ab) >= 3
                       and len(re.findall(r"\d", ab)) < 4)  # 去掉项目编号之类
    out += ["## 1. 缩写定义", ""] + (issues or ["- 未发现先用后定义或全称不一致"])
    if undefined:
        out += ["", "使用 ≥3 次但全文未按“中文（English Full Name，ABBR）”格式定义的缩写（常见缩写可忽略，方法名/数据集名应在绪论或首次出现处定义）：", "",
                "  " + ", ".join(undefined[:80])]

    # 2. 关键指标数值：同一指标在摘要、绪论、各章、总结中的取值
    metrics = [m.strip() for m in (a.metrics or "").split(",") if m.strip()]
    if not metrics:
        cand = defaultdict(int)
        for s in texts.values():
            for m in re.finditer(r"\b([A-Z][A-Za-z0-9@.\-]{1,12})\s*(?:为|达到|达|提升至|降至|=|：|:)?\s*\$?(\d+(?:\.\d+)?)\s*\$?\s*(%|\\%|dB|FPS)?", strip_tex(s)):
                cand[m.group(1)] += 1
        metrics = [k for k, v in sorted(cand.items(), key=lambda x: -x[1]) if v >= 3 and not k.isdigit()][:12]
    out += ["", "## 2. 关键指标在各章的取值（同一结果在摘要/绪论/各章/总结中必须一致）", ""]
    for met in metrics:
        vals = defaultdict(set)
        rx = re.compile(re.escape(met) + r"[^。；;\n]{0,24}?(?<![\d.])(\d+(?:\.\d+)?)(\s*(?:%|\\%))?")
        for f, s in texts.items():
            for m in rx.finditer(strip_tex(s)):
                v = m.group(1)
                if re.fullmatch(r"(19|20)\d\d", v) or ("." not in v and not m.group(2) and int(v) < 10):
                    continue  # 年份、计数类小整数不是指标值
                vals[v].add(f.stem)
        if vals:
            line = "；".join(f"{v}（{', '.join(sorted(fs))}）" for v, fs in sorted(vals.items(), key=lambda x: -float(x[0])))
            out.append(f"- **{met}**：{line}")
    out.append("")
    out.append("说明：只列出数值与出现文件，用于人工比对。同一实验结果在不同章节出现不同数值，或摘要与正文不一致，是答辩和盲审中最容易被指出的问题。")

    # 3. 术语变体
    if a.terms and Path(a.terms).exists():
        out += ["", "## 3. 术语变体", ""]
        found = False
        for line in Path(a.terms).read_text(encoding="utf-8").splitlines():
            if "|" not in line or line.strip().startswith(("|---", "| 标准", "#")):
                continue
            parts = [p.strip() for p in line.strip().strip("|").split("|")]
            if len(parts) < 2:
                continue
            std, variants = parts[0], [v.strip() for v in re.split(r"[,，、]", parts[1]) if v.strip()]
            for v in variants:
                for f, s in texts.items():
                    for no, l in enumerate(cp.uncomment(s).split("\n"), 1):
                        if v in l:
                            found = True
                            out.append(f"- {f.relative_to(root)}:{no} 使用了“{v}”，统一为“{std}”")
        if not found:
            out.append("- 未发现术语变体")

    # 4. 编号与命名规范
    out += ["", "## 4. 章节编号规范（label 前缀与插图命名）", ""]
    bad = []
    for f, s in texts.items():
        ch = chapter_no(f)
        if ch is None:
            continue
        u = cp.uncomment(s)
        for m in re.finditer(r"\\label\{(sec|fig|tab|eq|alg|chap):([^}]*)\}", u):
            if not re.match(rf"ch{ch}\b|ch{ch}-", m.group(2)):
                bad.append(f"- {f.relative_to(root)}:{cp.line_of(u, m.start())} label `{m.group(1)}:{m.group(2)}` 建议用 `{m.group(1)}:ch{ch}-…` 前缀，避免跨章重名")
        for m in re.finditer(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}", u):
            name = Path(m.group(1)).name
            mm = re.match(r"ch(\d+)-", name)
            if mm and int(mm.group(1)) != ch:
                bad.append(f"- {f.relative_to(root)}:{cp.line_of(u, m.start())} 第 {ch} 章使用了 `{name}`（命名属于第 {mm.group(1)} 章），确认是否放错或需要重命名")
    out += bad[:60] or ["- 未发现问题"]
    text = "\n".join(out)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"已写入 {a.out}")
    print(text if len(text) < 5000 else text[:5000] + "\n…（完整内容见报告）")
    return 0


# ---------------------------------------------------------------- cite-audit
def cmd_cite_audit(a):
    root, files = body_files(a.root)
    by_key = defaultdict(list)
    for f in files:
        u = cp.uncomment(cp.read(f)[0])
        sents = re.split(r"(?<=[。！？；])|(?<=[.!?])\s+(?=[A-Z])", u)
        pos = 0
        for sent in sents:
            start = u.find(sent, pos)
            pos = start + len(sent) if start >= 0 else pos
            for m in re.finditer(CITE_RE, sent):
                clean = re.sub(r"\s+", " ", sent).strip()
                for k in m.group(1).split(","):
                    k = k.strip()
                    if k and k != "*" and "#" not in k:
                        by_key[k].append((f.relative_to(root), cp.line_of(u, max(start, 0)), clean[:300]))
    lines = ["# 引文一致性审核工作表", "",
             "逐条核对：被引文献（看摘要，必要时看全文）是否真的支持这句话。用 `ref_tool.py show --doi/--arxiv` 查看摘要。",
             "结论分级：**高** = 文献中没有该内容或与之相反；**中** = 部分不符或夸大；**低** = 措辞不准；无问题不必记录。",
             "审核结果写入 reports/引文一致性审核报告.md（位置、原句、引用键、问题、依据、修改建议）。", "",
             f"共 {len(by_key)} 个引用键，{sum(len(v) for v in by_key.values())} 处引用。", ""]
    for k in sorted(by_key, key=lambda x: (-len(by_key[x]), x)):
        lines.append(f"## {k}（{len(by_key[k])} 处）")
        for f, no, s in by_key[k]:
            lines.append(f"- [ ] {f}:{no} — {s}")
        lines.append("")
    text = "\n".join(lines)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"已写入 {a.out}：{len(by_key)} 个引用键")
    else:
        print(text[:4000])
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("todo-list")
    t.add_argument("root")
    t.add_argument("--out")
    s = sub.add_parser("stats")
    s.add_argument("root")
    s.add_argument("--budget", help='JSON：{"chapter3": [9000, 12000], "4": 14000}')
    c = sub.add_parser("consistency")
    c.add_argument("root")
    c.add_argument("--terms")
    c.add_argument("--metrics", help="逗号分隔，如 IDF1,MOTA,PCK@0.05；缺省自动挑选高频指标")
    c.add_argument("--out")
    ca = sub.add_parser("cite-audit")
    ca.add_argument("root")
    ca.add_argument("--out")
    a = ap.parse_args()
    return {"todo-list": cmd_todo, "stats": cmd_stats, "consistency": cmd_consistency, "cite-audit": cmd_cite_audit}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
