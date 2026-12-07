---
name: "source-command-review"
description: "Conduct a five-axis code review — correctness, readability, architecture, security, performance"
---

# source-command-review

Use this skill when the user asks to run the migrated source command `review`.

## Command Template

Invoke the agent-skills:code-review-and-quality skill.

In a repo whose `docs/agents/workflow.md` tracks tasks in GitHub Issues, start with `agent-skills brief review <pr>`, which prints the task issue and names the spec and the standard, and read its whole output, with no `head` or `tail` (add `--full` for the whole PR body). Run tests with `agent-skills run --`.

Review the current changes (staged or recent commits) across all five axes:

1. **Correctness** — Does it match the spec? Edge cases handled? Tests adequate?
2. **Readability** — Clear names? Straightforward logic? Well-organized?
3. **Architecture** — Follows existing patterns? Clean boundaries? Right abstraction level?
4. **Security** — Input validated? Secrets safe? Auth checked?
5. **Performance** — No N+1 queries? No unbounded ops? (See references/performance-checklist.md)

Categorize findings as Critical, Required, Optional, or Nit.
Output a structured review with specific file:line references and fix recommendations.

## In a repo that tracks tasks in GitHub Issues

Handle the findings with the steps in `${CLAUDE_PLUGIN_ROOT}/references/workflow/review-steps.md`. `agent-skills brief review <pr>` prints them, so its output holds them already. That file also covers a repo with no GitHub remote.
