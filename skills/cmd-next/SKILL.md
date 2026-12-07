---
name: cmd-next
description: "List what to do next in a repo that /agent-skills:cmd-setup-workflow set up in GitHub mode: PRs to review, tasks to build, and issues to spec, plan or refine, each with the /agent-skills command to paste. It changes nothing but the needs-triage label. Use when the user types /agent-skills:cmd-next."
disable-model-invocation: true
---

# What to do next

Run `agent-skills next` from the repository root and print its output unchanged. It lists the PRs to review, the tasks to build and the issues to plan, spec or refine, each with the `/agent-skills` command to paste.

The command reads the tracker and changes one thing only: it creates the `needs-triage` label in the repo, or resets its color and description. It adds no assignee or comment, and it checks out no branch.

When `agent-skills next` exits with code 2, print its message and stop. The rules for the groups, the frontier and the spec lookup are in `scripts/agent_skills/tracker.py` and its tests, not here.

## In Codex

Codex loads this file as the skill `$agent-skills:cmd-next`. The text the user typed after it is the arguments of this stage. Read `${CLAUDE_PLUGIN_ROOT}` as the plugin root, which is two directories above this file. Read a skill name such as `agent-skills:incremental-implementation` as the Codex skill of the same name, and a command `/agent-skills:<name>` in helper output as `$agent-skills:<name>`. Keep the `/agent-skills:` form in text that you post to GitHub, because Claude Code sessions read it too. Where this file names a Claude Code tool that Codex does not have, do the same step with the closest Codex tool. For `AskUserQuestion`, ask the user in chat.
