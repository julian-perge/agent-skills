import io
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from agent_skills import cli
from fakes import FakeRunner

LAZY_MODULES = ("brief", "github", "land", "render", "run", "tracker")
LAZY_NAMES = ("brief", "land", "render", "run", "tracker", "GitHub", "Runner", "run_process")


def fresh_python(code: str) -> str:
    scripts = str(Path(cli.__file__).resolve().parents[1])
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "PYTHONPATH": scripts},
    )
    return result.stdout.strip()


class LazyImportTest(unittest.TestCase):
    def test_importing_the_cli_loads_none_of_the_verb_modules(self) -> None:
        loaded = fresh_python(
            "import sys, agent_skills.cli; "
            f"print(' '.join(m for m in {LAZY_MODULES!r} if f'agent_skills.{{m}}' in sys.modules))"
        )
        self.assertEqual(loaded, "")

    def test_every_lazy_name_of_the_cli_resolves(self) -> None:
        loaded = fresh_python(
            "import sys, agent_skills.cli as cli; "
            f"[getattr(cli, name) for name in {LAZY_NAMES!r}]; "
            f"print(' '.join(m for m in {LAZY_MODULES!r} if f'agent_skills.{{m}}' in sys.modules))"
        )
        self.assertEqual(loaded, " ".join(LAZY_MODULES))


class WrongVerbTest(unittest.TestCase):
    def test_a_wrong_verb_names_the_nearest_verb(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["clam"], FakeRunner())
        self.assertEqual(code, 2)
        self.assertIn("maybe you meant 'claim'?", err.getvalue())


if __name__ == "__main__":
    unittest.main()
