import datetime
import json
import re
from typing import NamedTuple

from guild import dungeon_tree, loot, migrate_files, migrate_state, names, refs, sanitize, timeutil
from guild.errors import GuildError
from guild.migrate_fields import one_line

_STATE_NAME = "state.json"
_MAX_NUMBER = 2**63 - 1
_STATE_MAX_BYTES = 64 << 20
_TEXT_MAX_BYTES = 1 << 20
_MAX_DEPTH = 32
_YEARS = range(2000, 2101)
_BUNDLE_HEADERS = (b"# v2 git bundle\n", b"# v3 git bundle\n")
_REPO_PART = r"[A-Za-z0-9_][A-Za-z0-9._-]*"
_REPO_RE = re.compile(f"{_REPO_PART}/{_REPO_PART}")
_BUNDLE_RE = re.compile(r"bundles/[A-Za-z0-9_][A-Za-z0-9._-]*\.bundle")
_PARTY_STATES = ("active", "awaiting-leader")
_TASK_STATES = ("queued", "active", "done", "blocked")


class Package(NamedTuple):
    root: object
    state: dict
    handoffs: dict


def _require(condition, message):
    if not condition:
        raise GuildError(message, 1)


def _text(value):
    _require(isinstance(value, str) and "\x00" not in value, "must be text")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise GuildError("must be valid text", 1) from None
    _require(len(value) <= _TEXT_MAX_BYTES, "is too long")


def _flag(value):
    _require(isinstance(value, bool), "must be true or false")


def _number(value):
    _require(type(value) is int and 0 <= value <= _MAX_NUMBER, "must be a whole number")


def _name(value):
    _text(value)
    names.validate_name(value, "name")


def _ref_word(value):
    _text(value)
    _require(value == sanitize.strip_control_sequences(value), "holds control or invisible characters")
    _require(value != "" and not value.startswith("-") and value.split() == [value], "is not a valid ref or id")


def _tid(value):
    _ref_word(value)
    _require("/" not in value, "must not contain '/'")


def _repo(value):
    _text(value)
    _require(_REPO_RE.fullmatch(value) is not None and ".." not in value, "must be owner/repo")


def _bundle(value):
    _text(value)
    _require(_BUNDLE_RE.fullmatch(value) is not None, "must be a file under bundles/")


def _file_name(value):
    _text(value)
    _require(value not in ("", ".", "..") and "/" not in value, "must be a plain file name")


def _ask_ref(value):
    _ref_word(value)
    _require(refs.parse_ask_ref(value) == value, "is not a valid ask ref")


def _date(value):
    _text(value)
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        raise GuildError("must be a date", 1) from None


def _moment(value):
    _text(value)
    try:
        year = timeutil.from_iso(value).year
    except ValueError:
        raise GuildError("must be a time", 1) from None
    _require(year in _YEARS, "must be between the years 2000 and 2100")


def _one_of(allowed):
    def check(value):
        _require(value in allowed, "must be one of " + ", ".join(allowed))

    return check


_MEMORY = {"text": _text}
_PARTY = {
    "uid": _ref_word,
    "name": _name,
    "project": (_name,),
    "state": _one_of(_PARTY_STATES),
    "goal": (_text,),
    "done_when": (_text,),
    "reason": (_text,),
    "starred": _flag,
    "parked": (_text,),
    "cwd": (_text,),
    "cwd_in_repo": ({"repo": _repo, "path": _text},),
    "permission_mode": (_text,),
    "next": (_text,),
    "handoff": (_file_name,),
    "memory": [_MEMORY],
}
_TASK = {
    "tid": _tid,
    "title": _text,
    "state": _one_of(_TASK_STATES),
    "summary": (_text,),
    "blocked_reason": (_text,),
    "no_sdd": _flag,
}
_QUEST = {
    "uid": _ref_word,
    "slug": _name,
    "project": (_name,),
    "party": (_name,),
    "epic": (_ref_word,),
    "title": _text,
    "after": (_name,),
    "left_by": (_text,),
    "tasks": [_TASK],
}
_PR = {
    "uid": _ref_word,
    "project": (_name,),
    "repo": _repo,
    "number": _number,
    "party": _text,
    "adventurer": (_number,),
    "task_quest": (_name,),
    "task_tid": (_tid,),
    "card": (_ref_word,),
    "what": _text,
    "waits": (_text,),
    "lifecycle": _ref_word,
    "branch": (_ref_word,),
    "title": (_text,),
    "gh_state": (_ref_word,),
    "gh_draft": (_number,),
    "needs_ask_answer": (_number,),
    "needs_human_pr_review": (_number,),
    "fixes_main": (_number,),
    "fixes_flaky": (_number,),
    "blocked_external": (_text,),
}
_ASK = {
    "uid": _ref_word,
    "id": _number,
    "project": (_name,),
    "party": _text,
    "question": _text,
    "context": _text,
    "refs": [_ask_ref],
    "options": [_text],
    "recommend": (_text,),
}
_IDEA = {
    "uid": _ref_word,
    "id": _number,
    "uuid": (_ref_word,),
    "title": _text,
    "description": _text,
    "requester": (_text,),
    "deadline": (_date,),
    "project": (_name,),
    "parties": [_name],
}
_ADVENTURER = {
    "uid": _ref_word,
    "id": _number,
    "project": (_name,),
    "job": _text,
    "task": (_ref_word,),
    "pending": (_text,),
}
_ITEM = {
    "kind": _one_of(refs.DUNGEON_KINDS),
    "ref": _ref_word,
    "note": (_text,),
    "added_by": _text,
    "state": (_one_of(dungeon_tree.ITEM_STATES),),
}
_DUNGEON = {
    "uid": _ref_word,
    "slug": _name,
    "project": _name,
    "title": _text,
    "goal": _text,
    "done_when": _text,
    "created_by": _text,
    "items": [_ITEM],
}
_LOOT = {
    "uid": _ref_word,
    "id": _number,
    "owner_kind": _one_of(loot.OWNER_KINDS),
    "owner": _name,
    "project": _name,
    "kind": _one_of(loot.KINDS),
    "text": _text,
    "state": _one_of(loot.DUNGEON_STATES),
    "added_by": _text,
}
_STATE = {
    "created_at": _moment,
    "origin": _text,
    "home": _text,
    "complete": _flag,
    "last_seq": _number,
    "projects": [{"name": _name, "repos": [_repo], "state_paths": [{"path": _text, "copy": (_text,)}]}],
    "bundles": [{"repo": _repo, "path": _text, "bundle": (_bundle,), "error": (_text,)}],
    "solo_players": [{"project": _name, "repo": _repo, "job": _text}],
    "parties": [_PARTY],
    "quests": [_QUEST],
    "prs": [_PR],
    "asks": [_ASK],
    "ideas": [_IDEA],
    "adventurers": [_ADVENTURER],
    "dungeons": [_DUNGEON],
    "loot": [_LOOT],
}
_FAMILIES = ("parties", "quests", "prs", "asks", "ideas", "adventurers", "dungeons", "loot")


def _check(value, shape, where):
    if isinstance(shape, tuple):
        if value is not None:
            _check(value, shape[0], where)
    elif isinstance(shape, list):
        _require(isinstance(value, list), f"state.json: {where} must be a list")
        for number, item in enumerate(value):
            _check(item, shape[0], f"{where}[{number}]")
    elif isinstance(shape, dict):
        _require(isinstance(value, dict), f"state.json: {where} must be an object")
        for key, inner in shape.items():
            _require(key in value, f"state.json: {where}.{key} is missing")
            _check(value[key], inner, f"{where}.{key}")
    else:
        try:
            shape(value)
        except GuildError as error:
            raise GuildError(f"state.json: {where}: {error.message}", 1) from None


def _require_unique(keys, what):
    seen = set()
    for key in keys:
        _require(key not in seen, f"state.json: {what} {key} is repeated")
        seen.add(key)


def _require_links(state):
    _require_unique([item["uid"] for family in _FAMILIES for item in state[family]], "uid")
    parties = [party["name"] for party in state["parties"]]
    quests = [quest["slug"] for quest in state["quests"]]
    dungeons = [dungeon["slug"] for dungeon in state["dungeons"]]
    _require_unique(parties, "party")
    _require_unique(quests, "quest")
    _require_unique(dungeons, "dungeon")
    _require_unique([(quest["slug"], task["tid"]) for quest in state["quests"] for task in quest["tasks"]], "task")
    _require_unique([(pr["repo"], pr["number"]) for pr in state["prs"]], "PR")
    for family in ("asks", "ideas", "adventurers", "loot"):
        _require_unique([item["id"] for item in state[family]], f"{family} id")
    _require_unique([idea["uuid"] for idea in state["ideas"] if idea["uuid"] is not None], "idea uuid")
    for quest in state["quests"]:
        _require(quest["party"] is None or quest["party"] in parties, f"state.json: quest {quest['slug']}: no party")
    owners = {"quest": quests, "dungeon": dungeons}
    for entry in state["loot"]:
        _require(entry["owner"] in owners[entry["owner_kind"]], f"state.json: loot {entry['id']}: no owner")
    for dungeon in state["dungeons"]:
        _require_items(dungeon)
    _require_no_cycle(state["quests"])


def _require_items(dungeon):
    for item in dungeon["items"]:
        parsed = refs.parse_dungeon_ref(f"{item['kind']}:{item['ref']}")
        _require(parsed == (item["kind"], item["ref"]), f"state.json: dungeon {dungeon['slug']}: invalid item")
    _require_unique([(item["kind"], item["ref"]) for item in dungeon["items"]], f"item of {dungeon['slug']}")


def _require_no_cycle(quests):
    after = {quest["slug"]: quest["after"] for quest in quests}
    for slug in after:
        seen = set()
        cursor = slug
        while cursor in after:
            _require(cursor not in seen, f"state.json: quest {slug} runs after itself")
            seen.add(cursor)
            cursor = after[cursor]


def load(root):
    try:
        return _load(root)
    except GuildError as error:
        raise GuildError(one_line(error.message), error.exit_code) from None


def _require_size(path, limit):
    _require(path.stat().st_size <= limit, f"cannot import: {path.name} is too large")


def _require_depth(state):
    pending = [(state, 1)]
    while pending:
        value, depth = pending.pop()
        _require(depth <= _MAX_DEPTH, "cannot import: state.json is nested too deep")
        if isinstance(value, dict):
            pending.extend((item, depth + 1) for item in value.values())
        elif isinstance(value, list):
            pending.extend((item, depth + 1) for item in value)


def _require_bundle(root, name):
    path = root / name
    _require(path.is_file(), f"cannot import: {name} is not in the package")
    with open(path, "rb") as reader:
        header = reader.read(len(_BUNDLE_HEADERS[0]))
    _require(header in _BUNDLE_HEADERS, f"cannot import: {name} is not a git bundle")


def _handoffs(root, parties):
    texts = {}
    for party in parties:
        name = party["handoff"]
        if name is None or not (root / "handoffs" / name).is_file():
            continue
        _require_size(root / "handoffs" / name, _TEXT_MAX_BYTES)
        texts[name] = (root / "handoffs" / name).read_text(encoding="utf-8", errors="replace")
    return texts


def _load(root):
    _require(root.is_dir(), f"cannot import: {root} is not a folder")
    try:
        migrate_files.verify_sums(root)
        _require_size(root / _STATE_NAME, _STATE_MAX_BYTES)
        state = json.loads((root / _STATE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as error:
        raise GuildError(f"cannot import: the package cannot be read: {error}", 1) from error
    _require_depth(state)
    _require(
        isinstance(state, dict) and state.get("format") == migrate_state.FORMAT,
        f"cannot import: {root} is not a {migrate_state.FORMAT} package",
    )
    _check(state, _STATE, "state")
    try:
        _require_links(state)
    except GuildError as error:
        raise GuildError(f"cannot import: {error.message}", error.exit_code) from None
    for bundle in state["bundles"]:
        if bundle["bundle"] is not None:
            _require_bundle(root, bundle["bundle"])
    return Package(root, state, _handoffs(root, state["parties"]))
