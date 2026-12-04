import io
import unittest
from contextlib import redirect_stderr, redirect_stdout

from agent_skills import cli
from fakes import FakeRunner


class WrongVerbTest(unittest.TestCase):
    def test_a_wrong_verb_names_the_nearest_verb(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(["clam"], FakeRunner())
        self.assertEqual(code, 2)
        self.assertIn("maybe you meant 'claim'?", err.getvalue())


if __name__ == "__main__":
    unittest.main()
