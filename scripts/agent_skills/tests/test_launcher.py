import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LAUNCHER = ROOT / "bin" / "agent-skills"
SCRIPT_BLOCK = re.compile(r"^# /// script$\s(?P<content>(^#(| .*)$\s)+)^# ///$", re.MULTILINE)


def script_metadata(text: str) -> dict:
    found = SCRIPT_BLOCK.search(text)
    assert found, "the launcher has no PEP 723 script block"
    lines = found.group("content").splitlines(keepends=True)
    return tomllib.loads("".join(line[2:] if line.startswith("# ") else line[1:] for line in lines))


class LauncherTest(unittest.TestCase):
    def test_launcher_and_pyproject_ask_for_the_same_python_and_dependencies(self) -> None:
        script = script_metadata(LAUNCHER.read_text(encoding="utf-8"))
        project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
        self.assertEqual(script["requires-python"], project["requires-python"])
        self.assertEqual(sorted(script["dependencies"]), sorted(project["dependencies"]))

    def test_a_link_to_the_launcher_runs_from_another_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            link = Path(tmp) / "agent-skills"
            try:
                link.symlink_to(LAUNCHER)
            except OSError as error:
                self.skipTest(f"this host cannot make a symlink: {error}")
            result = subprocess.run(
                [sys.executable, str(link), "--help"],
                cwd=tmp,
                capture_output=True,
                text=True,
                check=False,
                env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"},
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("usage: agent-skills", result.stdout)


if __name__ == "__main__":
    unittest.main()
