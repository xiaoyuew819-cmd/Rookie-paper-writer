#!/usr/bin/env python3
"""清理、复检并打包 Overleaf 工程为 zip，打包后回读校验。

用法：
    package_overleaf.py <overleaf工程目录> --out <build>/<短标题>_overleaf.zip [--keep-bbl] [--force]

- 清理编译中间文件与系统文件（不改动源目录，只是不打进 zip）
- 调用 check_project.run_checks 做静态检查；有 ERROR 时拒绝打包（--force 可强制，但须在交付报告中说明）
- zip 根目录即工程根目录（main.tex 在 zip 顶层），路径统一正斜杠，文件名 UTF-8
- 回读 zip：文件数一致、CRC 正确、被引用的文件都在包内
"""
import argparse
import os
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # python -I 不会自动加入脚本目录
import check_project as cp  # noqa: E402

SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini", ".gitignore", ".git"}


def skip(rel, keep_bbl):
    parts = Path(rel).parts
    if any(p in SKIP_NAMES or p == "__MACOSX" or p.startswith("._") for p in parts):
        return True
    if any(p.startswith(".") and p not in (".latexmkrc",) for p in parts):
        return True
    if keep_bbl and rel.endswith(".bbl"):
        return False
    return any(rel.endswith(e) for e in cp.AUX_EXT) or rel.endswith(".pdf") and Path(rel).stem == "main" and len(parts) == 1


def tree(paths):
    out, seen = [], set()
    for p in sorted(paths, key=lambda x: (x.count("/") > 0, x)):
        parts = p.split("/")
        for d in range(len(parts) - 1):
            key = "/".join(parts[: d + 1])
            if key not in seen:
                seen.add(key)
                out.append("  " * d + parts[d] + "/")
        out.append("  " * (len(parts) - 1) + parts[-1])
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root")
    ap.add_argument("--out", required=True)
    ap.add_argument("--keep-bbl", action="store_true", help="保留 .bbl（arXiv 投稿需要）")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--anonymous", action="store_true")
    a = ap.parse_args()
    root = Path(a.root).expanduser().resolve()
    out = Path(a.out).expanduser().resolve()
    if out.is_relative_to(root):
        sys.exit("zip 不能输出到工程目录内部")

    files = []
    for p in root.rglob("*"):
        if p.is_file():
            r = p.relative_to(root).as_posix()
            if not skip(r, a.keep_bbl):
                files.append(r)
    # 在干净副本上检查（排除被跳过的文件，确保检查对象 = 打包对象）
    with tempfile.TemporaryDirectory() as td:
        clean = Path(td) / "p"
        for r in files:
            dst = clean / r
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes((root / r).read_bytes())
        R, meta = cp.run_checks(clean, "auto", a.anonymous)
    errs = [i for i in R.items if i[0] == "ERROR"]
    print(f"静态检查：ERROR {len(errs)}，WARN {R.count('WARN')}，INFO {R.count('INFO')}")
    for _, w, m in errs:
        print(f"  [ERROR] {w} {m}")
    if errs and not a.force:
        print("存在 ERROR，拒绝打包。修复后重试（或 --force 强制，并在交付报告中注明）。")
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for r in sorted(files):
            zi = zipfile.ZipInfo(r, date_time=(2020, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zi.flag_bits |= 0x800  # UTF-8 文件名
            z.writestr(zi, (root / r).read_bytes())

    # 回读校验
    with zipfile.ZipFile(out) as z:
        bad = z.testzip()
        names = set(z.namelist())
        with tempfile.TemporaryDirectory() as td:
            z.extractall(td)
            R2, meta2 = cp.run_checks(Path(td), "auto", a.anonymous)
    problems = []
    if bad:
        problems.append(f"CRC 校验失败：{bad}")
    if names != set(files):
        problems.append("zip 内文件与清单不一致")
    if "main.tex" not in names and meta2.get("main") not in names:
        problems.append("zip 顶层没有主文件")
    missing = [i for i in R2.items if i[0] == "ERROR" and ("找不到" in i[2] or "不存在" in i[2])]
    problems += [f"{w} {m}" for _, w, m in missing]
    size = out.stat().st_size / 1e6
    print(f"\n打包完成：{out}（{size:.2f} MB，{len(names)} 个文件）")
    print(f"主文件：{meta2.get('main')}；引擎：{meta2.get('engine')}（Overleaf Menu → Compiler 选此项）")
    print(tree(names))
    if size > 50:
        problems.append(f"zip {size:.1f} MB 超过 Overleaf 上传上限 50 MB")
    if problems:
        print("\n[回读校验失败]\n  " + "\n  ".join(problems))
        return 1
    print("\n回读校验通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
