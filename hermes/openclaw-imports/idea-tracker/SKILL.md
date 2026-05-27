---
name: idea-tracker
description: Add new ideas to the MTF project's roadmap. Use when user wants to record a new idea, feature suggestion, or improvement for the Metamorphic Testing Framework project on their desktop. Triggers on phrases like "add idea", "记录 idea", "添加新想法", "add to roadmap".
---

# Idea Tracker Skill

Add new ideas to the MTF (Metamorphic Testing Framework) project roadmap.

## Project Location
- **Desktop**: `~/Desktop/idea/`
- **Roadmap**: `~/Desktop/idea/ROADMAP.md`

## How to Add an Idea

### Step 1: Read Current Roadmap
Read `~/Desktop/idea/ROADMAP.md` to understand the current structure and Phase organization.

### Step 2: Collect Idea Details
Ask user for:
1. **Idea title**: Short descriptive name
2. **Description**: What the idea does
3. **Target Phase**: Which Phase to add to (Phase 1-4), or ask if they're unsure

### Step 3: Add to Roadmap
Append the idea under the appropriate Phase section in this format:

```markdown
#### New Idea Title
- **提交者**: (if known)
- **状态**: 📋 (not started)
- **描述**: Detailed description
- **预期收益**: What this achieves
```

### Step 4: Confirm
Tell the user the idea was added successfully with location (Phase X, line number).

## Phase Reference

| Phase | Focus | Status |
|-------|-------|--------|
| Phase 1 | 基础框架 | ✅ 已完成 |
| Phase 2 | 生产就绪 | 🚧 进行中 |
| Phase 3 | 范畴论深化 | 📋 规划中 |
| Phase 4 | 高级功能 | 📋 规划中 |

## Example

User: "添加一个 idea：实现 Rust 版本的 MTF 以提高性能"

Response:
1. Read ROADMAP.md
2. Ask user: "你想加到哪个 Phase？建议 Phase 4 (高级功能)"
3. Add entry under Phase 4
4. Confirm: "✅ 已添加到 Phase 4"
