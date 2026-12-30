import json
from pathlib import Path
from typing import NamedTuple

from guild import config, migrate_files, names, paths
from guild.errors import GuildError

_PROJECTS = Path("projects")
_DELETED_IN_KEY = "outputs_dir"


class Configs(NamedTuple):
    projects: list
    missing: list
    kept: list
    commands: list
    paths: list
    dropped: list
    skipped: list


def _commands(project):
    found = [
        f"lifecycle {event}: {' '.join(entry['command'])}" for event, entry in project.get("lifecycle", {}).items()
    ]
    if project.get("notify") is not None:
        found.append(f"notify: {' '.join(project['notify']['command'])}")
    found.extend(f"health job {job['name']}: {job['command']}" for job in project.get("health_jobs", []))
    found.extend(
        f"solo player {player['job']}: {player['command']}"
        for player in project.get("solo_players", [])
        if "command" in player
    )
    validator = project.get("human_ready", {}).get("trace_validator")
    if validator is not None:
        found.append(f"trace validator: {' '.join(validator['command'])}")
    return found


def _load(source, loader, problems):
    try:
        return loader(source)
    except (GuildError, ValueError, TypeError) as error:
        problems.append(f"config of the package {source}: {getattr(error, 'message', error)}")
        return None


def _is_project_file(relative):
    if relative.parent != _PROJECTS or relative.suffix != ".json":
        return False
    try:
        names.validate_name(relative.stem, "project name")
    except GuildError:
        return False
    return True


def _same(target, content):
    return target.is_file() and not target.is_symlink() and target.read_bytes() == content


def _place(found, target, content):
    if not target.exists() and not target.is_symlink():
        found.missing.append((target, content))
        return True
    if _same(target, content):
        return True
    found.kept.append(target)
    return False


def _add_global(found, source, problems):
    data = _load(source, config.load_global, problems)
    if data is None:
        return
    content = source.read_bytes()
    if _DELETED_IN_KEY in data:
        del data[_DELETED_IN_KEY]
        content = (json.dumps(data, indent=2) + "\n").encode()
        found.dropped.append(f"guild.json key {_DELETED_IN_KEY}: it names a folder where guild deletes")
    _place(found, paths.global_config_path(), content)


def _add_project(found, source, target, problems):
    project = _load(source, config.load_project_file, problems)
    if project is None:
        return
    here = target.exists()
    if not _place(found, target, source.read_bytes()):
        return
    if not here:
        if project["name"] in {known["name"] for known in found.projects}:
            problems.append(f"two configs are for project {project['name']}: {target} of the package and one here")
            return
        found.projects.append(project)
    found.commands.extend(f"{target.name} {command}" for command in _commands(project))
    found.paths.append(f"{target.name} paths: {', '.join(str(path) for path in project['paths'])}")
    if project.get("state_paths"):
        found.paths.append(f"{target.name} state_paths: {', '.join(project['state_paths'])}")


def collect(package_root, projects_dir, problems, warnings):
    found = Configs(config.load_all_projects(projects_dir), [], [], [], [], [], [])
    folder = package_root / "config"
    for source in sorted(path for path in folder.rglob("*") if path.is_file()):
        relative = source.relative_to(folder)
        if migrate_files.is_config_secret(relative):
            warnings.append(f"not restored, it looks like a credential or realm file: {relative}")
        elif relative == Path(paths.global_config_path().name):
            _add_global(found, source, problems)
        elif _is_project_file(relative):
            _add_project(found, source, paths.config_dir() / relative, problems)
        else:
            found.skipped.append(f"not restored: {relative}")
    return found
