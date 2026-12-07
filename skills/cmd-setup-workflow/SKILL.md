---
name: cmd-setup-workflow
description: "Set up this repo for the /agent-skills workflow (idea, interview, spec, plan, build, review), or migrate it there from an older skill plugin. Safe to re-run. Use when the user types /agent-skills:cmd-setup-workflow."
disable-model-invocation: true
---

# Setup agent-skills workflow

Give a repo the `agent-skills` stages with no other skill plugin in the loop. Tasks are GitHub issues with labels (the tracker mode of `planning-and-task-breakdown`), specs are files under `spec/`, and ADRs stay in `docs/adr/`.

This is a prompt-driven command. Explore, build a **gap table**, confirm, write, verify. The repo may be blank, half set up, or set up for an older skill plugin. Every artifact is classified, so a re-run changes only what is not **current**.

## Process

### 1. Preflight

Check where `agent-skills` is enabled: in the repo's `.claude/settings.local.json`, in the repo's `.claude/settings.json`, or in neither. The repo needs its own enable line, because the plugin can be off in `~/.claude/settings.json` and on only for this session (`claude --settings '{"enabledPlugins": {"agent-skills@addy-agent-skills": true}}'`). The gap table tracks it.

### 2. Explore

Read the repo. Do not assume.

- **Tracker**: `gh repo view --json nameWithOwner,isFork,hasIssuesEnabled,parent` and `gh label list`. A fork can have issues off. `.scratch/` with spec and ticket files means the repo tracks work in local files today.
- **Agent file**: which of `CLAUDE.md` and `AGENTS.md` exist, whether `CLAUDE.md` is only `@AGENTS.md`, and whether it holds a `## Workflow` block, an old `## Agent skills` block, or both.
- **`docs/agents/`**: which of `workflow.md`, `issue-tracker.md`, `triage-labels.md` and `domain.md` exist. Diff each old file against the seed of the plugin that wrote it to find the lines the repo's owner wrote. Those lines are **owner text** and must survive.
- **Convention evidence**: the last five merged PR titles and branch names (`gh pr list --state merged --limit 5`, `git branch -r`), `git log --oneline -15`, and any rule in a roadmap or parent issue about branches, PRs or reviews. These beat the defaults in the templates.
- **Verify command**: `package.json` scripts, `pyproject.toml`, `prek.toml`, `Makefile`, `justfile`, and any "Every task" or "Build" lines in the agent file.
- **Domain docs**: whether `GLOSSARY.md`, `docs/adr/` and `CODING_STANDARDS.md` exist. Create none of them.
- **Old workflow in live docs**: `rg -uu -n -e '/to-spec|/to-tickets|implement-spec|grill-with-docs|/wayfinder|/triage|/domain-modeling|\bcode-review([^-\w]|$)' AGENTS.md CLAUDE.md docs/agents` (skip the paths that do not exist). Also search code and scripts for helpers of the old flow, and report them without changing them.
- **Open wayfinder work**: `gh issue list --state open --label wayfinder:map` and any open `wayfinder:*` issue.

Build the gap table. One row per artifact, one state per row:

| Artifact | States |
|---|---|
| Agent file `## Workflow` block | missing, current, stale (an `## Agent skills` block still exists, or the block says "Read `docs/agents/workflow.md` before any `/agent-skills` command.", or it says "Read all of `docs/agents/workflow.md` before other work in this repo." with no "do not read that file in a stage") |
| Agent file `## Every task` verify line | missing, current |
| Claude Code loads `AGENTS.md` (`agent-skills doctor` does not exit 1) | missing, current |
| `docs/agents/workflow.md` | missing, current, stale (names old stage skills, names a stage command without its `cmd-` prefix such as `/agent-skills:build`, says specs live in issues, or has no rule that a stage ends by printing the next command with real values, or GitHub mode has no `## Helpers` section, or GitHub mode says "Report every guess and every gap you accepted" with no `agent-skills decide`, or says `tasks/plan.md` holds the plan's decisions, or GitHub mode has no rule about closing keywords under Reports, or its `auto` pull request does not close the source issue, or it says "`/agent-skills:build` reads one argument", or it has no `## Unattended run` section, or files mode has no `## Checks` section), foreign (owner-written, different shape) |
| `docs/agents/issue-tracker.md` | missing, current, stale (still has the triage, "When a skill says" or wayfinding sections, reads issues with raw `gh` where the seed names an `agent-skills` verb, or has a frontier query without the `ready-for-agent` condition) |
| `docs/agents/triage-labels.md`, `docs/agents/domain.md` | absent, present (to fold and delete) |
| `tasks/` in `.gitignore` | missing, current |
| `agent-skills` enabled in `.claude/settings.local.json`, and that file git-ignored | missing, current |
| The five labels on the tracker | missing (name them), current |
| Open wayfinder issues | none, found (list them) |

### 3. Ask

First print the gap table with one line of evidence per row. Then one `AskUserQuestion` call, up to four questions. Ask only what exploration left open. Recommended answer first.

- **Tracker mode**: GitHub issues (recommended when the remote is GitHub), or files (`tasks/todo.md`, the `agent-skills` default). A fork with issues off needs `gh repo edit --enable-issues` for the first answer. A repo that tracks work in `.scratch/` today has no recommended answer: ask.
- **No agent file**: create `AGENTS.md` plus a `CLAUDE.md` holding `@AGENTS.md` (recommended), or `CLAUDE.md` alone.
- **No verify command found, or several**: which single command proves a change? Offer the candidates found.
- **Unattended run**: the unit of a pause (one source issue in GitHub mode or one plan in file mode is recommended) and the subagent cap. Ask these two in a second call when the first one is full.
- **Open wayfinder issues found**: leave them and keep the older skill plugin enabled until they close (recommended), or convert them now. Converting means the user settles each open decision ticket with `/agent-skills:interview-me`, then runs `/agent-skills:cmd-spec` with a capability map. This command converts nothing itself.

### 4. Draft and confirm

Show every row that is not **current** as the exact edit: a diff for existing files, full text for new ones, and the name of each file to delete with the owner text it carries and where that text goes. Then ask with `AskUserQuestion`: write as shown (recommended), or change first. Write nothing until the user answers. This step is done when that answer is in.

### 5. Write

Rules for every edit: edit the existing file; update a block in place; keep owner text.

- **Agent file**: replace the whole `## Agent skills` block with the block below, or add the block when there is none.

  ```markdown
  ## Workflow

  - Tasks are tracked in GitHub Issues for <owner>/<repo>, with the `gh` CLI. `/agent-skills:cmd-plan` creates one sub-issue per task. `tasks/` is git-ignored scratch.
  - Specs are files at `spec/<issue>-<slug>.md`, not `SPEC.md`.
  - ADRs go in `docs/adr/`. Read `GLOSSARY.md` and `docs/adr/` (those that exist) before design work.
  - Start each `/agent-skills` stage with `agent-skills brief <stage> <n>`. It prints every rule of `docs/agents/workflow.md` that the stage needs, so do not read that file in a stage. Before other work in this repo, read all of `docs/agents/workflow.md`.
  ```

  Files mode: the first bullet becomes "Tasks are tracked in `tasks/todo.md`, and `tasks/` is committed." and the spec path is `spec/<slug>.md`.

  When `AGENTS.md` exists and `agent-skills doctor` exits 1, do what its message says: add a line `@AGENTS.md` near the top of `CLAUDE.md` (`@../AGENTS.md` in `.claude/CLAUDE.md`), outside any code block or HTML comment, or create `CLAUDE.md` with only that line. When a `CLAUDE.md` exists in the repo or in a parent folder, Claude Code reads it instead of `AGENTS.md`, so without the import it never loads the rules in `AGENTS.md`. When `CLAUDE.md` is a link to `AGENTS.md`, do not add the import, because the line would go into `AGENTS.md` itself.

  When the agent file has no verify line, add a `## Every task` section above `## Workflow` with one line naming the verify command. The verify command lives only in the agent file.
- **`docs/agents/workflow.md`**: seed from `${CLAUDE_PLUGIN_ROOT}/references/workflow/workflow-github.md` or `${CLAUDE_PLUGIN_ROOT}/references/workflow/workflow-files.md`. Replace the template defaults (branch names, PR title form, one PR per task or per spec) with the convention evidence. Under `## Checks`, write the verify command of the agent file, one list item per command. Under `## Evidence paths`, write the globs of the files that draw what the user sees and the command that takes a screenshot of the real product, or delete the section when the repo has nothing to look at. Ask the user when the repo does not show which paths these are. Under `## Unattended run`, fill the four values in angle brackets: the pause unit and the subagent cap from the answers of step 3, the CI line from `.github/workflows/` (no workflow that runs on a pull request means no CI), and the programs with a window from the verify command of `## Evidence paths` (none when that section is deleted). Change nothing else in a seeded file. For a **stale** or **foreign** file, rewrite these parts to the template's and keep the owner text, each rule under the stage it belongs to: the "The user types each stage" paragraph, the `## Helpers` section (GitHub mode), the stage table, the task body line and the `tasks/plan.md` line under Plan, the frontier, claim, `Closes` and verify lines and the review command under Build, the Review section, and the Reports section. Add the `## Checks` section, the `## Evidence paths` section (GitHub mode) and the `## Unattended run` section when the file has none, in the order of the template, and fill their values.
- **`docs/agents/issue-tracker.md`** (GitHub mode): when missing, seed from `${CLAUDE_PLUGIN_ROOT}/references/workflow/issue-tracker-github.md`. When stale, delete the sections "Pull requests as a triage surface", "When a skill says ..." and "Wayfinding operations", and keep their blocking, frontier and claim bullets under a `## Sub-issues and blocking` heading, with "map" reworded to "parent issue". Rewrite the Conventions bullets and the frontier and claim bullets from the seed, so reads use the `agent-skills` verbs and the frontier needs `ready-for-agent`. Keep owner text. Leave the wayfinding section in place when the user chose to keep open wayfinder issues.
- **`docs/agents/triage-labels.md` and `docs/agents/domain.md`**: move their owner text into `workflow.md` (label overrides under Labels, domain rules under Design), then delete both files. Keep `triage-labels.md` when the user chose to keep open wayfinder issues.
- **`.gitignore`** (GitHub mode): add `tasks/`.
- **`.claude/settings.local.json`**: merge `"enabledPlugins": {"agent-skills@addy-agent-skills": true}` into it, or create it with only that key. When `git check-ignore -q .claude/settings.local.json` fails, add `/.claude/settings.local.json` to `.gitignore`, below any rule that includes `.claude/` again, because the last matching rule wins.
- **Labels** (GitHub mode): `gh label create` for each missing one of `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`.
- **Old workflow in live docs**: swap each old stage skill for its stage in the template's table. Leave history (`docs/research/`, `docs/superpowers/`, `.superpowers/`, `.recall/`, closed tickets) alone.

### 6. Verify

Done when all eight hold. Run them; do not assume.

1. The old-workflow `rg` from step 2 returns no hit in live docs, except the files the user chose to keep for open wayfinder issues.
2. Every path named in the agent file's `## Workflow` block and linked from `workflow.md` exists, except `GLOSSARY.md`, `docs/adr/` and `spec/`, which appear when first used.
3. `git status --short` lists only the files this command meant to change.
4. GitHub mode: `gh repo view --json nameWithOwner` names the user's own repo, and every label exists.
5. `command -v agent-skills` prints a path, so the verbs that `workflow.md` names can run.
6. `jq '.enabledPlugins["agent-skills@addy-agent-skills"]' .claude/settings.local.json` prints `true`, and `git check-ignore -q .claude/settings.local.json` succeeds.
7. The Pause, Subagents, CI and Programs lines of `## Unattended run` hold no value in angle brackets.
8. GitHub mode: `agent-skills doctor` exits 0. Files mode: it exits 2 with the message that `next` does not support files mode, and not 1.

### 7. Done

Report one table: each artifact, and **written**, **deleted**, **left** or **declined**. Then:

- Existing `ready-for-agent` issues stay valid. Report the sections they lack, such as a verification line or a `Spec` line, and convert nothing.
- GitHub mode: tell the user that `/agent-skills:cmd-next` lists the PRs to review, the tasks to build and the issues to spec or plan, each with the command to paste.
- Name the open wayfinder issues, the old-flow helper scripts and any issue text that names an old skill. The user decides each one.
- Name the two unproven parts, for the user to dry-run on one small feature: `/agent-skills:cmd-plan` creating sub-issues, and `/agent-skills:cmd-build <source issue>` running every tracker task on one branch.
- Tell the user the last step, to do by hand after three issues pass through the new flow and no wayfinder issue is open: set the older skill plugin to `false` under `enabledPlugins` in the repo's `.claude/settings.json`. Say that it is unverified that a project-level `false` overrides a user-level `true`.
- Print the survey prompt from `${CLAUDE_PLUGIN_ROOT}/references/workflow/survey-prompt.md`.

## In Codex

Codex loads this file as the skill `$agent-skills:cmd-setup-workflow`. The text the user typed after it is the arguments of this stage. Read `${CLAUDE_PLUGIN_ROOT}` as the plugin root, which is two directories above this file. Read a skill name such as `agent-skills:incremental-implementation` as the Codex skill of the same name, and a command `/agent-skills:<name>` in helper output as `$agent-skills:<name>`. Keep the `/agent-skills:` form in text that you post to GitHub, because Claude Code sessions read it too. Where this file names a Claude Code tool that Codex does not have, do the same step with the closest Codex tool. For `AskUserQuestion`, ask the user in chat.
