import dataclasses
import io
import json
import os
import sys
import tempfile
import unittest
from collections.abc import Callable, Sequence
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from agent_skills import cli, land
from agent_skills.github import LAND_QUERY, GitHub, parse_worktrees
from fakes import check_run, ci_rollup, fixture_text, names_repo, status_context
from gitrepo import URL, RealGit, commit, git, hermetic, new_origin

URCHIN = "julian-perge/urchin"
HEAD = "6baf62c2ba12fbdb9f53609af6710f6bcfa45b55"
BRANCH = "fix/227-inventory-doll"
REVIEWER = "agent-skills:code-reviewer subagent"


def decision(head: str | None, reviewer: str | None = REVIEWER) -> str:
    lines = [f"Reviewed head: {head}"] * (head is not None) + [f"Reviewer: {reviewer}"] * (
        reviewer is not None
    )
    return (
        "### Decisions from the review of PR #326\n\n"
        + "".join(f"{line}\n" for line in lines)
        + "\n- No findings."
    )


DECISION = decision(HEAD)
OPEN = land.LandPull(
    326, "Place the doll", base="main", head=BRANCH, head_commit=HEAD, comments=(DECISION,)
)
NO_EVIDENCE = land.Evidence(configured=False)
GATE = "docs/agents/workflow.md"
NO_CI = ci_rollup()


def workflow(items: str) -> str:
    return f"# Workflow\n\n## Checks\n\n{items}"


def refusals(
    pull: land.LandPull = OPEN,
    branch: str = BRANCH,
    commit: str = HEAD,
    dirty: bool = False,
    found: land.Evidence = NO_EVIDENCE,
    commands: tuple[str, ...] = ("just gut",),
) -> list[str]:
    return land.refusals(pull, branch, commit, dirty, found, commands)


def changed(**fields: object) -> land.LandPull:
    return dataclasses.replace(OPEN, **fields)


def check_item(path: Path, code: int) -> str:
    """A list item for `## Checks` that writes its working directory to a marker file.

    It exits with `code`.
    """
    return (
        f'- `{sys.executable} -c "import os, pathlib, sys; '
        f'pathlib.Path({str(path)!r}).write_text(os.getcwd()); sys.exit({code})"`\n'
    )


class RefusalsTest(unittest.TestCase):
    def test_a_ready_pull_request_has_none(self) -> None:
        self.assertEqual(refusals(), [])

    def test_a_merged_pull_request_gives_only_that_reason(self) -> None:
        self.assertEqual(
            refusals(changed(state="MERGED", comments=()), branch="main"),
            ["the pull request is merged."],
        )

    def test_a_draft(self) -> None:
        self.assertEqual(refusals(changed(draft=True)), ["the pull request is a draft."])

    def test_another_branch(self) -> None:
        self.assertEqual(
            refusals(branch="main"),
            [f"this checkout is on main, not on the PR branch {BRANCH}. Run `gh pr checkout 326`."],
        )

    def test_a_commit_that_is_not_the_head_of_the_pull_request(self) -> None:
        self.assertEqual(
            refusals(commit="1234567890abcdef"),
            [
                (
                    "HEAD is 12345678 and the pull request is at 6baf62c2. Push or pull until "
                    "they are the same commit."
                )
            ],
        )

    def test_a_tree_with_changes(self) -> None:
        self.assertEqual(
            refusals(dirty=True),
            ["the working tree has changes. Commit and push them, or stash them."],
        )

    def test_merge_conflicts(self) -> None:
        self.assertEqual(
            refusals(changed(mergeable="CONFLICTING")),
            ["the pull request has merge conflicts with main."],
        )

    def test_an_unknown_merge_state(self) -> None:
        self.assertIn("has not worked out yet", refusals(changed(mergeable="UNKNOWN"))[0])

    def test_no_review_decision_comment(self) -> None:
        reasons = refusals(
            changed(
                comments=(
                    "### Decisions from the build of #227\n\n- a",
                    "### Decisions from the review of PR #32\n\n- b",
                )
            )
        )
        self.assertEqual(
            reasons,
            [
                (
                    "no review decision comment names PR #326 on the pull request, on an "
                    "issue it closes or on the parent of one. "
                    "The review posts it with `agent-skills decide <issue or PR> --from "
                    "review --pr 326 --reviewer <reviewer>`."
                )
            ],
        )

    def test_a_review_decision_without_its_two_lines(self) -> None:
        cases = (
            (decision(None), "no `Reviewed head:` line"),
            (decision(HEAD, None), "no `Reviewer:` line"),
            (decision(None, None), "no `Reviewed head:` line and no `Reviewer:` line"),
            (decision(HEAD[:8]), "no `Reviewed head:` line"),
        )
        for body, missing in cases:
            with self.subTest(body=body):
                self.assertEqual(
                    refusals(changed(comments=(body,))),
                    [
                        (
                            f"the newest review decision comment of PR #326 has {missing}. "
                            f"The reviewer posts the decision again with "
                            "`agent-skills decide <issue or PR> --from review --pr 326 "
                            "--reviewer <reviewer>`, which writes both lines."
                        )
                    ],
                )

    def test_only_the_newest_review_decision_counts(self) -> None:
        self.assertIn(
            "has no `Reviewer:` line",
            refusals(changed(comments=(DECISION, decision(HEAD, None))))[0],
        )
        self.assertEqual(refusals(changed(comments=(decision(HEAD, None), DECISION))), [])

    def test_a_stale_review_is_a_reason_only_when_the_comment_is_whole(self) -> None:
        stale = ["the review covers 11111111, but the PR head is 6baf62c2 and its change differs."]
        self.assertEqual(
            land.refusals(OPEN, BRANCH, HEAD, False, NO_EVIDENCE, ("just gut",), stale=stale),
            stale,
        )
        self.assertEqual(
            len(
                land.refusals(
                    changed(comments=()),
                    BRANCH,
                    HEAD,
                    False,
                    NO_EVIDENCE,
                    ("just gut",),
                    stale=stale,
                )
            ),
            1,
        )

    def test_only_a_whole_first_line_is_a_review_decision(self) -> None:
        for body in (
            "### Decisions from the review of PR #3260",
            "### Decisions from the review of PR #326 are not made yet",
            "Decisions pending. Later: decisions from the review of PR #326",
            "Notes\n### Decisions from the review of PR #326",
        ):
            with self.subTest(body=body):
                self.assertIsNone(land.review_decision(326, [body]))
        for body in (
            DECISION,
            "**Decisions from the review of PR #326**\n\n- a",
            "decisions from the review of pr #326",
        ):
            with self.subTest(body=body):
                self.assertEqual(land.review_decision(326, [body]), body)

    def test_missing_evidence(self) -> None:
        reasons = refusals(
            found=land.Evidence(True, ("scenes/a.tscn",), 0, "the verify-urchin skill")
        )
        self.assertEqual(
            reasons,
            [
                (
                    "it changes 1 evidence path (scenes/a.tscn), and its body has no `## "
                    "Verification` section with an image. "
                    "Make the screenshots with the verify-urchin skill. Then run "
                    "`agent-skills evidence 326 --add <image>...`."
                )
            ],
        )

    def test_no_check_command(self) -> None:
        self.assertEqual(
            refusals(commands=()),
            [
                (
                    "docs/agents/workflow.md has no `## Checks` heading with a command, so "
                    "the checks of the repo cannot run."
                )
            ],
        )

    def test_every_reason_is_listed(self) -> None:
        self.assertEqual(
            len(
                refusals(
                    changed(draft=True, mergeable="CONFLICTING", comments=()),
                    dirty=True,
                    commands=(),
                )
            ),
            5,
        )


class WorktreesTest(unittest.TestCase):
    def test_the_main_worktree_is_first_and_a_detached_one_has_no_branch(self) -> None:
        porcelain = (
            "worktree /home/j/code/urchin\nHEAD 2521519\nbranch refs/heads/main\n\n"
            "worktree /home/j/code/urchin/.claude/worktrees/a b\nHEAD 6baf62c\nbranch "
            "refs/heads/fix/227-inventory-doll\n\n"
            "worktree /tmp/x\nHEAD 1111111\ndetached\n"
        )
        self.assertEqual(
            parse_worktrees(porcelain),
            [
                ("/home/j/code/urchin", "main"),
                ("/home/j/code/urchin/.claude/worktrees/a b", BRANCH),
                ("/tmp/x", None),
            ],
        )


class LandCase(unittest.TestCase):
    """Runs `land` with real git.

    It uses a bare origin, a clone on the PR branch, and a fake gh whose merge really merges on the
    origin.
    """

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        env = hermetic(TMPDIR=str(self.folder))
        env.start()
        self.addCleanup(env.stop)
        self.marker = self.folder / "check-ran"
        self.origin, self.work = new_origin(
            self.folder, {**self.base_files(), "app.txt": "one\n", ".gitignore": "ignored.env\n"}
        )
        git(self.work, "switch", "-q", "-c", BRANCH)
        self.head = commit(
            self.work, {"app.txt": "two\n", **self.branch_files()}, "fix: the app (#227)"
        )
        git(self.work, "push", "-q", "-u", "origin", BRANCH)
        self.addCleanup(os.chdir, str(Path.cwd()))
        os.chdir(self.work)

    def base_files(self) -> dict[str, str]:
        return {GATE: workflow(self.check("check-ran"))}

    def branch_files(self) -> dict[str, str]:
        return {}

    def check(self, marker: str, code: int = 0) -> str:
        return check_item(self.folder / marker, code)

    def pull(self, **changes: object) -> str:
        data = json.loads(fixture_text("land-urchin-326.json"))
        files = {"totalCount": 1, "nodes": [{"path": "app.txt"}]}
        pull = {
            "state": "OPEN",
            "mergeable": "MERGEABLE",
            "headRefName": BRANCH,
            "headRefOid": self.head,
            "files": files,
            "body": "Closes #227\n",
            "comments": self.comments(decision(self.head)),
            **changes,
        }
        data["data"]["repository"]["pullRequest"].update(pull)
        return json.dumps(data)

    def comments(self, *bodies: str) -> dict[str, object]:
        """Comments that are newer than every comment of the fixture."""
        return {
            "nodes": [
                {"body": body, "createdAt": f"2026-11-23T{10 + index:02}:00:00Z"}
                for index, body in enumerate(bodies)
            ]
        }

    def merge_on_origin(self) -> None:
        side = self.folder / "merger"
        if not side.exists():
            git(self.folder, "clone", "-q", str(self.origin), str(side))
        git(side, "fetch", "-q", "origin")
        git(side, "switch", "-q", "main")
        git(side, "merge", "-q", "--no-ff", f"origin/{BRANCH}", "-m", "Merge pull request #326")
        git(side, "push", "-q", "origin", "main")
        git(side, "push", "-q", "origin", "--delete", BRANCH)

    def push_to_main(self) -> None:
        side = self.folder / "other"
        git(self.folder, "clone", "-q", str(self.origin), str(side))
        commit(side, {"other.txt": "x\n"}, "feat: another change")
        git(side, "push", "-q", "origin", "main")

    def runner(
        self,
        *pulls: str,
        merges: bool = True,
        ci: Sequence[str] = (NO_CI,),
        workflows: str | None = None,
    ) -> RealGit:
        runner = RealGit(self.merge_on_origin if merges else None)
        self.queue_ci(runner, ci, workflows)
        for pull in pulls or (self.pull(),):
            runner.gh.on("gh", "api", "graphql", stdout=pull)
        return runner

    def land(self, runner: RealGit | None = None) -> tuple[int, str, str, RealGit]:
        runner = runner or self.merging()
        out, err = io.StringIO(), io.StringIO()
        with (
            redirect_stdout(out),
            redirect_stderr(err),
            mock.patch("agent_skills.cli.time.sleep") as self.sleep,
        ):
            code = cli.main(["--repo", URCHIN, "land", "326"], runner)
        return code, out.getvalue(), err.getvalue(), runner

    def queue_ci(self, runner: RealGit, reads: Sequence[str], workflows: str | None) -> None:
        for read in reads:
            runner.gh.on("gh", "api", "graphql", f"oid={self.head}", stdout=read)
        runner.gh.on(
            "gh",
            "api",
            f"repos/{URCHIN}/actions/permissions",
            stdout="false\n" if workflows is None else "true\n",
        )
        if workflows is not None:
            runner.gh.on("gh", "api", f"repos/{URCHIN}/actions/workflows", stdout=workflows)

    def merging(
        self,
        *pulls: str,
        on_merge: Callable[[], object] | None = None,
        ci: Sequence[str] = (NO_CI,),
        workflows: str | None = None,
    ) -> RealGit:
        """A runner whose gh merges on the origin and runs `on_merge` after that.

        Then it reports the pull request as merged.
        """

        def merge() -> None:
            self.merge_on_origin()
            if on_merge:
                on_merge()

        runner = RealGit(merge)
        self.queue_ci(runner, ci, workflows)
        for pull in pulls or (self.pull(),):
            runner.gh.on("gh", "api", "graphql", stdout=pull)
        runner.gh.on("gh", "pr", "merge").on("gh", "pr", "view", stdout="MERGED\n")
        return runner

    def merged(self, runner: RealGit) -> bool:
        return any(call[:3] == ["gh", "pr", "merge"] for call in runner.calls)

    def branches(self, repo: Path, *args: str) -> list[str]:
        return git(repo, "branch", "--format=%(refname:short)", *args).split()

    def assert_refused(
        self, reason: str, runner: RealGit | None = None, branch: str = BRANCH
    ) -> str:
        """Exit 1 with the reason, and nothing ran or changed.

        There was no check and no merge, and both repos are as they were.
        """
        code, out, err, runner = self.land(runner)
        self.assertEqual((code, out), (1, ""))
        self.assertIn("Not landed: PR #326", err.splitlines())
        self.assertIn(f"- {reason}", err)
        self.assertFalse(self.marker.exists())
        self.assertFalse(self.merged(runner))
        self.assertEqual(git(self.work, "branch", "--show-current"), branch)
        self.assertEqual(git(self.origin, "rev-parse", BRANCH), self.head)
        return err


class LandVerbTest(LandCase):
    def test_a_clean_pull_request_merges_and_the_checkout_ends_on_the_base_branch(self) -> None:
        code, out, err, runner = self.land()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.marker.read_text(), str(self.work))
        merge = git(self.origin, "rev-parse", "main")
        self.assertEqual(git(self.work, "branch", "--show-current"), "main")
        self.assertEqual(git(self.work, "rev-parse", "HEAD"), merge)
        self.assertEqual(git(self.work, "log", "-1", "--format=%s"), "Merge pull request #326")
        self.assertEqual(self.branches(self.work, "--all"), ["main", "origin", "origin/main"])
        self.assertEqual(git(self.work, "status", "--porcelain"), "")
        self.assertIn(
            [
                "gh",
                "pr",
                "merge",
                "326",
                "--repo",
                URCHIN,
                "--merge",
                "--delete-branch",
                "--match-head-commit",
                self.head,
            ],
            runner.calls,
        )
        self.assertTrue(
            out.endswith(
                "Landed PR #326 into main: https://github.com/julian-perge/urchin/pull/326\n"
                f"This checkout is on main at {merge[:7]}.\nDeleted the local branch {BRANCH}.\n"
            )
        )
        self.assertTrue(all(names_repo(call, URCHIN) for call in runner.gh_calls()))

    def test_the_checks_run_in_the_repo_root(self) -> None:
        (self.work / "sub").mkdir()
        os.chdir(self.work / "sub")
        code, _, _, _ = self.land()
        self.assertEqual(code, 0)
        self.assertEqual(self.marker.read_text(), str(self.work))

    def test_a_draft_is_refused(self) -> None:
        self.assert_refused("the pull request is a draft.", self.runner(self.pull(isDraft=True)))

    def test_a_merged_pull_request_is_refused(self) -> None:
        err = self.assert_refused(
            "the pull request is merged.", self.runner(self.pull(state="MERGED"))
        )
        self.assertEqual(len(err.splitlines()), 2)

    def test_a_checkout_on_another_branch_is_refused(self) -> None:
        git(self.work, "switch", "-q", "main")
        self.assert_refused(
            f"this checkout is on main, not on the PR branch {BRANCH}.", branch="main"
        )

    def test_a_checkout_that_is_not_at_the_head_of_the_pull_request_is_refused(self) -> None:
        self.assert_refused(
            f"HEAD is {self.head[:8]} and the pull request is at 11111111.",
            self.runner(self.pull(headRefOid="1" * 40)),
        )

    def test_a_changed_tracked_file_is_refused(self) -> None:
        (self.work / "app.txt").write_text("not committed\n")
        self.assert_refused("the working tree has changes.")

    def test_a_branch_that_conflicts_with_its_base_is_refused_before_any_check(self) -> None:
        side = self.folder / "other"
        git(self.folder, "clone", "-q", str(self.origin), str(side))
        tip = commit(side, {"app.txt": "conflict\n"}, "feat: another change to the app")
        git(side, "push", "-q", "origin", "main")
        self.assert_refused(
            f"{BRANCH} does not merge cleanly into main at {tip[:8]} (CONFLICT (content): Merge "
            f"conflict in app.txt). Run `git merge origin/main` on the PR branch, fix the "
            f"conflicts, push, and run the command again."
        )
        self.assertEqual(len(parse_worktrees(git(self.work, "worktree", "list", "--porcelain"))), 1)

    def test_merge_conflicts_are_refused(self) -> None:
        self.assert_refused(
            "the pull request has merge conflicts with main.",
            self.runner(self.pull(mergeable="CONFLICTING")),
        )

    def test_an_unknown_merge_state_is_read_5_times_and_then_refused(self) -> None:
        runner = self.runner(*[self.pull(mergeable="UNKNOWN")] * 5)
        self.assert_refused(
            "GitHub has not worked out yet whether the pull request merges cleanly.", runner
        )
        self.assertEqual(len(runner.gh_calls()), 5)
        self.assertEqual(self.sleep.call_args_list, [mock.call(2)] * 4)

    def test_an_unknown_merge_state_that_settles_goes_on(self) -> None:
        code, _, _, _runner = self.land(self.merging(self.pull(mergeable="UNKNOWN"), self.pull()))
        self.assertEqual(code, 0)
        self.sleep.assert_called_once_with(2)

    def test_no_review_decision_comment_is_refused(self) -> None:
        issue = {
            "comments": self.comments("### Decisions from the build of #227\n\n- a"),
            "parent": None,
        }
        self.assert_refused(
            "no review decision comment names PR #326",
            self.runner(
                self.pull(comments=self.comments(), closingIssuesReferences={"nodes": [issue]})
            ),
        )

    def test_a_decision_comment_on_the_parent_issue_counts(self) -> None:
        issue = {
            "comments": self.comments(),
            "parent": {"comments": self.comments(decision(self.head))},
        }
        code, _, _, runner = self.land(
            self.merging(
                self.pull(comments=self.comments(), closingIssuesReferences={"nodes": [issue]})
            )
        )
        self.assertEqual(code, 0)
        self.assertTrue(self.merged(runner))

    def test_a_decision_comment_on_the_pull_request_itself_counts(self) -> None:
        pull = self.pull(
            closingIssuesReferences={"nodes": []}, comments=self.comments(decision(self.head))
        )
        code, _, _, runner = self.land(self.merging(pull))
        self.assertEqual(code, 0)
        self.assertTrue(self.merged(runner))

    def test_a_merge_that_github_refuses_leaves_the_checkout_alone(self) -> None:
        runner = self.runner(merges=False)
        runner.gh.on(
            "gh",
            "pr",
            "merge",
            returncode=1,
            stderr="Pull request is not mergeable: the base branch policy prohibits the merge.",
        )
        runner.gh.on("gh", "pr", "view", stdout="OPEN\n")
        code, _, err, _ = self.land(runner)
        self.assertEqual(code, 2)
        self.assertIn("gh failed: Pull request is not mergeable", err)
        self.assertEqual(git(self.work, "branch", "--show-current"), BRANCH)
        self.assertEqual(git(self.origin, "rev-parse", BRANCH), self.head)

    def test_a_merge_that_is_done_although_gh_fails_still_syncs(self) -> None:
        runner = self.runner()
        runner.gh.on("gh", "pr", "merge", returncode=1, stderr="failed to delete remote branch").on(
            "gh", "pr", "view", stdout="MERGED\n"
        )
        code, _out, err, _ = self.land(runner)
        self.assertEqual(code, 0)
        self.assertIn(
            (
                "Note: gh reported a problem after the merge: gh failed: failed to delete "
                "remote branch\n"
            ),
            err,
        )
        self.assertEqual(git(self.work, "branch", "--show-current"), "main")
        self.assertEqual(self.branches(self.work), ["main"])

    def test_a_local_base_branch_with_commits_of_its_own_is_refused(self) -> None:
        git(self.work, "switch", "-q", "main")
        commit(self.work, {"local.txt": "only here\n"}, "wip: not pushed")
        git(self.work, "switch", "-q", BRANCH)
        self.assert_refused(
            "the local branch main has 1 commit that the merge will not hold, so it "
            "cannot be fast-forwarded after the merge."
        )

    def test_a_local_base_branch_that_holds_only_commits_of_the_pull_request_lands(self) -> None:
        git(self.work, "branch", "-f", "main", BRANCH)
        code, _, _, _ = self.land()
        self.assertEqual(code, 0)
        self.assertEqual(git(self.work, "rev-parse", "HEAD"), git(self.origin, "rev-parse", "main"))

    def test_a_base_branch_that_another_worktree_holds_is_refused(self) -> None:
        git(self.work, "worktree", "add", "-q", str(self.folder / "base-tree"), "main")
        self.assert_refused(
            f"the base branch main is checked out in the worktree "
            f"{self.folder / 'base-tree'}, so this checkout cannot switch to it after the "
            f"merge."
        )

    def test_a_clone_without_the_base_branch_is_an_environment_error(self) -> None:
        git(
            self.work,
            "config",
            "remote.origin.fetch",
            f"+refs/heads/{BRANCH}:refs/remotes/origin/{BRANCH}",
        )
        git(self.work, "update-ref", "-d", "refs/remotes/origin/main")
        code, out, err, runner = self.land()
        self.assertEqual((code, out), (2, ""))
        self.assertIn(
            "This clone has no origin/main, so the gate of the base branch cannot be read.", err
        )
        self.assertFalse(self.merged(runner))

    def test_a_gh_merge_that_ends_well_and_merges_nothing_is_not_trusted(self) -> None:
        runner = self.runner(merges=False)
        runner.gh.on("gh", "pr", "merge").on("gh", "pr", "view", stdout="OPEN\n")
        code, out, err, _ = self.land(runner)
        self.assertEqual(code, 2)
        self.assertIn("gh pr merge ended without an error, but PR #326 is open, not merged.", err)
        self.assertNotIn("Landed", out)
        self.assertEqual(git(self.work, "branch", "--show-current"), BRANCH)
        self.assertEqual(git(self.origin, "rev-parse", BRANCH), self.head)

    def test_six_closing_issues_are_all_read(self) -> None:
        silent = {"comments": self.comments(), "parent": None}
        last = {"comments": self.comments(decision(self.head)), "parent": None}
        code, _, _, _ = self.land(
            self.merging(
                self.pull(
                    comments=self.comments(),
                    closingIssuesReferences={"nodes": [silent] * 5 + [last]},
                )
            )
        )
        self.assertEqual(code, 0)
        self.assertIn("closingIssuesReferences(first: 50)", LAND_QUERY)

    def test_a_failure_after_the_merge_says_that_the_pull_request_is_merged(self) -> None:
        def diverge_local_main() -> None:
            mine = git(
                self.work,
                "commit-tree",
                "refs/heads/main^{tree}",
                "-p",
                "refs/heads/main",
                "-m",
                "wip: made during the checks",
            )
            git(self.work, "update-ref", "refs/heads/main", mine)

        code, _, err, _ = self.land(self.merging(on_merge=diverge_local_main))
        self.assertEqual(code, 2)
        self.assertTrue(
            err.startswith("PR #326 is merged, but the checkout is not synced: `git -C"), err
        )
        self.assertIn(BRANCH, self.branches(self.work))

    def test_a_branch_that_moved_after_the_merge_stays(self) -> None:
        code, out, _, _ = self.land(
            self.merging(
                on_merge=lambda: commit(
                    self.work, {"late.txt": "after the merge\n"}, "fix: one more thing"
                )
            )
        )
        self.assertEqual(code, 0)
        self.assertIn(f"Kept the local branch {BRANCH}: it moved after the merge.\n", out)
        self.assertEqual(git(self.work, "log", "-1", "--format=%s", BRANCH), "fix: one more thing")


class ReviewFreshnessTest(LandCase):
    def push_branch(self) -> str:
        git(self.work, "push", "-q", "--force", "origin", BRANCH)
        return git(self.work, "rev-parse", "HEAD")

    def land_after_review_of(self, reviewed: str) -> tuple[int, str, str, RealGit]:
        return self.land(self.merging(self.pull(comments=self.comments(decision(reviewed)))))

    def test_a_review_of_the_head_commit_lands_with_no_note(self) -> None:
        code, _, err, runner = self.land_after_review_of(self.head)
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(self.merged(runner))

    def test_a_rebase_that_keeps_the_change_keeps_the_review(self) -> None:
        reviewed = self.head
        self.push_to_main()
        git(self.work, "fetch", "-q", "origin")
        git(self.work, "rebase", "-q", "origin/main")
        self.head = self.push_branch()
        code, _, err, runner = self.land_after_review_of(reviewed)
        self.assertEqual(code, 0, err)
        self.assertEqual(
            err,
            (
                f"Note: the review covers {reviewed[:8]} and the PR head is {self.head[:8]}, "
                f"but the change of the pull request has the same patch-id at both, so the "
                f"review still counts.\n"
            ),
        )
        self.assertTrue(self.merged(runner))

    def test_a_merge_of_the_base_branch_keeps_the_review(self) -> None:
        reviewed = self.head
        self.push_to_main()
        git(self.work, "fetch", "-q", "origin")
        git(self.work, "merge", "-q", "--no-edit", "origin/main")
        self.head = self.push_branch()
        code, _, err, _ = self.land_after_review_of(reviewed)
        self.assertEqual(code, 0, err)
        self.assertIn("has the same patch-id at both", err)

    def test_a_push_that_changes_only_whitespace_needs_a_new_review(self) -> None:
        reviewed = self.head
        commit(self.work, {"app.txt": "  two\n"}, "fix: indent the app")
        self.head = self.push_branch()
        self.assert_refused(
            f"the review covers {reviewed[:8]}, but the PR head is {self.head[:8]} and "
            f"its change differs. "
            "Review the PR again and post the decision with `agent-skills decide`.",
            self.runner(self.pull(comments=self.comments(decision(reviewed)))),
        )

    def test_a_push_that_changes_the_change_needs_a_new_review(self) -> None:
        reviewed = self.head
        commit(self.work, {"app.txt": "three\n"}, "fix: one more thing")
        self.head = self.push_branch()
        self.assert_refused(
            f"the review covers {reviewed[:8]}, but the PR head is {self.head[:8]} and "
            f"its change differs. "
            "Review the PR again and post the decision with `agent-skills decide`.",
            self.runner(self.pull(comments=self.comments(decision(reviewed)))),
        )

    def test_a_review_comment_without_the_reviewer_line_is_refused(self) -> None:
        pull = self.pull(comments=self.comments(decision(self.head, None)))
        self.assert_refused(
            (
                "the newest review decision comment of PR #326 has no `Reviewer:` line. The "
                "reviewer posts the decision again with `agent-skills decide"
            ),
            self.runner(pull),
        )

    def test_a_reviewed_commit_that_cannot_be_fetched_is_refused(self) -> None:
        gone = "0123456789abcdef" * 2 + "01234567"
        self.assert_refused(
            (
                f"the review covers 01234567, but this clone does not have commit 01234567 "
                f"and `git fetch origin {gone}` cannot get it, so the two changes cannot be "
                f"compared."
            ),
            self.runner(self.pull(comments=self.comments(decision(gone)))),
        )


class LinkedWorktreeTest(LandCase):
    def setUp(self) -> None:
        super().setUp()
        self.tree = self.folder / "tree"
        git(self.work, "switch", "-q", "main")
        git(self.work, "worktree", "add", "-q", str(self.tree), BRANCH)
        os.chdir(self.tree)

    def test_the_worktree_and_the_branch_go_and_the_main_checkout_moves(self) -> None:
        (self.tree / "ignored.env").write_text("KEY=1\n")
        code, out, err, _ = self.land()
        self.assertEqual((code, err), (0, ""))
        merge = git(self.origin, "rev-parse", "main")
        self.assertFalse(self.tree.exists())
        self.assertEqual(git(self.work, "rev-parse", "HEAD"), merge)
        self.assertEqual(self.branches(self.work, "--all"), ["main", "origin", "origin/main"])
        self.assertTrue(
            out.endswith(
                f"The main checkout {self.work} is on main at {merge[:7]}.\n"
                f"Removed the worktree {self.tree}. Run `cd {self.work}`.\n"
                "Git-ignored paths that went with it: ignored.env.\n"
                f"Deleted the local branch {BRANCH}.\n"
            )
        )

    def test_the_worktree_goes_under_the_path_that_git_registered(self) -> None:
        # Under MSYS2 the registered path is C:/... and the top level of the checkout is /c/.... A
        # trailing /. gives the
        # same folder in another spelling on every system, so land must find it with samefile and
        # pass that spelling on.
        registered = f"{self.tree}{os.sep}."
        listed = [(str(self.work), "main"), (registered, BRANCH)]
        remove = GitHub.remove_worktree
        with (
            mock.patch.object(GitHub, "worktrees", return_value=listed),
            mock.patch.object(
                GitHub, "remove_worktree", autospec=True, side_effect=remove
            ) as removal,
        ):
            code, out, err, _ = self.land()
        self.assertEqual((code, err), (0, ""))
        self.assertFalse(self.tree.exists())
        self.assertEqual(removal.call_args.args[1:], (str(self.work), registered))
        self.assertIn(f"Removed the worktree {self.tree}. Run `cd {self.work}`.\n", out)

    def test_a_main_checkout_on_another_branch_is_not_moved(self) -> None:
        git(self.work, "switch", "-q", "-c", "feat/other")
        before = git(self.work, "rev-parse", "HEAD")
        code, out, _, _ = self.land()
        self.assertEqual(code, 0)
        self.assertIn(
            (
                f"The main checkout {self.work} is on feat/other, so it was not moved. "
                f"origin/main has the merge.\n"
            ),
            out,
        )
        self.assertEqual(
            (git(self.work, "branch", "--show-current"), git(self.work, "rev-parse", "HEAD")),
            ("feat/other", before),
        )
        self.assertEqual(
            git(self.work, "rev-parse", "origin/main"), git(self.origin, "rev-parse", "main")
        )
        self.assertFalse(self.tree.exists())

    def test_a_main_checkout_with_commits_of_its_own_is_refused(self) -> None:
        commit(self.work, {"local.txt": "only here\n"}, "wip: not pushed")
        self.assert_refused(
            "the local branch main has 1 commit that the merge will not hold", branch="main"
        )

    def test_a_worktree_whose_head_moved_after_the_merge_stays(self) -> None:
        code, out, _, _ = self.land(
            self.merging(
                on_merge=lambda: git(
                    self.tree, "commit", "-q", "--allow-empty", "-m", "fix: one more thing"
                )
            )
        )
        self.assertEqual(code, 0)
        self.assertIn(
            (
                f"Kept the worktree {self.tree} and the branch {BRANCH}: its HEAD moved after "
                f"the merge."
            ),
            out,
        )
        self.assertEqual(git(self.tree, "log", "-1", "--format=%s"), "fix: one more thing")

    def test_a_git_config_that_hides_untracked_files_does_not_hide_them_from_land(self) -> None:
        git(self.work, "config", "status.showUntrackedFiles", "no")
        (self.tree / "notes.md").write_text("not committed\n")
        code, out, _, _ = self.land()
        self.assertEqual(code, 0)
        self.assertIn("it has changed or untracked files (notes.md)", out)
        self.assertTrue((self.tree / "notes.md").exists())

    def test_a_worktree_with_an_untracked_file_stays(self) -> None:
        (self.tree / "notes.md").write_text("not committed\n")
        code, out, _, _ = self.land()
        self.assertEqual(code, 0)
        self.assertIn(
            (
                f"Kept the worktree {self.tree} and the branch {BRANCH}: it has changed or "
                f"untracked files (notes.md)."
            ),
            out,
        )
        self.assertEqual((self.tree / "notes.md").read_text(), "not committed\n")
        self.assertIn(BRANCH, self.branches(self.work))


class SubmoduleWorktreeTest(LandCase):
    def setUp(self) -> None:
        super().setUp()
        lib = self.folder / "lib"
        git(self.folder, "init", "-q", "-b", "main", str(lib))
        commit(lib, {"lib.txt": "x\n"}, "first")
        git(self.work, "submodule", "add", "-q", str(lib), "lib")
        self.head = commit(self.work, {}, "feat: add the lib submodule")
        git(self.work, "push", "-q", "origin", BRANCH)
        git(self.work, "switch", "-q", "main")
        git(self.work, "submodule", "deinit", "-q", "-f", "--all")
        self.tree = self.folder / "tree"
        git(self.work, "worktree", "add", "-q", str(self.tree), BRANCH)
        git(self.tree, "submodule", "update", "-q", "--init")
        os.chdir(self.tree)

    def test_a_worktree_with_a_clean_submodule_is_removed(self) -> None:
        code, _out, _, _ = self.land()
        self.assertEqual(code, 0)
        self.assertFalse(self.tree.exists())

    def kept_for_the_submodule(self) -> None:
        code, out, _, _ = self.land()
        self.assertEqual(code, 0)
        self.assertIn(
            (
                f"Kept the worktree {self.tree} and the branch {BRANCH}: a submodule in it "
                f"holds a commit, a branch or a stash that no remote has ("
            ),
            out,
        )
        self.assertTrue((self.tree / "lib" / "lib.txt").exists())

    def test_a_submodule_branch_that_was_never_pushed_keeps_the_worktree(self) -> None:
        lib = self.tree / "lib"
        pinned = git(lib, "rev-parse", "HEAD")
        git(lib, "switch", "-q", "-c", "side")
        commit(lib, {"side.txt": "only here\n"}, "wip: side work")
        git(lib, "switch", "-q", "--detach", pinned)
        self.assertEqual(git(self.tree, "status", "--porcelain"), "")
        self.kept_for_the_submodule()

    def test_a_stash_inside_a_submodule_keeps_the_worktree(self) -> None:
        lib = self.tree / "lib"
        (lib / "lib.txt").write_text("changed\n")
        git(lib, "stash", "-q")
        self.assertEqual(git(self.tree, "status", "--porcelain"), "")
        self.kept_for_the_submodule()

    def test_a_git_config_that_hides_submodule_changes_does_not_hide_them_from_land(self) -> None:
        git(self.tree, "config", "submodule.lib.ignore", "dirty")
        (self.tree / "lib" / "untracked-in-submodule.txt").write_text("not committed\n")
        code, out, _, _ = self.land()
        self.assertEqual(code, 0)
        self.assertIn("it has changed or untracked files (lib)", out)
        self.assertTrue((self.tree / "lib" / "untracked-in-submodule.txt").exists())

    def test_a_changed_file_inside_a_submodule_is_refused_whatever_the_config_hides(self) -> None:
        git(self.tree, "config", "submodule.lib.ignore", "dirty")
        (self.tree / "lib" / "lib.txt").write_text("changed\n")
        code, _, err, runner = self.land()
        self.assertEqual(code, 1)
        self.assertIn("- the working tree has changes.", err)
        self.assertFalse(self.merged(runner))

    def test_an_untracked_file_inside_a_submodule_keeps_the_worktree(self) -> None:
        (self.tree / "lib" / "untracked-in-submodule.txt").write_text("not committed\n")
        code, out, _, _ = self.land()
        self.assertEqual(code, 0)
        self.assertIn(
            (
                f"Kept the worktree {self.tree} and the branch {BRANCH}: it has changed or "
                f"untracked files (lib)."
            ),
            out,
        )
        self.assertEqual(
            (self.tree / "lib" / "untracked-in-submodule.txt").read_text(), "not committed\n"
        )


def tree_item(path: Path) -> str:
    return (
        f'- `{sys.executable} -c "import pathlib; pathlib.Path({str(path)!r}).write_text('
        f"''.join(sorted(open(name).read() for name in ('app.txt', 'other.txt') "
        f'if pathlib.Path(name).exists())))"`\n'
    )


class BehindBaseTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {GATE: workflow(tree_item(self.marker))}

    def test_a_branch_behind_its_base_lands_and_its_checks_see_both_changes(self) -> None:
        self.push_to_main()
        code, _, err, runner = self.land()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.marker.read_text(), "two\nx\n")
        self.assertIn(
            [
                "gh",
                "pr",
                "merge",
                "326",
                "--repo",
                URCHIN,
                "--merge",
                "--delete-branch",
                "--match-head-commit",
                self.head,
            ],
            runner.calls,
        )
        self.assertEqual(len(parse_worktrees(git(self.work, "worktree", "list", "--porcelain"))), 1)

    def test_a_branch_that_holds_its_base_runs_its_checks_in_the_checkout(self) -> None:
        code, _, err, _ = self.land()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.marker.read_text(), "two\n")


class MovingBaseCase(LandCase):
    moves = 0

    def base_files(self) -> dict[str, str]:
        script = self.folder / "move-main.py"
        runs = self.folder / "runs"
        origin = self.folder / "origin.git"
        script.write_text(
            "import pathlib, subprocess, sys\n"
            f"runs = pathlib.Path({str(runs)!r})\n"
            "done = runs.read_text().splitlines() if runs.exists() else []\n"
            "seen = ' '.join(sorted(p.name for p in pathlib.Path().glob('base-*.txt')))\n"
            "runs.write_text(''.join(line + '\\n' for line in [*done, seen or '-']))\n"
            f"if len(done) < {self.moves}:\n"
            f"    side = pathlib.Path({str(self.folder)!r}, f'mover-{{len(done)}}')\n"
            f"    subprocess.run(['git', 'clone', '-q', {str(origin)!r}, str(side)], check=True)\n"
            "    (side / f'base-{len(done) + 1}.txt').write_text('x\\n')\n"
            "    for args in (['add', '-A'], ['commit', '-q', '-m', 'move'], ['push', '-q']):\n"
            "        subprocess.run(['git', '-C', str(side), *args], check=True)\n"
        )
        return {GATE: workflow(f"- `{sys.executable} {script}`\n")}

    def runs(self) -> list[str]:
        return (self.folder / "runs").read_text().splitlines()


class BaseMovesOnceTest(MovingBaseCase):
    moves = 1

    def test_the_checks_run_again_on_the_new_merge_result_and_then_it_merges(self) -> None:
        code, _, err, runner = self.land()
        self.assertEqual(code, 0, err)
        self.assertEqual(self.runs(), ["-", "base-1.txt"])
        self.assertIn("Note: main moved from ", err)
        self.assertTrue(self.merged(runner))
        self.assertEqual(len(parse_worktrees(git(self.work, "worktree", "list", "--porcelain"))), 1)


class BaseKeepsMovingTest(MovingBaseCase):
    moves = 99

    def test_three_runs_on_a_moving_base_are_refused(self) -> None:
        code, _, err, runner = self.land()
        self.assertEqual(code, 1)
        self.assertIn(
            "- main moved during each of the 3 runs of the checks, so no run tested the merge "
            "result that would land. Run the command again.",
            err,
        )
        self.assertEqual(self.runs(), ["-", "base-1.txt", "base-1.txt base-2.txt"])
        self.assertFalse(self.merged(runner))
        self.assertEqual(git(self.work, "branch", "--show-current"), BRANCH)


class TwoChecksTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {GATE: workflow(self.check("first-ran", 3) + self.check("check-ran"))}

    def test_a_failing_first_check_stops_the_second_and_the_merge(self) -> None:
        code, out, err, runner = self.land()
        self.assertEqual(code, 1)
        self.assertIn("exit 3 after ", out)
        self.assertEqual(err.splitlines()[0], "Not landed: PR #326")
        self.assertIn(f"exited 3 on {BRANCH}.", err)
        self.assertTrue((self.folder / "first-ran").exists())
        self.assertFalse(self.marker.exists())
        self.assertFalse(self.merged(runner))
        self.assertEqual(git(self.work, "branch", "--show-current"), BRANCH)


class LastCheckFailsTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {GATE: workflow(self.check("first-ran") + self.check("check-ran", 1))}

    def test_a_failing_last_check_stops_the_merge(self) -> None:
        code, _, _, runner = self.land()
        self.assertEqual(code, 1)
        self.assertTrue(self.marker.exists())
        self.assertFalse(self.merged(runner))


class CheckMovesHeadTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {GATE: workflow("- `git commit -q --allow-empty -m moved`\n")}

    def test_a_check_that_moves_head_stops_the_merge(self) -> None:
        code, _, err, runner = self.land()
        self.assertEqual(code, 1)
        self.assertIn("- the checks changed tracked files or moved HEAD.", err)
        self.assertFalse(self.merged(runner))


class CheckChangesFileTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {
            GATE: workflow(f"- `{sys.executable} -c \"open('app.txt', 'w').write('formatted')\"`\n")
        }

    def test_a_check_that_changes_a_tracked_file_stops_the_merge(self) -> None:
        code, _, err, runner = self.land()
        self.assertEqual(code, 1)
        self.assertIn("- the checks changed tracked files or moved HEAD.", err)
        self.assertFalse(self.merged(runner))


class EvidenceGateTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {
            GATE: workflow(self.check("check-ran"))
            + "\n## Evidence paths\n\nVerify command: just verify\n\n- `app.txt`\n"
        }

    def test_a_pull_request_without_its_image_is_refused(self) -> None:
        self.assert_refused(
            "it changes 1 evidence path (app.txt), and its body has no `## Verification` "
            "section with an image. Make the screenshots with just verify."
        )

    def test_a_pull_request_with_its_image_lands(self) -> None:
        body = (
            "Closes #227\n\n## "
            "Verification\n\n![app](https://github.com/julian-perge/urchin/blob/abc/pr-326/app.png?raw=true)\n"
        )
        code, _, _, runner = self.land(self.merging(self.pull(body=body)))
        self.assertEqual(code, 0)
        self.assertTrue(self.merged(runner))


class CiGateTest(LandCase):
    TEST_URL = "https://github.com/o/r/actions/runs/9/job/1"

    def ci_reads(self, runner: RealGit) -> list[list[str]]:
        return [call for call in runner.gh_calls() if f"oid={self.head}" in call]

    def reruns(self, runner: RealGit) -> list[list[str]]:
        return [call for call in runner.gh_calls() if call[:3] == ["gh", "run", "rerun"]]

    def assert_landed(self, runner: RealGit) -> tuple[str, str]:
        code, out, err, _ = self.land(runner)
        self.assertEqual(code, 0, err)
        self.assertTrue(self.marker.exists())
        self.assertIn(
            [
                "gh",
                "pr",
                "merge",
                "326",
                "--repo",
                URCHIN,
                "--merge",
                "--delete-branch",
                "--match-head-commit",
                self.head,
            ],
            runner.calls,
        )
        return out, err

    def test_a_head_without_ci_checks_in_a_repo_with_actions_off_lands_at_once(self) -> None:
        runner = self.merging()
        _, err = self.assert_landed(runner)
        self.assertEqual(err, "")
        self.assertEqual(len(self.ci_reads(runner)), 1)
        self.sleep.assert_not_called()

    def test_a_head_without_ci_checks_in_a_repo_without_active_workflows_lands_at_once(
        self,
    ) -> None:
        runner = self.merging(workflows="disabled_manually\n")
        _, err = self.assert_landed(runner)
        self.assertEqual(err, "")
        self.assertEqual(len(self.ci_reads(runner)), 1)
        self.sleep.assert_not_called()

    def test_checks_that_register_late_are_waited_for(self) -> None:
        runner = self.merging(
            ci=[NO_CI, ci_rollup(check_run("test")), ci_rollup(check_run("test", "SUCCESS"))],
            workflows="active\n",
        )
        self.assert_landed(runner)
        self.assertEqual(self.sleep.call_args_list, [mock.call(30)] * 2)
        self.assertEqual(len(self.ci_reads(runner)), 3)

    def test_a_head_whose_checks_never_register_lands_after_2_minutes(self) -> None:
        runner = self.merging(ci=[NO_CI] * 5, workflows="disabled_manually\nactive\n")
        self.assert_landed(runner)
        self.assertEqual(self.sleep.call_args_list, [mock.call(30)] * 4)
        self.assertEqual(len(self.ci_reads(runner)), 5)

    def test_a_failed_read_of_the_checks_is_tried_once_more(self) -> None:
        runner = RealGit(self.merge_on_origin)
        runner.gh.on("gh", "api", "graphql", f"oid={self.head}", returncode=1, stderr="HTTP 502")
        self.queue_ci(runner, [ci_rollup(check_run("test", "SUCCESS"))], None)
        runner.gh.on("gh", "api", "graphql", stdout=self.pull())
        runner.gh.on("gh", "pr", "merge").on("gh", "pr", "view", stdout="MERGED\n")
        self.assert_landed(runner)
        self.assertEqual(self.sleep.call_args_list, [mock.call(30)])

    def test_passing_checks_land_at_once(self) -> None:
        runner = self.merging(
            ci=[ci_rollup(check_run("test", "SUCCESS"), status_context("ci/lint", "SUCCESS"))]
        )
        self.assert_landed(runner)
        self.sleep.assert_not_called()

    def test_pending_checks_are_read_again_until_they_pass(self) -> None:
        pending = ci_rollup(check_run("test"), status_context("ci/lint", "PENDING"))
        runner = self.merging(
            ci=[
                pending,
                pending,
                ci_rollup(check_run("test", "SUCCESS"), status_context("ci/lint", "SUCCESS")),
            ]
        )
        _, err = self.assert_landed(runner)
        self.assertIn(f"Waiting up to 30 minutes for 2 pending CI checks on {self.head[:8]}", err)
        self.assertEqual(self.sleep.call_args_list, [mock.call(30)] * 2)
        self.assertEqual(len(self.ci_reads(runner)), 3)

    def test_a_failed_check_is_rerun_once_and_then_lands(self) -> None:
        runner = self.merging(
            ci=[
                ci_rollup(check_run("test", "FAILURE", check_id=1)),
                ci_rollup(check_run("test", "FAILURE", check_id=1)),
                ci_rollup(check_run("test", check_id=2)),
                ci_rollup(check_run("test", "SUCCESS", check_id=2)),
            ]
        )
        runner.gh.on("gh", "run", "rerun")
        _, err = self.assert_landed(runner)
        self.assertEqual(
            self.reruns(runner), [["gh", "run", "rerun", "9", "--failed", "--repo", URCHIN]]
        )
        self.assertIn(f"`test` ({self.TEST_URL})", err)
        self.assertEqual(self.sleep.call_args_list, [mock.call(30)] * 3)

    def test_a_second_failure_on_the_same_head_is_refused_and_names_the_check(self) -> None:
        runner = self.runner(
            ci=[
                ci_rollup(check_run("test", "FAILURE", check_id=1)),
                ci_rollup(check_run("test", "FAILURE", check_id=2)),
            ]
        )
        runner.gh.on("gh", "run", "rerun")
        err = self.assert_refused(
            f"CI failed on {self.head[:8]} after land re-ran the failed jobs once, so it is not "
            f"a flake: `test` (https://github.com/o/r/actions/runs/9/job/2).",
            runner,
        )
        self.assertEqual(len(self.reruns(runner)), 1, err)

    def test_a_failure_waits_for_the_pending_checks_before_the_rerun(self) -> None:
        runner = self.merging(
            ci=[
                ci_rollup(check_run("test", "FAILURE", check_id=1), check_run("lint", check_id=3)),
                ci_rollup(
                    check_run("test", "FAILURE", check_id=1),
                    check_run("lint", "SUCCESS", check_id=3),
                ),
                ci_rollup(
                    check_run("test", "SUCCESS", check_id=2),
                    check_run("lint", "SUCCESS", check_id=3),
                ),
            ]
        )
        runner.gh.on("gh", "run", "rerun")
        self.assert_landed(runner)
        self.assertEqual(len(self.reruns(runner)), 1)
        rerun = runner.calls.index(self.reruns(runner)[0])
        self.assertEqual(
            [call for call in runner.calls[:rerun] if f"oid={self.head}" in call],
            self.ci_reads(runner)[:2],
        )

    def test_a_rerun_that_does_not_finish_in_30_minutes_is_refused(self) -> None:
        runner = self.runner(
            ci=[ci_rollup(check_run("test", "FAILURE", check_id=1))]
            + [ci_rollup(check_run("test", check_id=2))] * 60
        )
        runner.gh.on("gh", "run", "rerun")
        self.assert_refused(
            f"CI on {self.head[:8]} did not finish within 30 minutes: `test` "
            f"(https://github.com/o/r/actions/runs/9/job/2) is still pending. Run the command "
            f"again when it finishes.",
            runner,
        )
        self.assertEqual(len(self.reruns(runner)), 1)

    def test_a_failure_on_the_last_read_is_not_rerun(self) -> None:
        runner = self.runner(
            ci=[ci_rollup(check_run("test"))] * 60
            + [ci_rollup(check_run("test", "FAILURE", check_id=1))]
        )
        self.assert_refused(
            f"CI failed on {self.head[:8]}, and the 30 minutes of the wait ended before a re-run: "
            f"`test` ({self.TEST_URL}). Run the command again to re-run it.",
            runner,
        )
        self.assertEqual(self.reruns(runner), [])

    def test_a_rerun_that_gh_refuses_is_a_refusal_that_names_the_check(self) -> None:
        runner = self.runner(ci=[ci_rollup(check_run("test", "FAILURE", check_id=1))])
        runner.gh.on("gh", "run", "rerun", returncode=1, stderr="run 9 cannot be rerun")
        code, _, err, _ = self.land(runner)
        self.assertEqual(code, 1)
        self.assertIn(
            f"- CI failed on {self.head[:8]}, and the re-run of its failed jobs failed (gh "
            f"failed: run 9 cannot be rerun): `test` ({self.TEST_URL}).",
            err,
        )
        self.assertFalse(self.marker.exists())
        self.assertFalse(self.merged(runner))

    def test_a_check_that_land_cannot_rerun_is_refused_at_once(self) -> None:
        runner = self.runner(ci=[ci_rollup(status_context("ci/legacy", "ERROR"))])
        self.assert_refused(
            f"CI failed on {self.head[:8]}, and land can re-run only GitHub Actions jobs: "
            f"`ci/legacy` (https://ci.example/ci/legacy).",
            runner,
        )
        self.assertEqual(self.reruns(runner), [])

    def test_checks_that_stay_pending_for_30_minutes_are_refused(self) -> None:
        runner = self.runner(ci=[ci_rollup(check_run("test"))] * 61)
        self.assert_refused(
            f"CI on {self.head[:8]} did not finish within 30 minutes: `test` ({self.TEST_URL}) "
            f"is still pending. Run the command again when it finishes.",
            runner,
        )
        self.assertEqual(self.sleep.call_args_list, [mock.call(30)] * 60)

    def test_more_checks_than_one_read_holds_are_refused(self) -> None:
        runner = self.runner(ci=[ci_rollup(check_run("test", "SUCCESS"), total=101)])
        self.assert_refused(
            f"the head commit {self.head[:8]} has 101 CI checks, and land reads only the first "
            f"100, so it cannot tell whether CI passed.",
            runner,
        )


class NoChecksTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {GATE: "# Workflow\n\n## Review\n\nText.\n"}

    def test_a_repo_without_a_check_command_is_refused(self) -> None:
        self.assert_refused("docs/agents/workflow.md has no `## Checks` heading with a command")


class GateFromBaseTest(LandCase):
    def branch_files(self) -> dict[str, str]:
        return {GATE: workflow(self.check("weaker-check-ran"))}

    def test_a_pull_request_cannot_swap_the_checks_it_is_judged_by(self) -> None:
        files = {"totalCount": 2, "nodes": [{"path": "app.txt"}, {"path": GATE}]}
        code, _, err, _ = self.land(self.merging(self.pull(files=files)))
        self.assertEqual(code, 0)
        self.assertEqual(
            err, f"Note: this pull request changes {GATE}. The gate comes from main.\n"
        )
        self.assertTrue(self.marker.exists())
        self.assertFalse((self.folder / "weaker-check-ran").exists())


class NoGateOnBaseTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {}

    def branch_files(self) -> dict[str, str]:
        return {GATE: workflow(self.check("check-ran"))}

    def test_the_first_pull_request_of_a_repo_is_judged_by_its_own_file(self) -> None:
        code, _, err, _ = self.land()
        self.assertEqual(code, 0)
        self.assertEqual(
            err, f"Note: main has no {GATE} yet, so the gate comes from this checkout.\n"
        )
        self.assertTrue(self.marker.exists())


class NoChecksOnBaseTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {GATE: "# Workflow\n\nThe stages of this repo, written before it had checks.\n"}

    def branch_files(self) -> dict[str, str]:
        return {GATE: workflow(self.check("check-ran"))}

    def test_the_setup_that_adds_the_first_checks_is_judged_by_its_own_file(self) -> None:
        code, _, err, _ = self.land()
        self.assertEqual(code, 0)
        self.assertEqual(
            err,
            (
                f"Note: the {GATE} of main has no `## Checks` yet, so the gate comes from "
                f"this checkout.\n"
            ),
        )
        self.assertTrue(self.marker.exists())


class UnreadableChecksOnBaseTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {GATE: "# Workflow\n\n## Checks\n\n- just test\n"}

    def branch_files(self) -> dict[str, str]:
        return {GATE: workflow(self.check("check-ran"))}

    def test_a_base_with_checks_it_cannot_read_still_judges_the_pull_request(self) -> None:
        code, _, err, _ = self.land()
        self.assertEqual(code, 2)
        self.assertIn("has list items that cannot be read", err)
        self.assertFalse(self.marker.exists())


class OtherChecksHeadingOnBaseTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {GATE: "# Workflow\n\n### Checks\n\n- `just test`\n"}

    def branch_files(self) -> dict[str, str]:
        return {GATE: workflow(self.check("check-ran"))}

    def test_a_base_with_another_checks_heading_still_judges_the_pull_request(self) -> None:
        code, _, err, _ = self.land()
        self.assertNotEqual(code, 0)
        self.assertNotIn("gate comes from this checkout", err)
        self.assertFalse(self.marker.exists())


class UnreadableGateTest(LandCase):
    def base_files(self) -> dict[str, str]:
        return {GATE: workflow("- `just gut` and then `just pytest`\n- `sh -c 'open quote`\n")}

    def test_a_list_item_that_cannot_be_read_stops_before_anything_runs(self) -> None:
        code, out, err, runner = self.land()
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(len(err.splitlines()), 3)
        self.assertIn("is not one command in backticks with nothing after it.", err)
        self.assertIn("does not parse as a command (No closing quotation).", err)
        self.assertFalse(self.merged(runner))


LOCAL = "feat/local-land"
REVIEW_FILE = "docs/reviews/feat-local-land.md"


class LocalLandCase(unittest.TestCase):
    """Runs `decide --local` and `land --local` with real git in a repo with no remote.

    Every gh call would fail the test.
    """

    name = "repo"

    def check(self, marker: str, code: int = 0) -> str:
        return check_item(self.folder / marker, code)

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        env = hermetic(TMPDIR=str(self.folder))
        env.start()
        self.addCleanup(env.stop)
        self.marker = self.folder / "check-ran"
        self.repo = self.folder / self.name
        git(self.folder, "init", "-q", "-b", "main", str(self.repo))
        commit(
            self.repo,
            {**self.base_files(), "app.txt": "one\n", ".gitignore": "ignored.env\n"},
            "first",
        )
        git(self.repo, "switch", "-q", "-c", LOCAL)
        self.reviewed = commit(self.repo, {"app.txt": "two\n"}, "feat: the app")
        self.addCleanup(os.chdir, str(Path.cwd()))
        os.chdir(self.repo)

    def base_files(self) -> dict[str, str]:
        return {GATE: workflow(self.check("check-ran"))}

    def cli(self, argv: list[str], stdin: str = "") -> tuple[int, str, str, RealGit]:
        runner = RealGit()
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch("sys.stdin", io.StringIO(stdin)),
            redirect_stdout(out),
            redirect_stderr(err),
        ):
            code = cli.main(argv, runner)
        self.assertFalse([call for call in runner.calls if "fetch" in call or "push" in call])
        return code, out.getvalue(), err.getvalue(), runner

    def decide(self, *extra: str, stdin: str = "- No findings.\n") -> tuple[int, str, str, RealGit]:
        return self.cli(["decide", "--from", "review", "--local", *extra], stdin)

    def record(self) -> str:
        code, _, err, _ = self.decide("--reviewer", REVIEWER)
        self.assertEqual(code, 0, err)
        return git(self.repo, "rev-parse", "HEAD")

    def land(self, *extra: str) -> tuple[int, str, str, RealGit]:
        return self.cli(["land", "--local", *extra])

    def assert_refused(self, reason: str, branch: str = LOCAL) -> str:
        """Exit 1 with the reason, no check ran, and the branches are as they were."""
        branches = git(self.repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads")
        code, out, err, _ = self.land()
        self.assertEqual((code, out), (1, ""), err)
        self.assertIn(reason, err)
        self.assertFalse(self.marker.exists())
        self.assertEqual(git(self.repo, "branch", "--show-current"), branch)
        self.assertEqual(
            git(self.repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"),
            branches,
        )
        return err


def add_origin(case: LocalLandCase) -> None:
    """A bare origin that is not on GitHub, with main pushed to it and fetched."""
    origin = case.folder / "origin.git"
    git(case.folder, "init", "-q", "--bare", "-b", "main", str(origin))
    git(case.repo, "remote", "add", "origin", str(origin))
    git(case.repo, "push", "-q", "origin", "main")
    git(case.repo, "fetch", "-q", "origin")


class DecideLocalTest(LocalLandCase):
    def test_it_writes_and_commits_only_the_review_file(self) -> None:
        (self.repo / "notes.md").write_text("untracked\n")
        code, out, err, runner = self.decide(
            "--reviewer",
            REVIEWER,
            stdin="### Decisions from the review of feat/local-land\n\n- No findings.\n",
        )
        self.assertEqual((code, err), (0, ""))
        head = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(out, f"{REVIEW_FILE}\n{head}\n")
        self.assertEqual(git(self.repo, "rev-parse", "HEAD~1"), self.reviewed)
        self.assertEqual(
            git(self.repo, "log", "-1", "--format=%s"), "docs: record the review of feat/local-land"
        )
        self.assertEqual(git(self.repo, "show", "--name-only", "--format=", "HEAD"), REVIEW_FILE)
        self.assertEqual(
            git(self.repo, "show", f"HEAD:{REVIEW_FILE}") + "\n",
            (
                f"### Decisions from the review of {LOCAL}\n\nReviewed head: "
                f"{self.reviewed}\nReviewer: {REVIEWER}\n\n- No findings.\n"
            ),
        )
        self.assertEqual(git(self.repo, "status", "--porcelain"), "?? notes.md")
        self.assertEqual(runner.gh_calls(), [])

    def assert_not_written(self, reason: str, *extra: str, stdin: str = "- a\n") -> None:
        before = git(self.repo, "rev-parse", "HEAD")
        code, out, err, _ = self.decide(*extra, stdin=stdin)
        self.assertEqual((code, out), (1, ""))
        self.assertIn(reason, err)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), before)
        self.assertFalse((self.repo / REVIEW_FILE).exists())

    def test_a_tree_with_changes_is_refused(self) -> None:
        (self.repo / "app.txt").write_text("not committed\n")
        self.assert_not_written("the working tree has changes.", "--reviewer", REVIEWER)

    def test_the_base_branch_is_refused(self) -> None:
        git(self.repo, "switch", "-q", "main")
        self.assert_not_written("this checkout is on the base branch main.", "--reviewer", REVIEWER)

    def test_no_reviewer_is_refused(self) -> None:
        self.assert_not_written("a local review needs --reviewer <text>")

    def test_empty_stdin_is_refused(self) -> None:
        self.assert_not_written("stdin was empty", "--reviewer", REVIEWER, stdin=" \n\n")

    def test_another_stage_or_an_issue_number_is_a_usage_error(self) -> None:
        for argv in (
            ["decide", "--from", "build", "--local"],
            ["decide", "215", "--from", "review", "--local", "--reviewer", REVIEWER],
        ):
            with self.subTest(argv=argv):
                code, _, _, runner = self.cli(argv, "- a\n")
                self.assertEqual(code, 2)
                self.assertEqual(runner.calls, [])


class LandLocalTest(LocalLandCase):
    def test_a_reviewed_branch_merges_into_main_and_the_branch_goes(self) -> None:
        self.record()
        tip, main_before = git(self.repo, "rev-parse", "HEAD"), git(self.repo, "rev-parse", "main")
        code, out, err, runner = self.land()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.marker.read_text(), str(self.repo))
        self.assertEqual(git(self.repo, "branch", "--show-current"), "main")
        self.assertEqual(
            git(self.repo, "rev-parse", "HEAD^1", "HEAD^2").split(), [main_before, tip]
        )
        self.assertEqual(git(self.repo, "branch", "--format=%(refname:short)"), "main")
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertTrue(
            out.endswith(
                f"Landed {LOCAL} into main at "
                f"{git(self.repo, 'rev-parse', '--short', 'HEAD')}.\nThis checkout is on "
                f"main.\nDeleted the local branch {LOCAL}.\n"
            ),
            out,
        )
        self.assertEqual(runner.gh_calls(), [])

    def test_the_base_branch_is_refused(self) -> None:
        self.record()
        git(self.repo, "switch", "-q", "main")
        self.assert_refused(
            "- this checkout is on the base branch main. Switch to the branch to land.",
            branch="main",
        )

    def test_a_changed_tracked_file_is_refused(self) -> None:
        self.record()
        (self.repo / "app.txt").write_text("not committed\n")
        self.assert_refused("- the working tree has changes.")

    def test_a_branch_behind_its_base_lands_and_its_checks_run_on_the_merge_result(self) -> None:
        tip = self.record()
        git(self.repo, "switch", "-q", "main")
        main_before = commit(self.repo, {"other.txt": "x\n"}, "feat: another change")
        git(self.repo, "switch", "-q", LOCAL)
        code, _, err, _ = self.land()
        self.assertEqual((code, err), (0, ""))
        self.assertNotEqual(self.marker.read_text(), str(self.repo))
        self.assertEqual(
            git(self.repo, "rev-parse", "HEAD^1", "HEAD^2").split(), [main_before, tip]
        )
        self.assertEqual(len(parse_worktrees(git(self.repo, "worktree", "list", "--porcelain"))), 1)

    def test_a_base_branch_that_another_worktree_holds_is_refused(self) -> None:
        self.record()
        git(self.repo, "worktree", "add", "-q", str(self.folder / "base-tree"), "main")
        self.assert_refused(
            f"- the base branch main is checked out in the worktree "
            f"{self.folder / 'base-tree'}, so this checkout cannot switch to it for the "
            f"merge."
        )

    def test_no_review_file_is_refused(self) -> None:
        self.assert_refused(
            f"- this branch has no review file {REVIEW_FILE}. A reviewer that did not "
            f"write the code records it with `agent-skills decide --from review --local "
            f"--reviewer <text>`."
        )

    def test_a_review_file_without_its_two_lines_is_refused(self) -> None:
        for text, missing in (
            (f"Reviewer: {REVIEWER}\n", "no `Reviewed head:` line"),
            (f"Reviewed head: {self.reviewed}\n", "no `Reviewer:` line"),
        ):
            with self.subTest(missing=missing):
                commit(
                    self.repo,
                    {REVIEW_FILE: f"### Decisions from the review of {LOCAL}\n\n{text}\n- a\n"},
                    "docs: a review by hand",
                )
                self.assert_refused(
                    f"- {REVIEW_FILE} has {missing}. The reviewer records the review again with"
                )

    def test_a_code_change_after_the_review_is_refused(self) -> None:
        self.record()
        head = commit(self.repo, {"app.txt": "three\n"}, "feat: one more thing")
        self.assert_refused(
            f"- the review covers {self.reviewed[:8]}, but HEAD is {head[:8]} and the "
            f"change of the branch differs. Review the branch again"
        )

    def test_a_rebase_onto_a_newer_base_keeps_the_review(self) -> None:
        self.record()
        git(self.repo, "switch", "-q", "main")
        commit(self.repo, {"other.txt": "x\n"}, "feat: another change")
        git(self.repo, "switch", "-q", LOCAL)
        git(self.repo, "rebase", "-q", "main")
        head = git(self.repo, "rev-parse", "HEAD")
        code, _, err, _ = self.land()
        self.assertEqual(code, 0, err)
        self.assertEqual(
            err,
            (
                f"Note: the review covers {self.reviewed[:8]} and HEAD is {head[:8]}, but the "
                f"change of the branch has the same patch-id at both, so the review still "
                f"counts.\n"
            ),
        )
        self.assertEqual(git(self.repo, "rev-parse", "HEAD^2"), head)

    def test_a_merge_of_the_base_branch_that_drops_its_change_is_refused(self) -> None:
        self.record()
        git(self.repo, "switch", "-q", "main")
        commit(self.repo, {"base.txt": "only on main\n"}, "feat: a change on main")
        git(self.repo, "switch", "-q", LOCAL)
        git(self.repo, "merge", "-q", "-s", "ours", "--no-edit", "main")
        head = git(self.repo, "rev-parse", "HEAD")
        self.assert_refused(
            f"- the review covers {self.reviewed[:8]}, but HEAD is {head[:8]} and the "
            f"change of the branch differs."
        )

    def test_a_branch_whose_upstream_lacks_the_merge_is_still_deleted(self) -> None:
        add_origin(self)
        git(self.repo, "branch", "-q", "-u", "origin/main", LOCAL)
        self.record()
        code, out, err, _ = self.land()
        self.assertEqual((code, err), (0, ""))
        self.assertIn(f"Deleted the local branch {LOCAL}.", out)
        self.assertEqual(git(self.repo, "branch", "--format=%(refname:short)"), "main")

    def test_a_github_origin_is_refused(self) -> None:
        self.record()
        git(self.repo, "remote", "add", "origin", URL)
        code, out, err, _ = self.land()
        self.assertEqual((code, out), (1, ""))
        self.assertEqual(
            err,
            (
                f"Not landed: origin points at GitHub ({URL}). Push the branch, open a pull "
                f"request and run `agent-skills land <pr>`.\n"
            ),
        )
        self.assertFalse(self.marker.exists())
        self.assertEqual(git(self.repo, "branch", "--show-current"), LOCAL)

    def test_a_pr_number_with_local_is_a_usage_error(self) -> None:
        code, _, _, runner = self.cli(["land", "326", "--local"])
        self.assertEqual(code, 2)
        self.assertEqual(runner.calls, [])


class LocalOnlyRepoTest(LocalLandCase):
    name = "osrs-shorts"

    def test_a_github_origin_is_accepted_and_nothing_is_pushed(self) -> None:
        self.record()
        git(self.repo, "remote", "add", "origin", URL)
        code, _, err, _ = self.land()
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(git(self.repo, "branch", "--show-current"), "main")


class LocalNoChecksTest(LocalLandCase):
    def base_files(self) -> dict[str, str]:
        return {GATE: "# Workflow\n\n## Review\n\nText.\n"}

    def test_a_repo_without_a_check_command_is_refused(self) -> None:
        self.record()
        self.assert_refused("- docs/agents/workflow.md has no `## Checks` heading with a command")


class LocalFailingCheckTest(LocalLandCase):
    def base_files(self) -> dict[str, str]:
        return {GATE: workflow(self.check("check-ran", 4))}

    def test_a_failing_check_stops_the_merge(self) -> None:
        self.record()
        main_before = git(self.repo, "rev-parse", "main")
        code, _, err, _ = self.land()
        self.assertEqual(code, 1)
        self.assertIn(f"exited 4 on {LOCAL}.", err)
        self.assertEqual(
            (git(self.repo, "branch", "--show-current"), git(self.repo, "rev-parse", "main")),
            (LOCAL, main_before),
        )


class LocalConflictTest(LocalLandCase):
    def base_files(self) -> dict[str, str]:
        script = self.folder / "move-main.py"
        side = self.folder / "side"
        script.write_text(
            "import pathlib, subprocess\n"
            f"subprocess.run(['git', 'worktree', 'add', '-q', {str(side)!r}, 'main'], check=True)\n"
            f"pathlib.Path({str(side)!r}, 'app.txt').write_text('conflict\\n')\n"
            f"subprocess.run(['git', '-C', {str(side)!r}, 'commit', '-q', '-am', 'feat: a "
            f"change on main'], check=True)\n"
            f"subprocess.run(['git', 'worktree', 'remove', {str(side)!r}], check=True)\n"
        )
        return {GATE: workflow(f"- `{sys.executable} {script}`\n")}

    def test_a_base_that_moves_into_a_conflict_is_refused_before_the_merge(self) -> None:
        tip = self.record()
        code, _out, err, _ = self.land()
        self.assertEqual(code, 1, err)
        moved = git(self.repo, "rev-parse", "main")
        self.assertIn(
            f"Not landed: {LOCAL}\n- {LOCAL} does not merge cleanly into main at {moved[:8]} "
            f"(CONFLICT (content): Merge conflict in app.txt). Run `git merge main` on the "
            f"branch, fix the conflicts, and run the command again.",
            err,
        )
        self.assertEqual(git(self.repo, "branch", "--show-current"), LOCAL)
        self.assertEqual(git(self.repo, "rev-parse", "HEAD"), tip)
        self.assertEqual(
            git(self.repo, "log", "-1", "--format=%s", "main"), "feat: a change on main"
        )
        self.assertEqual(git(self.repo, "status", "--porcelain"), "")
        self.assertFalse((self.repo / ".git" / "MERGE_HEAD").exists())


class LocalWorktreeTest(LocalLandCase):
    def setUp(self) -> None:
        super().setUp()
        self.tree = self.folder / "tree"
        git(self.repo, "switch", "-q", "main")
        git(self.repo, "worktree", "add", "-q", str(self.tree), LOCAL)
        os.chdir(self.tree)

    def test_the_merge_runs_in_the_main_checkout_and_the_worktree_goes(self) -> None:
        self.record()
        code, out, err, _ = self.land()
        self.assertEqual((code, err), (0, ""))
        self.assertFalse(self.tree.exists())
        self.assertEqual(git(self.repo, "branch", "--format=%(refname:short)"), "main")
        self.assertEqual(git(self.repo, "log", "-1", "--format=%s"), f"Merge branch '{LOCAL}'")
        self.assertTrue(
            out.endswith(
                f"The main checkout {self.repo} is on main.\nRemoved the worktree "
                f"{self.tree}. Run `cd {self.repo}`.\nDeleted the local branch {LOCAL}.\n"
            ),
            out,
        )

    def test_a_main_checkout_on_another_branch_merges_in_the_worktree(self) -> None:
        git(self.repo, "switch", "-q", "-c", "feat/other")
        self.record()
        code, _out, err, _ = self.land()
        self.assertEqual((code, err), (0, ""))
        self.assertFalse(self.tree.exists())
        self.assertEqual(git(self.repo, "branch", "--show-current"), "feat/other")
        self.assertEqual(
            git(self.repo, "log", "-1", "--format=%s", "main"), f"Merge branch '{LOCAL}'"
        )
        self.assertNotIn(LOCAL, git(self.repo, "branch", "--format=%(refname:short)").split())

    def test_a_worktree_branch_whose_upstream_lacks_the_merge_goes_with_its_worktree(self) -> None:
        git(self.repo, "switch", "-q", "-c", "feat/other")
        add_origin(self)
        git(self.tree, "branch", "-q", "-u", "origin/main")
        self.record()
        code, _out, err, _ = self.land()
        self.assertEqual((code, err), (0, ""))
        self.assertFalse(self.tree.exists())
        self.assertNotIn(LOCAL, git(self.repo, "branch", "--format=%(refname:short)").split())
        self.assertEqual(
            git(self.repo, "log", "-1", "--format=%s", "main"), f"Merge branch '{LOCAL}'"
        )

    def test_untracked_files_that_block_the_merge_are_named(self) -> None:
        commit(self.tree, {"new.txt": "from the branch\n"}, "feat: a new file")
        self.record()
        (self.repo / "new.txt").write_text("untracked in the main checkout\n")
        main_before = git(self.repo, "rev-parse", "main")
        code, out, err, _ = self.land()
        self.assertEqual((code, out.count("Landed")), (1, 0), err)
        self.assertIn(
            (
                f"- untracked files in {self.repo} (new.txt) block the merge of {LOCAL} into "
                f"main. The merge is aborted and main is as it was. Move or remove them"
            ),
            err,
        )
        self.assertNotIn("fix the conflicts", err)
        self.assertEqual(git(self.repo, "rev-parse", "main"), main_before)
        self.assertTrue(self.tree.exists())

    def test_a_worktree_with_an_untracked_file_stays(self) -> None:
        self.record()
        (self.tree / "notes.md").write_text("not committed\n")
        code, out, _, _ = self.land()
        self.assertEqual(code, 0)
        self.assertIn(
            (
                f"Kept the worktree {self.tree} and the branch {LOCAL}: it has changed or "
                f"untracked files (notes.md)."
            ),
            out,
        )
        self.assertEqual(
            git(self.repo, "log", "-1", "--format=%s", "main"), f"Merge branch '{LOCAL}'"
        )


if __name__ == "__main__":
    unittest.main()
