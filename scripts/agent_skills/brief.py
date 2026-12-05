import re
from pathlib import Path

from agent_skills import CliError

STAGES = ("idea", "design", "spec", "plan", "build", "bug", "review")
COMMAND_NAMES = frozendict({"idea-refine": "idea", "interview-me": "design", "test": "bug"})
RULES_NOTE = (
    "These are all the rules of docs/agents/workflow.md that this stage needs. Do not read "
    "that file."
)

# A heading that is not in this table goes to every stage, so that owner text is never dropped.
SECTION_STAGES = frozendict(
    {
        "helpers": STAGES,
        "reports": STAGES,
        "stages": ("idea", "design"),
        "design": ("idea", "design", "spec"),
        "spec": ("spec",),
        "plan": ("plan",),
        "labels": ("plan",),
        "build": ("build", "bug"),
        "checks": ("build", "bug", "review"),
        "evidence": ("build", "bug", "review"),
        "unattended": STAGES,
        "review": ("review",),
        # The Earlier layout section names old spec and task paths that no stage works on.
        "earlier": (),
    }
)


MAIN_SESSION_HELPERS = frozenset({"brief", "issue", "pr", "ac", "land", "next"})
MAIN_SESSION_UNATTENDED = frozenset(
    {
        "pre-flight",
        "queue",
        "pause",
        "subagents",
        "review",
        "merge",
        "ci",
        "failed ci run",
        "land refused",
        "report",
    }
)
SECTION_DROPS = frozendict(
    {
        "helpers": frozendict({"build": MAIN_SESSION_HELPERS, "bug": MAIN_SESSION_HELPERS}),
        "unattended": frozendict(
            {"build": MAIN_SESSION_UNATTENDED, "bug": MAIN_SESSION_UNATTENDED}
        ),
    }
)
REVIEW_STEPS = Path(__file__).resolve().parents[2] / "references" / "workflow" / "review-steps.md"
HELPER_ROW = re.compile(r"\| `agent-skills (?P<key>[a-z-]+)")
LABELED_ITEM = re.compile(r"- \*\*(?P<key>[^*]+?):?\*\*")


def stage_name(name: str) -> str:
    stage = COMMAND_NAMES.get(name, name)
    if stage not in STAGES:
        raise ValueError(f"expected one of {', '.join(STAGES)}, got {name!r}")
    return stage


def sections(text: str) -> list[str]:
    pieces: list[str] = []
    for line in text.splitlines(keepends=True):
        if line.startswith("## ") or not pieces:
            pieces.append(line)
        else:
            pieces[-1] += line
    return pieces


def section_key(section: str) -> str | None:
    if not section.startswith("## "):
        return None
    words = section.removeprefix("## ").split(maxsplit=1)
    return words[0].lower() if words else ""


def stage_rules(intro: str) -> str:
    """Drops the title line and the first paragraph.

    The first paragraph tells the agent to read the whole file.
    """
    lines = [line for line in intro.splitlines(keepends=True) if not line.startswith("# ")]
    start = 0
    for wanted_blank in (True, False, True):
        while start < len(lines) and (not lines[start].strip()) == wanted_blank:
            start += 1
    return "".join(lines[start:])


def item_key(line: str) -> str | None:
    found = HELPER_ROW.prefixmatch(line) or LABELED_ITEM.prefixmatch(line)
    return found["key"].lower() if found else None


def stage_items(section: str, dropped: frozenset[str]) -> str:
    lines: list[str] = []
    dropping = False
    for line in section.splitlines(keepends=True):
        key = item_key(line)
        if key is not None:
            dropping = key in dropped
        elif not (line[:1].isspace() and line.strip()):
            dropping = False
        if not dropping:
            lines.append(line)
    return "".join(lines)


def review_steps() -> str:
    path = REVIEW_STEPS
    if not path.is_file():
        raise CliError(
            f"The review steps file {path} is missing from the agent-skills plugin. Install the "
            "plugin again."
        )
    return path.read_text()


def stage_sections(text: str, stage: str) -> list[str]:
    stage = stage_name(stage)
    kept = []
    for section in sections(text):
        key = section_key(section)
        if key is None:
            rules = stage_rules(section)
            if rules:
                kept.append(rules)
        elif stage in SECTION_STAGES.get(key, STAGES):
            dropped = SECTION_DROPS.get(key, {}).get(stage)
            kept.append(section if dropped is None else stage_items(section, dropped))
    return kept
