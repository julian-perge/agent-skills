---
name: cmd-review
description: "Conduct a five-axis code review: correctness, readability, architecture, security, performance. Use when the user types /agent-skills:cmd-review, or when helper output names /agent-skills:cmd-review for a pull request."
effort: high
---

Invoke the agent-skills:code-review-and-quality skill.

In a repo whose `docs/agents/workflow.md` tracks tasks in GitHub Issues, start with `agent-skills brief review <pr>`, which prints the task issue and names the spec and the standard, and read its whole output, with no `head` or `tail` (add `--full` for the whole PR body). Run tests with `agent-skills run --`.

Review the current changes (staged or recent commits) across all five axes:

1. **Correctness** — Does it match the spec? Edge cases handled? Tests adequate?
2. **Readability** — Clear names? Straightforward logic? Well-organized?
3. **Architecture** — Follows existing patterns? Clean boundaries? Right abstraction level?
4. **Security** — Input validated? Secrets safe? Auth checked?
5. **Performance** — No N+1 queries? No unbounded ops? (See `${CLAUDE_PLUGIN_ROOT}/references/performance-checklist.md`)

Categorize findings as Critical, Required, Optional, or Nit.
Output a structured review with specific file:line references and fix recommendations.

## In a repo that tracks tasks in GitHub Issues

Handle the findings with the steps in `${CLAUDE_PLUGIN_ROOT}/references/workflow/review-steps.md`. `agent-skills brief review <pr>` prints them, so its output holds them already. That file also covers a repo with no GitHub remote.

## In Codex

Codex loads this file as the skill `$agent-skills:cmd-review`. The text the user typed after it is `$ARGUMENTS`. The text the user typed after it is `$ARGUMENTS`. Read `${CLAUDE_PLUGIN_ROOT}` as the plugin root, which is two directories above this file. Read a skill name such as `agent-skills:incremental-implementation` as the Codex skill of the same name, and a command `/agent-skills:<name>` in helper output as `$agent-skills:<name>`. Keep the `/agent-skills:` form in text that you post to GitHub, because Claude Code sessions read it too. Where this file names a Claude Code tool that Codex does not have, do the same step with the closest Codex tool. For `AskUserQuestion`, ask the user in chat.
