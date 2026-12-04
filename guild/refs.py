import re

from guild import names
from guild.errors import GuildError

_PR_RE = re.compile(r"^([^/#]+/[^/#]+)#(\d+)$")
_TASK_RE = re.compile(r"^([^/]+)/(.+)$")
_ASK_REF_RE = re.compile(r"^(pr|task|card):(.+)$")
_CARD_KEY_RE = re.compile(r"^[^\s/]+$")
_UNTIL_RE = re.compile(r"^pr:([^/#]+/[^/#]+)#(\d+):(merged|closed)$")


def parse_pr_ref(text):
    match = _PR_RE.match(text)
    if not match:
        raise GuildError("invalid PR ref '{}': expected owner/repo#number".format(text), 1)
    return match.group(1), int(match.group(2))


def parse_task_ref(text):
    match = _TASK_RE.match(text)
    if not match:
        raise GuildError("invalid task ref '{}': expected quest/tid".format(text), 1)
    return match.group(1), match.group(2)


def parse_card_key(text):
    if not _CARD_KEY_RE.match(text):
        raise GuildError("invalid card ref '{}': expected a key without spaces or slashes".format(text), 1)
    return text


def parse_ask_ref(text):
    match = _ASK_REF_RE.match(text)
    if not match:
        raise GuildError(
            "invalid ask ref '{}': expected pr:owner/repo#number, task:quest/tid or card:KEY".format(text),
            1,
        )
    kind, rest = match.group(1), match.group(2)
    if kind == "pr":
        repo, number = parse_pr_ref(rest)
        return "pr:{}#{}".format(repo, number)
    if kind == "card":
        return "card:{}".format(parse_card_key(rest))
    quest, tid = parse_task_ref(rest)
    return "task:{}/{}".format(quest, tid)


def parse_until(text):
    match = _UNTIL_RE.match(text)
    if not match:
        raise GuildError("invalid --until '{}': expected pr:owner/repo#number:merged|closed".format(text), 1)
    return {"repo": match.group(1), "number": int(match.group(2)), "state": match.group(3)}


DUNGEON_KINDS = ("quest", "epic", "task", "pr", "card", "item")
_DUNGEON_REF_RE = re.compile(r"^({}):(.+)$".format("|".join(DUNGEON_KINDS)))
_NO_SPACE_RE = re.compile(r"^\S+$")


def parse_dungeon_ref(text):
    match = _DUNGEON_REF_RE.match(text)
    if not match or match.group(2).strip() == "":
        raise GuildError(
            "invalid dungeon ref '{}': expected kind:ref with kind quest, epic, task, pr, card or item".format(text),
            1,
        )
    kind, rest = match.group(1), match.group(2)
    if kind == "pr":
        repo, number = parse_pr_ref(rest)
        return kind, "{}#{}".format(repo, number)
    if kind == "task":
        quest, tid = parse_task_ref(rest)
        return kind, "{}/{}".format(quest, tid)
    if kind == "card":
        return kind, parse_card_key(rest)
    if kind == "item":
        return kind, names.validate_name(rest, "item ref")
    if not _NO_SPACE_RE.match(rest):
        raise GuildError("invalid {} ref '{}': must not contain spaces".format(kind, rest), 1)
    return kind, rest
