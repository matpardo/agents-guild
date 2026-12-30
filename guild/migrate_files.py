import hashlib
import os
from pathlib import Path

from guild import migrate_repos, pii
from guild.errors import GuildError

SUMS_NAME = "SHA256SUMS"
_CHUNK = 1 << 20
_TOKEN_FILES = ("realm.json", "realm-hub.json")
_PKI_DIR = "realm-hub"


class Copied:
    def __init__(self):
        self.left_out = []
        self.skipped = []


def is_config_secret(relative):
    if relative.parts[0] == _PKI_DIR:
        return True
    return relative.name.startswith(_TOKEN_FILES) or migrate_repos.is_credential(relative.name)


def is_secret(relative):
    return migrate_repos.is_credential(relative.name)


def copy_tree(source, target, leave_out, copied):
    if source.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        _copy_file(source, target)
        return
    target.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        _copy_entries(source, target, Path(), leave_out, copied)


def _copy_entries(source, target, relative, leave_out, copied):
    with os.scandir(source / relative) as scanned:
        entries = sorted(scanned, key=lambda entry: entry.name)
    for entry in entries:
        name = relative / entry.name
        if entry.is_symlink():
            copied.skipped.append(f"symbolic link: {entry.path}")
        elif leave_out(name):
            copied.left_out.append(entry.path)
        elif entry.is_dir():
            (target / name).mkdir()
            _copy_entries(source, target, name, leave_out, copied)
        elif entry.is_file():
            _copy_file(Path(entry.path), target / name)
        else:
            copied.skipped.append(f"not a regular file: {entry.path}")


def _copy_file(source, target):
    with open(source, "rb") as reader, open(target, "xb") as writer:
        while chunk := reader.read(_CHUNK):
            writer.write(chunk)


def files_in(package):
    return sorted(path for path in package.rglob("*") if path.is_file())


def secret_hits(package, names):
    hits = []
    for name in names:
        root = package / name
        for path in [root] if root.is_file() else files_in(root):
            with open(path, encoding="utf-8", errors="replace") as lines:
                hits.extend(
                    (str(path.relative_to(package)), number)
                    for number, line in enumerate(lines, start=1)
                    if pii.holds_secret(line)
                )
    return hits


def _sum_line(package, path):
    digest = hashlib.sha256()
    with open(path, "rb") as reader:
        while chunk := reader.read(_CHUNK):
            digest.update(chunk)
    name = os.fsencode(path.relative_to(package))
    escaped = name.replace(b"\\", b"\\\\").replace(b"\n", b"\\n").replace(b"\r", b"\\r")
    mark = b"" if escaped == name else b"\\"
    return mark + digest.hexdigest().encode() + b"  " + escaped + b"\n"


def changed_since_sums(package):
    sums = package / SUMS_NAME
    known = set(sums.read_bytes().splitlines(keepends=True)) if sums.is_file() else set()
    return [
        str(path.relative_to(package))
        for path in sorted(package.rglob("*"))
        if path != sums and (path.is_symlink() or path.is_file()) and _sum_line(package, path) not in known
    ]


def verify_sums(package):
    for path in package.rglob("*"):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise GuildError(f"cannot import: {path} is a symbolic link or not a regular file", 1)
    sums = package / SUMS_NAME
    if not sums.is_file():
        raise GuildError(f"cannot import: {package} has no {SUMS_NAME}", 1)
    listed = sorted(sums.read_bytes().splitlines(keepends=True))
    found = sorted(_sum_line(package, path) for path in files_in(package) if path != sums)
    if listed == found:
        return
    changed = changed_since_sums(package)
    detail = ", ".join(changed[:3]) if changed else "a listed file is missing"
    raise GuildError(f"cannot import: the files of {package} do not match {SUMS_NAME}: {detail}", 1)


def write_sums(package):
    sums = package / SUMS_NAME
    if sums.exists():
        raise GuildError(f"cannot export: {SUMS_NAME} already exists in {package}", 1)
    sums.write_bytes(b"".join(_sum_line(package, path) for path in files_in(package)))
