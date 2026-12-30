import re
from collections import Counter

from guild import paths, pii, sanitize
from guild.errors import GuildError
from guild.migrate_fields import LABEL_MAX_LENGTH, cut, one_line

_OLD_PERMISSION = "[old permission, it no longer applies] "
_ORIGIN_PREFIX_RE = re.compile(r"^\[from [^\]]*\] (?:" + re.escape(_OLD_PERMISSION) + ")?")
_PERMISSION_LINE_MAX_LENGTH = 120
_REVIEWED = {
    "parties": ("goal", "done_when", "reason", "next", "parked", "in_flight", "learned"),
    "quests": ("title", "tasks"),
    "prs": ("what", "waits", "title", "blocked_external"),
    "asks": ("question", "context", "options", "recommend"),
    "ideas": ("title", "description", "requester"),
    "dungeons": ("title", "goal", "done_when", "items"),
    "loot": ("text",),
}
_NESTED_TEXTS = ("title", "summary", "blocked_reason", "note")


def _memory_prefix(state, text):
    origin = cut(one_line(state["origin"]).replace("[", "").replace("]", ""), LABEL_MAX_LENGTH)
    mark = _OLD_PERMISSION if pii.looks_permission_like(text) else ""
    return f"[from {origin}, {state['created_at'][:10]}] {mark}"


def _missing_memory(plan, name, texts):
    folder = paths.memory_dir() / name
    existing = Counter(
        _ORIGIN_PREFIX_RE.sub("", sanitize.strip_control_sequences(path.read_text(errors="replace")))
        for path in folder.glob("*.md")
    )
    missing = []
    for text in texts:
        if existing[text]:
            existing[text] -= 1
            continue
        if pii.looks_permission_like(text):
            line = f"party {name}: memory reads like a permission, marked as old: {one_line(text)}"
            plan.review.append(cut(line, _PERMISSION_LINE_MAX_LENGTH))
        missing.append(_memory_prefix(plan.state, text) + text)
    return missing


def plan_memory(plan):
    fresh = {party["uid"] for party in plan.new["party"]}
    records = plan.identity.records
    for party in plan.state["parties"]:
        uid, old = party["uid"], party["name"]
        record = records.get(f"{uid}/memory")
        if record is not None:
            if (record["kind"], record["old"]) != ("memory", old):
                plan.problems.append(f"party {old}: its uid is that of the memory of {record['old']}")
            continue
        if uid not in fresh and uid not in records:
            continue
        name = plan.names["party"][old]
        texts = [
            plan.trim.block(f"party {name} memory", item["text"], pii.MEMORY_ITEM_MAX_LENGTH)
            for item in party["memory"]
        ]
        for text in texts:
            _review_text(plan, f"party {name} memory", text, party["project"])
        plan.memory[name] = {
            "uid": uid,
            "old": old,
            "digest": plan.digest(party["memory"]),
            "texts": _missing_memory(plan, name, texts),
        }


def _needed_repos(plan):
    needed = {project: set() for project, _ in plan.records if project is not None}
    for party in plan.new["party"]:
        if party["project"] is not None and party["cwd_in_repo"] is not None:
            needed[party["project"]].add(party["cwd_in_repo"]["repo"])
    for pr in plan.prs:
        if pr["project"] is not None:
            needed[pr["project"]].add(pr["repo"])
    return needed


def check_projects(plan):
    packaged = {project["name"]: set(project["repos"]) for project in plan.state["projects"]}
    for name, repos in sorted(_needed_repos(plan).items()):
        project = plan.projects.get(name)
        if project is None:
            config_file = plan.package.root / "config" / "projects" / f"{name}.json"
            plan.problems.append(
                f"project '{name}' is not registered here: copy {config_file}, fix its paths for this computer"
                f" and run `guild init-project {name} --config <copy>`"
            )
            continue
        lacking = sorted((repos & packaged.get(name, set())) - set(project["github"]["repos"]))
        if lacking:
            plan.problems.append(
                f"project '{name}' lacks {', '.join(lacking)}: add them to github.repos in"
                f" {paths.projects_config_dir() / f'{name}.json'}"
            )


def check_leftovers(plan):
    for party in plan.parties:
        folder = paths.memory_dir() / party["name"]
        handoff = paths.handoffs_dir() / f"{party['name']}-g1.md"
        if any(folder.glob("*.md")):
            plan.problems.append(f"memory files are left over in {folder}: move them or rename the party")
        if handoff.exists():
            plan.problems.append(f"a handoff file is left over at {handoff}: move it or rename the party")


def _texts(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [value[key] for key in _NESTED_TEXTS if isinstance(value.get(key), str)]
    if isinstance(value, list):
        return [text for item in value for text in _texts(item)]
    return []


def _review_text(plan, where, text, project):
    patterns = plan.projects[project].get("pii_patterns") or [] if project in plan.projects else []
    try:
        pii.validate_field(text, where, len(text), patterns)
    except GuildError as error:
        plan.review.append(error.message)


def review_texts(plan):
    for family, fields in _REVIEWED.items():
        for item in getattr(plan, family):
            label = next(item[key] for key in ("name", "slug", "number", "id") if key in item)
            for field in fields:
                for text in _texts(item[field]):
                    _review_text(plan, f"{family} {label} {field}", text, item.get("project"))
