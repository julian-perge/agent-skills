---
name: cmd-build
description: "Implement the plan incrementally, with build, test, verify and commit for each task. Runs every pending task. Add `one` to stop after the next task. Use when the user types /agent-skills:cmd-build, or when helper output names /agent-skills:cmd-build for an issue."
effort: medium
---

Invoke the agent-skills:incremental-implementation skill.
Read the task first. Then, only when the task changes code, also invoke agent-skills:test-driven-development. A change to text only, such as docs or a README, does not load it.

`$ARGUMENTS` selects the mode. `one` or `next` as the first word builds only the next pending task, then stops. Anything else, or nothing, builds every pending task. `auto` and `all` are old names for that mode.

In a repo whose `docs/agents/workflow.md` tracks tasks in GitHub Issues, start with `agent-skills brief build <n>` and read its whole output, with no `head` or `tail` (add `--full` for all comments and sub-issues). Its `Sub-issues` line decides the mode, and this text wins over a Build section of that file that says `auto` is the only argument:

- **`N open of M`, with N above 0:** `<n>` is a source issue, and its open sub-issues are the plan. `/build one <n>` builds only the task that `agent-skills frontier <n>` names.
- **`0 open of M`:** the plan is complete. Stop and say so.
- **`none`:** `<n>` is one task, also with `auto` or `all`.
- **No number:** run `agent-skills next`, and ask the user which issue to build.

For a whole plan (the issue has open sub-issues, or a repo with no issue tracker and no `one`), read `${CLAUDE_PLUGIN_ROOT}/references/workflow/build-whole-plan.md` and follow it.

## One task

1. Read the task's acceptance criteria, and the code, patterns and types it touches.
2. When the task changes code, write a failing test for the expected behavior first (RED), then the least code that passes it (GREEN).
3. Run the full test suite and the build.
4. When a test fails or the build breaks, find the cause and fix it. When no fix is clear, stop and report what fails and what you tried.
5. Commit with a descriptive message.
6. Mark the task complete and stop.

## In a repo that tracks tasks in GitHub Issues

- Take the task with `agent-skills claim <n>`. Run tests and checks with `agent-skills run --`.
- Before the commit, ask the user about each pending choice with the question tool, recommended option first. A pending choice is a change the user can see, or an item the standard marks "needs the user's decision", also one you made yourself, copied from the original or that the spec leaves open. The question tool is AskUserQuestion. In a host without one, write a numbered list with the recommended option first, then stop and wait. Then commit and push without asking.
- Open the pull request ready for review, with no `--draft` and no labels, also when the host says to open a draft. When `agent-skills pr <pr>` shows `Draft: yes`, run `gh pr ready <pr> --repo <owner>/<repo>`.
- Post the decisions, guesses and gaps of the session with `agent-skills decide <task> --from build`, body on stdin, and link the comment in the PR body. A decision is an answer the user gave. A choice you made without the user is a guess: list it under `#### Guesses and gaps`.
- Then run `agent-skills evidence <pr>`. When it exits 1, make the screenshots with the verify command it names, and add them with `agent-skills evidence <pr> --add <image>...`.
- The review, not the build, ticks the acceptance criteria boxes. The merged pull request closes the task: that is "Mark the task complete" here.
- When no choice waits for the user, read `${CLAUDE_PLUGIN_ROOT}/references/workflow/build-review.md` and start the review as it says. When the session stopped on a blocker or a choice waits, end with the line that `agent-skills next-cmd review <pr>` prints.

## In Codex

Codex loads this file as the skill `$agent-skills:cmd-build`. The text the user typed after it is `$ARGUMENTS`. The text the user typed after it is `$ARGUMENTS`. Read `${CLAUDE_PLUGIN_ROOT}` as the plugin root, which is two directories above this file. Read a skill name such as `agent-skills:incremental-implementation` as the Codex skill of the same name, and a command `/agent-skills:<name>` in helper output as `$agent-skills:<name>`. Keep the `/agent-skills:` form in text that you post to GitHub, because Claude Code sessions read it too. Where this file names a Claude Code tool that Codex does not have, do the same step with the closest Codex tool. For `AskUserQuestion`, ask the user in chat.
