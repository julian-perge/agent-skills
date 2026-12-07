---
name: cmd-plan
description: "Break work into small verifiable tasks with acceptance criteria and dependency ordering. Use when the user types /agent-skills:cmd-plan, or when helper output names /agent-skills:cmd-plan for an issue."
effort: high
---

Invoke the agent-skills:planning-and-task-breakdown skill.

In a repo whose `docs/agents/workflow.md` tracks tasks in GitHub Issues, start with `agent-skills brief plan <n>` and read its whole output, with no `head` or `tail` (add `--full` for all comments and sub-issues). End with the line that `agent-skills next-cmd build <n> --whole` prints. It builds the whole plan on one branch with one pull request. On the line before it, say that `/agent-skills:cmd-build one #<n>` builds one task per pull request instead.

Read the existing spec (SPEC.md or equivalent) and the relevant codebase sections. Then:

1. Enter plan mode — read only, no code changes
2. Identify the dependency graph between components
3. Slice work vertically (one complete path per task, not horizontal layers)
4. Write tasks with acceptance criteria and verification steps
5. Add checkpoints between phases
6. Present the plan for human review

Save the plan to tasks/plan.md and task list to tasks/todo.md.

If tasks/plan.md or tasks/todo.md already exists with unchecked tasks for different work, stop and ask before writing — never silently overwrite an incomplete plan.

## In Codex

Codex loads this file as the skill `$agent-skills:cmd-plan`. The text the user typed after it is `$ARGUMENTS`. The text the user typed after it is `$ARGUMENTS`. Read `${CLAUDE_PLUGIN_ROOT}` as the plugin root, which is two directories above this file. Read a skill name such as `agent-skills:incremental-implementation` as the Codex skill of the same name, and a command `/agent-skills:<name>` in helper output as `$agent-skills:<name>`. Keep the `/agent-skills:` form in text that you post to GitHub, because Claude Code sessions read it too. Where this file names a Claude Code tool that Codex does not have, do the same step with the closest Codex tool. For `AskUserQuestion`, ask the user in chat.
