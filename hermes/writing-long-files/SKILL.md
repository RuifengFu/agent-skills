---
name: writing-long-files
description: Write very long files (10K+ chars) reliably by splitting into segments. Use write_file for the first chunk, then patch() to append each subsequent chunk. Avoids timeout/truncation issues with single massive writes.
version: 1.0.0
---

# Writing Long Files

When generating a very long document (10K+ characters), a single `write_file` or `execute_code` call may fail or truncate. Use the segmented approach instead.

## Method

1. Write the first section using `execute_code` → `write_file(path, content)` with the first ~8000-12000 chars of content. Make sure the content ends with a unique "anchor line" that won't appear elsewhere in the file.

2. For each subsequent section, use `execute_code` → `patch(path, old_string=<anchor_line>, new_string=<anchor_line + new_section_content>)`. The anchor line from the previous chunk gets replaced by itself plus the new content appended after it.

3. After all sections are written, verify with `wc -c -l <path>`.

## Example

```python
# Chunk 1: write_file
write_file(path="report.md", content="...first section...\nEND_OF_SECTION_1")

# Chunk 2: patch to append
patch(path="report.md",
      old_string="END_OF_SECTION_1",
      new_string="END_OF_SECTION_1\n\n...second section...\nEND_OF_SECTION_2")

# Chunk 3: patch to append
patch(path="report.md",
      old_string="END_OF_SECTION_2",
      new_string="END_OF_SECTION_2\n\n...third section...")
```

## Tips

- Each chunk should be ~8000-12000 chars. Going above 15K per chunk risks issues.
- The anchor text must be unique in the file. Use the last natural sentence/paragraph of each chunk — it doesn't need to be a special marker if it's unique.
- Use `execute_code` to call `write_file` and `patch` from `hermes_tools` — this avoids any per-tool output limits.
- If writing a structured document (sections/parts), split at natural section boundaries.

## Workflow: Write → Check → Polish

User preference: do NOT dump the entire document in one shot. Instead:

1. Write the first batch (one section or ~200-300 lines) using `write_file`
2. Verify the file was written correctly (`wc -l`, `read_file` to spot-check)
3. Polish: check for completeness, clarity, missing details
4. Write the next batch using `patch` to append, repeating the cycle
5. After all batches: final review of the complete document

This is especially important for research reports where the user needs "足够多的细节" (enough detail). Writing in batches gives you a chance to assess depth after each section and add more if needed, rather than discovering at the end that the whole thing was too shallow.

## Writing Style: Prose, Not Notes

CRITICAL: When writing research reports, business analysis, or any document meant to be read by humans, write in FULL PARAGRAPHS with COMPLETE SENTENCES. Do NOT write keyword-bullet-note style.

Bad (user will reject this):
```
MuJoCo:
- 定位：学术研究标准工具
- 商业模式：完全开源
- 技术优势：接触动力学
```

Good (user wants this):
```
MuJoCo is currently the most popular physics engine in academic research,
with over 13,500 GitHub stars. Its core advantage lies in contact dynamics—
it uses a convex optimization approach that is more stable and faster than
the sequential impulse method used by Bullet and ODE. The mathematical
formulation avoids the NP-hard complementarity problem by relaxing
constraints, converging in about 10 iterations...
```

Each claim should be EXPANDED with explanation, examples, and implications.
The reader should learn something they didn't know, not just see a list of facts.

Signs your writing is too shallow:
- Mostly bullet points without explanation
- Headers followed by 1-2 line descriptions
- You only summarized search snippets without reading source material
- Comparisons are feature-list level, not implementation-level
- User says "太简单了" (too simple), "没有深度" (no depth), or "信息量太少" (too little information)

## Research Depth: Go to the Source

For technical research reports, do NOT rely solely on web search summaries. You must:

1. **Read actual source code** — clone repos, read core files, understand architecture
2. **Use DeepWiki** (deepwiki.com/owner/repo) for architecture overviews
3. **Read official documentation** — not just marketing pages
4. **Check GitHub stats** — stars, forks, recent activity, issue counts
5. **Trace the execution path** — understand what happens when the code runs

Pattern: `web_search` for overview → `mcp_vibe_trading_read_url` for detailed pages → `terminal` to clone and read source → `write_file` to produce analysis

## File Organization

After writing multiple documents in a project directory, organize them:

```
project/
├── README.md              # Index with summary
├── category_a/            # Group related files
│   ├── doc1.md
│   └── doc2.md
├── category_b/
│   └── doc3.md
└── artifacts/             # Generated files, test outputs
```

Rules:
- Root directory should be clean: only README.md and subdirectories
- Delete intermediate artifacts (.html, .pdf exports, test scripts) when done
- Group by topic/category, not by creation order
- README.md should list the directory structure and key findings
