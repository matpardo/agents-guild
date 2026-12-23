import re
import unittest
from pathlib import Path

from guild import cli

_SKILL = Path(__file__).resolve().parent.parent / "skills" / "guild-officer" / "SKILL.md"
_COMMAND_RE = re.compile(r"`guild ([a-z][a-z-]*)(?: ([a-z][a-z-]*))?")


def _subparsers(parser):
    for action in parser._actions:
        if action.choices and hasattr(action, "_name_parser_map"):
            return action.choices
    return {}


class OfficerSkillTests(unittest.TestCase):
    def test_frontmatter_has_name_and_description(self):
        head = _SKILL.read_text().split("---")[1]
        self.assertIn("name: guild-officer\n", head)
        self.assertRegex(head, r"description: \S+")

    def test_every_named_command_exists_in_the_cli(self):
        top = _subparsers(cli.build_parser())
        named = _COMMAND_RE.findall(_SKILL.read_text())
        self.assertTrue(named)
        for command, sub in named:
            if command == "command":
                continue
            self.assertIn(command, top, command)
            children = _subparsers(top[command])
            if children and sub and not sub.startswith("-"):
                self.assertIn(sub, children, "{} {}".format(command, sub))


if __name__ == "__main__":
    unittest.main()
