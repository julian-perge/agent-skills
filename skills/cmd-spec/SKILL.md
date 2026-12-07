---
name: cmd-spec
description: "Start spec-driven development: write a structured specification before writing code. Use when the user types /agent-skills:cmd-spec, or when helper output names /agent-skills:cmd-spec for an issue."
effort: high
---

Invoke the agent-skills:spec-driven-development skill.

In a repo whose `docs/agents/workflow.md` tracks tasks in GitHub Issues, start with `agent-skills brief spec <n>` and read its whole output, with no `head` or `tail` (add `--full` for all comments and sub-issues). End with the line that `agent-skills next-cmd plan <n>` prints.

First check whether SPEC.md already exists in the project root — that decides which flow applies.

**New spec** (no SPEC.md, or the request is unrelated to what it describes): Begin by understanding what the user wants to build. Ask clarifying questions about:
1. The objective and target users
2. Core features and acceptance criteria
3. Tech stack preferences and constraints
4. Known boundaries (what to always do, ask first about, and never do)

Then generate a structured spec covering all six core areas: objective, commands, project structure, code style, testing strategy, and boundaries.

If the request bundles several independently testable capabilities, first propose a capability map (module ids, dependency direction, build order) per the skill's Phase 0 and get it approved, then spec each module in dependency order.

Save the spec as SPEC.md in the project root and confirm with the user before proceeding.

**Delta spec** (SPEC.md exists and this request is a change to what it describes): do not overwrite it — write a delta spec (e.g. SPEC-<change-slug>.md) covering only the change, per the skill's Spec Evolution section, and confirm with the user before proceeding.

## In Codex

Codex loads this file as the skill `$agent-skills:cmd-spec`. The text the user typed after it is `$ARGUMENTS`. The text the user typed after it is `$ARGUMENTS`. Read `${CLAUDE_PLUGIN_ROOT}` as the plugin root, which is two directories above this file. Read a skill name such as `agent-skills:incremental-implementation` as the Codex skill of the same name, and a command `/agent-skills:<name>` in helper output as `$agent-skills:<name>`. Keep the `/agent-skills:` form in text that you post to GitHub, because Claude Code sessions read it too. Where this file names a Claude Code tool that Codex does not have, do the same step with the closest Codex tool. For `AskUserQuestion`, ask the user in chat.
