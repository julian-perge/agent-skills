# Workflow

This repo keeps its tasks in `tasks/todo.md` and its specs in `spec/`, as [spec/helpers-map.md](../../spec/helpers-map.md) says. This file holds what `agent-skills land` reads.

## Checks

`agent-skills land <pr>` first waits for the CI checks of the head commit of the PR, as GitHub reports them in its status check rollup. A head commit with no CI checks passes at once when the repo has GitHub Actions off or no active workflow. Otherwise `land` waits up to 2 minutes for checks to appear, and passes when none do. `land` re-runs the failed GitHub Actions jobs once. It refuses a second failure on the same head, a failed check that it cannot re-run, and CI that does not finish within 30 minutes, and it names the failing checks with their URLs. Then it runs each command below once, in this order, on the merge result of the PR branch and the tip of its base branch, and merges only when all of them pass. It runs them again only when the base branch moves before the merge. The merge names the checked head commit, so a push during the gate stops the merge.

- `uv run python -m unittest discover -s scripts/agent_skills/tests`
- `uvx ty@1.1.0 check scripts`
- `node scripts/validate-skills.js`
- `node scripts/validate-commands.js`
- `node scripts/validate-reference-links.js`
- `node scripts/validate-artifact-paths.js`
- `node scripts/validate-versions.js`
- `node scripts/run-evals.js --min-rank1 95`
