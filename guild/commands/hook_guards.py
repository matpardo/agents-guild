import re
from pathlib import Path

from guild import (
    identity,
    localbase,
)
from guild.commands.hook_shell import (
    ASSIGNMENT_TOKEN_RE,
    COMMAND_WRAPPERS,
    SHELLS,
    cd_destination,
    command_segments,
    current_branch,
    gh_pr_target,
    git_global_options,
    hook_segments,
    is_delete_push,
    push_segments,
    resolve_push_branch,
    shell_script,
)

_GIT_WRITE_VERBS = ("push", "rebase", "commit")


def _git_pr_target(tokens, default_cwd):
    if not tokens or Path(tokens[0]).name != "git":
        return None
    target_dir, remaining = git_global_options(tokens[1:], default_cwd)
    if not remaining or remaining[0] not in _GIT_WRITE_VERBS:
        return None
    if remaining[0] == "push":
        if is_delete_push(remaining[1:]):
            return None
        branch = resolve_push_branch(remaining[1:], target_dir)
    else:
        branch = current_branch(target_dir)
    if not branch:
        return None
    return {"repo": localbase.origin_repo_slug(target_dir), "number": None, "branch": branch}


def _pr_target(tokens, default_cwd):
    git_target = _git_pr_target(tokens, default_cwd)
    if git_target is not None:
        return git_target
    return gh_pr_target(tokens, default_cwd)


def _foreign_pr(ctx, binding, target):
    if target["number"] is None and not target["branch"]:
        return None
    if target["number"] is not None and target["repo"] is None:
        return None
    return ctx.conn.execute(
        "SELECT repo, number, party FROM prs"
        " WHERE party != ? AND COALESCE(gh_state, 'OPEN') = 'OPEN'"
        " AND (? IS NULL OR repo = ?) AND (? IS NULL OR number = ?) AND (? IS NULL OR branch = ?)"
        " ORDER BY repo, number LIMIT 1",
        (
            binding["party"],
            target["repo"],
            target["repo"],
            target["number"],
            target["number"],
            target["branch"],
            target["branch"],
        ),
    ).fetchone()


def _foreign_pr_confirmation(binding, row):
    reason = "guild: {}#{} belongs to party '{}'; this session is party '{}' — confirm before touching it".format(
        row["repo"], row["number"], row["party"], binding["party"]
    )
    return _ask(reason)


def _ask(reason):
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": reason,
        }
    }


def _pr_targets(command, default_cwd):
    try:
        segments = push_segments(command)
    except ValueError:
        return
    cwd = default_cwd
    for tokens in segments:
        is_cd, cwd = cd_destination(tokens, cwd)
        if is_cd or cwd is None:
            continue
        target = _pr_target(tokens, cwd)
        if target is not None:
            yield target


def _retired_confirmation(ctx, command):
    retired = identity.retired_from(ctx.conn, ctx.session_id)
    if retired is None or next(_pr_targets(command, ctx.cwd), None) is None:
        return None
    return _ask("guild: {} — confirm before writing".format(identity.retired_message(retired)))


def pre_pr_owner(ctx, command):
    binding = identity.resolve_binding(ctx.conn, ctx.session_id)
    if binding is None:
        return _retired_confirmation(ctx, command)
    for target in _pr_targets(command, ctx.cwd):
        row = _foreign_pr(ctx, binding, target)
        if row is not None:
            return _foreign_pr_confirmation(binding, row)
    return None


_DENIED_ANSWER_SUBCOMMANDS = ("answer", "dismiss")
_ANSWER_DENY_REASON = "guild: agents cannot answer or dismiss an ask; only a human may run this outside a session"
_REALM_DENY_REASON = (
    "guild: agents cannot run realm commands other than status and doctor; only a human may run this outside a session"
)


_IDEA_TRANSFER_SUBCOMMANDS = ("export", "unexport", "import", "confirm-export")
_IDEA_TRANSFER_DENY_REASON = (
    "guild: agents cannot export, import or confirm ideas; only a human may run this outside a session"
)


_MIGRATE_IMPORT_DENY_REASON = (
    "guild: agents may only run `guild migrate import --dry-run`; a human applies an import outside a session"
)
_MIGRATE_IMPORT_RE = re.compile(r"\bmigrate\b[\s\S]*\bimport\b")
_IDEA_TRANSFER_RE = re.compile(r"\bidea\b.*\b(export|unexport|import|confirm-export)\b")
_PYTHON_RE = re.compile(r"python(3(\.\d+)?)?")
_GUILD_MODULES = ("guild", "guild.cli")
_MODULE_FLAG_RE = re.compile(r"-[A-Za-z]*?m(.*)")
_MIGRATE_WRAPPERS = (*COMMAND_WRAPPERS, "setsid")


def _module_end(tokens, index):
    match = _MODULE_FLAG_RE.fullmatch(tokens[index])
    if match is None:
        return None
    if match[1] in _GUILD_MODULES:
        return index + 1
    if not match[1] and index + 1 < len(tokens) and tokens[index + 1] in _GUILD_MODULES:
        return index + 2
    return None


def _guild_words(tokens):
    if not tokens:
        return []
    name = Path(tokens[0]).name
    if name == "guild":
        rest = tokens[1:]
    elif _PYTHON_RE.fullmatch(name):
        ends = [_module_end(tokens, index) for index in range(1, len(tokens))]
        start = next((end for end in ends if end is not None), None)
        if start is None:
            return []
        rest = tokens[start:]
    else:
        return []
    return [token for token in rest if not token.startswith("-")]


def _is_redirection(token):
    return set(token) <= set("<>&|") and bool(set(token) & set("<>"))


def _without_redirections(tokens):
    kept = []
    is_target = False
    for token in tokens:
        if is_target:
            is_target = False
            continue
        if not _is_redirection(token):
            kept.append(token)
            continue
        is_target = True
        if kept and kept[-1].isdigit():
            kept.pop()
    return kept


def _may_run_guild(name):
    return name == "guild" or name in SHELLS or _PYTHON_RE.fullmatch(name) is not None


def _only_reads(invocation):
    flags = invocation[: invocation.index("--")] if "--" in invocation else invocation
    return any(flag in flags for flag in ("--dry-run", "--help", "-h"))


def _invocations(tokens):
    while tokens and ASSIGNMENT_TOKEN_RE.match(tokens[0]):
        tokens = tokens[1:]
    if not tokens:
        return []
    if Path(tokens[0]).name not in _MIGRATE_WRAPPERS:
        return [tokens]
    return [tokens[start:] for start, token in enumerate(tokens) if _may_run_guild(Path(token).name)]


def _applies_import(command):
    for segment in command_segments(command):
        for tokens in _invocations(segment):
            script = shell_script(tokens)
            if script is not None and _applies_import(script):
                return True
            invocation = _without_redirections(tokens)
            if _guild_words(invocation)[:2] == ["migrate", "import"] and not _only_reads(invocation):
                return True
    return False


def _segment_deny_reason(tokens):
    words = _guild_words(tokens)
    if words[:1] and words[0] in _DENIED_ANSWER_SUBCOMMANDS:
        return _ANSWER_DENY_REASON
    if words[:1] == ["realm"] and words[1:2] not in (["status"], ["doctor"]):
        return _REALM_DENY_REASON
    if words[:1] == ["idea"] and words[1:2] and words[1] in _IDEA_TRANSFER_SUBCOMMANDS:
        return _IDEA_TRANSFER_DENY_REASON
    return None


def _unparseable_deny_reason(command):
    if re.search(r"\bguild\b", command) is None:
        return None
    if re.search(r"\b(answer|dismiss)\b", command):
        return _ANSWER_DENY_REASON
    if re.search(r"\brealm\b", command):
        return _REALM_DENY_REASON
    if _MIGRATE_IMPORT_RE.search(command):
        return _MIGRATE_IMPORT_DENY_REASON
    if _IDEA_TRANSFER_RE.search(command):
        return _IDEA_TRANSFER_DENY_REASON
    return None


def pre_answer(command):
    try:
        segments = hook_segments(command)
        applies_import = _applies_import(command)
    except ValueError:
        reason = _unparseable_deny_reason(command)
        return None if reason is None else deny_result(reason)
    for tokens in segments:
        reason = _segment_deny_reason(tokens)
        if reason is not None:
            return deny_result(reason)
    return deny_result(_MIGRATE_IMPORT_DENY_REASON) if applies_import else None


def deny_result(reason):
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }
