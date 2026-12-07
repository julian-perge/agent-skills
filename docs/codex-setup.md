# Using agent-skills with Codex

This repository is also a [Codex plugin](https://developers.openai.com/codex/plugins/build). The same root-level `skills/` directory used by Claude Code is consumed by Codex, so no files are copied or duplicated.

## Install

```bash
codex plugin marketplace add addyosmani/agent-skills
codex plugin add agent-skills@agent-skills
```

> Requires Codex CLI v0.122 or later. On older releases the command was `codex marketplace add`. See the [Codex CLI docs](https://developers.openai.com/codex/cli).

The first command registers this repository as the `agent-skills` marketplace. The second command installs and enables the `agent-skills` plugin from that marketplace. Start a new Codex session after installation so the skills are discovered.

Local clones work too:

```bash
codex plugin marketplace add /path/to/your/clone
codex plugin add agent-skills@agent-skills
```

## Usage

After install, invoke a skill in Codex chat with `@` (e.g. `@spec-driven-development`) or just describe the task and let Codex pick the right skill. The 8 workflow skills and the 6 stage skills (`skills/cmd-<stage>/`) are available.

[Codex uses progressive disclosure](https://developers.openai.com/codex/skills): it starts with each skill's `name` and `description`, chooses skills on demand, then loads the full `SKILL.md` only when selected.

## How it works

- `.codex-plugin/plugin.json` — Codex plugin manifest at the repo root. Points `skills` at `./skills/` and provides the metadata required by Codex.
- `.agents/plugins/marketplace.json` — marketplace entry declaring the repo root (`./`) as the plugin source.
- `skills/<name>/SKILL.md` — unchanged. Codex and Claude Code share the same `name` + `description` frontmatter format, so one file serves both platforms.

Personas in `agents/` stay Claude Code-specific.

## Commands

Each stage is one skill, `skills/cmd-<stage>/SKILL.md`, whose frontmatter `name` is the stage. Claude Code and Codex both read that one file. Type the stage where you would type the slash command in Claude Code:

| Claude Code | Codex |
|---|---|
| `/agent-skills:build #226` | `$agent-skills:build #226` |
| `/agent-skills:review issue #219, PR #290` | `$agent-skills:review issue #219, PR #290` |
| `/agent-skills:<stage> <arguments>` | `$agent-skills:<stage> <arguments>` |

Codex and Claude Code may start spec, plan, build and review by themselves, for example when helper output names the next stage. Only a person starts next and setup-workflow: their `agents/openai.yaml` turns off implicit invocation, and their frontmatter sets `disable-model-invocation`. When you add a stage, add it to `STAGES` in `scripts/validate-commands.js`, which checks each stage's name and flags.
