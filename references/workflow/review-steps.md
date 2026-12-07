# Review: handle the findings

`/agent-skills:cmd-review` and `agent-skills brief review <pr>` take the steps of a review from this file, and no other file copies them. They apply in a repo whose `docs/agents/workflow.md` tracks tasks in GitHub Issues. A repo with no GitHub remote changes some steps, as the last section says.

## Terms

- A finding is **yours to apply** when it changes nothing the user can see, the standard does not mark it "needs the user's decision", and its fix fits in this session. Apply it with its one reasonable fix, or with your recommended option when it has several fixes.
- Every other finding is a **choice**.
- The **question tool** is AskUserQuestion. In a host without one, write a numbered list with the recommended option first, then stop and wait.
- An **unattended run** follows the `## Unattended run` section of `docs/agents/workflow.md`. Nobody answers questions in it.

## Who does which step

- **A review session that the user started with `/agent-skills:cmd-review`:** it does every step.
- **A reviewer subagent:** the build session or the main session of an unattended run starts it as one `agent-skills:code-reviewer` subagent, with the whole output of `agent-skills brief review <pr>`. It does steps 1 to 7 and asks the user nothing. It never runs `agent-skills land` and never merges. It ends with the report that the paragraph after the steps names.
- **The main session that started the reviewer subagent:** it asks the user about the choices that the subagent returns, applies the answers, does step 7 for the commits it pushes, starts a new reviewer subagent when step 6 says so, and does step 8. It does not post the review decision itself, because it wrote the code.

## Steps

1. Label each finding Critical, Required, Optional, Nit or FYI, and mark it as yours to apply or a choice. Check each acceptance criterion of the task. A criterion that is not met is a finding. Run `agent-skills evidence <pr>`. Exit 1 is a Required finding that is yours to apply: make the screenshots with the verify command it names, and add them with `agent-skills evidence <pr> --add <image>...`.
2. Apply every finding that is yours to apply, at every severity. Run the checks with `agent-skills run --`. Commit and push without asking.
3. Ask about every other finding with the question tool, one question per finding and at most 4 per call. Each question says where the finding is (`file:line`), what is wrong and what happens if it stays. Put the recommended option first. Give a finding that is too large for this session the option "File a follow-up issue".
   - **Reviewer subagent outside an unattended run:** do not ask. Return each choice with `file:line`, what is wrong, what happens if it stays and your recommended option. The main session asks the user, applies the answers, runs the checks, commits and pushes.
   - **Unattended run:** nobody answers, so take the option you recommend for each choice and apply it in step 4. Post each such choice and the option you took under `#### Guesses and gaps` of the decision comment, so the user can revert it. File a choice that is too large for this session as a follow-up issue.
4. Apply the answers. Run the checks. Commit and push, unless the user chose otherwise.
5. Tick each acceptance criterion that step 1 found met: run `agent-skills ac <task> --tick <list>`.
6. Post the review decision with `agent-skills decide <issue> --from review --pr <pr> --reviewer <text>`, with the body on stdin: each answer the user gave and its reason, then the guesses and gaps you accepted under `#### Guesses and gaps`. List there each finding from step 2 or 4 that had more than one fix, with the option you applied, so the user can revert it. Post on the task issue, or on the source issue when later tasks need the decision. When the session has nothing to record, post "No findings and no decisions.", because `agent-skills land` merges only a pull request that has this comment. When the pull request closes no issue, post on the pull request itself: `agent-skills decide <pr> --from review --pr <pr> --reviewer <text>`.
   - The decision comes from a reviewer that did not write the code at the PR head, and `--reviewer` names it. The comment records the PR head and the reviewer. The reviewer identity is recorded, not verified.
   - A reviewer that committed no fix in step 2 or 4 and returns no choice posts the decision itself: a review session with `--reviewer "/agent-skills:cmd-review session"`, a reviewer subagent with `--reviewer "agent-skills:code-reviewer subagent"`.
   - A reviewer subagent that returns choices posts no decision, because the main session still applies the answers. The main session adds each answer and its reason to the decision body, and starts the new subagent that the next item names, also when the answers changed no code.
   - A reviewer that committed fixes wrote part of the code, so it posts no decision. A review session starts one new `agent-skills:code-reviewer` subagent. A reviewer subagent returns the decision body instead, and the main session starts the new subagent, because a subagent cannot start one. The new subagent gets the whole output of `agent-skills brief review <pr>`, the commits after the first review and the decision body. It reviews those commits. When it finds no Critical or Required finding, it posts the body with `--reviewer "agent-skills:code-reviewer subagent"`. Otherwise it returns its findings, posts nothing, and its findings go through these steps again.
   - A push after the decision needs a new review and a new decision, unless the patch-id of the PR change is unchanged. `agent-skills land` refuses a decision whose `Reviewed head:` has a different change.
7. Fix each line of the PR body that the fixes made false. Add a line that links the decision comment.
8. Only the review session or the main session does this step. When the review passes and its findings are fixed, run `agent-skills land <pr>` on the PR branch, without asking. It waits for CI, runs the checks of the repo, merges the pull request, moves the checkout to the base branch and deletes the PR branch. It exits 1 and merges nothing when its gate fails: fix what it names and run it again, or stop and report the reasons when a fix is not yours to apply. Exit 2 with "is merged, but the checkout is not synced" means the merge is done: report the message, and do not run `land` again. In a linked worktree, `land` removes the worktree, so change to the folder it names before the next command. Do not run `gh pr merge` yourself. When a choice still waits for the user, do not land. Then print the next stage's command as the last line.

A reviewer subagent returns this report: the URL of the decision comment, or the decision body when it posted none; each finding it applied, with the option it chose when there were several; each choice it did not apply, as step 3 says; and the acceptance criteria that are met and not met.

## In a repo with no GitHub remote

There is no pull request, so start with `agent-skills brief review` with no number, and review the branch against its base branch. Commit each fix on the branch and push nothing.

- Skip `agent-skills evidence`, `agent-skills ac` and step 7. Write the acceptance criteria that are met and not met into the decision body.
- A finding that nobody applied goes into the decision body or the report of the reviewer, not into a follow-up issue.
- The reviewer records the review decision with `agent-skills decide --from review --local --reviewer <text>`, with the body on stdin. It commits the decision to a file on the branch, under the same rule: the reviewer did not write the code at the branch head.
- When `docs/agents/workflow.md` allows the merge, the main session lands the branch with `agent-skills land --local`, which merges the branch into its base branch and pushes nothing. A subagent never runs it.
