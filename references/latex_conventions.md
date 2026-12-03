# LaTeX 写法规范

## 工程结构

```latex
% main.tex（以官方模板导言区为底）
\documentclass[journal]{IEEEtran}
% --- 模板原有宏包 ---
\usepackage{amsmath,amssymb,amsfonts}
\usepackage{graphicx}
\usepackage{booktabs}      % 三线表
\usepackage{multirow}
\usepackage{xcolor}
\usepackage[hidelinks]{hyperref}  % 若模板未加载且期刊允许
\graphicspath{{figures/}}
\input{macros}
\begin{document}
...
\input{sections/01_introduction}
...
\bibliographystyle{IEEEtran}
\bibliography{refs}
\end{document}
```

- 章节文件不含 `\begin{document}`；`\input{sections/01_introduction}` 不写 `.tex` 后缀也可，但大小写必须与文件名一致。
- 不随意加宏包。需要时先查模板是否冲突（如 IEEEtran 与 `subfigure` 冲突，用 `subcaption` 或 IEEE 推荐的 `subfig`；CVPR 模板已加载 `hyperref`，不要重复加载）。
- **不要使用 `cleveref`**，除非模板示例已使用；用 `Fig.~\ref{}`、`Table~\ref{}`、`Eq.~\eqref{}`、`Section~\ref{}`（IEEE 用 `Fig.`，Nature 用 `Fig.`，中文用 `图~\ref{}`）。

## macros.tex（全文符号与占位宏）

```latex
% 占位：资料缺失时使用，编译后显示红框，交付报告逐条列出
\providecommand{\PENDING}[1]{\fbox{\textcolor{red}{\footnotesize 待补：#1}}}
% 英文稿把“待补”改为 TODO

% 符号（示例）：全文只在此定义
\newcommand{\vect}[1]{\mathbf{#1}}
\newcommand{\mat}[1]{\mathbf{#1}}
\newcommand{\feat}{\mathbf{F}}
\newcommand{\loss}{\mathcal{L}}
\newcommand{\R}{\mathbb{R}}
% 方法名
\newcommand{\method}{XXNet\xspace}  % 需要 \usepackage{xspace}；否则写 \method{} 
```

`\PENDING` 在最终投稿前必须全部消除；打包时它只是提示，不算 ERROR。

## 图

```latex
\begin{figure}[t]
  \centering
  \includegraphics[width=\linewidth]{fig03_framework}
  \caption{Overview of the proposed framework. (a) ... (b) ...}
  \label{fig:framework}
\end{figure}

% 通栏图（双栏模板）
\begin{figure*}[t]
  \centering
  \includegraphics[width=\textwidth]{fig05_qualitative}
  \caption{...}
  \label{fig:qualitative}
\end{figure*}
```

- `\label` 必须在 `\caption` 之后，否则编号指向章节。
- 位置参数用 `[t]` 或 `[!t]`；双栏模板里 `figure*` 只能 `[t]`/`[p]`。不要用 `[H]`（多数期刊不允许，且会造成大片空白）。学位论文用 `[htbp]`：`[H]` 放不下时整张推到下一页，上一页底部留出大块空白。
- **图表要紧凑**：图与正文、图与图题之间不留大段空白。学位论文模板默认间距偏松时，拷入 `assets/thesis/compact-floats.tex` 并在导言区 `\input`（收紧 `\intextsep`/`\textfloatsep`/`\floatsep`、题注间距和表格行高）。图片宽度按内容定，不要一律 `\textwidth`：白边多、高宽比接近 1:1 或内容稀疏的图用 0.75–0.9`\textwidth`，单张照片 0.3–0.5`\linewidth`。宽表的表头写成两行（`\shortstack{进水F\\(mg/L)}`），不要让 `p{}` 列把表头挤断成单字一行。学位论文用 `[htbp]`：`[H]` 放不下时整张推到下一页，上一页底部留出大块空白。
- **图表要紧凑**：图与正文、图与图题之间不留大段空白。学位论文模板默认间距偏松时，拷入 `assets/thesis/compact-floats.tex` 并在导言区 `\input`（收紧 `\intextsep`/`\textfloatsep`/`\floatsep`、题注间距和表格行高）。图片本身白边多、高宽比接近 1:1 或内容稀疏时缩小宽度（0.75–0.9`\textwidth`），不要一律 `\textwidth`；单张照片 0.3–0.5`\linewidth`。宽表的表头写成两行（`\shortstack{进水F\\(mg/L)}`），不要让 `p{}` 列把表头挤断成单字一行。
- 子图用 `subcaption`（模板未禁止时）：`\begin{subfigure}{0.48\linewidth}...\end{subfigure}`，label 形如 `fig:abl_a`。
- `\includegraphics` 不写扩展名，让引擎按 `.pdf/.png/.jpg` 顺序找；但同名不同扩展名的文件只保留一个。
- 图中字体不小于正文 footnotesize（约 8pt）；颜色要在灰度打印下可分辨；坐标轴带单位。

## 表（三线表）

```latex
\begin{table}[t]
  \centering
  \caption{Quantitative comparison on X (PSNR/SSIM). Best in \textbf{bold}, second \underline{underlined}.}
  \label{tab:main}
  \setlength{\tabcolsep}{4pt}
  \begin{tabular}{lcc}
    \toprule
    Method & PSNR (dB)$\uparrow$ & SSIM$\uparrow$ \\
    \midrule
    A~\cite{a}  & 31.87 & 0.902 \\
    B~\cite{b}  & \underline{32.10} & \underline{0.908} \\
    Ours        & \textbf{32.41} & \textbf{0.913} \\
    \bottomrule
  \end{tabular}
\end{table}
```

- 表题位置按期刊（IEEE 在上）；无竖线；不用 `\hline`；分组用 `\cmidrule(lr){2-3}`。
- 每个对比方法带 `\cite`；数值保留位数一致；单位与方向箭头写在表头。
- 表太宽：先缩 `\tabcolsep`、缩写列名，再考虑 `table*`；不得已才用 `\resizebox{\linewidth}{!}{...}`（会缩小字号，有的期刊不允许）。
- 数据来自 `materials/tables/*.csv`；写表时逐格对照，不四舍五入改值（原数据小数位过多时，统一截取并在表注说明）。

## 公式

- 行间公式用 `equation`/`align`，需要引用的加 `\label{eq:xxx}`；不引用的用 `equation*` 或不编号写法（按期刊惯例，IEEE 习惯全部编号）。
- 公式是句子的一部分：前后标点按语法加（公式末尾的逗号、句号放在公式内）。
- 变量斜体、向量/矩阵粗体、算子用 `\operatorname{}` 或 `\mathrm{}`；下标中的文字用 `\mathrm{}`（如 $\loss_{\mathrm{rec}}$）。
- 不在公式中使用中文；中文稿文字说明放公式外。

## 交叉引用与引用

- 引用标签前缀：`sec:`、`fig:`、`tab:`、`eq:`、`alg:`。
- 引用前加不换行空格：`Fig.~\ref{fig:framework}`、`\cite` 前也加 `~`（`method~\cite{x}`）。
- natbib 体系（NeurIPS/ICML/ICLR/ACL）：作主语用 `\citet{}`，括号用 `\citep{}`；数字体系（IEEE/CVPR）用 `\cite{}`，不要写 “[3] shows”，写 “Wang et al.~\cite{x} show”。
- 多篇合引：`\cite{a,b,c}`，按论点相关性控制在 1–4 篇。

## 中文稿额外规则

- 文档类 `ctexart`（或期刊模板），XeLaTeX 编译，工程根目录放 `latexmkrc`（见 `assets/latexmkrc.xelatex`）。
- 字体使用 ctex 默认的 `fontset`（Overleaf 上 `fontset=fandol` 或不指定），**不要**指定本机字体名（如 “PingFang SC”），Overleaf 上没有。
- 参考文献：`\usepackage{gbt7714}` + `\bibliographystyle{gbt7714-numerical}`。
- 图题、表题用 `\caption{}`，ctex 自动生成“图 1”“表 1”。

## pdfLaTeX 下的字符

正文直接写的 Unicode 符号会导致 “Unicode character ... not set up for use with LaTeX”。改写：

| 字符 | 写法 |
|---|---|
| ≤ ≥ × ± → | `$\leq$` `$\geq$` `$\times$` `$\pm$` `$\rightarrow$` |
| µ | `$\mu$` 或 `\textmu`（textcomp） |
| ° | `$^\circ$` 或 `\textdegree` |
| “ ” ‘ ’ | ``` `` ``` `''` `` ` `` `'` |
| – — | `--` `---` |
| 不间断空格、零宽字符 | 删除 |
