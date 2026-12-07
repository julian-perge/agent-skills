import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from agent_skills import CliError, cli
from agent_skills.github import GitHub, parse_remote
from agent_skills.land import CiCheck, CiChecks
from fakes import (
    FakeRunner,
    check_run,
    ci_rollup,
    names_repo,
    status_context,
    with_origin,
)


class ParseRemoteTest(unittest.TestCase):
    def test_https_with_git_suffix(self) -> None:
        self.assertEqual(
            parse_remote("https://github.com/julian-perge/agent-skills.git"),
            "julian-perge/agent-skills",
        )

    def test_https_without_git_suffix(self) -> None:
        self.assertEqual(
            parse_remote("https://github.com/julian-perge/urchin"), "julian-perge/urchin"
        )

    def test_https_with_user_and_trailing_slash(self) -> None:
        self.assertEqual(
            parse_remote("https://someone@github.com/julian-perge/urchin/"), "julian-perge/urchin"
        )

    def test_scp_style_ssh(self) -> None:
        self.assertEqual(
            parse_remote("git@github.com:julian-perge/agent-skills.git"),
            "julian-perge/agent-skills",
        )

    def test_ssh_url(self) -> None:
        self.assertEqual(
            parse_remote("ssh://git@github.com/julian-perge/agent-skills.git"),
            "julian-perge/agent-skills",
        )

    def test_repo_name_with_dots_and_dashes(self) -> None:
        self.assertEqual(
            parse_remote("git@github.com:julian-perge/blender-addon-rs317-667mqo-makeup.git"),
            "julian-perge/blender-addon-rs317-667mqo-makeup",
        )

    def test_local_path_is_an_error(self) -> None:
        with self.assertRaises(CliError) as caught:
            parse_remote("/Users/someone/repo")
        self.assertEqual(caught.exception.code, 2)


class RepoTest(unittest.TestCase):
    def test_repo_comes_from_origin(self) -> None:
        runner = with_origin(FakeRunner())
        self.assertEqual(GitHub(runner).repo, "julian-perge/agent-skills")
        self.assertEqual(runner.calls, [["git", "remote", "get-url", "origin"]])

    def test_explicit_repo_skips_git(self) -> None:
        runner = FakeRunner()
        self.assertEqual(GitHub(runner, "julian-perge/urchin").repo, "julian-perge/urchin")
        self.assertEqual(runner.calls, [])

    def test_outside_a_repo_is_an_environment_error(self) -> None:
        runner = FakeRunner().on(
            "git",
            "remote",
            "get-url",
            "origin",
            returncode=128,
            stderr="fatal: not a git repository (or any of the parent directories): .git\n",
        )
        with self.assertRaises(CliError) as caught:
            _ = GitHub(runner).repo
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("not a git repository", str(caught.exception))

    def test_no_origin_is_an_environment_error(self) -> None:
        runner = FakeRunner().on(
            "git",
            "remote",
            "get-url",
            "origin",
            returncode=2,
            stderr="error: No such remote 'origin'\n",
        )
        with self.assertRaises(CliError) as caught:
            _ = GitHub(runner).repo
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("--repo", str(caught.exception))


class GraphqlTest(unittest.TestCase):
    def test_graphql_names_the_origin_repo_and_types_numbers(self) -> None:
        runner = with_origin(FakeRunner()).on(
            "gh", "api", "graphql", stdout=json.dumps({"data": {"repository": {}}})
        )
        GitHub(runner).graphql(
            "query($owner: String!, $name: String!, $number: Int!) { x }", number=49
        )
        call = runner.gh_calls()[0]
        self.assertTrue(names_repo(call, "julian-perge/agent-skills"))
        self.assertEqual(call[call.index("number=49") - 1], "-F")

    def test_graphql_leaves_out_none_variables(self) -> None:
        runner = FakeRunner().on(
            "gh", "api", "graphql", stdout=json.dumps({"data": {"repository": {}}})
        )
        GitHub(runner, "julian-perge/urchin").graphql("query { x }", after=None)
        self.assertFalse(any(arg.startswith("after=") for arg in runner.gh_calls()[0]))

    def test_missing_gh_is_an_environment_error(self) -> None:
        runner = FakeRunner(missing=frozenset({"gh"}))
        with self.assertRaises(CliError) as caught:
            GitHub(runner, "julian-perge/urchin").graphql("query { x }")
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("gh", str(caught.exception))

    def test_signed_out_gh_is_an_environment_error(self) -> None:
        runner = FakeRunner().on(
            "gh",
            "api",
            "graphql",
            returncode=4,
            stderr="To get started with GitHub CLI, please run:  gh auth login\n",
        )
        with self.assertRaises(CliError) as caught:
            GitHub(runner, "julian-perge/urchin").graphql("query { x }")
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("gh auth login", str(caught.exception))

    def test_api_error_is_an_environment_error(self) -> None:
        runner = FakeRunner().on(
            "gh",
            "api",
            "graphql",
            returncode=1,
            stderr="gh: Could not resolve to an Issue with the number of 99999.\n",
        )
        with self.assertRaises(CliError) as caught:
            GitHub(runner, "julian-perge/urchin").graphql("query { x }")
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("Could not resolve", str(caught.exception))


class CiChecksTest(unittest.TestCase):
    URCHIN = "julian-perge/urchin"
    COMMIT = "6baf62c2ba12fbdb9f53609af6710f6bcfa45b55"

    def read(self, rollup: str) -> tuple[CiChecks, FakeRunner]:
        runner = FakeRunner().on("gh", "api", "graphql", f"oid={self.COMMIT}", stdout=rollup)
        return GitHub(runner, self.URCHIN).ci_checks(self.COMMIT), runner

    def test_a_commit_without_a_rollup_has_no_checks(self) -> None:
        found, runner = self.read(ci_rollup())
        self.assertEqual(found, CiChecks())
        self.assertTrue(names_repo(runner.gh_calls()[0], self.URCHIN))

    def test_each_check_run_and_status_is_pending_passed_or_failed(self) -> None:
        nodes = {
            "running": ("pending", check_run("running")),
            "success": ("passed", check_run("success", "SUCCESS")),
            "neutral": ("passed", check_run("neutral", "NEUTRAL")),
            "skipped": ("passed", check_run("skipped", "SKIPPED")),
            "failure": ("failed", check_run("failure", "FAILURE")),
            "timed out": ("failed", check_run("timed out", "TIMED_OUT")),
            "cancelled": ("failed", check_run("cancelled", "CANCELLED")),
            "status pending": ("pending", status_context("status pending", "PENDING")),
            "status expected": ("pending", status_context("status expected", "EXPECTED")),
            "status success": ("passed", status_context("status success", "SUCCESS")),
            "status error": ("failed", status_context("status error", "ERROR")),
            "status failure": ("failed", status_context("status failure", "FAILURE")),
        }
        found, _ = self.read(ci_rollup(*(node for _, node in nodes.values())))
        self.assertEqual(
            {check.name: check.state for check in found.checks},
            {name: state for name, (state, _) in nodes.items()},
        )
        self.assertEqual(found.unread, 0)

    def test_a_check_run_keeps_its_ids_and_url_and_a_status_its_url(self) -> None:
        found, _ = self.read(
            ci_rollup(
                check_run("test", "FAILURE", check_id=5, run_id=7),
                check_run("app", "FAILURE", check_id=6, run_id=None),
                status_context("ci/legacy", "FAILURE"),
            )
        )
        self.assertEqual(
            found.checks,
            (
                CiCheck("test", "failed", "https://github.com/o/r/actions/runs/7/job/5", 5, 7),
                CiCheck("app", "failed", "https://github.com/o/r/actions/runs/None/job/6", 6),
                CiCheck("ci/legacy", "failed", "https://ci.example/ci/legacy"),
            ),
        )

    def test_checks_past_the_first_page_are_counted_as_unread(self) -> None:
        found, _ = self.read(ci_rollup(check_run("test", "SUCCESS"), total=101))
        self.assertEqual(found.unread, 100)

    def reporters(self, runner: FakeRunner) -> bool:
        return GitHub(runner, self.URCHIN).ci_can_report()

    def test_a_repo_with_actions_off_has_no_ci_that_can_report(self) -> None:
        runner = FakeRunner().on(
            "gh", "api", f"repos/{self.URCHIN}/actions/permissions", stdout="false\n"
        )
        self.assertFalse(self.reporters(runner))
        self.assertEqual(len(runner.calls), 1)

    def test_only_an_active_workflow_can_report(self) -> None:
        for states, expected in (("", False), ("disabled_manually\n", False), ("active\n", True)):
            runner = (
                FakeRunner()
                .on("gh", "api", f"repos/{self.URCHIN}/actions/permissions", stdout="true\n")
                .on("gh", "api", f"repos/{self.URCHIN}/actions/workflows", stdout=states)
            )
            with self.subTest(states=states):
                self.assertEqual(self.reporters(runner), expected)

    def test_unreadable_settings_count_as_ci_that_can_report(self) -> None:
        runner = (
            FakeRunner()
            .on("gh", "api", f"repos/{self.URCHIN}/actions/permissions", returncode=1)
            .on("gh", "api", f"repos/{self.URCHIN}/actions/workflows", returncode=1)
        )
        self.assertTrue(self.reporters(runner))

    def test_a_rerun_names_the_run_the_failed_jobs_and_the_repo(self) -> None:
        runner = FakeRunner().on("gh", "run", "rerun")
        GitHub(runner, self.URCHIN).rerun_failed(7)
        self.assertEqual(
            runner.calls, [["gh", "run", "rerun", "7", "--failed", "--repo", self.URCHIN]]
        )


class CliExitCodeTest(unittest.TestCase):
    def run_cli(self, argv: list[str], runner: FakeRunner) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(argv, runner)
        return code, out.getvalue(), err.getvalue()

    def test_help_exits_0(self) -> None:
        code, out, _ = self.run_cli(["--help"], FakeRunner())
        self.assertEqual(code, 0)
        self.assertIn("usage: agent-skills", out)

    def test_no_verb_is_a_usage_error(self) -> None:
        code, _, err = self.run_cli([], FakeRunner())
        self.assertEqual(code, 2)
        self.assertIn("usage: agent-skills", err)

    def test_malformed_repo_is_a_usage_error(self) -> None:
        code, _, err = self.run_cli(["--repo", "urchin", "--help"], FakeRunner())
        self.assertEqual(code, 2)
        self.assertIn("OWNER/REPO", err)


class RemoveWorktreeTest(unittest.TestCase):
    REFUSAL = (
        "fatal: validation failed, cannot remove working tree: 'C:/x/tree' does not point "
        "back to '.git/worktrees/tree'\n"
    )

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tree = Path(folder.name) / "tree"
        self.tree.mkdir()
        (self.tree / "ignored.env").write_text("KEY=1\n")

    def test_a_worktree_that_git_cannot_validate_is_deleted_and_pruned(self) -> None:
        runner = (
            FakeRunner().on("git", "remove", returncode=128, stderr=self.REFUSAL).on("git", "prune")
        )
        GitHub(runner).remove_worktree("/main", str(self.tree))
        self.assertFalse(self.tree.exists())
        self.assertEqual(runner.calls[-1], ["git", "-C", "/main", "worktree", "prune"])

    def test_any_other_refusal_keeps_the_folder(self) -> None:
        runner = FakeRunner().on(
            "git", "remove", returncode=128, stderr="fatal: cannot remove a locked working tree\n"
        )
        with self.assertRaisesRegex(CliError, "locked working tree"):
            GitHub(runner).remove_worktree("/main", str(self.tree))
        self.assertTrue(self.tree.exists())
        self.assertEqual(len(runner.calls), 1)


if __name__ == "__main__":
    unittest.main()
