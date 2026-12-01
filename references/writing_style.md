# 写作风格与去 AI 味规则

目标：读起来像该领域一位严谨的作者写的稿子。克制、具体、每句话都在推进论证。

## 一、外部去 AI 味 skill（可选接入）

| Skill | 语言 | 适用 | 安装 |
|---|---|---|---|
| [blader/humanizer](https://github.com/blader/humanizer) | 英文 | 通用英文，基于 Wikipedia “Signs of AI writing”，有 detect 模式 | Claude Code 中 `/plugin marketplace add blader/humanizer` 后 `/plugin install humanizer@humanizer`；或 `git clone https://github.com/blader/humanizer.git ~/.claude/skills/humanizer` |
| [matsuikentaro1/humanizer_academic](https://github.com/matsuikentaro1/humanizer_academic) | 英文 | 学术论文改编版（针对医学稿，规则大多通用） | `git clone https://github.com/matsuikentaro1/humanizer_academic.git ~/.claude/skills/humanizer_academic` |
| [op7418/Humanizer-zh](https://github.com/op7418/Humanizer-zh) | 中文 | 中文版，保留事实与作者立场 | `git clone https://github.com/op7418/Humanizer-zh.git ~/.claude/skills/humanizer-zh` |
| [conorbronsdon/avoid-ai-writing](https://github.com/conorbronsdon/avoid-ai-writing) | 英文 | 审计 + 改写两段式 | `git clone https://github.com/conorbronsdon/avoid-ai-writing.git ~/.claude/skills/avoid-ai-writing` |

调用方式：已安装时，在第 7 步对每个 `sections/*.tex` 调用对应 skill，并在请求中附加以下约束（原样复制）：

> 这是一篇 LaTeX 学术论文的一个章节。只改写自然语言部分。以下内容必须逐字保留：所有 LaTeX 命令及其参数（`\cite{}`、`\ref{}`、`\label{}`、`\eqref{}`、`\textbf{}` 等）、`$...$` 与 `\[...\]` 及 equation/align 环境内的公式、所有数字与单位、`\PENDING{}` 占位、表格与图片环境。不得新增事实、数据或文献，不得改变结论的确定程度。保持学术书面语，不要口语化，不要加入第一人称感想。

这些 skill 面向通用文本，会倾向于口语化或删掉学术惯用的 hedging（“may”“suggests”）。改完用 `deai_lint.py guard` 核对，并人工检查：**学术语体优先于“像人话”**。

未安装时不要求用户安装，按下面的规则执行即可。

## 二、英文规则

### 1. 禁用/慎用词（完整列表见 `ai_phrases_en.txt`）

高严重度（直接改掉）：delve, tapestry, testament, underscore(s), showcase, pivotal, intricate, multifaceted, realm, landscape (比喻义), embark, unleash, unlock, harness (比喻义), seamless(ly), meticulous(ly), paramount, groundbreaking, revolutionize, game-changer, cutting-edge, plays a crucial/pivotal role, In today's ... world, It is worth noting that, It is important to note that, In conclusion (正文中), Furthermore/Moreover 连续出现。

替换思路：不是换同义词，而是写出具体内容。
- ✗ This underscores the pivotal role of temporal alignment.
- ✓ Removing temporal alignment lowers PSNR by 0.61 dB (Table 4), the largest drop among all components.

### 2. 句式

- **不写“not only … but also”、“not just X, it's Y”式对比**，除非确有对照。
- **三段式排比**（“efficient, robust, and scalable”）全篇不超过 2–3 处，并且三项都要有证据。
- **段尾不写总结金句**（“…, paving the way for future research.”“…, which opens new avenues.”）。
- **不用 -ing 分词短语做空泛评价**（“…, highlighting the effectiveness of our method.”）。改成独立的、带数据的句子，或删掉。
- **破折号**每页不超过 1–2 处；英文正文用逗号、括号、冒号或拆句。
- 句长要有变化：短句陈述结果，长句解释机理。不要每句都 20–25 词。
- 段首不要连续用连接副词（Moreover / Furthermore / Additionally / In addition）。多数时候直接删掉连接词，逻辑由内容承接。

### 3. 学术表达习惯

- 主张强度与证据匹配：做了显著性检验才说 significantly；只在一个数据集上测过就写 “on X”。
- 用 “we” 描述作者做的事（CV/ML 惯例），用一般现在时陈述方法和结论，用过去时描述具体实验过程。
- 比较时给数值：“outperforms B by 1.2% mAP” 而不是 “substantially outperforms”。
- 局限性如实写，不用 “Despite these promising results” 式铺垫。
- 引用作主语时写方法名或作者：“Wang et al. [12] align frames with deformable convolution.” 不写 “[12] proposed …” 以外的空洞介绍（“A lot of works have been proposed [1]–[9]”）。

## 三、中文规则

### 1. 禁用/慎用词（完整列表见 `ai_phrases_zh.txt`）

高严重度：值得注意的是、综上所述（正文中间）、不仅如此、总而言之、众所周知、毋庸置疑、在当今……时代、随着……的飞速发展、发挥着至关重要的作用、具有重要的理论意义和实践价值、赋能、闭环、抓手、底层逻辑、全方位、多维度、深度融合、助力、彰显、不难发现、显而易见。

### 2. 句式

- 不用“首先……其次……再次……最后……”罗列超过三层；用段落组织逻辑。
- 不写口号式排比（“更快、更准、更稳”）。
- 不写“这不仅……更……”式拔高。
- 一句话一个主语，长定语拆开；避免“通过……的方式，实现了对……的……”这类名词化堆叠，改为动词句：“本文用可变形卷积对齐相邻帧”。
- 用“本文”或“我们”全篇统一一种。
- 数字与单位之间、中英文之间的空格规则全文统一；标点用全角，公式和英文缩写周围用半角。

### 3. 翻译腔

避免“被……所……”“进行了……的研究”“对于……来说”“基于……的基础上”等冗余结构。

## 四、通用原则

1. **具体胜过概括**：能给数字就给数字，能指向图表就指向图表。
2. **删掉不承载信息的句子**：读完一句，如果删掉它论证不受影响，就删。
3. **术语一致**：同一对象全篇一个名字（不在 “module / block / component” 之间换着说）。
4. **不加读者没要求的情绪**：没有 “exciting”“remarkable”“令人振奋”。
5. **贡献与局限对称**：贡献写多大，就要有多少证据；证据之外的推广放进局限或未来工作，并用克制语气。
