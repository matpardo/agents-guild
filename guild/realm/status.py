import re

from guild import loot, names, sanitize, timeutil
from guild.errors import GuildError

MAX_PROJECTS = 50
MAX_PARTIES = 20
MAX_DUNGEONS = 3
MAX_LOOT_TEXT = 120
MAX_NEXT_TEXT = 160
_MAX_NAME_LENGTH = 64
_MAX_ISO_LENGTH = 64
_COUNT_KEYS = ("parties", "open_quests", "open_prs", "ready_prs", "open_asks")
_PROJECT_KEYS = frozenset(("name",) + _COUNT_KEYS + ("main_red",))
_STATUS_KEYS = frozenset(("guild", "generated_at", "projects"))
_PARTY_KEYS = frozenset(("name", "project", "dungeons", "loot", "state", "idle_since", "ready_to_resume", "next"))
_PARTY_STATES = frozenset(("live", "parked", "handed off", "stopped"))
_LOOT_KEYS = frozenset(("kind", "text"))
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_INVALID = "invalid status"


def _reject():
    raise GuildError(_INVALID, 1)


def _check_name(value):
    if not isinstance(value, str) or not value or len(value) > _MAX_NAME_LENGTH:
        _reject()
    try:
        names.validate_name(value, "name")
    except GuildError:
        _reject()


def _check_count(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        _reject()


def _check_iso(value):
    if not isinstance(value, str) or len(value) > _MAX_ISO_LENGTH:
        _reject()
    try:
        timeutil.from_iso(value)
    except ValueError:
        _reject()


def _check_project(project):
    if not isinstance(project, dict) or set(project) != _PROJECT_KEYS:
        _reject()
    _check_name(project["name"])
    for key in _COUNT_KEYS:
        _check_count(project[key])
    if not isinstance(project["main_red"], bool):
        _reject()


def _check_text(value, max_length):
    if not isinstance(value, str) or len(value) > max_length:
        _reject()
    if _CONTROL_RE.search(value) or sanitize.strip_control_sequences(value) != value:
        _reject()


def _check_optional_text(value, max_length):
    if value is not None:
        _check_text(value, max_length)


def _check_loot(value):
    if value is None:
        return
    if not isinstance(value, dict) or set(value) != _LOOT_KEYS or value["kind"] not in loot.KINDS:
        _reject()
    _check_text(value["text"], MAX_LOOT_TEXT)


def _check_party(party):
    if not isinstance(party, dict) or set(party) != _PARTY_KEYS:
        _reject()
    _check_name(party["name"])
    _check_name(party["project"])
    dungeons = party["dungeons"]
    if not isinstance(dungeons, list) or len(dungeons) > MAX_DUNGEONS:
        _reject()
    for slug in dungeons:
        _check_name(slug)
    _check_loot(party["loot"])
    if party["state"] not in _PARTY_STATES:
        _reject()
    if party["idle_since"] is not None:
        _check_iso(party["idle_since"])
    if not isinstance(party["ready_to_resume"], bool):
        _reject()
    _check_optional_text(party["next"], MAX_NEXT_TEXT)


def _check_parties(parties):
    if not isinstance(parties, list) or len(parties) > MAX_PARTIES:
        _reject()
    for party in parties:
        _check_party(party)


def validate(payload, expect_received_at):
    if not isinstance(payload, dict):
        _reject()
    expected_keys = _STATUS_KEYS | {"received_at"} if expect_received_at else _STATUS_KEYS
    if not expected_keys <= set(payload) <= expected_keys | {"parties"}:
        _reject()
    _check_name(payload["guild"])
    _check_iso(payload["generated_at"])
    if expect_received_at:
        _check_iso(payload["received_at"])
    projects = payload["projects"]
    if not isinstance(projects, list) or len(projects) > MAX_PROJECTS:
        _reject()
    for project in projects:
        _check_project(project)
    if "parties" in payload:
        _check_parties(payload["parties"])
    return payload
