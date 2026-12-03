---
name: rookie-paper-writer
description: Rookie-paper-writer（论文写作助手）：把本地工作资料文件夹（PPT、PDF、Word、Excel/CSV 实验数据、照片与图表）端到端整理成符合目标期刊/会议官方 LaTeX 模板、可直接上传 Overleaf 编译的完整论文 zip 包。流程包括多源资料解析、插图筛选与格式转换、官方模板下载、按期刊结构撰写正文、真实文献检索与 DOI/arXiv 校验、去 AI 味润色、Overleaf 兼容性检查与打包。用户说“把这个文件夹写成论文”“按 IEEE TMM / CVPR / Nature 等模板写一篇论文”“根据我的 PPT 和实验数据生成 LaTeX 论文”“生成能直接传 Overleaf 的论文压缩包”“帮我写投稿稿件”时使用；也用于长篇学位论文：“写毕业论文/学位论文/硕士论文/博士论文”“按学校模板（如西工大 nwputhesis）写论文”“根据大纲写二稿/三稿”“把已发表论文整合成学位论文”。只做格式转换（tex 转 Word）、只润色一段文字、只查一篇文献时不要用。
---

# Rookie-paper-writer（论文写作助手）

把一个装着原始资料的文件夹，变成一个上传到 Overleaf 就能编译的论文工程 zip。

**三条底线，任何一步都不能破：**

1. **数据不编造。** 正文里每个数字、每条实验结论都必须能追溯到资料文件夹里的某个来源（事实台账 `notes/fact_sheet.md` 中的 `[Sxx]` 锚点）。资料里没有的结果，写成 `\PENDING{...}` 占位并在交付报告中列出，绝不补数。
2. **文献不幻觉。** `.bib` 中每一条都必须由 `scripts/ref_tool.py verify` 判为 `VERIFIED`（Crossref / arXiv / OpenAlex / DBLP 至少一处元数据吻合）。不允许凭记忆写 BibTeX；校验不通过的条目必须删除或替换，同时删除对应 `\cite`。
3. **交付物面向 Overleaf 编译。** 本 Skill 的终点是 zip 包，**不在本地编译**，由用户上传 Overleaf 自行编译。因此静态检查必须严格：`scripts/check_project.py` 报 0 个 ERROR 才能打包；交付时写明“未经本地编译，已通过静态检查”，不声称“零报错”。

## 两种模式

- **期刊/会议模式**（默认）：按下文九步流程执行。
- **学位论文模式**：目标是硕士/博士/本科学位论文时，先读 `references/thesis_mode.md`，按九步流程执行，并叠加其中的增量规则：多稿版本管理、章节—材料映射、学校模板整仓作骨架、篇幅预算、占位三件套与待补清单（`scripts/thesis_tools.py todo-list`）、按章并行改写与验收、导师意见的整块删除、**四层核验**（文献存在性、引文一致性 `cite-audit`、事实核对、跨章一致性 `consistency`）、盲审版与 Word 版交付。

## 目录结构

```
rookie-paper-writer/
├── SKILL.md                      # 本文件：触发条件、流程、检查清单
├── README.md / LICENSE           # 仓库说明（PolyForm Noncommercial 1.0.0，非商业许可）
├── tests/selftest.py             # 自测：python3 tests/selftest.py [--network]
├── docs/images/                  # README 示例图
├── references/
│   ├── venue_profiles.md         # 各期刊/会议的章节结构、篇幅、图表与引用格式、匿名要求
│   ├── writing_style.md          # 去 AI 味写作规则 + 外部 humanizer skill 的接入方式
│   ├── ai_phrases_en.txt         # 英文 AI 高频词/句式黑名单（deai_lint.py 读取）
│   ├── ai_phrases_zh.txt         # 中文 AI 高频词/句式黑名单
│   ├── latex_conventions.md      # 图、三线表、公式、符号宏、交叉引用的写法规范
│   ├── thesis_mode.md            # 学位论文模式：多稿管理、章节映射、学校模板、四层核验、交付
│   └── citation_policy.md        # 文献检索、筛选、核验、分布的规则
├── scripts/
│   ├── doctor.py                 # 环境自检：Python 依赖、TeX 引擎、转换工具
│   ├── extract_materials.py      # 遍历资料夹，解析 PPT/PDF/Word/Excel/CSV/文本，抽出文字、表格、内嵌图片
│   ├── prepare_figures.py        # 图片清单、缩略图总览、去重、格式转换与规范命名
│   ├── fetch_template.py         # 按期刊名下载官方 LaTeX 模板（注册表见 assets/templates.json）
│   ├── ref_tool.py               # 文献检索 / 取 BibTeX / 查摘要 / 批量真实性校验
│   ├── deai_lint.py              # 去 AI 味扫描；guard 子命令核对润色前后数字、引用、公式未被改动
│   ├── check_project.py          # Overleaf 兼容性静态检查（默认不编译；--compile 可选本地编译）
│   ├── thesis_tools.py           # 学位论文：待补清单、篇幅统计、跨章一致性、引文审核工作表
│   └── package_overleaf.py       # 清理、复检、打包 zip 并回读校验
└── assets/
    ├── templates.json            # 期刊/会议/高校学位论文 → 官方模板来源注册表
    ├── thesis/draft-macros.tex   # 学位论文占位三件套 \todo / \tbd / \figph
    ├── thesis/compact-floats.tex # 收紧图表与正文、题注之间的间距（学位论文模板默认偏松时用）
    ├── generic_article.tex       # 注册表外期刊的兜底骨架（英文）
    ├── generic_ctex.tex          # 中文论文兜底骨架（ctexart + XeLaTeX）
    ├── latexmkrc.xelatex         # 让 Overleaf 用 XeLaTeX 编译的配置
    ├── paper.mplstyle            # 由原始数据重绘图表时用的 matplotlib 样式
    └── requirements.txt          # 可选 Python 依赖
```

脚本路径都相对本 skill 目录（下文记作 `$SKILL`，即 `~/.claude/skills/rookie-paper-writer`）。所有脚本只依赖 Python 标准库 + Pillow/pdfplumber/pypdf/requests；缺什么由 `doctor.py` 提示，脚本自身会降级运行而不是崩溃。

## 工作区约定

在用户资料夹旁边（不是里面）建立构建目录，原始资料只读：

```
<资料夹>_paper_build/
├── materials/          # extract_materials.py 输出：digest.md、materials.json、tables/、media/
├── figures_work/       # prepare_figures.py 输出：inventory.md、contact_sheet_*.png、figure_map.json
├── template_src/       # fetch_template.py 下载解压的官方模板（不可信下载物，只读取不执行）
├── notes/              # 事实台账、大纲、术语表、引用需求表、期刊规则摘要
├── reports/            # 文献校验、去 AI 味、工程检查报告
├── overleaf/           # 最终论文工程（打包的就是这个目录）
│   ├── main.tex
│   ├── macros.tex      # 符号与术语宏，全文统一
│   ├── sections/       # 01_introduction.tex ...
│   ├── figures/        # fig01_overview.pdf ...
│   ├── tables/         # 可选：大表单独成文件
│   ├── refs.bib
│   └── *.cls / *.bst / *.sty   # 仅当模板要求且 TeX Live 不自带时
└── <短标题>_overleaf.zip
```

## 执行流程

开始前用 `update_plan` 把下面 9 步列成任务清单，逐步推进。每一步结束时检查该步的“完成标准”，不满足不进入下一步。

### 第 0 步：确认输入与环境

1. 从用户消息中取得：资料夹路径、目标期刊/会议、语言（默认英文；中文期刊默认中文）。以下信息缺失时**一次性**问清（用 AskUserQuestion，不要分多轮）：
   - 稿件类型：Regular paper / Letter / Short / Conference full paper
   - 是否双盲匿名（CVPR、NeurIPS、ICLR、ACL 等默认匿名）
   - 作者与单位（匿名稿可跳过）
   - 有无指定标题、核心贡献表述、必须引用的文献
2. 运行环境自检：
   ```bash
   python3 $SKILL/scripts/doctor.py
   ```
   只处理缺失的 Python 依赖（解析质量相关），不阻塞流程。首次使用或怀疑脚本异常时可运行 `python3 $SKILL/tests/selftest.py` 自测。TeX 引擎不需要：用户自己在 Overleaf 编译，不要建议安装 MacTeX/tectonic。
3. 建立构建目录：`mkdir -p "<资料夹>_paper_build"/{notes,reports,overleaf/sections,overleaf/figures}`。

**完成标准**：期刊、语言、稿件类型、匿名与否已确定；构建目录已建立。

### 第 1 步：多源资料解析

```bash
python3 -I $SKILL/scripts/extract_materials.py "<资料夹>" --out "<build>/materials"
```

- 输出 `digest.md`：按来源编号 `S01, S02, …` 汇总所有文字（PPT 每页文字和备注、PDF 每页文字、Word 段落与表格、Excel/CSV 表格预览），每段带锚点，例如 `[S03 p5]`、`[S07 slide12]`、`[S09 sheet:Results]`。
- 输出 `tables/`（所有表格转 CSV）、`media/`（PPT/Word/PDF 内嵌图片，文件名带来源锚点）、`materials.json`（文件清单与元数据）。
- `.ppt/.doc/.xls` 旧格式、扫描版 PDF 会被标记为 `NEEDS_CONVERSION` / `LOW_TEXT`。对扫描版 PDF 用 `anthropic-skills:pdf-reading` skill 的光栅化/OCR 方法补读；旧格式在有 LibreOffice 时脚本自动转换，没有时请用户另存为新格式。

然后**通读 `digest.md`**（太长就按来源分段读），写出 `notes/fact_sheet.md`（事实台账），格式固定：

```markdown
## 研究问题
- <一句话>  [S02 slide3]
## 方法要点
- 模块 A：…  [S05 p2]
## 实验设置
- 数据集：X（训练 n=…，测试 n=…） [S09 sheet:Setup]
- 指标、基线、硬件、超参 …
## 主要结果（逐条，原样保留数值与单位）
- 在 X 上 PSNR 32.41 dB，基线 B 为 31.87 dB  [S09 sheet:Main!B4:C4]
## 消融 / 其他发现
## 资料中缺失、写作需要的信息（→ 交付报告“待补清单”）
- 推理速度未给出 …
```

**完成标准**：事实台账覆盖研究问题、方法、实验设置、主结果；每条带来源锚点；资料冲突（如 PPT 与 Excel 数值不一致）已列出并询问用户以哪个为准。

### 第 2 步：插图整理

```bash
python3 -I $SKILL/scripts/prepare_figures.py inventory "<资料夹>" "<build>/materials/media" --out "<build>/figures_work"
```

- 生成 `inventory.md`（每张图的尺寸、估算 DPI、格式、透明通道、重复/近似重复分组）和 `contact_sheet_*.png`（带编号的缩略图总览）。**用 Read 工具查看 contact sheet 图片**，结合事实台账挑选论文插图：方法框架图 1 张、主结果可视化、消融/定性对比等。版面预算参考 `references/venue_profiles.md`（例如 IEEE 期刊通常 8–12 张图，CVPR 正文 8 页内 5–8 张）。
- 写 `figures_work/figure_map.json`，把选中的图映射到规范名：
  ```json
  [
    {"src": "/abs/path/framework.pptx_slide4_img1.png", "name": "fig01_framework", "width": "double", "caption_draft": "…", "source": "S05 slide4"},
    {"src": "/abs/path/results.tif", "name": "fig04_qualitative", "width": "single", "format": "png"}
  ]
  ```
  `width`: `single`（单栏，约 3.5 in）或 `double`（通栏，约 7.16 in），用于 DPI 检查。
- **不要照搬原图，先裁切**：
  ```bash
  python3 -I $SKILL/scripts/prepare_figures.py suggest-crop "<build>/figures_work/figure_map.json"
  ```
  脚本检测纯色底图表的白边，给出 `crop` 建议，写到 `figure_map.suggested.json`（原映射表不动）。照片（带相机 EXIF 或颜色丰富的 JPEG）不会自动裁，会提示人工取景：用 Read 看原图，手动写 `crop`，裁掉桌面、手、标签纸、暗角、杂物等与主体无关的部分，让主体居中并取合适的宽高比（如 4:3、1:1）。组图中只用到某几个分图时，只裁出用到的部分；从论文截出的图要裁掉原图自带的图号和标题。确认后把建议文件作为映射表运行 convert。
- 执行转换：
  ```bash
  python3 -I $SKILL/scripts/prepare_figures.py convert "<build>/figures_work/figure_map.json" --out "<build>/overleaf/figures"
  ```
  **默认无损**，每张图在 `figures_work/figures_manifest.json` 记录 `fidelity` 与推荐的 `includegraphics` 写法：
  - PNG/JPEG/PDF 无需改动 → 逐字节复制原文件（`byte-identical`）。PPT/Word 中的图片本来就是原始文件；PDF 中的 JPEG 取原始字节流，不重新编码。
  - JPEG 需裁剪 → **不重新编码**，原图放入工程，用 `\includegraphics[trim=..., clip]` 裁出显示区域（**目标会议禁止 trim/clip 时（如 AAAI）加 `--no-trim`**，改为输出像素无损的 PNG）；JPEG 带 EXIF 旋转 → 只改 2 字节方向标记，旋转交给 `angle=`（`image-data-identical`）。正文必须照抄 manifest 中的 `includegraphics` 写法（选项顺序有意义）。
  - PNG/TIFF/BMP/GIF/WebP/HEIC/JPEG2000 需裁剪或 LaTeX 不支持 → 按原色彩模式（含 16 位、透明、ICC）存 PNG，并逐像素比对（`pixel-identical`）。
  - PDF 某页/某区域、PPT 某页 → 单页原样拷贝或只改裁剪框，保持矢量（`vector-lossless`）。PPT 页需要 LibreOffice；没有时请用户在 PowerPoint/WPS 中“导出为 PDF”，再按页码和 pt 坐标取图。
  - 只有在映射表显式要求时才做有损/修改操作（`format: jpg`、`flatten_alpha: true`），CMYK 位图转 PNG 等无法无损的情况标为 `modified`/`lossy` 并写入交付报告。
  - 分辨率不足（按目标栏宽 < 300 DPI）只警告，**绝不插值放大冒充高清**。
  - 不加载 `\usepackage[draft]{graphicx}`；pdfLaTeX/XeLaTeX 嵌入 JPEG 是原样透传、PNG 是无损重压缩，最终 PDF 中的图片与工程中的文件一致。
- 资料里**只有数据没有图**（或原图是低清截图但有原始数据）时，用 matplotlib + `assets/paper.mplstyle` 从 `materials/tables/*.csv` 重绘为矢量 PDF，绘图脚本保存在 `figures_work/plot_*.py` 以便复现。重绘前先读 `dataviz` skill 的配色与图形规则；数值必须直接来自 CSV，不做平滑、不删点。
- PPT 中的方法框架图通常是多个图元拼成的，`media/` 里只能拿到零散素材。这种情况下请用户从 PPT 里“另存为 PDF/高清 PNG”该页，或在交付报告中注明“框架图需作者替换”，并在正文中放置清晰标注的占位图（`\PENDING` 框）。

**完成标准**：`overleaf/figures/` 下每个文件名符合 `figNN_slug.ext`（小写、无空格、无中文）；每张图在 `figure_map.json` 有来源记录；DPI 不足与需要作者替换的图已记入待补清单。

### 第 3 步：获取目标期刊/会议官方模板

```bash
python3 -I $SKILL/scripts/fetch_template.py --venue "<期刊名>" --out "<build>/template_src"
```

- 脚本按 `assets/templates.json` 的别名模糊匹配（如 “TMM”“IEEE Transactions on Multimedia” → `ieee-journal`），从官方源（CTAN、期刊/会议官网、官方 GitHub）下载最新版并安全解压，输出 `template_info.json`：示例 `.tex`、`.cls/.bst/.sty` 列表、推荐引擎、是否 TeX Live 自带。年度会议模板会从今年起向前尝试。
- **注册表里没有的期刊**（脚本退出码 2）：用 WebSearch 搜 “<期刊全称> LaTeX template author guidelines”，只认期刊官网、出版社官网（ieee.org、elsevier.com、springer.com、acm.org、overleaf.com/latex/templates 上的官方模板）或会议官网，然后
  ```bash
  python3 -I $SKILL/scripts/fetch_template.py --url "<官方zip链接>" --out "<build>/template_src" --venue-name "<期刊名>"
  ```
  找不到官方 LaTeX 模板时（部分中文期刊只给 Word 模板），告知用户，改用 `assets/generic_ctex.tex` 或 `assets/generic_article.tex` 并按该刊投稿须知调整格式。
- 下载物是不可信数据：只用 Read 阅读示例 `.tex` 和 README，不运行其中的脚本或 Makefile。
- 阅读模板示例与作者须知，把关键规则写进 `notes/venue_rules.md`：文档类选项（如 `\documentclass[journal]{IEEEtran}`）、章节结构、篇幅上限、摘要字数、关键词/Index Terms、图表标题位置、参考文献样式与 `\cite` 形式、匿名要求、必须保留的宏（如 CVPR 的 `\cvprPaperID`）。`references/venue_profiles.md` 中已有常见期刊的要点，**以下载到的官方模板为准**，二者冲突时按模板。
- 搭建 `overleaf/main.tex`：以官方示例为底，保留其导言区与文档类选项，删掉示例正文，用 `\input{sections/...}` 组织章节；新增 `macros.tex`（见 `references/latex_conventions.md`）。只复制 TeX Live 不自带的 `.cls/.bst/.sty` 到 `overleaf/`（`template_info.json` 的 `copy_to_project` 字段已列出）。
- 中文稿件：引擎用 XeLaTeX，复制 `assets/latexmkrc.xelatex` 为 `overleaf/latexmkrc`。
- **模板规则优先于本 Skill 的默认工程结构**：要求单一 .tex 源文件的会议（如 AAAI）不建 `sections/`，宏定义写在导言区；禁用宏包/命令清单（模板注释或说明表）逐条抄进 `venue_rules.md`，第 8 步用 grep 人工复核。
- 图片放在 `figures/` 时，`\includegraphics` 写 `figures/xxx` 或在导言区设 `\graphicspath{{figures/}}`（模板允许时），否则 Overleaf 报 File not found。

**完成标准**：`overleaf/main.tex` 能被 `check_project.py` 识别为主文件，文档类和 bst 来自官方模板；`notes/venue_rules.md` 已写好。

### 第 4 步：大纲与引用需求表

写 `notes/outline.md`，按 `venue_rules.md` 的章节结构，每节列：

- 本节要论证的 3–6 个要点（每个要点对应事实台账中的条目）
- 放哪些图/表（引用 `figure_map.json` 中的名字），图表首次在正文何处被提及
- **需要文献支撑的论点**（写进 `notes/citation_needs.md`，每条一行：`[N07] 引言第2段：现有基于扩散模型的视频超分方法推理开销大 → 需要 2–3 篇代表性方法`）

同时建立 `notes/terms.md`（术语表：中英文对照、缩写首次定义位置）和 `overleaf/macros.tex`（符号宏）。整篇论文的符号只在这里定义一次。

把大纲简要汇报给用户（标题候选、贡献点、章节与图表安排），用户无异议或确认后再写正文。用户不在线或已明确说“直接写”，可继续。

**完成标准**：每个贡献点都能在事实台账中找到支撑；每张选中的图/表都有归属章节。

### 第 5 步：文献检索与真实性校验

规则详见 `references/citation_policy.md`。核心流程，对 `citation_needs.md` 中每一条：

```bash
# 1) 检索候选（默认 OpenAlex，可加 --source crossref|arxiv|dblp|s2）
python3 -I $SKILL/scripts/ref_tool.py search "video super-resolution diffusion" --n 10 --since 2020
# 2) 看摘要，确认文献确实支持该论点
python3 -I $SKILL/scripts/ref_tool.py show --doi 10.1109/CVPR52729.2023.00XXX
# 3) 取官方 BibTeX 写入 refs.bib（自动生成 key、去重）
python3 -I $SKILL/scripts/ref_tool.py fetch --doi <DOI> --bib "<build>/overleaf/refs.bib"
python3 -I $SKILL/scripts/ref_tool.py fetch --arxiv 2303.XXXXX --bib "<build>/overleaf/refs.bib"
# 4) 全部写完后批量校验
python3 -I $SKILL/scripts/ref_tool.py verify "<build>/overleaf/refs.bib" --report "<build>/reports/refs_verify.md"
```

- **禁止**手写或凭记忆生成 BibTeX 条目；每条必须来自 `fetch`（Crossref 内容协商或 arXiv API）。用户资料中自带的 `.bib` 也要过 `verify`。
- 选文标准：与论点直接相关 > 领域代表作/高被引 > 近 3 年工作；同时出现 arXiv 版与正式发表版时引用正式版（`show` 会提示）。会议论文、期刊论文、预印本比例合理，避免集中引用单一课题组。
- 用户资料中出现的论文（PPT 引用、PDF 中的参考文献）优先纳入，但同样要校验。
- 数量参考 `venue_profiles.md`（如 IEEE Trans 正文通常 35–60 篇，CVPR 30–60 篇，Letter 15–25 篇）。
- `verify` 结果：`VERIFIED` 保留；`MISMATCH`（DOI 存在但标题/作者/年份对不上）按报告修正字段后重验；`NOT_FOUND` 删除；`NETWORK_ERROR` 稍后重试，三次失败告知用户并保留在待核清单中。
- 记录每条文献支撑的论点（`notes/citation_needs.md` 里把 key 填回去），写作时按此放 `\cite`。

**完成标准**：`refs_verify.md` 中 100% `VERIFIED`；每条文献都至少对应一个论点。

### 第 6 步：撰写正文

先读 `references/writing_style.md` 和 `references/latex_conventions.md`。写作顺序：**方法 → 实验 → 相关工作 → 引言 → 结论 → 摘要 → 标题**（先写有硬材料的部分）。每节一个文件 `sections/NN_name.tex`（模板要求单文件时直接写在 `main.tex`）。

写作要求：

- **只陈述事实台账中有的结果**。写到某个数字时回查台账锚点；在 `notes/fact_sheet.md` 对应条目后标注它被用在哪一节，确保不漏不错。缺失信息用 `\PENDING{描述}`（宏定义见 `latex_conventions.md`，渲染为红色方框，编译不报错）。
- 引言结构：问题与重要性（具体场景，不空谈）→ 现有方法及其具体局限（带引用）→ 本文思路 → 贡献列表（2–4 条，每条可验证）→ 结构安排（期刊需要、会议可省）。
- 方法：先给问题定义与符号，再按数据流讲模块；每个公式紧跟变量解释；配框架图。
- 实验：数据集与指标 → 实现细节 → 与 SOTA 比较（主表）→ 消融 → 定性结果 → 复杂度/效率 → 局限性。结论必须由表中数字支撑，描述差距用具体数值（“PSNR 提高 0.54 dB”），不说“显著提升”除非做过显著性检验。
- 表格：三线表（`booktabs`），最佳值加粗、次佳下划线（若期刊惯例如此），单位写在表头，数值小数位统一。
- 图表 `\label` 一律放在 `\caption` 之后；每个图表在正文中先被引用再出现；标题位置按期刊（IEEE：图题在下、表题在上）。
- 引用分布：引言与相关工作集中，方法与实验中对比方法、数据集、指标、所用工具首次出现时必须引用；一句话后堆 5 篇以上要拆开说明各自贡献。
- 术语与符号：首次出现给全称与缩写，之后只用缩写；同一概念全篇一个说法；符号统一走 `macros.tex`。
- 匿名稿：不写作者信息、致谢、基金号；自引用第三人称；不放带机构标识的图片。

**完成标准**：所有章节文件写完；`grep -n PENDING` 的结果全部进入待补清单。

### 第 7 步：去 AI 味

1. 扫描：
   ```bash
   python3 -I $SKILL/scripts/deai_lint.py scan "<build>/overleaf" --lang en --report "<build>/reports/deai_report.md"
   ```
   报告按 文件:行 列出黑名单词、套话、连接词滥用、过度三段式排比、破折号密度、句长过于均匀、段首重复等问题，并给出每千词密度。
2. 改写：先按 `references/writing_style.md` 的规则逐节修改。若本机装有开源去 AI 味 skill，按语言调用，并在调用时附上约束（保留所有 LaTeX 命令、数字、`\cite`、`\ref`、公式原样不动；不新增事实；学术语体）：
   - 英文：[`blader/humanizer`](https://github.com/blader/humanizer)，学术稿优先 [`matsuikentaro1/humanizer_academic`](https://github.com/matsuikentaro1/humanizer_academic)
   - 中文：[`op7418/Humanizer-zh`](https://github.com/op7418/Humanizer-zh)
   - 安装方法与取舍说明见 `references/writing_style.md`。没装就只按 `writing_style.md` 执行，不要求用户安装。
3. 改写前先备份（`cp sections/03_method.tex reports/bak_03_method.tex`），改完用 guard 核对：
   ```bash
   python3 -I $SKILL/scripts/deai_lint.py guard reports/bak_03_method.tex sections/03_method.tex
   ```
   guard 报告数字、`\cite` key、`\ref/\label`、行内与行间公式、`\PENDING` 是否有增删改。有差异必须逐条确认是有意修改，否则还原。
4. 复扫，直到高严重度命中为 0，且每千词中低严重度命中低于报告给出的阈值。

**完成标准**：`deai_report.md` 复扫通过；guard 无未解释的差异。

### 第 8 步：Overleaf 适配检查（静态）

```bash
python3 -I $SKILL/scripts/check_project.py "<build>/overleaf" --engine auto --report "<build>/reports/check_report.md"
```

静态检查项：主文件唯一且在根目录；UTF-8 无 BOM；`\input/\include/\includegraphics/\bibliography` 路径存在且**大小写完全一致**（macOS 不区分大小写，Overleaf 区分）；无绝对路径和 `..`；文件名无空格/中文/特殊字符；`\label` 重复、`\ref` 悬空、`\label` 在 `\caption` 之前；未被正文引用的图表；`\cite` key 缺失、bib key 重复；`\begin/\end` 与花括号配对；pdfLaTeX 下不可用的 Unicode 字符（如 `≤ × µ` 直接写在正文）；中文内容与引擎/`latexmkrc` 是否匹配；宏包在 TeX Live 中是否存在（有 `kpsewhich` 时实查）；残留 `TODO`、`??`、`\PENDING`（后者降级为提示）。双栏版式下还会估算每张单栏 `table` 的宽度（栏宽约 238pt），超宽给出 WARN：期刊禁止改字号时（如 AAAI），只能缩短行名/表头、减小 `\tabcolsep`（说明移到表注），或改用 `table*`；表格单元格的占位用 `\PENDING{}`（空参数只渲染一个小的红色 ? 框）。

默认不编译（用户在 Overleaf 编译）。只有用户明确要求本地试编译时才加 `--compile auto`（依次尝试 latexmk → Docker texlive → tectonic，并解析日志）。

因为没有编译器兜底，静态检查之外再人工过一遍最常见的 Overleaf 报错来源：模板要求的宏（如 `\paperID`、`\IEEEpeerreviewmaketitle`）是否保留；自定义命令是否都在 `macros.tex` 中定义；`\cite` 的形式与 bst 匹配（natbib 体系用 `\citep/\citet`，数字体系用 `\cite`）；特殊字符（`% & _ # $`）在正文中已转义。

修复所有 ERROR 后重跑，直到 0 ERROR。WARN 中的未引用图表、`[H]`、竖线表格也要处理；无法处理的写进交付报告。

**完成标准**：0 ERROR。

### 第 9 步：打包交付

```bash
python3 -I $SKILL/scripts/package_overleaf.py "<build>/overleaf" --out "<build>/<短标题>_overleaf.zip"
```

脚本会：清理 `.aux/.log/.synctex.gz/.DS_Store/__MACOSX` 等；再跑一遍 `check_project` 静态检查（有 ERROR 拒绝打包）；以项目根为 zip 根目录、正斜杠路径、UTF-8 文件名写入；回读 zip 核对文件清单与引用完整性；打印目录树。

最后向用户交付（简明，不罗列过程）：

1. zip 路径；Overleaf 用法：New Project → Upload Project → 选 zip；Menu 中 Compiler 选 `pdfLaTeX` 或 `XeLaTeX`（按 `check_report.md` 的结论），Main document 选 `main.tex`。
2. 编译说明：“未经本地编译，已通过静态检查”；如 Overleaf 报错，请用户把报错的前几行发回，按日志定位修复后重新打包。
3. **待补清单**：所有 `\PENDING`、需作者替换的图、资料冲突、未能核验的信息。
4. 文献：总数、全部 VERIFIED、按类型分布。
5. 需要作者亲自确认的内容：贡献表述、与 SOTA 对比是否公平、作者与单位信息、伦理/数据使用声明。

## 质量检查清单（打包前逐项打勾，写入 `reports/final_checklist.md`）

**内容真实性**
- [ ] 正文每个实验数字都能在 `fact_sheet.md` 中找到 `[Sxx]` 来源，数值、单位、小数位一致
- [ ] 没有资料不支持的结论（如“实时”“SOTA”“首次”），“首次/首个”类说法已删除或经文献检索确认
- [ ] 所有缺失信息以 `\PENDING{}` 标出并列入待补清单

**结构与论证**
- [ ] 章节结构符合 `venue_rules.md`；摘要字数、关键词数量、篇幅在限制内
- [ ] 贡献列表的每一条都在方法或实验中有对应证据
- [ ] 每张图、每个表在正文中被引用且先引用后出现；图表标题能独立读懂

**图表与公式**
- [ ] `figures_manifest.json` 中无 `lossy`（或已在交付报告说明原因）；正文的 `\includegraphics` 与 manifest 写法一致
- [ ] 图片按目标栏宽 ≥ 300 DPI，或为矢量；文件名规范；无截图水印、无 PPT 残留边框
- [ ] 原图已裁切（`suggest-crop` 去白边，照片人工取景），没有照搬素材文件夹里的原始照片
- [ ] 图表紧凑：图宽按内容定（不一律 `\textwidth`），图表与正文之间无大段空白；学位论文模板间距偏松时已加 `compact-floats.tex`
- [ ] 三线表（`\toprule/\midrule/\bottomrule`），无竖线；单位在表头；最佳结果标注方式一致
- [ ] 图题/表题位置符合期刊；`\label` 在 `\caption` 之后
- [ ] 公式编号连续；所有变量首次出现即定义；符号经 `macros.tex` 统一

**参考文献**
- [ ] `refs_verify.md` 100% VERIFIED，无手写条目
- [ ] 无未引用的条目（或期刊允许）；无重复文献（arXiv 与正式版并存）
- [ ] 引用格式与期刊一致（数字/作者-年份）；`\cite` 与论点匹配，单处不堆砌

**文风**
- [ ] `deai_report.md` 复扫通过；guard 核对无意外改动
- [ ] 术语、缩写全文一致；时态规范（方法用一般现在时，实验过程可用过去时）
- [ ] 中文稿：全角标点、中英文之间空格规则统一、数字与单位间空格一致

**Overleaf 工程**
- [ ] `check_project.py` 0 ERROR（未本地编译，交付说明中已注明）
- [ ] 主文件为根目录 `main.tex`；引擎设置（及 `latexmkrc`）正确
- [ ] 只包含必要文件；单文件 < 50 MB，总文件数 < 2000
- [ ] 匿名稿已检查 PDF 元数据、图片、致谢、自引用

## 异常处理

- **资料严重不足**（没有实验结果、方法描述只有标题）：完成第 1 步后停下，列出缺失项问用户，不要用通用内容凑篇幅。
- **期刊不收 LaTeX 或只给 Word 模板**：告知用户，询问是否改用通用 LaTeX 版式先成稿，或转用 `latex-to-ieee-word`/`anthropic-skills:docx` 输出 Word。
- **资料来自 PDF 文本层的公式**：双栏 PDF 抽取会打乱公式，按上下文重建后必须在交付报告中请作者逐式核对。
- **同一工作已投/在审期刊**：交付时提醒目标会议的一稿多投政策。
- **网络受限**（模板或文献 API 无法访问）：模板改用 TeX Live 自带文档类（IEEEtran、elsarticle、acmart、llncs 均自带）；文献校验无法完成时**不交付**未核验文献，在报告中列出“待联网核验”。
- **用户要求跳过某步**：可以跳过撰写细节，但第 5 步核验、第 8 步检查不可跳过；如用户坚持，在交付报告中显著标注风险。
