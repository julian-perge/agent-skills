# AGENTS.md

This file provides guidance to AI coding agents (Claude Code, Cursor, Copilot, Antigravity, etc.) when working with code in this repository.

> **Scope:** This file configures agents working on `julian-perge/agent-skills` itself, a fork of [`addyosmani/agent-skills`](https://github.com/addyosmani/agent-skills) that diverges on purpose. It is not meant to be copied into other projects or into a global agent configuration; the reusable assets are the skills in `skills/`, not this file.

## Repository Overview

A collection of skills for Claude.ai and Claude Code for senior software engineers. Skills are packaged instructions and scripts that extend Claude and your coding agents capabilities.

## OpenCode Integration

OpenCode uses a **skill-driven execution model** powered by the `skill` tool and this repository's `/skills` directory.

### Core Rules

- If a task matches a skill, you MUST invoke it
- Skills are located in `skills/<skill-name>/SKILL.md`
- Never implement directly if a skill applies
- Always follow the skill instructions exactly (do not partially apply them)

### Intent → Skill Mapping

The agent should automatically map user intent to skills:

- Underspecified ask → `interview-me`
- Vague idea → `idea-refine`
- Feature / new functionality → `spec-driven-development`, then `incremental-implementation`, `test-driven-development`
- Planning / breakdown → `planning-and-task-breakdown`
- Bug / failure / unexpected behavior → `test-driven-development` (a failing test that reproduces the bug comes first)
- Code review → `code-review-and-quality`
- Architecture decision / docs → `documentation-and-adrs`

### Lifecycle Mapping (Implicit Commands)

OpenCode does not support slash commands like `/spec` or `/plan`.

Instead, the agent must internally follow this lifecycle:

- DEFINE → `spec-driven-development`
- PLAN → `planning-and-task-breakdown`
- BUILD → `incremental-implementation` + `test-driven-development`
- REVIEW → `code-review-and-quality`

### Execution Model

For every request:

1. Determine if any skill applies (even 1% chance)
2. Invoke the appropriate skill using the `skill` tool
3. Follow the skill workflow strictly
4. Only proceed to implementation after required steps (spec, plan, etc.) are complete

### Anti-Rationalization

The following thoughts are incorrect and must be ignored:

- "This is too small for a skill"
- "I can just quickly implement this"
- "I’ll gather context first"

Correct behavior:

- Always check for and use skills first

This ensures OpenCode behaves similarly to Claude Code with full workflow enforcement.

## Orchestration: Personas, Skills, and Commands

This repo has three composable layers. They have different jobs and should not be confused:

- **Skills** (`skills/<name>/SKILL.md`) — workflows with steps and exit criteria. The *how*. Mandatory hops when an intent matches.
- **Personas** (`agents/<role>.md`) — roles with a perspective and an output format. The *who*.
- **Stage skills** (`skills/cmd-<stage>/SKILL.md`, offered as `/agent-skills:cmd-<stage>`) — user-facing entry points. The *when*. The orchestration layer.

Composition rule: **the user (or a slash command) is the orchestrator. Personas do not invoke other personas.** A persona may invoke skills.

The plugin has one reviewer persona, `code-reviewer`. The build and review stages start it as a subagent, so the review comes from a context that did not write the code. `agent-skills land <pr>` is the merge gate: it runs the checks of the repo and merges only when they pass. No command fans out to several personas. Do not build a "router" persona that decides which other persona to call; that's the job of slash commands and intent mapping.

See [docs/agents.md](docs/agents.md) for the decision matrix and [references/orchestration-patterns.md](references/orchestration-patterns.md) for the full pattern catalog.

**Claude Code interop:** the personas in `agents/` work as Claude Code subagents (auto-discovered from this plugin's `agents/` directory) and as Agent Teams teammates (referenced by name when spawning). Two platform constraints align with our rules: subagents cannot spawn other subagents, and teams cannot nest. Plugin agents silently ignore the `hooks`, `mcpServers`, and `permissionMode` frontmatter fields.

## Creating a New Skill

> **Before you start:** run the pre-flight checks in [CONTRIBUTING.md](CONTRIBUTING.md#before-proposing-a-new-skill), search the catalog, check open PRs (`gh pr list --repo julian-perge/agent-skills --state open`), confirm the idea fits [docs/skill-anatomy.md](docs/skill-anatomy.md), and justify the gap in your PR description. Most new-skill ideas overlap an existing skill or an open PR; prefer extending an existing skill over adding a near-duplicate. CONTRIBUTING.md is the single source of truth for this workflow.

Skills in this repo are markdown-first: each lives at `skills/<kebab-case-name>/SKILL.md` with YAML frontmatter (`name`, `description`) and follows the section anatomy (Overview, When to Use, Process, Common Rationalizations, Red Flags, Verification). Add a `scripts/` directory only when the skill ships runnable helpers; most skills are markdown only, and there are no per-skill zip packages.

For the full format, naming conventions, frontmatter rules, supporting-file thresholds, and writing principles, see [docs/skill-anatomy.md](docs/skill-anatomy.md), the single source of truth for skill structure. Do not restate that guidance here, link to it.

## Pull Requests and Upstream

PRs target `main` of this fork, `julian-perge/agent-skills`, which is the `origin` remote. Pass `--repo julian-perge/agent-skills` on every `gh` write, so it never lands on the parent repo `addyosmani/agent-skills`. This checkout has no `upstream` remote. To bring in upstream changes, add it with `git remote add upstream https://github.com/addyosmani/agent-skills.git`, then run `git fetch upstream && git merge upstream/main`.

Claude Code reads this plugin in place from this checkout, because the `addy-agent-skills` marketplace is a local directory: `claude plugin list --json` shows `"readFromFolder": "/Users/sweetjp/code/agent-skills"`. So a change to skills or hooks reaches the next session, or the current one after `/reload-plugins`, with no version bump and no `claude plugin update`. The `agent-skills` CLI in `bin/` also runs from this checkout. Change the version only for a release, in every manifest that `scripts/validate-versions.js` lists.

## Local Install

On Julian's Mac, Claude Code (a directory marketplace) and OpenCode (its `skills` path) read `~/code/agent-skills` in place, so an edit applies at the next session or after `/reload-plugins`. Codex installs a copy into `~/.codex/plugins/cache/agent-skills/`, so after an edit run `codex plugin add agent-skills@agent-skills` to copy it again.
