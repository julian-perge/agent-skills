# Build: start the review

The `/agent-skills:cmd-build` command reads this file when its pull request is open and no choice waits for the user. It applies in a repo whose `docs/agents/workflow.md` tracks tasks in GitHub Issues. The review steps are in `review-steps.md` in this folder, and `agent-skills brief review <pr>` prints them.

## Start the review subagent

Start the review as one subagent, so that the review does not come from the context that wrote the code. In Claude Code, use `subagent_type: "agent-skills:code-reviewer"`. Its prompt is:

1. The whole output of `agent-skills brief review <pr>`, which names the task issue, the PR, the spec and the standard, and holds the review steps.
2. "You are the reviewer subagent of the review steps above. Read the spec and the standard named above in full before you review. Review the PR branch across correctness, readability, architecture, security and performance."

## Finish the review

When the review subagent returns, this build session is the main session of the review steps. Do the steps that they give the main session, in their order, and end with the next stage's command. In an unattended run, also follow the Review, Merge, CI, Failed CI run and Land refused items of the `## Unattended run` section that `agent-skills brief review <pr>` prints. The build brief does not hold them.
