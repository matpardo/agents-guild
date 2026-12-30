import hashlib
import json

from guild import migrate_state, names
from guild.errors import GuildError
from guild.migrate_fields import one_line

NAMED = {"party": ("parties", "name"), "quest": ("quests", "slug"), "dungeon": ("dungeons", "slug")}
_OWN_LABELS = ("human", "unbound session", "guild")


def parse_renames(values):
    renames = []
    for value in values:
        old, separator, new = value.partition("=")
        prefix, colon, rest = old.partition(":")
        kind, old = (prefix, rest) if colon else (None, old)
        if not separator or not old or (kind is not None and kind not in NAMED):
            raise GuildError(f"invalid --rename '{value}': use [party:|quest:|dungeon:]old=new", 1)
        renames.append((kind, old, names.validate_name(new, "new name")))
    return renames


def digest(item):
    return hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()


def refuse(problems):
    if not problems:
        return
    listed = "\n".join(f"- {one_line(problem)}" for problem in problems)
    raise GuildError(f"nothing was written, fix these and import again:\n{listed}", 1)


class Identity:
    def __init__(self, conn, state):
        query = "SELECT payload FROM events WHERE kind = 'migration.imported' ORDER BY seq"
        self.records = {}
        for row in conn.execute(query):
            payload = json.loads(row["payload"])
            self.records[payload["uid"]] = payload
        families = {kind: family for kind, (family, _) in NAMED.items()}
        families.update(ask="asks", idea="ideas", adventurer="adventurers", pr="prs", loot="loot")
        self.new = {kind: [] for kind in families}
        self.here = {kind: {} for kind in families}
        self.changed = []
        problems = []
        for kind, family in families.items():
            for item in state[family]:
                self._classify(conn, kind, item, problems)
        refuse(problems)

    def _classify(self, conn, kind, item, problems):
        key = old_key(kind, item)
        record = self.records.get(item["uid"])
        if record is not None:
            if (record["kind"], record["old"]) != (kind, key):
                problems.append(f"{kind} {key}: its uid is that of the imported {record['kind']} {record['old']}")
                return
            self.here[kind][key] = record["new"]
            if record["digest"] != digest(item):
                self.changed.append(f"{kind} {key}")
            return
        event = conn.execute("SELECT kind, payload FROM events WHERE id = ?", (item["uid"],)).fetchone()
        if event is None:
            self.new[kind].append(item)
            return
        if not _creates(event, kind, item):
            problems.append(f"{kind} {key}: its uid is the id of another local event")
            return
        self.here[kind][key] = key


def _creates(event, kind, item):
    family, fields = migrate_state.CREATION_KINDS.get(event["kind"], (None, ()))
    if family != kind:
        return False
    payload = json.loads(event["payload"])
    expected = (item["repo"], item["number"]) if kind == "pr" else (old_key(kind, item),)
    return tuple(payload[field] for field in fields) == expected


def old_key(kind, item):
    if kind == "pr":
        return f"{item['repo']}#{item['number']}"
    if kind in NAMED:
        return item[NAMED[kind][1]]
    return item["id"]


def _rename_targets(identity, kind, old):
    kinds = NAMED if kind is None else (kind,)
    return [
        found
        for found in kinds
        if old in identity.here[found] or any(old_key(found, item) == old for item in identity.new[found])
    ]


def _renamed(identity, renames, problems):
    chosen = {kind: {} for kind in NAMED}
    for kind, old, new in renames:
        targets = _rename_targets(identity, kind, old)
        if not targets:
            problems.append(f"--rename {old}={new} matches nothing that is imported")
        elif len(targets) > 1:
            problems.append(
                f"--rename {old}={new} is ambiguous: use {' or '.join(f'{t}:{old}={new}' for t in targets)}"
            )
        elif old in chosen[targets[0]]:
            problems.append(f"--rename of {targets[0]} {old} is repeated")
        elif identity.here[targets[0]].get(old, new) != new:
            problems.append(f"{targets[0]} {old} was already imported as {identity.here[targets[0]][old]}")
        else:
            chosen[targets[0]][old] = new
    return chosen


def assign_names(conn, identity, renames, problems):
    chosen = _renamed(identity, renames, problems)
    mapping = {}
    for kind, (table, column) in NAMED.items():
        mapping[kind] = dict(identity.here[kind])
        taken = {row[0] for row in conn.execute(f"SELECT {column} FROM {table}")}
        planned = set(mapping[kind].values())
        problems.extend(f"{kind} '{new}' was imported before and is not here" for new in planned - taken)
        for item in identity.new[kind]:
            old = old_key(kind, item)
            new = chosen[kind].get(old, old)
            mapping[kind][old] = new
            if new in taken:
                problems.append(f"{kind} '{new}' already exists here: pass --rename {kind}:{old}=<new name>")
            elif new in planned:
                problems.append(f"{kind} '{new}' would be created twice: pass another --rename for {kind}:{old}")
            planned.add(new)
    return mapping


def label(party_names, who):
    if who is None or who in _OWN_LABELS:
        return who
    if who in party_names:
        return party_names[who]
    return f"imported {who}"
