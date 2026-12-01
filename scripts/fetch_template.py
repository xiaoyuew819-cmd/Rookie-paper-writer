#!/usr/bin/env python3
"""按期刊/会议名获取官方 LaTeX 模板。

用法：
    python3 -I fetch_template.py --venue "IEEE TMM" --out <build>/template_src
    python3 -I fetch_template.py --url <官方 zip/tar.gz 链接> --venue-name "XX Journal" --out <build>/template_src
    python3 -I fetch_template.py --list

退出码：0 成功；2 注册表中没有或需要人工检索官方链接（会打印官网入口）；1 下载/解压失败。
下载物是不可信数据：只解压与列出文件，不执行其中任何脚本。
"""
import argparse
import datetime as dt
import io
import json
import os
import re
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE.parent / "assets"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
MAX_TOTAL = 500 * 1024 * 1024
PUBLISHER_HINT = {"ieee": "ieee-", "acm": "acm", "elsevier": "elsevier", "springer": "springer", "lncs": "springer-lncs"}


def load_registry():
    return json.loads((ASSETS / "templates.json").read_text(encoding="utf-8"))["venues"]


def resolve(venue, reg):
    v = venue.lower().strip()
    scored = []
    for key, info in reg.items():
        best = 0
        for al in info.get("aliases", []) + [key]:
            al_l = al.lower()
            if re.search(r"[一-鿿]", al_l):
                hit = al_l in v
            else:
                hit = re.search(r"(?<![a-z0-9])" + re.escape(al_l) + r"(?![a-z0-9])", v) is not None
            if hit:
                best = max(best, len(al_l))
        if best:
            for word, prefix in PUBLISHER_HINT.items():
                if re.search(r"\b" + word + r"\b", v) and key.startswith(prefix):
                    best += 100
            if key == "ieee-conference" and re.search(r"conference|conf\b|symposium|workshop", v):
                best += 50
            scored.append((best, key))
    scored.sort(reverse=True)
    return scored


def http_get(url, timeout=90):
    try:
        import requests
        r = requests.get(url, headers={"User-Agent": UA}, timeout=timeout, stream=True)
        r.raise_for_status()
        data = b""
        for chunk in r.iter_content(1 << 20):
            data += chunk
            if len(data) > MAX_TOTAL:
                raise RuntimeError("下载文件过大")
        return data
    except ImportError:
        pass
    import ssl
    try:
        import certifi
        ctx = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        data = r.read(MAX_TOTAL + 1)
    if len(data) > MAX_TOTAL:
        raise RuntimeError("下载文件过大")
    return data


def safe_extract(data, dest):
    dest.mkdir(parents=True, exist_ok=True)
    root = dest.resolve()
    total = 0
    if data[:2] == b"PK":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for m in z.infolist():
                if m.is_dir() or "__MACOSX" in m.filename:
                    continue
                total += m.file_size
                if total > MAX_TOTAL:
                    raise RuntimeError("解压后体积过大")
                target = (dest / m.filename).resolve()
                if not str(target).startswith(str(root) + os.sep):
                    raise RuntimeError(f"非法路径：{m.filename}")
                if (m.external_attr >> 16) & 0o170000 == 0o120000:
                    continue  # 跳过符号链接
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(z.read(m))
    else:
        with tarfile.open(fileobj=io.BytesIO(data)) as t:
            for m in t.getmembers():
                if not m.isfile():
                    continue
                total += m.size
                if total > MAX_TOTAL:
                    raise RuntimeError("解压后体积过大")
                target = (dest / m.name).resolve()
                if not str(target).startswith(str(root) + os.sep):
                    raise RuntimeError(f"非法路径：{m.name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(t.extractfile(m).read())


def candidate_urls(info):
    year = dt.date.today().year
    out = []
    for u in info.get("urls", []):
        if "{year}" in u or "{yy}" in u:
            for y in (year + 1, year, year - 1, year - 2):
                out.append((u.replace("{year}", str(y)).replace("{yy}", str(y)[-2:]), y))
        else:
            out.append((u, None))
    return out


def analyse(dest, info, year):
    files = [p for p in dest.rglob("*") if p.is_file()]
    base = dest
    pat = info.get("subdir_pattern")
    if pat:
        dirs = {}
        for p in files:
            parts = p.relative_to(dest).parts[:-1]
            for i, part in enumerate(parts):
                m = re.fullmatch(pat, part)
                if m:
                    dirs[int(m.group(1))] = dest.joinpath(*parts[: i + 1])
        if dirs:
            year = max(dirs)
            base = dirs[year]
            files = [p for p in base.rglob("*") if p.is_file()]
    rel = lambda p: str(p.relative_to(dest))
    tex = [p for p in files if p.suffix == ".tex"]
    mains = []
    texts = {}
    for p in tex:
        try:
            texts[p] = re.sub(r"(?<!\\)%.*", "", p.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            continue

    def has_body(p, depth=0):  # 学位论文模板常把 \begin{document} 放在被 \input 的文件里
        if "\\begin{document}" in texts.get(p, ""):
            return True
        if depth > 6:
            return False
        for m in re.finditer(r"\\(?:input|include)\{([^}#]+)\}", texts.get(p, "")):
            n = m.group(1).strip()
            n = n if n.endswith(".tex") else n + ".tex"
            for q in (p.parent / n, base / n):
                if q in texts and has_body(q, depth + 1):
                    return True
        return False

    for p in tex:
        if "\\documentclass" in texts.get(p, "") and has_body(p):
            mains.append(p)
    hints = [h.replace("{year}", str(year or "")).replace("{year2}", str(year or "")[-2:]) for h in info.get("main_hint", [])]
    mains.sort(key=lambda p: (0 if p.name in hints else 1, len(p.parts), p.name))
    style = [p for p in files if p.suffix in (".cls", ".sty", ".bst") and not re.search(r"/(doc|docs|testflow|tools)/", rel(p))]
    copy = [] if info.get("in_texlive") else [rel(p) for p in style]
    return {
        "base_dir": str(base),
        "year": year,
        "main_candidates": [rel(p) for p in mains],
        "tex_files": [rel(p) for p in tex],
        "style_files": [rel(p) for p in style],
        "dtx_files": [rel(p) for p in files if p.suffix in (".dtx", ".ins")],
        "readme": [rel(p) for p in files if re.match(r"(readme|instructions|guide)", p.name, re.I)],
        "copy_to_project": copy,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--venue")
    ap.add_argument("--url")
    ap.add_argument("--venue-name", default="")
    ap.add_argument("--out")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    reg = load_registry()

    if args.list:
        for k, v in reg.items():
            print(f"{k:<18} {v['name']}\n{'':<18} 别名：{', '.join(v.get('aliases', [])[:12])}")
        return 0
    if not args.out or not (args.venue or args.url):
        ap.error("需要 --out，以及 --venue 或 --url")
    out = Path(args.out).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    if args.url:
        key, info = "custom", {"name": args.venue_name or args.url, "in_texlive": False, "engine": "pdflatex"}
        urls = [(args.url, None)]
    else:
        scored = resolve(args.venue, reg)
        if not scored:
            print(f"注册表中没有“{args.venue}”。请用 WebSearch 查找其官方 LaTeX 模板（期刊/出版社/会议官网或 Overleaf 官方模板），再用 --url 下载。")
            return 2
        if len(scored) > 1 and scored[0][0] == scored[1][0]:
            print(f"匹配有歧义：{[k for _, k in scored[:3]]}，取 {scored[0][1]}；如不对请改用更完整的期刊名。")
        key = scored[0][1]
        info = reg[key]
        urls = candidate_urls(info)
        print(f"匹配：{key} — {info['name']}")

    if not urls:
        if info.get("fallback_asset"):
            shutil.copyfile(ASSETS / info["fallback_asset"], out / info["fallback_asset"])
            print(f"已复制兜底骨架：{out / info['fallback_asset']}")
        if info.get("search_required"):
            page = (info.get("official_page") or "").replace("{year}", str(dt.date.today().year))
            print(f"该期刊/会议的官方模板链接需人工检索。官网入口：{page or '（无，按期刊名检索）'}")
            print(f"说明：{info.get('notes', '')}")
            print("找到官方 zip 后运行：fetch_template.py --url <链接> --venue-name '<名称>' --out <同一目录>")
            (out / "template_info.json").write_text(json.dumps({"venue_key": key, **info, "status": "SEARCH_REQUIRED"}, ensure_ascii=False, indent=2), encoding="utf-8")
            return 2
        (out / "template_info.json").write_text(json.dumps({"venue_key": key, **info, "status": "FALLBACK"}, ensure_ascii=False, indent=2), encoding="utf-8")
        return 0

    data, used, year, errs = None, None, None, []
    for u, y in urls:
        try:
            data = http_get(u)
            if data[:2] != b"PK" and data[:3] != b"\x1f\x8b\x08":
                raise RuntimeError("返回内容不是 zip/tar.gz")
            used, year = u, y
            break
        except Exception as e:
            errs.append(f"{u} → {e}")
            data = None
    if data is None:
        print("下载失败：\n  " + "\n  ".join(errs))
        if info.get("in_texlive"):
            print("该文档类为 TeX Live 自带，可在无模板包的情况下直接按 documentclass 搭建 main.tex。")
        return 1

    dest = out / (key if key != "custom" else "custom")
    if dest.exists():
        shutil.rmtree(dest)
    safe_extract(data, dest)
    res = analyse(dest, info, year)
    this_year = dt.date.today().year
    warn = []
    if year and year < this_year:
        warn.append(f"只找到 {year} 年版模板；{this_year} 年版发布后需替换（年度会议样式文件每年更新）。")
    meta = {"venue_key": key, "name": info["name"], "source_url": used, "official_page": info.get("official_page", ""),
            "documentclass": info.get("documentclass", ""), "bst": (info.get("bst") or "").replace("{year}", str(year or "")),
            "engine": info.get("engine", "pdflatex"), "in_texlive": info.get("in_texlive", False),
            "notes": info.get("notes", ""), "warnings": warn, "extracted_to": str(dest), **res,
            "fetched_at": dt.datetime.now().isoformat(timespec="seconds")}
    (out / "template_info.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"来源：{used}")
    print(f"解压到：{dest}")
    print(f"主文件候选：{res['main_candidates'][:5]}")
    print(f"样式文件：{res['style_files'][:10]}")
    print(f"需拷贝进工程：{res['copy_to_project'] or '无（TeX Live 自带）'}")
    if res["readme"]:
        print(f"说明文档：{res['readme']}")
    for w in warn:
        print(f"[WARN] {w}")
    if info.get("notes"):
        print(f"备注：{info['notes']}")
    print(f"详情：{out/'template_info.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
