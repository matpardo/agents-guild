import os
from datetime import timezone
from pathlib import Path
from typing import NamedTuple

from guild import localbase, timeutil
from guild.migrate_fields import one_line

_CARRIED_MODES = ("default", "acceptEdits", "plan")


class Fetch(NamedTuple):
    bundle: Path
    repo: str
    clone: str
    namespace: str


def clones_by_repo(projects):
    clones = {}
    for project in projects:
        for clone in localbase.locate_clones(project):
            found = clones.setdefault(clone["repo"], [])
            if clone["path"] not in found:
                found.append(clone["path"])
    return clones


def _rehomed(path, old_home):
    normalized = Path(os.path.normpath(path))
    if not normalized.is_relative_to(old_home):
        return None
    return Path.home() / normalized.relative_to(old_home)


def _preferred(candidates, old_path, old_home):
    wanted = None if old_path is None else _rehomed(old_path, old_home)
    if wanted is None:
        return candidates[0]
    inside = [clone for clone in candidates if wanted.is_relative_to(clone)]
    return max(inside, key=len) if inside else candidates[0]


def _inside(path, roots):
    resolved = Path(os.path.realpath(path))
    return resolved.is_dir() and any(resolved.is_relative_to(os.path.realpath(root)) for root in roots)


def _roots(clones):
    return [*clones, *(tree["path"] for clone in clones for tree in localbase.worktrees(clone))]


def _folder(party, old_home, clones):
    place = party["cwd_in_repo"]
    if place is None:
        wanted = None if party["cwd"] is None else _rehomed(party["cwd"], old_home)
        every = [clone for found in clones.values() for clone in found]
        if wanted is None or not _inside(wanted, _roots(every)):
            return None
        return str(wanted)
    candidates = clones.get(place["repo"])
    if not candidates:
        return None
    clone = _preferred(candidates, party["cwd"], old_home)
    wanted = os.path.normpath(os.path.join(clone, place["path"]))
    return wanted if _inside(wanted, _roots([clone])) else clone


def party_cwd(party, old_home, clones, repos):
    folder = _folder(party, old_home, clones)
    if folder is not None and folder.isprintable():
        return folder
    return next((clone for repo in repos for clone in clones.get(repo, []) if clone.isprintable()), None)


def is_same_place(party, old_home, cwd):
    place = party["cwd_in_repo"]
    if place is not None:
        return os.path.normpath(cwd).endswith(os.path.normpath("/" + place["path"])) or place["path"] == "."
    return _rehomed(party["cwd"], old_home) == Path(cwd)


def start_folder(plan, name, party):
    project = plan.projects.get(party["project"])
    repos = [] if project is None else project["github"]["repos"]
    cwd = party_cwd(party, plan.state["home"], plan.clones, repos)
    if cwd is None and project is not None:
        plan.problems.append(
            f"party {name}: no clone of its project here to start in: clone {' or '.join(repos)}"
            f" where the paths of project {project['name']} find it ({', '.join(project['paths'])})"
        )
    elif cwd is None:
        plan.warnings.append(f"party {name}: it has no project and no folder: guild revive cannot start it")
    elif party["cwd"] is not None and not is_same_place(party, plan.state["home"], cwd):
        plan.warnings.append(f"party {name}: it starts in {cwd}, not in {party['cwd']}")
    return cwd


def carried_mode(plan, name, party, cwd):
    mode = party["permission_mode"]
    if mode is None:
        return None
    if cwd is not None and mode in _CARRIED_MODES:
        return mode
    plan.warnings.append(
        f"party {name}: permission mode {one_line(mode)} is not carried over, choose the mode when you start it"
    )
    return None


def fetches(package, clones):
    state = package.state
    stamp = timeutil.from_iso(state["created_at"]).astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    found, warnings, used = [], [], {}
    for bundle in state["bundles"]:
        repo = bundle["repo"]
        if bundle["error"] is not None:
            warnings.append(f"{repo} was not packed from {bundle['path']}: {bundle['error']}")
        if bundle["bundle"] is None:
            continue
        if repo not in clones:
            warnings.append(f"no clone of {repo} here: clone it and import again to fetch {bundle['bundle']}")
            continue
        used[repo] = used.get(repo, 0) + 1
        suffix = "" if used[repo] == 1 else f"-{used[repo]}"
        clone = _preferred(clones[repo], bundle["path"], state["home"])
        found.append(Fetch(package.root / bundle["bundle"], repo, clone, f"refs/migration/{stamp}{suffix}"))
    return found, warnings
