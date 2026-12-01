# 期刊/会议要点速查

**以下载到的官方模板和当年的 Call for Papers / Information for Authors 为准。** 本表只用于在模板到手前做规划，以及提醒容易漏掉的硬性要求。篇幅、字数等数字逐年变化，写作前必须到官网核对并记入 `notes/venue_rules.md`。

## IEEE Transactions / Letters（TMM、TIP、TPAMI、TCSVT、TNNLS、TIFS、TGRS、TVCG、SPL 等）

- 模板：`IEEEtran.cls`（TeX Live 自带），`\documentclass[journal]{IEEEtran}`；Computer Society 期刊（TPAMI、TVCG 等）用 `[10pt,journal,compsoc]`。
- 结构：Title → Abstract（单段，IEEE 要求不超过 250 词，无引用、无公式）→ Index Terms（按字母序）→ I. Introduction → II. Related Work → III. Method → IV. Experiments → V. Conclusion → Acknowledgment → References → Biographies（终稿）。
- 篇幅：各刊不同（常规稿多在 12–14 页双栏，超页收费），Letter 多为 4–5 页。查该刊 “Information for Authors”。
- 图题在图**下方**，表题在表**上方**（IEEEtran 会自动把表题排成小型大写）。
- 引用：数字式 `[1]`，`IEEEtran.bst`，`\cite{a,b}` 自动排成 `[1], [2]`；配合 `cite` 宏包得到 `[1]–[3]`。
- 公式：`\begin{equation}`，用 `\eqref`；IEEEtran 不建议 `\usepackage{amsmath}` 之外的整页宏包（如 `geometry`、`titlesec`）。
- 参考文献数：常规稿常见 35–60 篇，Letter 15–25 篇。
- 不要加 `\usepackage{hyperref}` 以外改动版式的包；不要改字体、页边距。

## IEEE 会议（ICIP、ICME、ICASSP、IJCNN 等）

- 模板：`\documentclass[conference]{IEEEtran}`；ICASSP/ICIP 有自己的 author kit（`spconf.sty`），以会议官网为准。
- 篇幅通常 4–6 页 + 参考文献页；摘要 100–150 词。

## CVPR / ICCV / WACV

- 模板：`cvpr-org/author-kit`（`cvpr.sty`，`ieeenat_fullname.bst`）；投稿用 `\usepackage[review]{cvpr}`，填 `\def\paperID{}`。
- 正文 8 页（不含参考文献），双盲；补充材料单独提交。
- 结构：Abstract → 1. Introduction → 2. Related Work → 3. Method → 4. Experiments → 5. Conclusion → References。
- 引用：数字式 `[1]`；用 `\cite`，自引用写第三人称。
- 首页常放 teaser 图（`\twocolumn[{...}]` 方式见模板示例）。
- 参考文献常见 40–70 篇。

## NeurIPS / ICML / ICLR

- 模板：`neurips_20XX.sty` / `icml20XX.sty` / ICLR `Master-Template` 当年目录。均为双盲。
- 篇幅：主文 8–10 页不等（逐年调整），参考文献与附录不计；NeurIPS 必须包含 Paper Checklist。
- 引用：natbib 作者-年份，正文用 `\citet{}`（作主语）与 `\citep{}`（括号）。
- 常含 Broader Impact / Limitations（按当年要求）。

## AAAI（依据 AuthorKit27 实测整理）

- 模板：`aaai20XX.sty` + `aaai20XX.bst`（不在 TeX Live 中，必须放进工程）；官网 `https://aaai.org/authorkitYY/` 跳转到 zip（非浏览器 UA 会被 403，`fetch_template.py` 已处理）。
- 导言区固定：`\documentclass[letterpaper]{article}` + `\usepackage[submission]{aaai20XX}`（终稿去掉 submission）+ url[hyphens] + graphicx + natbib（无选项）+ caption（无选项）+ `\frenchspacing` + `\pdfinfo{/TemplateVersion (...)}`。
- **单一 .tex 源文件**（不得 `\input` 章节；.bib 可单独）；pdfLaTeX；不得用 .eps/.ps 图。
- 禁用宏包：authblk, babel, balance, CJK, epsf/epsfig, euler, float, flushend, fullpage, geometry, graphics, hyperref, indentfirst, layout, lmodern, multicol, nameref, navigator, pdfcomment, pgfplots, psfig, pstricks, savetrees, setspace, stfloats, t1enc, tabu, times, titlesec, tocbibind, ulem, wrapfig。
- 禁用命令：`\nocopyright`、`\addtolength`、`\balance`、`\baselinestretch`、`\clearpage`、`\newpage`、`\pagebreak`、`\pagestyle`、`\columnsep`、`\tiny`、图表/标题附近的负 `\vspace`/`\vskip`；**禁止 trim/clip/viewport 裁图**（`prepare_figures.py convert --no-trim`）；`\setlength{\tabcolsep}` 允许。
- 正文 7 页（双栏 US letter），参考文献不计；默认不编号章节（`secnumdepth=0`），正文不要引用节号。
- **表题在表格下方**；不得改 caption、正文字号（表格也不要用 `\small`，超宽时缩短表头/行名或用 `table*`）。
- 引用：作者-年份 `(Author et al. Year)`，作者与年份间无逗号，多篇用分号；`\cite` 括号式，`\citet` 作主语；不写 `\bibliographystyle`（sty 已设置）。
- 匿名稿：作者写 “Anonymous Submission”，affiliations 留空；自引用第三人称；提交前清除 PDF 元数据；Reproducibility Checklist 按当年要求附加。
- 标题 Title Case。

## ACL / EMNLP / NAACL（ACL Rolling Review）

- 模板：`acl-org/acl-style-files`，`\usepackage[review]{acl}`。
- Long 8 页、Short 4 页；**Limitations 节必需**（不计页数）；Ethics Statement 视情况。
- 引用：natbib 作者-年份，`\citet` / `\citep`。

## ACM（MM、KDD、CHI、WWW、TOMM 等）

- 模板：`acmart.cls`（TeX Live 自带），会议 `\documentclass[sigconf,anonymous,review]{acmart}`，期刊 `[acmsmall]` 等。
- 必须有 CCS Concepts（`\begin{CCSXML}...` 与 `\ccsdesc`）与 Keywords；`ACM-Reference-Format.bst`。
- ACM MM 通常 6–8 页正文 + 参考文献，以 CFP 为准。

## Elsevier（Pattern Recognition、Neurocomputing、Information Fusion、KBS 等）

- 模板：`elsarticle.cls`（TeX Live 自带），投稿 `\documentclass[preprint,12pt]{elsarticle}`（单栏），部分期刊要求 `review` 双倍行距。
- 需要 Highlights（3–5 条，每条 ≤ 85 字符，单独文件）与 Graphical Abstract（部分期刊）。
- 引用：`elsarticle-num.bst`（数字）或 `elsarticle-harv.bst`（作者-年份），按期刊 Guide for Authors。
- 摘要通常 ≤ 250 词；关键词 1–7 个。

## Springer LNCS（ECCV、MICCAI 等会议论文集）与 Springer Nature 期刊

- LNCS：`llncs.cls`（TeX Live 自带）+ `splncs04.bst`；ECCV、MICCAI 发布自有 kit（含行号、匿名设置），优先用会议 kit。
- Springer Nature 期刊（含 Scientific Reports 等）：`sn-jnl.cls`（Springer Nature LaTeX template，Overleaf 模板库有官方版本），引用样式随期刊选择 `sn-mathphys-num`、`sn-basic` 等选项。

## Nature 及 Nature 子刊

- Nature 接受 LaTeX 投稿但**不强制版式模板**；初投可用 Springer Nature 模板或期刊提供的 LaTeX 模板，以期刊官网 “Formatting guide” 为准。
- Article 正文约 3,000 词左右（不含 Methods、参考文献、图注），摘要约 150–200 词、无引用；图通常 ≤ 6 张；正文参考文献约 ≤ 50 篇（Methods 中可另加）。具体以该刊 formatting guide 为准。
- 结构与 CS 论文不同：Abstract（summary paragraph）→ Main（无 “Introduction” 小标题或按刊要求）→ Results（带描述性小标题）→ Discussion → Methods → References → Acknowledgements → Author contributions → Competing interests → Data availability → Code availability。
- 引用：上标数字，按出现顺序编号。
- 写作上更强调科学意义与可读性，术语首次出现给解释。

## 中文期刊（计算机学报、软件学报、自动化学报、中国科学：信息科学、电子学报等）

- 多数期刊官网提供 Word 模板，少数提供 LaTeX 模板（如《中国科学》系列、《计算机学报》有 LaTeX 版）。先用 WebSearch 在期刊官网“下载中心/投稿指南”查找。
- 无官方 LaTeX 模板时用 `assets/generic_ctex.tex`（`ctexart` + XeLaTeX），参考文献用 `gbt7714` 宏包（TeX Live 自带，`\bibliographystyle{gbt7714-numerical}`）。
- 需要：中文标题、中文摘要（通常 200–300 字）、中文关键词、中图分类号（部分期刊）、英文标题/作者/摘要/关键词；基金项目、作者简介按刊要求放脚注。
- 图题、表题通常中英双语或仅中文，按刊要求；表题在上，图题在下。

## 通用兜底

注册表与上文都没有的期刊：在其官网找 “Author Guidelines / Instructions for Authors / LaTeX template”；Overleaf 模板库中带 “Official” 标签的模板也可以接受。都没有就用 `assets/generic_article.tex`，并在交付报告中说明“未找到官方 LaTeX 模板”。
