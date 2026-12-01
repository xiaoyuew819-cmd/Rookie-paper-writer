#!/usr/bin/env python3
"""环境自检：列出 Python 依赖、TeX 引擎、图像/文档转换工具的可用情况与安装建议。"""
import importlib
import shutil
import subprocess
import sys

PY_MODULES = [
    # (模块名, pip 包名, 是否必需, 用途)
    ("PIL", "Pillow", True, "图片读取、转换、缩略图"),
    ("pdfplumber", "pdfplumber", True, "PDF 文字与表格抽取"),
    ("pypdf", "pypdf", True, "PDF 内嵌图片抽取（pdfplumber 缺失时兜底读文字）"),
    ("requests", "requests", False, "文献 API 访问（缺失时用 urllib）"),
    ("pptx", "python-pptx", False, "PPT 解析（缺失时用内置 XML 解析）"),
    ("docx", "python-docx", False, "Word 解析（缺失时用内置 XML 解析）"),
    ("openpyxl", "openpyxl", False, "Excel 解析（缺失时用内置 XML 解析）"),
    ("matplotlib", "matplotlib", False, "由原始数据重绘矢量图"),
    ("cairosvg", "cairosvg", False, "SVG → PDF"),
]

TOOLS = [
    # (命令, 用途, macOS 安装建议)
    ("latexmk", "可选：本地试编译（默认不需要）", "brew install --cask mactex-no-gui"),
    ("kpsewhich", "查询宏包是否存在于 TeX Live", "随 MacTeX 安装"),
    ("docker", "用 texlive/texlive 镜像编译（无本地 TeX 时的最佳替代）", "安装 Docker Desktop"),
    ("tectonic", "轻量 XeTeX 编译器（仅作参考编译）", "brew install tectonic"),
    ("soffice", "旧版 .ppt/.doc/.xls、EMF/WMF 转换", "brew install --cask libreoffice"),
    ("rsvg-convert", "SVG → PDF", "brew install librsvg"),
    ("inkscape", "SVG/EPS/EMF → PDF", "brew install --cask inkscape"),
    ("gs", "EPS → PDF", "brew install ghostscript"),
]


def main():
    ok = True
    print("== Python", sys.version.split()[0])
    missing_pip = []
    for mod, pkg, required, use in PY_MODULES:
        try:
            importlib.import_module(mod)
            print(f"  [OK]   {pkg:<12} {use}")
        except Exception:
            tag = "[缺失]" if required else "[可选]"
            print(f"  {tag} {pkg:<12} {use}")
            missing_pip.append(pkg)
            if required:
                ok = False
    if missing_pip:
        print(f"  安装：python3 -m pip install {' '.join(missing_pip)}")

    print("\n== 外部工具")
    for cmd, use, hint in TOOLS:
        path = shutil.which(cmd)
        if path:
            print(f"  [OK]   {cmd:<12} {use}")
        else:
            print(f"  [无]   {cmd:<12} {use}   → {hint}")

    engines = [c for c in ("latexmk", "tectonic") if shutil.which(c)]
    docker_ok = False
    if shutil.which("docker"):
        try:
            docker_ok = subprocess.run(["docker", "info"], capture_output=True, timeout=15).returncode == 0
        except Exception:
            docker_ok = False
    print("\n== 编译能力结论")
    if "latexmk" in engines:
        print("  可本地完整编译（latexmk）。")
    elif docker_ok:
        print("  可用 Docker texlive/texlive 镜像编译（首次需下载数 GB 镜像）。")
    elif "tectonic" in engines:
        print("  仅有 tectonic：可做参考编译（XeTeX 内核，与 Overleaf pdfLaTeX 不完全一致）。")
    else:
        print("  无 TeX 引擎：正常。论文在 Overleaf 编译，本地只做静态检查。")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
