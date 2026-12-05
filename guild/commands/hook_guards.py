import re
from pathlib import Path

from guild import (
    identity,
    localbase,
)
from guild.commands.hook import (
    cd_destination,
    current_branch,
    deny_result,
    git_global_options,
    hook_segments,
    is_delete_push,
    push_segments,
    resolve_push_branch,
)

_GIT_WRITE_VERBS = ("push", "rebase", "commit")
_GH_PR_WRITE_VERBS = ("checkout", "comment", "review", "edit", "ready", "close", "merge")
_GH_PR_VALUE_FLAGS = ("-R", "--repo", "-b", "--body", "-F", "--body-file", "-t", "--title", "-B", "--base")
_GH_REPO_FLAGS = ("-R", "--repo")
_PR_NUMBER_RE = re.compile(r"^\d+$")
_PR_URL_RE = re.compile(r"github\.com/([^/]+/[^/]+)/pull/(\d+)")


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


def gh_pr_arguments(args):
    repo = None
    positional = None
    index = 0
    while index < len(args):
        token = args[index]
        if token in _GH_PR_VALUE_FLAGS:
            if token in _GH_REPO_FLAGS and index + 1 < len(args):
                repo = args[index + 1]
            index += 2
            continue
        if token.startswith("--repo="):
            repo = token[len("--repo=") :]
        if not token.startswith("-") and positional is None:
            positional = token
        index += 1
    return repo, positional


def gh_pr_command(tokens):
    if len(tokens) < 3 or Path(tokens[0]).name != "gh":
        return None
    global_repo = None
    index = 1
    while index + 1 < len(tokens):
        if tokens[index] in _GH_REPO_FLAGS:
            global_repo = tokens[index + 1]
            index += 2
        elif tokens[index].startswith("--repo="):
            global_repo = tokens[index][len("--repo=") :]
            index += 1
        else:
            break
    if index + 1 >= len(tokens) or tokens[index] != "pr":
        return None
    return global_repo, tokens[index + 1], tokens[index + 2 :]


def gh_pr_target(tokens, default_cwd):
    command = gh_pr_command(tokens)
    if command is None:
        return None
    global_repo, verb, args = command
    if verb not in _GH_PR_WRITE_VERBS:
        return None
    repo, positional = gh_pr_arguments(args)
    repo = repo or global_repo or localbase.origin_repo_slug(default_cwd)
    if positional is None:
        return {"repo": repo, "number": None, "branch": current_branch(default_cwd)}
    if _PR_NUMBER_RE.match(positional):
        return {"repo": repo, "number": int(positional), "branch": None}
    url_match = _PR_URL_RE.search(positional)
    if url_match:
        return {"repo": url_match.group(1), "number": int(url_match.group(2)), "branch": None}
    return {"repo": repo, "number": None, "branch": positional}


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
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": reason,
        }
    }


def pre_pr_owner(ctx, command):
    binding = identity.resolve_binding(ctx.conn, ctx.session_id)
    if binding is None:
        return None
    try:
        segments = push_segments(command)
    except ValueError:
        return None
    cwd = ctx.cwd
    for tokens in segments:
        is_cd, cwd = cd_destination(tokens, cwd)
        if is_cd or cwd is None:
            continue
        target = _pr_target(tokens, cwd)
        if target is None:
            continue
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
