import re
from pathlib import Path

from guild import (
    identity,
    localbase,
)
from guild.commands.hook_shell import (
    cd_destination,
    current_branch,
    gh_pr_target,
    git_global_options,
    hook_segments,
    is_delete_push,
    push_segments,
    resolve_push_branch,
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


_IDEA_TRANSFER_RE = re.compile(r"\bidea\b.*\b(export|unexport|import|confirm-export)\b")
_PYTHON_RE = re.compile(r"python(3(\.\d+)?)?")
_GUILD_MODULES = ("guild", "guild.cli")


def _guild_words(tokens):
    if not tokens:
        return []
    name = Path(tokens[0]).name
    if name == "guild":
        rest = tokens[1:]
    elif _PYTHON_RE.fullmatch(name):
        starts = [
            index + 2
            for index in range(len(tokens) - 1)
            if tokens[index] == "-m" and tokens[index + 1] in _GUILD_MODULES
        ]
        if not starts:
            return []
        rest = tokens[starts[0] :]
    else:
        return []
    return [token for token in rest if not token.startswith("-")]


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
    if _IDEA_TRANSFER_RE.search(command):
        return _IDEA_TRANSFER_DENY_REASON
    return None


def pre_answer(command):
    try:
        segments = hook_segments(command)
    except ValueError:
        reason = _unparseable_deny_reason(command)
        return None if reason is None else deny_result(reason)
    for tokens in segments:
        reason = _segment_deny_reason(tokens)
        if reason is not None:
            return deny_result(reason)
    return None


def deny_result(reason):
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }
