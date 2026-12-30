import contextlib
import os
import shutil
import subprocess
import tempfile
from fnmatch import fnmatchcase
from pathlib import Path
from typing import NamedTuple

from guild.errors import GuildError

_CREDENTIAL_PATTERNS = (
    ".env",
    ".env.*",
    "*.env.local",
    "*.pem",
    "*.key",
    "id_rsa*",
    "id_ed25519*",
    "id_ecdsa*",
    "credentials.json",
    "*.p12",
    "*.pfx",
    ".netrc",
    ".npmrc",
)
_NOT_CREDENTIALS = (".env.example", ".env.sample", ".env.template")
_OVERRIDES = (
    "core.fsmonitor=false",
    "core.hooksPath=/dev/null",
    "core.splitIndex=false",
    "core.safecrlf=false",
    "commit.gpgsign=false",
    "i18n.commitEncoding=utf-8",
    "filter.lfs.clean=",
    "filter.lfs.smudge=",
    "filter.lfs.process=",
    "filter.lfs.required=false",
)
_ENVIRONMENT = {
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_OPTIONAL_LOCKS": "0",
    "GIT_NO_REPLACE_OBJECTS": "1",
    "GIT_AUTHOR_NAME": "migration",
    "GIT_AUTHOR_EMAIL": "migration@localhost",
    "GIT_COMMITTER_NAME": "migration",
    "GIT_COMMITTER_EMAIL": "migration@localhost",
}
_UNREADABLE = "could not open directory"


class _Packed(NamedTuple):
    bundle: Path | None
    refs: list
    left_out: dict
    warnings: list


def pack_repo(repo, destination):
    _refuse_incomplete(repo)
    destination = Path(destination).resolve()
    common = _git(repo, ["rev-parse", "--path-format=absolute", "--git-common-dir"], {}, None).rstrip("\n")
    object_format = _git(repo, ["rev-parse", "--show-object-format"], {}, None).strip()
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        store = Path(temporary) / "store.git"
        _init_bare(store, object_format)
        source_objects = os.path.join(common, "objects")
        (store / "objects" / "info" / "alternates").write_bytes(os.fsencode(_quoted(source_objects) + "\n"))
        _git(store, ["symbolic-ref", "HEAD", "refs/unborn/HEAD"], {}, None)
        warnings = []
        left_out = {}
        refs, remote_refs = _source_refs(repo)
        worktrees = _worktrees(repo)
        for number, worktree in enumerate(worktrees):
            if worktree["detached"]:
                refs[f"refs/packed/head/{number}"] = worktree["head"]
            dirty, found = _inspect(worktree)
            warnings.extend(found)
            if not dirty:
                continue
            label = _label(worktrees[0]["path"], worktree["path"])
            embedded = _embedded_repos(worktree["path"])
            warnings.extend(_embedded_warnings(worktree["path"], embedded, worktrees))
            index = Path(temporary) / f"index-{number}"
            snapshot, excluded = _snapshot(worktree, label, embedded, index, store, source_objects)
            refs[f"refs/packed/dirty/{number}"] = snapshot
            if excluded:
                left_out[label] = excluded
        _pack_stashes(repo, refs, warnings)
        _create_refs(store, refs)
        _add_stale_remote_refs(store, remote_refs, refs)
        if not refs:
            return _Packed(None, [], left_out, warnings)
        bundle = Path(temporary) / "packed.bundle"
        _git(store, ["bundle", "create", "--quiet", str(bundle), "--all"], {}, None)
        _verify(bundle, Path(temporary) / "verify.git", object_format, refs)
        with contextlib.suppress(PermissionError):
            bundle.chmod(0o600)
        os.replace(bundle, destination)
    return _Packed(destination, sorted(refs), left_out, warnings)


def fetch_bundle(repo, bundle, namespace):
    fsck = ["-c", "transfer.fsckObjects=true", "-c", "fetch.fsckObjects=true"]
    fetch = ["fetch", "--quiet", "--no-tags", "--no-prune", "--no-write-fetch-head", "--no-auto-gc"]
    args = [*fsck, *fetch, "--no-recurse-submodules", str(bundle), f"refs/*:{namespace}/*"]
    _git(repo, args, {}, None)


def _run(directory, args, extra_environment, stdin):
    environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    environment.update(_ENVIRONMENT)
    environment.update(extra_environment)
    overrides = [part for override in _OVERRIDES for part in ("-c", override)]
    command = ["git", "-C", str(directory), *overrides, *args]
    data = None if stdin is None else os.fsencode(stdin)
    return subprocess.run(command, capture_output=True, env=environment, input=data)


def _git(directory, args, extra_environment, stdin):
    result = _run(directory, args, extra_environment, stdin)
    if result.returncode != 0:
        error = os.fsdecode(result.stderr).strip()
        raise GuildError(f"git {' '.join(args)} failed in {directory}: {error}", 1)
    return os.fsdecode(result.stdout)


def _nul_separated(output):
    return [item for item in output.split("\0") if item]


def _refuse_incomplete(repo):
    if _git(repo, ["rev-parse", "--is-shallow-repository"], {}, None).strip() == "true":
        raise GuildError(f"{repo} is a shallow clone: run git fetch --unshallow, then pack it again", 1)
    partial = _run(repo, ["config", "--get-regexp", r"^(remote\..*\.promisor|extensions\.partialclone)$"], {}, None)
    if partial.returncode == 0:
        raise GuildError(f"{repo} is a partial clone: clone it again without a filter, then pack it", 1)


def _init_bare(path, object_format):
    args = ["init", "--quiet", "--bare", "--template=", f"--object-format={object_format}", str(path)]
    _git(path.parent, args, {}, None)


def _quoted(path):
    escaped = path.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _source_refs(repo):
    refs = {}
    remote_refs = {}
    fields = "%(objectname)%00%(refname)%00%(objecttype)%00%(*objecttype)%00%(symref)"
    for line in _git(repo, ["for-each-ref", f"--format={fields}"], {}, None).splitlines():
        oid, name, kind, peeled_kind, symref = line.split("\0")
        if name == "refs/stash" or (symref and name.startswith("refs/remotes/")):
            continue
        if name.startswith("refs/remotes/"):
            remote_refs["refs/packed/remotes/" + name.removeprefix("refs/remotes/")] = oid
        elif name.startswith(("refs/heads/", "refs/tags/")) or "commit" in (kind, peeled_kind):
            if name.startswith("refs/packed/"):
                name = "refs/packed/kept/" + name.removeprefix("refs/packed/")
            refs[name] = oid
    return refs, remote_refs


def _worktrees(repo):
    worktrees = []
    for line in _git(repo, ["worktree", "list", "--porcelain", "-z"], {}, None).split("\0"):
        key, _, value = line.partition(" ")
        if key == "worktree":
            worktrees.append({"path": value, "head": None, "detached": False, "bare": False})
        elif key == "HEAD" and set(value) != {"0"}:
            worktrees[-1]["head"] = value
        elif key in ("detached", "bare"):
            worktrees[-1][key] = True
    return worktrees


def _label(main, path):
    if path == main:
        return "."
    return path.removeprefix(main + os.sep)


def _encoded(path):
    return path.replace("%", "%25").replace("\n", "%0A")


def _inspect(worktree):
    path = worktree["path"]
    if worktree["bare"]:
        return False, []
    if not os.path.isdir(path):
        return False, [f"missing worktree, its files are not packed: {path}"]
    args = ["status", "--porcelain", "-z", "--untracked-files=normal", "--ignore-submodules=none"]
    status = _run(path, args, {}, None)
    warnings = []
    if status.returncode != 0 or _UNREADABLE in os.fsdecode(status.stderr):
        warnings.append(f"unreadable worktree, check its files by hand: {path}")
    if status.returncode != 0:
        return False, warnings
    if os.path.isfile(os.path.join(path, ".gitmodules")):
        warnings.append(f"submodules are not packed: {path}")
    if _git(path, ["ls-files", "-z", "--", ":(attr:filter=lfs)"], {}, None):
        warnings.append(f"LFS objects are not packed: {path}")
    return bool(status.stdout), warnings


def _embedded_warnings(path, embedded, worktrees):
    own = {worktree["path"] for worktree in worktrees}
    return [
        f"embedded repository is not packed: {os.path.join(path, name)}"
        for name in embedded
        if os.path.join(path, name) not in own
    ]


def _embedded_repos(path):
    untracked = _git(path, ["ls-files", "-z", "--others", "--exclude-standard"], {}, None)
    return [name.rstrip("/") for name in _nul_separated(untracked) if name.endswith("/")]


def _snapshot(worktree, label, embedded, index, store, source_objects):
    path = worktree["path"]
    head = worktree["head"]
    environment = {
        "GIT_INDEX_FILE": str(index),
        "GIT_OBJECT_DIRECTORY": str(store / "objects"),
        "GIT_ALTERNATE_OBJECT_DIRECTORIES": _quoted(source_objects),
    }
    source_index = Path(_git(path, ["rev-parse", "--path-format=absolute", "--git-path", "index"], {}, None)[:-1])
    if source_index.is_file():
        shutil.copy2(source_index, index)
    pathspecs = ["--", ".", *(f":(exclude,literal){name}" for name in embedded)] if embedded else []
    _git(path, ["add", "-A", *pathspecs], environment, None)
    if head is None:
        added = _git(path, ["ls-files", "-z"], environment, None)
    else:
        args = ["diff", "--cached", "--name-only", "-z", "--no-renames", "--diff-filter=A", head]
        added = _git(path, args, environment, None)
    excluded = [name for name in _nul_separated(added) if is_credential(name)]
    if excluded:
        removed = "".join(name + "\0" for name in excluded)
        _git(path, ["update-index", "--force-remove", "-z", "--stdin"], environment, removed)
    tree = _git(path, ["write-tree"], environment, None).strip()
    message = f"worktree: {_encoded(label)}\n" + "".join(f"left-out: {_encoded(name)}\n" for name in excluded)
    parents = [] if head is None else ["-p", head]
    commit = _git(path, ["commit-tree", "--no-gpg-sign", tree, *parents, "-F", "-"], environment, message)
    return commit.strip(), excluded


def is_credential(path):
    name = os.path.basename(path)
    if name in _NOT_CREDENTIALS:
        return False
    return any(fnmatchcase(name, pattern) for pattern in _CREDENTIAL_PATTERNS)


def _pack_stashes(repo, refs, warnings):
    listed = _git(repo, ["-c", "log.showSignature=false", "stash", "list", "--format=%H %P"], {}, None)
    for number, line in enumerate(listed.splitlines()):
        commit, *parents = line.split()
        refs[f"refs/packed/stash/{number}"] = commit
        if len(parents) < 3:
            continue
        names = _git(repo, ["ls-tree", "-r", "-z", "--name-only", parents[2]], {}, None)
        warnings.extend(
            f"stash@{{{number}}} of {repo} is packed with what looks like a credential: {name}"
            for name in _nul_separated(names)
            if is_credential(name)
        )


def _create_refs(store, refs):
    commands = "".join(f"create {name} {oid}\n" for name, oid in refs.items())
    _git(store, ["update-ref", "--stdin"], {}, commands)


def _add_stale_remote_refs(store, remote_refs, refs):
    for name, oid in remote_refs.items():
        if not _git(store, ["rev-list", "--max-count=1", oid, "--not", "--all"], {}, None):
            continue
        _create_refs(store, {name: oid})
        refs[name] = oid


def _verify(bundle, clone, object_format, refs):
    _init_bare(clone, object_format)
    _git(clone, ["fetch", "--quiet", "--no-auto-gc", str(bundle), "+refs/*:refs/*"], {}, None)
    _git(clone, ["fsck", "--connectivity-only", "--no-progress"], {}, None)
    listed = _git(clone, ["for-each-ref", "--format=%(refname) %(objectname)"], {}, None)
    fetched = dict(line.split(" ") for line in listed.splitlines())
    if fetched != refs:
        differing = sorted(name for name in refs.keys() | fetched.keys() if refs.get(name) != fetched.get(name))
        raise GuildError(f"the bundle {bundle.name} does not restore these refs: {', '.join(differing)}", 1)
