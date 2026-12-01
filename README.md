# Rookie-paper-writer（论文写作助手）

一个 [Claude Code](https://claude.com/claude-code) Agent Skill：把本地的工作资料文件夹（PPT、PDF、Word、Excel/CSV 实验数据、照片与图表），整理成符合目标期刊/会议**官方 LaTeX 模板**、可以直接上传 Overleaf 编译的论文工程 zip 包。

An Agent Skill for Claude Code that turns a folder of raw research materials (slides, PDFs, Word reports, spreadsheets, photos) into a complete LaTeX manuscript in the target venue's official template, packaged as an Overleaf-ready zip.

## 示例

下图是用本 Skill 把一个真实的研究资料文件夹转成 **AAAI-27 匿名投稿稿件**后，在 Overleaf 编译出的页面。论文尚未发表，标题、方法名、正文、实验数字和实验照片均已打码，只展示版式。

| 首页（AAAI-27 模板、匿名署名） | 流程图（由方法描述重绘的矢量图）+ 三线表 |
|---|---|
| ![首页](docs/images/example_first_page.png) | ![图表](docs/images/example_figures_tables.png) |

![实验结果表（通栏三线表、作者-年份引用体系）](docs/images/example_results_tables.png)

## 它做什么

| 步骤 | 内容 | 对应脚本 |
|---|---|---|
| 0 | 确认期刊、语言、稿件类型、是否匿名；环境自检 | `doctor.py` |
| 1 | 解析 PPT/PDF/Word/Excel/CSV，文字带来源锚点（`[S03 p5]`），抽出表格、原生图表数据、内嵌图片 | `extract_materials.py` |
| 2 | 图片清单与缩略图总览、去重；**默认无损**的格式转换与规范命名 | `prepare_figures.py` |
| 3 | 按期刊名下载官方 LaTeX 模板（IEEE、CVPR、NeurIPS、ICML、ICLR、ACL、ACM、Elsevier、Springer、AAAI…） | `fetch_template.py` |
| 4 | 事实台账、大纲、引用需求表 | —（Claude 执行） |
| 5 | 文献检索 → 看摘要 → 从 Crossref/arXiv 取 BibTeX → **批量真实性核验** | `ref_tool.py` |
| 6 | 按期刊结构撰写正文，图表编号与交叉引用一致 | —（Claude 执行） |
| 7 | 去 AI 味扫描 + 润色前后“数字/引用/公式不变”核对 | `deai_lint.py` |
| 8 | Overleaf 兼容性静态检查（路径大小写、悬空引用、宏包、字符、表格宽度…） | `check_project.py` |
| 9 | 清理、复检、打包 zip 并回读校验 | `package_overleaf.py` |
| + | 学位论文：待补清单、篇幅统计、跨章一致性、引文审核工作表 | `thesis_tools.py` |

## 学位论文模式

除了期刊/会议论文，也能写**长篇学位论文**（本科/硕士/博士）。这一模式的做法是从一篇真实的硕士学位论文（约 5.4 万字、6 章）从初稿写到三稿的完整过程中总结出来的：

- **多稿管理**：每一稿新开目录、旧稿只读、改动前留快照；大纲的 md 和 tex 两版同步，并记录每轮调整了什么。
- **章节—材料映射**：已发表论文改写为研究章，结题报告和 PPT 改写为系统章。方法细节补全、缺什么标什么，不把方案写成已完成。
- **学校模板**：以学校模板整个仓库为骨架。已收录西北工业大学（nwputhesis）、清华（thuthesis）、上交（SJTUThesis）、中科大（ustcthesis）、北理工（BIThesis）、南大（NJUThesis）；其他学校会自动检索。
- **占位三件套与待补清单**：`\todo{}`、`\tbd`、`\figph{}`，用 `thesis_tools.py todo-list` 自动列出每处待补的文件和行号。
- **四层核验**：文献是否真实存在、引用句是否与文献内容一致（`cite-audit`）、对照原始材料的事实核对、跨章一致性（`consistency`：缩写是否先定义后使用、同一指标在各章的数值是否一致、术语变体、图号是否放错章）。
- **长文协作**：按章并行改写并逐章验收；导师要求删除某块内容时，按功能在全文清理残留。
- **交付**：Overleaf 包（XeLaTeX，字体随包，UTF-8 文件名），可选盲审版和 Word 版。

详见 [`references/thesis_mode.md`](references/thesis_mode.md)。

## 三条底线

1. **数据不编造**：正文中每个数字都必须能追溯到资料里的来源锚点；资料里没有的结果写成红色 `\PENDING{}` 占位，交付时列入待补清单。
2. **文献不幻觉**：不允许凭记忆写 BibTeX。每一条都由 `ref_tool.py verify` 在 Crossref / arXiv / OpenAlex / DBLP 上核对标题、第一作者、年份，全部 `VERIFIED` 才能交付。
3. **面向 Overleaf**：Skill 的终点是 zip 包，由你在 Overleaf 上编译；交付前必须通过严格的静态检查（0 ERROR），并如实注明“未经本地编译”。

## 一些细节

- **图片无损**：PPT/Word 中的图片按原始文件逐字节复制；PDF 中的 JPEG 直接取原始数据流，不重新编码；JPEG 需要裁剪或旋转时不重新压缩，改用 `trim/clip` 和 `angle=`，或只改写 EXIF 的 2 个字节；其他格式按原色彩模式（含 16 位、透明通道）转 PNG，并逐像素比对。每张图的保真度都记录在 `figures_manifest.json` 中。
- **模板规则优先**：例如 AAAI 要求单文件源码、禁止 `trim/clip`、表题放在表格下方、禁用 hyperref 等，这些都以下载到的官方模板为准。
- **去 AI 味**：内置中英文高频词/句式黑名单和文体指标（句长变化、段首重复、三段式排比、破折号密度）。如果装了开源 humanizer skill 会自动接入：[blader/humanizer](https://github.com/blader/humanizer)、[matsuikentaro1/humanizer_academic](https://github.com/matsuikentaro1/humanizer_academic)、[op7418/Humanizer-zh](https://github.com/op7418/Humanizer-zh)。

## 安装

```bash
git clone https://github.com/xiaoyuew819-cmd/Rookie-paper-writer.git ~/.claude/skills/rookie-paper-writer
```

```bash
python3 -m pip install -r ~/.claude/skills/rookie-paper-writer/assets/requirements.txt
```

```bash
python3 ~/.claude/skills/rookie-paper-writer/tests/selftest.py
```

目录名必须是小写的 `rookie-paper-writer`（Claude Code 的 skill 名称规则）。必需依赖只有 Pillow、pdfplumber、pypdf、requests；python-pptx、python-docx、openpyxl 是可选的，缺了会用内置的 XML 解析器代替。本地**不需要**安装 TeX。

## 使用

在 Claude Code 里直接说，例如：

> 把 `~/Desktop/my_research` 这个文件夹写成一篇 AAAI 论文，生成能直接传 Overleaf 的压缩包

> 根据我的 PPT 和实验数据，按 IEEE TMM 模板写一篇英文论文

> 按西工大模板，把我发表的几篇论文和结题报告整合成硕士学位论文，先给我大纲

构建目录建在资料夹旁边（`<资料夹>_paper_build/`），原始资料只读。交付内容包括 zip 包、事实台账、文献核验报告、去 AI 味报告、工程检查报告和最终检查清单。

## 目录结构

```
rookie-paper-writer/
├── SKILL.md              # Skill 主文件：触发条件、9 步流程、检查清单
├── references/           # 期刊要点、学位论文模式、写作风格、LaTeX 规范、文献规则、AI 词表
├── scripts/              # 9 个 Python 脚本（见上表，另有 thesis_tools.py 用于学位论文）
├── assets/               # 模板注册表（期刊/会议/高校）、兜底骨架、占位宏、latexmkrc、绘图样式
├── tests/selftest.py     # 自测（离线 18 项 + 联网 2 项）
└── docs/images/          # README 示例图
```

## 限制与注意

- 不在本地编译：页数、版面溢出等需要在 Overleaf 编译后确认。检查器会估算单栏表格的宽度，但这只是近似。
- 从 PDF 文本层重建的公式可能有误，Skill 会在交付报告中提醒你逐式核对。
- 生成的是初稿。贡献表述、与 SOTA 对比是否公平、伦理声明、一稿多投政策等，都需要作者本人负责确认。
- 文献 API（Crossref、arXiv、OpenAlex、DBLP、Semantic Scholar）有访问频率限制；设置环境变量 `PAPER_MAILTO=<你的邮箱>` 可以进入 Crossref/OpenAlex 的 polite pool，访问更稳定。

## 许可证 / License

本项目采用 [PolyForm Noncommercial License 1.0.0](LICENSE)（非商业许可）。

- **可以免费使用**：个人学习、写自己的论文、学术研究，以及高校、科研机构、公益组织等非商业用途。使用、修改和转载都可以，但必须保留 LICENSE 文件和其中的 `Required Notice` 版权声明。
- **不可以用于商业用途**：包括但不限于付费出售或转售本 Skill 或其修改版、在付费平台或 Skill 市场上架、作为付费服务或产品的一部分提供。
- **需要商业授权**：请在本仓库提交 [Issue](https://github.com/xiaoyuew819-cmd/Rookie-paper-writer/issues) 联系作者。

This project is licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE). Personal, academic, research and other noncommercial use is free. Any commercial use, including selling, reselling or listing this skill (or modified versions) on paid marketplaces, requires a separate license from the author; please open an issue to ask.

说明：2026 年 12 月 1 日提交 `5a63e25` 和 `b95293a` 时，本项目使用的是 MIT 许可证。从此后的版本起改用上述非商业许可。
