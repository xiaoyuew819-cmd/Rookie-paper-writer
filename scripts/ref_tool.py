#!/usr/bin/env python3
"""文献检索、取 BibTeX、看摘要、批量真实性校验。所有元数据来自 Crossref / arXiv / OpenAlex / DBLP / Semantic Scholar。

用法：
    ref_tool.py search "<关键词>" [--n 10] [--since 2020] [--source openalex|crossref|arxiv|dblp|s2] [--json]
    ref_tool.py show  --doi <DOI> | --arxiv <ID> | --title "<标题>"
    ref_tool.py fetch --doi <DOI> | --arxiv <ID>  --bib refs.bib [--key 自定义key]
    ref_tool.py verify refs.bib [--report reports/refs_verify.md] [--tex-dir overleaf]

环境变量 PAPER_MAILTO=<邮箱> 可进入 Crossref/OpenAlex 的 polite pool（更稳定）。
verify 退出码：0 全部 VERIFIED；1 存在 MISMATCH/NOT_FOUND/NETWORK_ERROR。
"""
import argparse
import html
import difflib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

MAILTO = os.environ.get("PAPER_MAILTO", "")
UA = f"rookie-paper-writer/1.0 (mailto:{MAILTO or 'anonymous@example.org'})"
ATOM = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
_cache = {}
STOP = {"a", "an", "the", "on", "of", "for", "in", "to", "and", "with", "via", "towards", "toward", "from", "by", "is", "are", "at"}


class NetErr(Exception):
    pass


# ---------------- HTTP ----------------
def _ssl_context():
    import ssl
    try:
        import certifi  # requests 自带的证书包
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


try:
    import requests as _rq
except ImportError:
    _rq = None
_SSL = None


def http(url, accept="application/json", retries=3, timeout=30):
    global _SSL
    k = (url, accept)
    if k in _cache:
        return _cache[k]
    last = None
    headers = {"User-Agent": UA, "Accept": accept}
    for i in range(retries):
        try:
            if _rq is not None:
                r = _rq.get(url, headers=headers, timeout=timeout)
                code, data = r.status_code, (r.content.decode("utf-8", errors="replace") if r.ok else "")
            else:
                if _SSL is None:
                    _SSL = _ssl_context()
                try:
                    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout, context=_SSL) as r:
                        code, data = 200, r.read().decode("utf-8", errors="replace")
                except urllib.error.HTTPError as e:
                    code, data = e.code, ""
            if code == 200:
                _cache[k] = data
                return data
            if code in (404, 410):
                _cache[k] = None
                return None
            last = f"HTTP {code}"
            if code in (429, 500, 502, 503, 504):
                time.sleep(2 * (i + 1) + (3 if code == 429 else 0))
                continue
            raise NetErr(f"HTTP {code}: {url}")
        except NetErr:
            raise
        except Exception as e:  # 超时、DNS、SSL 等
            last = f"{type(e).__name__}: {e}"
            if "CERTIFICATE_VERIFY_FAILED" in str(e):
                raise NetErr("SSL 证书校验失败：请 pip install requests certifi，或运行 /Applications/Python*/Install Certificates.command")
            time.sleep(1.5 * (i + 1))
    raise NetErr(f"{last} ({url})")


def jget(url):
    d = http(url)
    return json.loads(d) if d else None


def q(s):
    return urllib.parse.quote(s, safe="")


def polite(url):
    if MAILTO and ("openalex.org" in url or "crossref.org" in url):
        url += ("&" if "?" in url else "?") + "mailto=" + q(MAILTO)
    return url


# ---------------- 文本规范化 ----------------
def strip_latex(s):
    s = re.sub(r"\\[a-zA-Z]+\s*", "", s or "")
    s = re.sub(r"\\.", "", s)
    return s.replace("{", "").replace("}", "").replace("~", " ")


def norm(s):
    s = unicodedata.normalize("NFKD", strip_latex(s))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]+", " ", s).strip()  # 保留中日韩字符


def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def surname(author_field_item):
    a = strip_latex(author_field_item).strip()
    if "," in a:
        return norm(a.split(",")[0]).split(" ")[-1] if norm(a.split(",")[0]) else ""
    parts = norm(a).split()
    return parts[-1] if parts else ""


# ---------------- BibTeX 解析 ----------------
def parse_bib(text):
    entries, i, n = [], 0, len(text)
    while True:
        m = re.compile(r"@(\w+)\s*([{(])").search(text, i)
        if not m:
            break
        etype, start = m.group(1).lower(), m.end()
        op = m.group(2)
        cl = "}" if op == "{" else ")"
        depth, j = 1, start
        while j < n and depth:  # 与 BibTeX 一致：只统计入口定界符本身（值里的括号不影响条目边界）
            if text[j] == "\\":
                j += 2
                continue
            if text[j] == op:
                depth += 1
            elif text[j] == cl:
                depth -= 1
            j += 1
        body = text[start: j - 1]
        i = j
        if etype in ("comment", "string", "preamble"):
            continue
        key, _, rest = body.partition(",")
        fields, k = {}, 0
        while k < len(rest):
            fm = re.compile(r"\s*([\w\-:.]+)\s*=\s*").match(rest, k)
            if not fm:
                k += 1
                continue
            name, k = fm.group(1).lower(), fm.end()
            if k < len(rest) and rest[k] == "{":
                d, s = 1, k + 1
                k += 1
                while k < len(rest) and d:
                    d += {"{": 1, "}": -1}.get(rest[k], 0)
                    k += 1
                val = rest[s: k - 1]
            elif k < len(rest) and rest[k] == '"':
                s, d = k + 1, 0
                k += 1
                while k < len(rest) and not (rest[k] == '"' and d == 0):  # {\"u} 之类在花括号内的引号不结束字段
                    d += {"{": 1, "}": -1}.get(rest[k], 0)
                    k += 1
                val = rest[s:k]
                k += 1
            else:
                vm = re.compile(r"[^,]*").match(rest, k)
                val = vm.group(0).strip()
                k = vm.end()
            fields[name] = re.sub(r"\s+", " ", val).strip()
            cm = re.compile(r"\s*,").match(rest, k)
            if cm:
                k = cm.end()
        entries.append({"type": etype, "key": key.strip(), "fields": fields, "raw": text[m.start(): j]})
    return entries


def fmt_entry(etype, key, fields):
    order = ["author", "title", "journal", "booktitle", "year", "volume", "number", "pages", "publisher", "doi", "eprint", "archiveprefix", "primaryclass", "url"]
    names = {"archiveprefix": "archivePrefix", "primaryclass": "primaryClass"}
    keys = [k for k in order if k in fields] + [k for k in fields if k not in order]
    body = ",\n".join(f"  {names.get(k, k)} = {{{fields[k]}}}" for k in keys)
    return f"@{etype}{{{key},\n{body}\n}}\n"


def protect_title(t):
    """给全大写缩写与含大写的混合词加花括号，防止 bst 改成小写。"""
    def rep(m):
        w = m.group(0)
        return "{" + w + "}" if (sum(c.isupper() for c in w) >= 2 or re.search(r"[A-Z].*\d|\d.*[A-Z]", w)) else w
    if t.startswith("{") and t.endswith("}"):
        return t
    return re.sub(r"(?<![{\\\w])[A-Za-z][A-Za-z0-9\-]*[A-Z][A-Za-z0-9\-]*", rep, t)


def make_key(fields, existing):
    first = fields.get("author", "").split(" and ")[0]
    sn = surname(first).replace(" ", "") or "anon"
    yr = re.sub(r"\D", "", fields.get("year", ""))[:4] or "nd"
    words = [w for w in norm(fields.get("title", "")).split() if w not in STOP]
    base = f"{sn}{yr}{words[0] if words else ''}"
    key, c = base, 0
    while key in existing:
        c += 1
        key = base + "abcdefghijklmnopqrstuvwxyz"[c - 1]
    return key


# ---------------- 数据源 ----------------
def openalex_work_to_rec(w):
    doi = (w.get("doi") or "").replace("https://doi.org/", "") or None
    arx = None
    for loc in w.get("locations") or []:
        u = (loc.get("landing_page_url") or "")
        m = re.search(r"arxiv\.org/abs/([\w.\-/]+?)(v\d+)?$", u)
        if m:
            arx = m.group(1)
    src = ((w.get("primary_location") or {}).get("source") or {}).get("display_name")
    return {"title": w.get("display_name") or w.get("title"), "year": w.get("publication_year"),
            "authors": [a["author"]["display_name"] for a in w.get("authorships", []) if a.get("author")],
            "venue": src, "doi": doi, "arxiv": arx, "cited_by": w.get("cited_by_count"), "type": w.get("type"),
            "retracted": w.get("is_retracted"), "openalex": w.get("id"), "_raw": w}


def s_openalex(query, n, since):
    url = f"https://api.openalex.org/works?search={q(query)}&per-page={n}"
    if since:
        url += f"&filter=from_publication_date:{since}-01-01"
    d = jget(polite(url)) or {}
    return [openalex_work_to_rec(w) for w in d.get("results", [])]


def crossref_item_to_rec(it):
    title = (it.get("title") or [""])[0]
    years = []
    for k in ("issued", "published-online", "published-print", "created"):
        dp = (it.get(k) or {}).get("date-parts")
        if dp and dp[0] and dp[0][0]:
            years.append(int(dp[0][0]))
    return {"title": title, "year": years[0] if years else None, "years": years,
            "authors": [f"{a.get('given','')} {a.get('family','')}".strip() or a.get("name", "") for a in it.get("author", [])],
            "family": [norm(a.get("family") or a.get("name") or "") for a in it.get("author", [])],
            "venue": (it.get("container-title") or [""])[0], "doi": it.get("DOI"), "type": it.get("type"),
            "cited_by": it.get("is-referenced-by-count")}


def s_crossref(query, n, since):
    url = f"https://api.crossref.org/works?query.bibliographic={q(query)}&rows={n}"
    if since:
        url += f"&filter=from-pub-date:{since}"
    d = jget(polite(url)) or {}
    return [crossref_item_to_rec(it) for it in d.get("message", {}).get("items", [])]


def arxiv_entries(xml_text):
    out = []
    root = ET.fromstring(xml_text)
    for e in root.findall("a:entry", ATOM):
        idurl = e.findtext("a:id", default="", namespaces=ATOM)
        m = re.search(r"abs/([\w.\-/]+?)(v\d+)?$", idurl)
        if not m:
            continue
        cat = e.find("arxiv:primary_category", ATOM)
        out.append({"title": re.sub(r"\s+", " ", e.findtext("a:title", default="", namespaces=ATOM)).strip(),
                    "year": int(e.findtext("a:published", default="0000", namespaces=ATOM)[:4]),
                    "authors": [a.findtext("a:name", default="", namespaces=ATOM) for a in e.findall("a:author", ATOM)],
                    "venue": "arXiv", "arxiv": m.group(1),
                    "doi_published": e.findtext("arxiv:doi", default=None, namespaces=ATOM),
                    "journal_ref": e.findtext("arxiv:journal_ref", default=None, namespaces=ATOM),
                    "primary_class": cat.get("term") if cat is not None else None,
                    "abstract": re.sub(r"\s+", " ", e.findtext("a:summary", default="", namespaces=ATOM)).strip()})
    return out


def s_arxiv(query, n, since):
    terms = " AND ".join(f"all:{w}" for w in re.findall(r"\w+", query)[:8])
    url = f"http://export.arxiv.org/api/query?search_query={q(terms)}&max_results={n}&sortBy=relevance"
    d = http(url, accept="application/atom+xml")
    recs = arxiv_entries(d) if d else []
    return [r for r in recs if not since or r["year"] >= int(since)]


def s_dblp(query, n, since):
    d = jget(f"https://dblp.org/search/publ/api?q={q(query)}&format=json&h={n}") or {}
    out = []
    for h in (d.get("result", {}).get("hits", {}).get("hit") or []):
        info = h.get("info", {})
        au = info.get("authors", {}).get("author", [])
        au = au if isinstance(au, list) else [au]
        yr = int(info.get("year", 0) or 0)
        if since and yr < int(since):
            continue
        out.append({"title": re.sub(r"\.$", "", info.get("title", "")), "year": yr,
                    "authors": [re.sub(r"\s\d{4}$", "", a.get("text", "")) for a in au],
                    "venue": info.get("venue"), "doi": info.get("doi"), "type": info.get("type")})
    return out


def s_s2(query, n, since):
    url = f"https://api.semanticscholar.org/graph/v1/paper/search?query={q(query)}&limit={n}&fields=title,year,authors,venue,externalIds,citationCount"
    if since:
        url += f"&year={since}-"
    d = jget(url) or {}
    return [{"title": p.get("title"), "year": p.get("year"), "authors": [a["name"] for a in p.get("authors", [])],
             "venue": p.get("venue"), "doi": (p.get("externalIds") or {}).get("DOI"),
             "arxiv": (p.get("externalIds") or {}).get("ArXiv"), "cited_by": p.get("citationCount")} for p in d.get("data", [])]


SOURCES = {"openalex": s_openalex, "crossref": s_crossref, "arxiv": s_arxiv, "dblp": s_dblp, "s2": s_s2}


def print_recs(recs):
    for i, r in enumerate(recs, 1):
        au = r.get("authors") or []
        au_s = (au[0] + (" et al." if len(au) > 1 else "")) if au else "?"
        ids = " ".join(x for x in [f"DOI:{r['doi']}" if r.get("doi") else "", f"arXiv:{r['arxiv']}" if r.get("arxiv") else ""] if x)
        flag = " [RETRACTED 撤稿]" if r.get("retracted") else ""
        cb = f" cited:{r['cited_by']}" if r.get("cited_by") is not None else ""
        print(f"[{i}] {r.get('title')} ({r.get('year')}) — {au_s} — {r.get('venue') or ''}\n     {ids}{cb}{flag}")


def cmd_search(a):
    recs = SOURCES[a.source](a.query, a.n, a.since)
    if a.json:
        print(json.dumps([{k: v for k, v in r.items() if not k.startswith("_")} for r in recs], ensure_ascii=False, indent=1))
    else:
        print_recs(recs)
    return 0


def abstract_from_openalex(w):
    inv = w.get("abstract_inverted_index") or {}
    if not inv:
        return ""
    pos = sorted((p, word) for word, ps in inv.items() for p in ps)
    return " ".join(wd for _, wd in pos)


def arxiv_by_id(aid):
    d = http(f"http://export.arxiv.org/api/query?id_list={q(aid)}", accept="application/atom+xml")
    e = arxiv_entries(d) if d else []
    return e[0] if e else None


def published_version_of(title, exclude_doi=None, first_author=None):
    """找预印本对应的正式发表版本：标题几乎一致、类型为期刊/会议论文、第一作者一致。"""
    bad_types = {"preprint", "posted-content", "book-chapter", "book", "other", "dataset", "paratext", "editorial", "erratum", "review"}
    try:
        for r in s_openalex(title, 8, None):
            d = (r.get("doi") or "").lower()
            if not d or d.startswith("10.48550") or d == (exclude_doi or "").lower() or r.get("type") in bad_types:
                continue
            if sim(r["title"], title) < 0.95:
                continue
            if first_author:
                fams = [norm(a).split()[-1] for a in r.get("authors", []) if norm(a)]
                if fams and fams[0] != first_author:
                    continue
            return r
    except NetErr:
        pass
    return None


def cmd_show(a):
    if a.doi:
        w = jget(polite(f"https://api.openalex.org/works/doi:{a.doi}"))
        if not w:
            cr = jget(polite(f"https://api.crossref.org/works/{q(a.doi)}"))
            if not cr:
                print("DOI 不存在（Crossref 与 OpenAlex 均无记录）")
                return 1
            r = crossref_item_to_rec(cr["message"])
            print_recs([r])
            print("（OpenAlex 无记录，无摘要）")
            return 0
        r = openalex_work_to_rec(w)
        print_recs([r])
        print("\n摘要：", abstract_from_openalex(w) or "（无）")
        if r.get("type") == "preprint" or (r.get("doi") or "").startswith("10.48550"):
            fa = norm(r["authors"][0]).split()[-1] if r.get("authors") and norm(r["authors"][0]) else None
            pv = published_version_of(r["title"], r.get("doi"), fa)
            if pv:
                print(f"\npublished_version：已正式发表 → {pv['venue']} ({pv['year']}) DOI:{pv['doi']}，请引用正式版")
    elif a.arxiv:
        e = arxiv_by_id(a.arxiv)
        if not e:
            print("arXiv ID 不存在")
            return 1
        print_recs([e])
        print("\n摘要：", e["abstract"])
        if e.get("doi_published") or e.get("journal_ref"):
            print(f"\npublished_version：作者登记了正式版 DOI:{e.get('doi_published')} {e.get('journal_ref') or ''}，请优先引用")
        else:
            fa = norm(e["authors"][0]).split()[-1] if e.get("authors") and norm(e["authors"][0]) else None
            pv = published_version_of(e["title"], None, fa)
            if pv:
                print(f"\npublished_version：可能已发表 → {pv['venue']} ({pv['year']}) DOI:{pv['doi']}，核对后引用正式版")
    else:
        recs = s_openalex(a.title, 3, None)
        print_recs(recs)
        if recs:
            print("\n摘要[1]：", abstract_from_openalex(recs[0]["_raw"]) or "（无）")
    return 0


def clean_fields(f):
    drop = {"abstract", "file", "keywords", "keyword", "note", "copyright", "issn", "isbn", "language", "langid", "urldate", "eprinttype", "mendeley-groups", "shorttitle",
            "month"}  # Crossref 的 month 是 Mar/Sept 等文字，biber 报 legacy month field；GB/T 7714 与多数期刊样式也不用
    f = {k.lower(): unicodedata.normalize("NFC", v) for k, v in f.items() if k.lower() not in drop}  # NFC：pdfLaTeX 不支持组合附加符
    for k, v in list(f.items()):
        if k in ("url", "doi", "eprint"):
            continue
        v = html.unescape(re.sub(r"</?(i|b|em|strong|sub|sup|scp|mml:[a-z]+|jats:[a-z]+)[^>]*>", "", v))  # Crossref 标题常带 HTML
        f[k] = re.sub(r"(?<!\\)([&%#])", r"\\\1", v)  # 裸 & % # 会让 LaTeX 报错
    if "title" in f:
        f["title"] = protect_title(f["title"])
    if "pages" in f:
        f["pages"] = re.sub(r"\s*[-–—]+\s*", "--", f["pages"])
    if f.get("doi") and "url" in f and "doi.org" in f["url"]:
        f.pop("url")
    return f


def cmd_fetch(a):
    bibp = Path(a.bib)
    existing_text = bibp.read_text(encoding="utf-8") if bibp.exists() else ""
    existing = parse_bib(existing_text)
    keys = {e["key"] for e in existing}
    if a.doi:
        doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", a.doi).strip()
        for e in existing:
            if e["fields"].get("doi", "").lower() == doi.lower():
                print(f"已存在：{e['key']}")
                return 0
        bt = http(f"https://doi.org/{urllib.parse.quote(doi, safe='/')}", accept="application/x-bibtex; charset=utf-8")
        if not bt or "@" not in bt:
            print("DOI 无法解析为 BibTeX（可能不存在）")
            return 1
        ents = parse_bib(bt)
        if not ents:
            print("返回的 BibTeX 无法解析：\n" + bt[:500])
            return 1
        etype, fields = ents[0]["type"], clean_fields(ents[0]["fields"])
        fields["doi"] = doi
        if etype == "article" and not fields.get("journal") and fields.get("booktitle"):
            etype = "inproceedings"
    else:
        e = arxiv_by_id(a.arxiv)
        if not e:
            print("arXiv ID 不存在")
            return 1
        if e.get("doi_published"):
            print(f"提示：该论文已登记正式版 DOI:{e['doi_published']}，建议改用 --doi 引用正式版")
        aid = e["arxiv"]
        for x in existing:
            if aid in (x["fields"].get("eprint", ""), x["fields"].get("url", "")):
                print(f"已存在：{x['key']}")
                return 0
        etype = "misc"
        fields = {"author": " and ".join(e["authors"]), "title": protect_title(e["title"]), "year": str(e["year"]),
                  "howpublished": f"arXiv:{aid}", "eprint": aid, "archiveprefix": "arXiv", "primaryclass": e.get("primary_class") or "",
                  "doi": f"10.48550/arXiv.{aid}", "url": f"https://arxiv.org/abs/{aid}"}
        if not fields["primaryclass"]:
            fields.pop("primaryclass")
    for x in existing:
        if sim(x["fields"].get("title", ""), fields.get("title", "")) > 0.95:
            print(f"标题与已有条目 {x['key']} 几乎相同，未重复添加（若为 arXiv 版与正式版，请只保留正式版）")
            return 0
    key = a.key or make_key(fields, keys)
    entry = fmt_entry(etype, key, fields)
    with open(bibp, "a", encoding="utf-8") as fh:
        fh.write(("\n" if existing_text and not existing_text.endswith("\n\n") else "") + entry)
    print(entry)
    print(f"已写入 {bibp}，key = {key}")
    return 0


# ---------------- verify ----------------
def check_match(entry_f, rec, family_names=None):
    reasons = []
    ts = sim(entry_f.get("title", ""), rec.get("title") or "")
    if ts < 0.90:
        reasons.append(f"标题相似度 {ts:.2f}（库中为：{rec.get('title')}）")
    ey = re.sub(r"\D", "", entry_f.get("year", ""))[:4]
    yrs = [int(y) for y in (rec.get("years") or [rec.get("year")]) if y]
    if ey and yrs and min(abs(int(ey) - y) for y in yrs) > 1:
        reasons.append(f"年份 {ey} ≠ {rec['year']}")
    first = entry_f.get("author", "").split(" and ")[0]
    sn = surname(first)
    fams = family_names or [norm(a) for a in rec.get("authors", [])]
    cand = set()
    for f_ in fams[:3]:  # 只看前三位作者（允许少量顺序出入），姓必须完全相等
        if f_:
            cand.add(f_.replace(" ", ""))
            cand.add(f_.split()[-1])
            cand.add(f_.split()[0])
    cjk = bool(re.search(r"[\u4e00-\u9fff]", sn + "".join(fams[:3])))
    if sn and fams and not cjk and sn not in cand:
        reasons.append(f"第一作者姓 “{sn}” 与库中前三位作者不符（{', '.join(rec.get('authors', [])[:3])}…）")
    return ts, reasons


def verify_entry(e):
    f = e["fields"]
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", f.get("doi", "")).strip()
    arx = f.get("eprint") if f.get("archiveprefix", "").lower() == "arxiv" or "arxiv" in f.get("journal", "").lower() + f.get("url", "").lower() else None
    if not arx:
        m = re.search(r"arxiv(?:\.org/abs/|[:./\s]*(?:abs/)?)(\d{4}\.\d{4,5})", " ".join(f.get(k, "") for k in ("journal", "url", "note", "howpublished", "eprint")), re.I)
        arx = m.group(1) if m else None
    res = {"key": e["key"], "title": strip_latex(f.get("title", "")), "status": None, "via": None, "reasons": [], "info": []}
    if doi:
        if doi.lower().startswith("10.48550/arxiv."):
            arx = arx or re.split(r"arxiv\.", doi, flags=re.I)[-1]
        else:
            cr = jget(polite(f"https://api.crossref.org/works/{q(doi)}"))
            if cr:
                rec = crossref_item_to_rec(cr["message"])
                ts, reasons = check_match(f, rec, rec.get("family"))
                res.update(status="VERIFIED" if not reasons else "MISMATCH", via=f"Crossref DOI:{doi}", reasons=reasons, matched=rec["title"])
                return res
            dc = jget(f"https://api.datacite.org/dois/{q(doi)}")
            if dc and dc.get("data"):
                at = dc["data"]["attributes"]
                rec = {"title": (at.get("titles") or [{}])[0].get("title"), "year": at.get("publicationYear"),
                       "authors": [c.get("name", "") for c in at.get("creators", [])],
                       }
                fams = [norm(c.get("familyName") or c.get("name", "").split(",")[0]) for c in at.get("creators", [])]
                ts, reasons = check_match(f, rec, fams)
                res.update(status="VERIFIED" if not reasons else "MISMATCH", via=f"DataCite DOI:{doi}", reasons=reasons, matched=rec["title"])
                return res
            res["reasons"].append(f"DOI {doi} 在 Crossref/DataCite 中不存在")
    if arx:
        ax = arxiv_by_id(arx)
        if ax:
            ts, reasons = check_match(f, ax)
            res.update(status="VERIFIED" if not reasons else "MISMATCH", via=f"arXiv:{arx}", reasons=res["reasons"] + reasons, matched=ax["title"])
            if ax.get("doi_published"):
                res["info"].append(f"已有正式版 DOI:{ax['doi_published']}，建议替换为正式版")
            return res
        res["reasons"].append(f"arXiv:{arx} 不存在")
    # 无标识符或标识符失效：按标题检索
    title = strip_latex(f.get("title", ""))
    if not title:
        res.update(status="NOT_FOUND", reasons=res["reasons"] + ["无标题"])
        return res
    first = surname(f.get("author", "").split(" and ")[0])
    best, best_s, via, ok_sources, net_errs = None, 0, None, 0, []
    passed = None
    for name, fn in (("Crossref", lambda: s_crossref(f"{title} {first}", 8, None)),
                     ("OpenAlex", lambda: s_openalex(title, 8, None)),
                     ("DBLP", lambda: s_dblp(title, 8, None))):
        try:
            cands = fn()
            ok_sources += 1
        except NetErr as ex:
            net_errs.append(f"{name}: {ex}")
            continue
        for r in cands:
            s_ = sim(title, r.get("title") or "")
            if s_ > best_s:
                best, best_s, via = r, s_, name
            if s_ >= 0.93:
                _, reasons = check_match(f, r, r.get("family"))
                if not [x for x in reasons if not x.startswith("标题相似度")]:
                    passed = (r, s_, name)
                    break
        if passed:
            break
    if passed:
        r, s_, name = passed
        res.update(status="VERIFIED" if not res["reasons"] else "MISMATCH", via=f"{name} 标题检索（相似度 {s_:.2f}）", matched=r.get("title"))
        if r.get("doi") and not doi:
            res["info"].append(f"检索到 DOI:{r['doi']}，建议补入 doi 字段或用 fetch 重新获取")
        return res
    if best and best_s >= 0.93:
        _, reasons = check_match(f, best, best.get("family"))
        reasons = [x for x in reasons if not x.startswith("标题相似度")]
        res.update(status="MISMATCH", via=f"{via} 标题检索（相似度 {best_s:.2f}）", reasons=res["reasons"] + reasons, matched=best.get("title"))
        return res
    if ok_sources == 0:
        res.update(status="NETWORK_ERROR", reasons=res["reasons"] + net_errs)
        return res
    res.update(status="NOT_FOUND", reasons=res["reasons"] + [f"标题检索最佳相似度仅 {best_s:.2f}" + (f"（{best.get('title')}）" if best else "")])
    return res


# natbib / biblatex 的各类引用命令（\cite \citep \citet \Citet \parencite \textcite \autocite \nocite ...）
CITE_RE = r"\\(?:no|paren|text|auto|foot|full|smart|super)?[cC]ite[a-zA-Z]*\*?\s*(?:\[[^\]]*\]\s*){0,2}\{([^}]*)\}"


def cited_keys(tex_dir):
    keys = set()
    for p in Path(tex_dir).rglob("*.tex"):
        s = re.sub(r"(?<!\\)%.*", "", p.read_text(encoding="utf-8", errors="ignore"))
        for m in re.finditer(CITE_RE, s):
            keys.update(k.strip() for k in m.group(1).split(",") if k.strip() and k.strip() != "*")
    return keys


def cmd_verify(a):
    entries = parse_bib(Path(a.bib).read_text(encoding="utf-8"))
    results = []
    seen = {}
    for i, e in enumerate(entries, 1):
        if e["key"] in seen:
            results.append({"key": e["key"], "title": "", "status": "MISMATCH", "via": "-", "reasons": ["重复的 key"], "info": []})
            continue
        seen[e["key"]] = 1
        try:
            r = verify_entry(e)
        except NetErr as ex:
            r = {"key": e["key"], "title": strip_latex(e["fields"].get("title", "")), "status": "NETWORK_ERROR", "via": "-", "reasons": [str(ex)], "info": []}
        results.append(r)
        print(f"[{i}/{len(entries)}] {r['status']:<13} {r['key']}  {'; '.join(r['reasons'])}")
        time.sleep(0.15)
    # 重复文献（不同 key 同一标题）
    for i in range(len(entries)):
        for j in range(i + 1, len(entries)):
            if sim(entries[i]["fields"].get("title", ""), entries[j]["fields"].get("title", "")) > 0.95:
                for r in results:
                    if r["key"] == entries[j]["key"]:
                        r["info"].append(f"与 {entries[i]['key']} 疑似同一文献（arXiv 版与正式版？），只保留一条")
    unused, missing = [], []
    if a.tex_dir:
        ck = cited_keys(a.tex_dir)
        bk = {e["key"] for e in entries}
        unused = sorted(bk - ck)
        missing = sorted(ck - bk)
    stat = {}
    for r in results:
        stat[r["status"]] = stat.get(r["status"], 0) + 1
    lines = ["# 参考文献真实性校验报告", "", f"共 {len(results)} 条：" + "，".join(f"{k} {v}" for k, v in stat.items()), "",
             "| 状态 | key | 标题 | 核验来源 | 问题 / 提示 |", "|---|---|---|---|---|"]
    for r in results:
        note = "；".join(r["reasons"] + r["info"]).replace("|", "/")
        lines.append(f"| {r['status']} | {r['key']} | {r['title'][:80].replace('|','/')} | {r.get('via') or ''} | {note} |")
    if missing:
        lines += ["", "## 正文中引用但 .bib 中没有的 key", ""] + [f"- {k}" for k in missing]
    if unused:
        lines += ["", "## .bib 中有但正文未引用的 key", ""] + [f"- {k}" for k in unused]
    lines += ["", "处理规则：MISMATCH 修正字段（或用 fetch 重新获取）后重验；NOT_FOUND 删除条目及其 \\cite；NETWORK_ERROR 重试。"]
    if a.report:
        Path(a.report).parent.mkdir(parents=True, exist_ok=True)
        Path(a.report).write_text("\n".join(lines), encoding="utf-8")
        Path(a.report).with_suffix(".json").write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"报告：{a.report}")
    print("汇总：", stat, f"；未定义引用 {len(missing)}，未使用条目 {len(unused)}" if a.tex_dir else "")
    ok = all(r["status"] == "VERIFIED" for r in results) and not missing
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--n", type=int, default=10)
    s.add_argument("--since", type=int)
    s.add_argument("--source", choices=list(SOURCES), default="openalex")
    s.add_argument("--json", action="store_true")
    sh = sub.add_parser("show")
    g = sh.add_mutually_exclusive_group(required=True)
    g.add_argument("--doi")
    g.add_argument("--arxiv")
    g.add_argument("--title")
    f = sub.add_parser("fetch")
    g2 = f.add_mutually_exclusive_group(required=True)
    g2.add_argument("--doi")
    g2.add_argument("--arxiv")
    f.add_argument("--bib", required=True)
    f.add_argument("--key")
    v = sub.add_parser("verify")
    v.add_argument("bib")
    v.add_argument("--report")
    v.add_argument("--tex-dir", help="同时检查正文 \\cite 与 .bib 的对应关系")
    a = ap.parse_args()
    try:
        return {"search": cmd_search, "show": cmd_show, "fetch": cmd_fetch, "verify": cmd_verify}[a.cmd](a)
    except NetErr as e:
        print(f"网络错误：{e}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
