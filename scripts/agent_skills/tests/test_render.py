import unittest

from agent_skills import render
from agent_skills.tracker import Frontier, SubIssue


class TableRowTest(unittest.TestCase):
    def test_every_value_has_its_pipes_escaped(self) -> None:
        path, total = "a|b.md", "1|2"
        self.assertEqual(render.table_row(t"| {path} | {total} |"), "| a\\|b.md | 1\\|2 |")

    def test_a_conversion_and_a_format_spec_apply_before_the_escape(self) -> None:
        name, count = "x|y", 7
        self.assertEqual(render.table_row(t"| {name!r} | {count:>3} |"), "| 'x\\|y' |   7 |")

    def test_a_number_takes_a_numeric_format_spec_as_in_an_f_string(self) -> None:
        count, share = 7, 0.5
        self.assertEqual(render.table_row(t"| {count:03d} | {share:.0%} |"), "| 007 | 50% |")

    def test_a_pipe_in_a_title_does_not_break_the_frontier_row(self) -> None:
        sub = SubIssue(
            number=4, title="Pick A | B", state="OPEN", assignees=(), open_blockers=0, labels=()
        )
        report = render.frontier_report(1, "Parent", [sub], Frontier(4, ""))
        self.assertIn("| #4 | none | 0 | Pick A \\| B |", report)


if __name__ == "__main__":
    unittest.main()
