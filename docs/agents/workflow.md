# Workflow

This repo keeps its tasks in `tasks/todo.md` and its specs in `spec/`, as [spec/helpers-map.md](../../spec/helpers-map.md) says. This file holds what `agent-skills land` reads.

## Checks

`agent-skills land <pr>` runs each command below once, in this order, on the merge result of the PR branch and the tip of its base branch, and merges only when all of them pass. It runs them again only when the base branch moves before the merge.

- `uv run python -m unittest discover -s scripts/agent_skills/tests`
- `uvx ty@1.1.0 check scripts`
- `node scripts/validate-skills.js`
- `node scripts/validate-commands.js`
- `node scripts/validate-reference-links.js`
- `node scripts/validate-artifact-paths.js`
- `node scripts/validate-versions.js`
- `node scripts/run-evals.js --min-rank1 95`
