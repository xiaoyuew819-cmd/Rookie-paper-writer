# 文献检索与真实性校验规则

## 硬性要求

1. **每条 BibTeX 都来自权威元数据源**：`ref_tool.py fetch`（DOI → Crossref/DataCite 内容协商；arXiv ID → arXiv API）。不手写、不凭记忆补全作者或页码。
2. **每条都通过 `ref_tool.py verify`**：
   - 有 DOI：Crossref（或 DataCite）可解析，标题相似度 ≥ 0.90、第一作者姓氏一致、年份相差 ≤ 1。
   - 有 arXiv eprint：arXiv API 可取回，标题相似度 ≥ 0.90。
   - 两者都没有（老会议论文、书籍）：用标题在 Crossref、OpenAlex、DBLP 检索，最佳匹配相似度 ≥ 0.93 且作者/年份吻合。
3. **读过摘要再引用**：用 `ref_tool.py show` 看摘要（OpenAlex 提供），确认文献内容支撑正文中的那句话。只看标题就引用，容易把“提出数据集”的文章当成“提出方法”的文章来引。
4. 校验不通过的条目：修正后重验，或删除并同步删除 `\cite`。**不交付任何未核验条目。**

## 检索策略

对 `notes/citation_needs.md` 的每条需求：

1. 从用户资料中找：PPT 末页参考文献、用户提供的 PDF 文献、Word 文档里的引用。用 `ref_tool.py search "<标题>"` 找到 DOI/arXiv ID。
2. 关键词检索：`search` 默认走 OpenAlex（覆盖广、带被引数和摘要）；CS 会议论文可加 `--source dblp`；最新预印本加 `--source arxiv`。用 2–3 组关键词（任务名 + 方法关键词、英文同义说法）。
3. 筛选：
   - 相关性：标题与摘要直接对应论点；
   - 代表性：被引数高的奠基工作 + 近 2–3 年的强基线（尤其是实验中对比的方法，**对比方法必须引用其原文**）；
   - 发表状态：同一工作有 arXiv 与正式版时引正式版（`show` 输出 `published_version` 提示）；
   - 不引撤稿文献（OpenAlex `is_retracted`，`show` 会标注）。
4. 数据集、评价指标、预训练模型、开源工具（PyTorch 等，按领域惯例）首次出现时引用其原始论文。

## 分布与数量

| 章节 | 引用占比（参考） | 要求 |
|---|---|---|
| 引言 | 20–30% | 背景与问题需要的代表作；现有方法的局限要有出处 |
| 相关工作 | 40–55% | 按主题分 2–4 小节，每小节讲清脉络与本文差异，不是罗列 |
| 方法 | 5–15% | 采用的现有模块、损失、网络骨干 |
| 实验 | 10–20% | 数据集、指标、对比方法、实现工具 |
| 结论 | 0 | 一般不引用 |

- 同一处 `\cite` 合引不超过 4 篇；超过时拆句分别说明各自做法。
- 自引用比例不超过 10–15%；双盲稿自引写第三人称。
- 总数参考 `venue_profiles.md`。

## BibTeX 规范

- key：`<第一作者姓><年份><标题首个实词>`，全小写，如 `he2016deep`。`ref_tool.py fetch` 自动生成并去重。
- 会议论文用 `@inproceedings`，`booktitle` 写会议全称（可加缩写），期刊用 `@article`。
- 标题中需要保持大写的缩写/专名用花括号保护：`{CNN}`、`{ImageNet}`（fetch 会对全大写词自动加保护）。
- 保留 `doi` 字段；arXiv 条目保留 `eprint`、`archivePrefix`、`primaryClass`。
- 移除 `abstract`、`file`、`keywords` 等无关字段（fetch 已处理）。
