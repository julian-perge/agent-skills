# agent-skills

This is the agent-skills project — a collection of production-grade engineering skills for AI coding agents.

> **Scope:** This file configures agents working on `julian-perge/agent-skills` itself, a fork of [`addyosmani/agent-skills`](https://github.com/addyosmani/agent-skills) that diverges on purpose, not other projects. Don't copy it into another project or a global agent configuration; the reusable assets are the skills in `skills/`.

@AGENTS.md

## Project Structure

```
skills/       → Core skills (SKILL.md per directory)
agents/       → Reusable agent personas (code-reviewer)
skills/cmd-*/ → Stage skills, offered as /agent-skills:cmd-spec, cmd-plan, cmd-build, cmd-review, cmd-next, cmd-setup-workflow
references/   → Supplementary checklists (testing, performance, security, accessibility, observability)
evals/        → Skill eval cases + framework (see evals/README.md)
docs/         → Setup guides for different tools
```

## Skills by Phase

**Define:** interview-me, idea-refine, spec-driven-development
**Plan:** planning-and-task-breakdown
**Build:** incremental-implementation, test-driven-development
**Review:** code-review-and-quality
**Ship:** documentation-and-adrs

## Conventions

- Every skill lives in `skills/<name>/SKILL.md`
- YAML frontmatter with `name` and `description` fields
- Description starts with what the skill does (third person), followed by trigger conditions ("Use when...")
- Every skill has: Overview, When to Use, Process, Common Rationalizations, Red Flags, Verification
- Shared references are in the root `references/` directory; the emerging convention for self-contained, distributable skills keeps a skill's own references inside `skills/<name>/references/`
- Supporting files only created when content exceeds 100 lines

## Contributing

Before adding a new skill or significantly reworking an existing one, run the pre-flight checks in [CONTRIBUTING.md](CONTRIBUTING.md#before-proposing-a-new-skill): search the catalog, check open PRs, confirm the idea fits [docs/skill-anatomy.md](docs/skill-anatomy.md), and justify the gap. Prefer extending an existing skill over adding a near-duplicate. CONTRIBUTING.md is the single source of truth for this workflow; do not restate its checklist here or elsewhere, link to it.

## Commands

- `npm test` — Not applicable (this is a documentation project)
- Validate: Check that all SKILL.md files have valid YAML frontmatter with name and description
- Evals: `node scripts/run-evals.js` — trigger/routing evals for every skill (CI); `--behavioral <skill>` for graded runs

## Pull Requests

PRs target `main` of this fork, `julian-perge/agent-skills`, which is the `origin` remote. Pass `--repo julian-perge/agent-skills` on every `gh` write, so it never lands on the parent repo `addyosmani/agent-skills`.

- This checkout has no `upstream` remote. To bring in upstream changes, add it with `git remote add upstream https://github.com/addyosmani/agent-skills.git`, then run `git fetch upstream && git merge upstream/main`. Expect conflicts in the files this fork edits on purpose, such as `skills/cmd-*/`, `.claude-plugin/marketplace.json`, `CLAUDE.md` and `AGENTS.md`.
- Claude Code reads this plugin in place from this checkout, because the `addy-agent-skills` marketplace is a local directory: `claude plugin list --json` shows `"readFromFolder": "/Users/sweetjp/code/agent-skills"`. So a change to skills or hooks reaches the next session, or the current one after `/reload-plugins`, with no version bump and no `claude plugin update`. The `agent-skills` CLI in `bin/` also runs from this checkout. Change the version only for a release, in every manifest that `scripts/validate-versions.js` lists.
- Prefer small, focused PRs over large refactors of widely shared files (for example, files under `scripts/`), because those collide with upstream merges.

## Boundaries

- Always: Run the CONTRIBUTING.md pre-flight checks before creating a new skill directory
- Always: Follow the skill-anatomy.md format for new skills
- Always: Pass `--repo julian-perge/agent-skills` on every `gh` write
- Never: Add skills that are vague advice instead of actionable processes
- Never: Duplicate content between skills — reference other skills instead
