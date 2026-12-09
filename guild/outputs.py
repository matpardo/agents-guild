import os
from pathlib import Path

from guild import config, names, paths

DEFAULT_DIR = "~/guild-outputs"
_ADVENTURER_PREFIX = "adventurer-"


def base_dir():
    override = os.environ.get("GUILD_OUTPUTS_DIR")
    if override:
        return Path(override).expanduser()
    global_config = config.load_global(paths.global_config_path())
    return Path(os.path.expanduser(global_config.get("outputs_dir", DEFAULT_DIR)))


def adventurer_owner(adventurer_id):
    return "{}{}".format(_ADVENTURER_PREFIX, adventurer_id)


def adventurer_id(owner):
    if not owner.startswith(_ADVENTURER_PREFIX) or not owner[len(_ADVENTURER_PREFIX) :].isdigit():
        return None
    return int(owner[len(_ADVENTURER_PREFIX) :])


def owner_dir(base, project, owner):
    names.validate_name(project, "project name")
    names.validate_name(owner, "outputs owner")
    return base / project / owner


def files(directory):
    if directory.is_symlink() or not directory.is_dir():
        return []
    found = []
    for root, dirs, entries in os.walk(directory):
        dirs[:] = sorted(name for name in dirs if not (Path(root) / name).is_symlink())
        for name in sorted(entries):
            path = Path(root) / name
            if path.is_symlink() or not path.is_file():
                continue
            found.append({"name": str(path.relative_to(directory)), "size": path.stat().st_size})
    return found


def owner_dirs(base):
    if not base.is_dir():
        return []
    found = []
    for project in sorted(base.iterdir()):
        if project.is_symlink() or not project.is_dir():
            continue
        found.extend(
            (project.name, owner.name, owner)
            for owner in sorted(project.iterdir())
            if owner.is_dir() or owner.is_symlink()
        )
    return found
