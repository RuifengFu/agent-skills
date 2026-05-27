---
name: paper-to-obsidian
description: >
  Convert academic papers (PDF) into Obsidian knowledge base notes with full-text extraction,
  structured analysis, LaTeX math rendering, and figure extraction.
  Use when user says "read this paper", "make notes from this PDF", "convert paper to obsidian",
  "write paper notes", "summarize this paper into my vault", or references a .pdf file
  for note-taking purposes.
---

# Paper to Obsidian Skill

Convert academic PDF papers into well-structured Obsidian notes with proper frontmatter,
LaTeX math, embedded figures, and Obsidian-specific formatting.

## Workflow Overview

1. **Extract full text** from PDF
2. **Extract figures** from PDF (if any)
3. **Read and analyze** the full paper content
4. **Identify user's vault/notes directory**
5. **Write the Obsidian note** with proper formatting
6. **Verify** rendering correctness

---

## Step 1: Extract Full Text from PDF

Try methods in order until one works:

```bash
# Method 1: pdftotext (fastest, best for text-based PDFs)
pdftotext "path/to/paper.pdf" /tmp/paper_full.txt

# Method 2: pymupdf (good fallback, supports more PDFs)
python3 -c "
import fitz
doc = fitz.open('path/to/paper.pdf')
with open('/tmp/paper_full.txt', 'w') as f:
    for page in doc:
        f.write(page.get_text())
doc.close()
"

# Method 3: textutil (macOS native, last resort)
textutil -convert txt -stdout "path/to/paper.pdf" > /tmp/paper_full.txt
```

If PDF is scanned/image-based, use OCR:

```bash
# Using pymupdf with OCR fallback
python3 -c "
import fitz
doc = fitz.open('path/to/paper.pdf')
with open('/tmp/paper_full.txt', 'w') as f:
    for page in doc:
        text = page.get_text()
        if len(text.strip()) < 50:  # likely scanned
            tp = page.get_textpage_ocr(language='eng')
            text = page.get_text(textpage=tp)
        f.write(text)
doc.close()
"
```

Read the extracted text in sections (use offset/limit) to avoid context overflow.

---

## Step 2: Extract Figures from PDF

Extract embedded images for embedding in the Obsidian note:

```bash
python3 -c "
import fitz, os
doc = fitz.open('path/to/paper.pdf')
output_dir = 'path/to/notes/assets'
os.makedirs(output_dir, exist_ok=True)

for i, page in enumerate(doc):
    images = page.get_images(full=True)
    for j, img in enumerate(images):
        xref = img[0]
        pix = fitz.Pixmap(doc, xref)
        if pix.n > 4:  # CMYK or other
            pix = fitz.Pixmap(fitz.csRGB, pix)
        filename = f'paper_name_fig{i+1}_{j+1}.png'
        pix.save(os.path.join(output_dir, filename))
        pix = None
doc.close()
print('Done')
"
```

### Handling Figures Without Embedded Images (推荐方式)

大多数学术论文的图是 LaTeX/TikZ 矢量渲染的，提取出的嵌入图片很小且模糊。
**推荐方案：裁剪关键区域 + 高 DPI 渲染。**

#### 第一步：分析图片位置

```bash
python3 -c "
import fitz
doc = fitz.open('path/to/paper.pdf')
for i, page in enumerate(doc):
    blocks = page.get_text('dict')['blocks']
    img_blocks = [b for b in blocks if b['type'] == 1]
    if img_blocks:
        print(f'Page {i+1}: {len(img_blocks)} image blocks, page_size={page.rect}')
        # 打印前几个和最后几个的 bbox，确定图的范围
        for b in img_blocks[:3]:
            print(f'  bbox={b[\"bbox\"]}, size={b[\"width\"]}x{b[\"height\"]}')
doc.close()
"
```

#### 第二步：裁剪区域 + 高 DPI 渲染（400 DPI）

```bash
python3 -c "
import fitz, os
doc = fitz.open('path/to/paper.pdf')
out = 'path/to/notes/assets'
os.makedirs(out, exist_ok=True)

# 根据第一步分析，确定每个 figure 的裁剪区域 (x0, y0, x1, y1)
# 然后以 400 DPI 渲染该区域
page = doc[1]  # 某个包含图的页

# Figure 1: 上半部分
clip1 = fitz.Rect(30, 100, 460, 300)  # 根据实际 bbox 调整
pix1 = page.get_pixmap(dpi=400, clip=clip1)
pix1.save(f'{out}/paper_name_fig1.png')

# Figure 2: 下半部分
clip2 = fitz.Rect(30, 310, 460, 500)
pix2 = page.get_pixmap(dpi=400, clip=clip2)
pix2.save(f'{out}/paper_name_fig2.png')

doc.close()
print('Done')
"
```

> **关键技巧**：
> - **不要渲染整页**（太糊），要**裁剪到 figure 的精确区域**
> - **400 DPI** 是最佳平衡点（清晰且文件大小合理，通常 100-400KB/张）
> - 用 `fitz.Rect(x0, y0, x1, y1)` 定义裁剪矩形，坐标从第一步的 bbox 分析得出
> - 如果 figure 跨越多个 image block，取所有 block 的 bbox 的并集，再加一些 padding

#### 第三步：验证图片质量

渲染后检查：
- 分辨率应在 1500-2500px 宽度（太小则提高 DPI，太大则降低）
- 文件大小 50-500KB 为宜
- 在 Obsidian 中预览确认文字清晰可读

### ⭐ 推荐：用多模态模型自动提取 Figure（最佳方案）

如果当前模型没有多模态能力（看不到图片），**委托给有多模态能力的模型来做**。

#### 图片 vs 公式的选择原则

**优先用 LaTeX 公式，只在必要时用图片。**

| 内容类型 | 用什么 | 原因 |
|----------|--------|------|
| 语法规则（syntax） | **公式** | 公式清晰可搜索，图片模糊 |
| 类型规则（typing rules） | **公式** | 推导分数线用 `\frac` 完美表达 |
| 求值规则（evaluation） | **公式** | 同上 |
| 编译规则（compilation） | **公式** | 同上 |
| 子类型关系（subtyping） | **公式** | 同上 |
| 算法伪代码 | **公式或代码块** | 公式/代码比截图清晰 |
| **神经网络结构图** | **图片** | 无法用公式表达 |
| **实验结果图表** | **图片** | 曲线图、柱状图必须截图 |
| **数据流/架构图** | **图片** | 流程图必须截图 |
| **示例截图（MNIST等）** | **图片** | 数据样本必须截图 |

> **经验法则**：如果论文中的 figure 是"可以用笔在黑板上画出来的规则"，就用公式。如果是"需要 matplotlib 画出来的图"，就用图片。

#### 使用 Codex CLI + GPT-5.4

```bash
codex exec --skip-git-repo-check -c model="gpt-5.4" -c sandbox_permissions='["disk-full-read-access"]' -c reasoning_effort="low" -- "你的任务：从 PDF 中提取所有 figure 图片。
```

#### 为什么多模态模型更好？

| 方式 | 优点 | 缺点 |
|------|------|------|
| 纯文本分析（bbox 坐标） | 不依赖多模态模型 | 看不到图，容易裁到正文或漏掉图 |
| **多模态模型** | 能看到图，精确裁剪边界，能描述内容 | 需要 GPT-5.4 或同等模型 |

多模态模型的工作流：
1. **200 DPI 渲染整页** → 看每页有什么 figure
2. **分析文字坐标** → 定位 figure 边界（避开正文、页眉）
3. **试裁 200 DPI** → 自己检查边界是否干净
4. **微调坐标** → 收紧或放宽裁剪框
5. **最终 400 DPI 导出** → 高清图片

#### 委托给 subAgent 的模式

如果主 agent 没有多模态能力，但系统有 Codex CLI：

```bash
# 让 Codex 看 PDF 页面并提取所有 figure
codex exec --skip-git-repo-check -c model="gpt-5.4" \
  -c sandbox_permissions='["disk-full-read-access"]' \
  -c reasoning_effort="low" \
  -- "从 PDF 中提取所有 figure，400 DPI，精确裁剪，完成后描述每张图内容"
```

Codex 会自动：渲染页面 → 看图 → 分析坐标 → 裁剪 → 验证 → 输出

> **经验法则**：一篇 20-30 页的论文通常有 10-20 张 figure。用多模态模型一次性提取比手动分析 bbox 快 10 倍，且质量更高。

### Image Storage Convention

- Save images to `{notes_dir}/assets/`
- Naming: `{paper_short_name}_fig{N}.png`（按论文中的 figure 编号）
- Reference in note: `![[assets/paper_name_fig1.png]]` (Obsidian wikilink embed)
- Set width: `![[assets/paper_name_fig1.png|600]]`（推荐 600-700，移动端友好）
- **不要**渲染整页保存为 `pageN.png`——太糊，且浪费存储

---

## Step 3: Note Structure Template

Every paper note should follow this structure:

```markdown
---
title: "Paper Title"
authors: Author1, Author2, Author3
venue: Conference/Journal Year
date: YYYY-MM
tags:
  - tag1
  - tag2
aliases:
  - Short Name
  - Alternative Title
---

# Paper Title

> **TL;DR**: One-paragraph summary of the paper's core contribution.

---

## 1. Problem & Motivation
## 2. Core Ideas
## 3. Technical Details (with formulas, definitions, examples)
## 4. Key Theorems & Results
## 5. Examples & Case Studies
## 6. Related Work & Comparisons
## 7. Limitations & Future Work
## 8. Personal Takeaways

---
```

### Frontmatter Properties

Use these Obsidian properties in YAML frontmatter:

| Property | Type | Description |
|----------|------|-------------|
| `title` | Text | Full paper title (quoted if contains special chars) |
| `authors` | Text | Author names |
| `venue` | Text | Conference/journal + year |
| `date` | Date | Publication date or note creation date |
| `tags` | List | Topic tags (use nested: `type-systems/subtyping`) |
| `aliases` | List | Alternative names for wikilink suggestions |
| `status` | Text | `unread` / `reading` / `done` / `to-review` |
| `rating` | Number | Personal rating 1-5 |

---

## Step 4: LaTeX Math in Obsidian

### Inline Math

Use single dollar signs: `$formula$`

```markdown
The typing judgment $M : A$ means...
```

### Display Math

Use double dollar signs on their own lines:

```markdown
$$
\frac{\Gamma \vdash M : A \quad \Gamma \vdash N : B}{\Gamma \vdash (M,N) : (A,B)}
$$
```

### CRITICAL: Avoiding Common Pitfalls

#### Pipe `|` in Tables vs Math

The `\mid` command renders as `|` which conflicts with Markdown table column separators.
**Never use `\mid` inside inline math within table cells.** Use `\mathrel{\vert}` instead.

```markdown
<!-- WRONG: will break table rendering -->
| Type | Semantics |
|------|-----------|
| $\text{Int}$ | $\{n \mid n \in \mathbb{Z}\}$ |

<!-- CORRECT: use \mathrel{\vert} -->
| Type | Semantics |
|------|-----------|
| $\text{Int}$ | $\{n \mathrel{\vert} n \in \mathbb{Z}\}$ |
```

For complex formulas with many `|` characters, move them out of the table as display math:

```markdown
| Type | Semantics |
|------|-----------|
| $(A, B)$ | See below |

$$(A, B) = \{(V, U) \mathrel{\vert} V \in A, U \in B\} \cup \{(S, N) \mathrel{\vert} S \in A^c\}$$
```

#### Double Brackets `〚〛` (Semantic Brackets) ⚠️ 高频踩坑

Obsidian 的 KaTeX **不支持** `\llbracket` / `\rrbracket`。必须替换：

```markdown
<!-- ❌ 错误：不会渲染 -->
$\llbracket A \rrbracket$
$\llbracket \mathbf{2} \rrbracket = \mathbb{R}^2$
$\llbracket \Delta \vdash e : \tau \rrbracket(\bar{\sigma}) = \bar{e}$

<!-- ✅ 正确：用 [\![ 和 ]\!] -->
$[\![ A ]\!]$
$[\![ \mathbf{2} ]\!] = \mathbb{R}^2$
$[\![ \Delta \vdash e : \tau ]\!](\bar{\sigma}) = \bar{e}$
```

> **经验法则**：写完笔记后，用 `rg 'llbracket|rrbracket' 文件名` 检查是否还有残留。每篇论文笔记都可能有 10-20 处需要替换。

#### Other KaTeX Limitations

- `\text{}` works, but avoid `|` inside `\text{}`
- `\mathbb{}` works for blackboard bold
- `\mathcal{}` works for calligraphic
- `\implies`, `\iff` work
- `\land`, `\lor` work (preferred over `\wedge`, `\vee` in tables)
- `\vdash`, `\dashv` work
- `\sqsubseteq`, `\sqsupseteq` work
- Avoid `\cfrac` in inline math (use `\frac`)

#### Table Complexity Guideline

If a table cell contains:
- Simple math (`$A \to B$`): use inline math in table — OK
- Set notation with `|`: use `\mathrel{\vert}` — OK
- Complex multi-line formulas: move to display math below table
- Multiple `|` characters: definitely move out of table

---

## Step 5: Obsidian-Specific Formatting

### Callouts for Highlights

Use callouts for key insights, warnings, and important notes:

```markdown
> [!tip] Key Insight
> The complement operator allows us to reason about programs that go wrong.

> [!warning] Subtlety
> The pair type $(A, B)$ is asymmetric due to left-to-right evaluation.

> [!example] Example
> Consider the program `let op = λxy. x + y in op 5 'you`...

> [!important] Theorem 4.1
> All refutation rules in Figure 4 are derivable from the basic rules.

> [!abstract] TL;DR
> One-paragraph summary here.
```

### Wikilinks for Cross-References

```markdown
See [[Incorrectness Logic]] for the foundational work.
This relates to [[Success Types]] used in Dialyzer.
The [[Curry-Howard Correspondence]] connects types to logic.
```

### Tags

```markdown
---
tags:
  - type-systems
  - incorrectness
  - verification
  - pl-theory
---
```

### Foldable Sections for Long Content

Use callout folding for lengthy derivations:

```markdown
> [!faq]- Full Derivation (click to expand)
> Step 1: ...
> Step 2: ...
> Step 3: ...
```

Or use HTML `<details>` tags:

```markdown
<details>
<summary>Full derivation</summary>

Content here...

</details>
```

### Mermaid Diagrams for System Architecture

````markdown
```mermaid
graph TD
    A[Term M] --> B{Typeable?}
    B -->|Yes| C[⊢ M : Ok]
    B -->|No| D[⊢ M : Okᶜ]
    C --> E[Cannot go wrong]
    D --> F[Cannot evaluate]
```
````

---

## Step 6: Writing Style Guide

### 语言：必须写中文

**笔记必须用中文撰写。** 以下内容可以保留英文：
- 论文标题、作者名
- 专有名词首次出现时附英文原文（如"线性类型（linear types）"）
- 代码、公式、类型签名
- 引用的论文标题

正文、解释、分析、个人思考全部用中文。

### Blog 风格的学术笔记

- 用口语化、博客风格的中文写作
- 用第一人称（"我们可以看到..."、"让我们考虑..."）
- 先解释直觉，再给出形式化定义
- 加入"为什么这很重要"的评论
- 结尾加个人思考

### Structure Each Section

1. **One-sentence summary** of what this section covers
2. **Key definitions** with formal notation
3. **Examples** with step-by-step walkthrough
4. **Intuition** explaining the "why"
5. **Connection** to other parts of the paper

### Include Many Examples

- Work through concrete examples from the paper
- Show step-by-step derivations
- Include "before/after" comparisons
- Add counter-examples to illustrate limitations

### Formula Presentation

For important formulas:
1. State the formula in display math
2. Explain each component
3. Give a concrete instantiation
4. Explain the intuition

```markdown
**Typing judgment**:

$$\Gamma \vdash \Delta$$

Where $\Gamma$ is the set of assumptions and $\Delta$ is the set of conclusions.
The meaning is: if all formulas in $\Gamma$ are true, then some formula in $\Delta$ is true.

For example, $\{x : \text{Int}\} \vdash \{x + 1 : \text{Int}\}$ says:
"if $x$ is an integer, then $x + 1$ is an integer."
```

---

## Step 7: Verification Checklist

**写完笔记后必须执行以下检查**（用 `rg` 命令验证，不要只靠肉眼）：

```bash
# 必须返回 0 matches！
rg 'llbracket|rrbracket' notes/你的笔记.md

# 检查表格中是否有未转义的 \mid
rg '\\mid' notes/你的笔记.md
```

- [ ] Frontmatter has all required fields (title, tags, date)
- [ ] `rg 'llbracket|rrbracket'` 返回 0 结果（`\llbracket`/`\rrbracket` 全部替换为 `[\![`/`]\!]`）
- [ ] `rg '\\mid'` 检查：表格内的 `\mid` 全部替换为 `\mathrel{\vert}`
- [ ] Complex formulas moved out of tables into display math
- [ ] **所有论文中的 Figure 都已提取并嵌入**（用 `rg '!\[\[' 笔记.md | wc -l` 检查图片数量，应等于论文 figure 总数）
- [ ] 每张图片只包含 figure 本体，不含正文文字、页眉、页码
- [ ] Images properly embedded with `![[path|width]]`
- [ ] Wikilinks use `[[double brackets]]`
- [ ] Callouts use `> [!type]` syntax
- [ ] Tags are in frontmatter YAML list
- [ ] No broken LaTeX that would fail KaTeX rendering
- [ ] Note is self-contained (readable without the original PDF)

---

## Quick Reference: Obsidian Syntax Cheat Sheet

| Feature | Syntax |
|---------|--------|
| Frontmatter | `---\nkey: value\n---` |
| Wikilink | `[[Note Name]]` |
| Embed image | `![[image.png\|300]]` |
| Embed note | `![[Note Name]]` |
| Callout | `> [!tip] Title\n> Content` |
| Foldable callout | `> [!faq]- Title\n> Content` |
| Tag | `#tag` or in frontmatter |
| Highlight | `==text==` |
| Comment | `%%hidden%%` |
| Inline math | `$formula$` |
| Display math | `$$\nformula\n$$` |
| Internal heading | `[[#Heading]]` |
| Block reference | `[[#^block-id]]` |
| Mermaid | ` ```mermaid ` |
| Footnote | `[^1]` and `[^1]: content` |
