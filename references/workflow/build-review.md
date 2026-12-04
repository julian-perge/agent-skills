# Build: start the review

The `/agent-skills:build` command reads this file when its pull request is open and no choice waits for the user. It applies in a repo whose `docs/agents/workflow.md` tracks tasks in GitHub Issues.

## Start the review subagent

Start the review as one subagent. A subagent has a fresh context, so the review does not come from the context that wrote the code. In Claude Code, use `subagent_type: "agent-skills:code-reviewer"`. Its prompt is:

1. The whole output of `agent-skills brief review <pr>`, which names the task issue, the PR, the spec and the standard.
2. "Read the spec and the standard named above in full before you review."
3. The review rules: "Review the PR branch across correctness, readability, architecture, security and performance. Label each finding Critical, Required, Optional, Nit or FYI. Check each acceptance criterion of the task. A finding is yours to apply when it changes nothing the user can see, the standard does not mark it 'needs the user's decision', and its fix fits in one session. Apply each such finding, with your recommended option when it has several fixes. Run the checks with `agent-skills run --`, then commit and push. Do not ask the user anything. When you applied no finding and return no choice for the user, post the review decision after your last push with `agent-skills decide <task> --from review --pr <pr> --reviewer 'agent-skills:code-reviewer subagent'`, with the body on stdin: each applied finding with several fixes and the option you chose under `#### Guesses and gaps`, or 'No findings and no decisions.' Return: the URL of the decision comment, if you posted one; the findings you applied, with the option you chose when there were several; every other finding with `file:line`, what is wrong, what happens if it stays, and your recommended option; and the acceptance criteria that are met and not met."

## Finish the review

When the review subagent returns, finish the review in the build session:

1. Tick the met criteria with `agent-skills ac <task> --tick <list>`.
2. When the subagent returned choices, ask about each one with the question tool, apply the answers, run the checks, commit and push.
3. When the subagent returned choices or applied findings, it posted no decision, and neither it nor this session may post one, because both wrote code. Start one new `agent-skills:code-reviewer` subagent for the new head. Its prompt is the whole output of `agent-skills brief review <pr>`, the commits after the first review, and the decision body: each answer the user gave and its reason, then each applied finding with several fixes under `#### Guesses and gaps`. It reviews those commits. When it finds no Critical or Required finding, it posts the body with `agent-skills decide <task> --from review --pr <pr> --reviewer "agent-skills:code-reviewer subagent"`. Otherwise it returns its findings and posts nothing.
4. Fix the PR body lines that the fixes made false.
5. Run `agent-skills land <pr>`, as step 8 of `/agent-skills:review` says. `land` merges only a pull request whose review decision covers the change at its head, so a push after the decision needs a new review, unless the patch-id of the PR change is unchanged. The reviewer identity is recorded, not verified.
6. End with the next stage's command, as step 8 of `/agent-skills:review` says.
