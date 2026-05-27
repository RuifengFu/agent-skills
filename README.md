# Agent Skills

跨机器同步 Hermes Agent 和 OpenCode 的 skill 定义。

## 目录结构

```
agent-skills/
├── hermes/        # Hermes Agent skills (~/.hermes/skills/)
├── opencode/      # OpenCode skills (~/.opencode/skills/)
└── shared/        # 跨 agent 共用的 skill
```

## 使用方式

### 在这台机器上（push 端）

修改 skill 后直接 git commit + push。

### 在另一台机器上（pull 端）

```bash
git clone git@github.com:RuifengFu/agent-skills.git ~/agent-skills

# 配置 Hermes 外部 skill 目录
hermes config set skills.external_dirs '["/Users/xxx/agent-skills/hermes"]'

# OpenCode 用 symlink
ln -sf ~/agent-skills/opencode ~/.opencode/skills
```
