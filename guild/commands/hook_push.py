import subprocess
from pathlib import Path

from guild import (
    config,
    localbase,
    pr_records,
)
from guild.adapters import github
from guild.commands import merge_queue as merge_queue_commands
from guild.commands.hook import (
    cd_destination,
    current_branch,
    git_global_options,
    is_delete_push,
    push_segments,
    resolve_push_branch,
)
from guild.commands.hook_edit import claim_shared_areas_or_reasons
from guild.commands.hook_guards import gh_pr_arguments, gh_pr_command, gh_pr_target

_UNRESOLVED_BRANCH_MESSAGE = "guild: could not determine the branch for this push; PR state not verified"


def _push_invocation(tokens, default_cwd):
    if not tokens or Path(tokens[0]).name != "git":
        return None
    target_dir, remaining = git_global_options(tokens[1:], default_cwd)
    if not remaining or remaining[0] != "push":
        return None
    return target_dir, remaining[1:]


def _push_diff_paths(target_dir, base_ref):
    try:
        result = subprocess.run(
            ["git", "-C", str(target_dir), "diff", "--name-only", "{}...HEAD".format(base_ref)],
            capture_output=True,
            text=True,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return [line for line in result.stdout.splitlines() if line]


def _push_paths_or_result(target_dir):
    base_ref = localbase.origin_head_ref(target_dir)
    if base_ref is None:
        return None, {
            "blocked": False,
            "message": None,
            "system_message": "guild: could not determine base branch; shared_areas not checked",
        }
    paths = _push_diff_paths(target_dir, base_ref)
    if paths is None:
        return None, {
            "blocked": False,
            "message": None,
            "system_message": "guild: could not diff against {}; shared_areas not checked".format(base_ref),
        }
    return paths, None


def _file_cap_warning(ctx, target_dir, branch, paths):
    repo = localbase.origin_repo_slug(target_dir)
    if repo is None:
        return None
    project = config.resolve_project(ctx.cwd, config.load_all_projects(ctx.projects_dir))
    if project is None:
        return None
    project_data = config.load_project(ctx.projects_dir, project)
    cap = project_data.get("max_open_prs_per_file")
    if cap is None:
        return None
    external = pr_records.external_blocked_refs(ctx.conn)
    lines = []
    for path in sorted(paths):
        rows = merge_queue_commands.file_pr_rows(ctx.conn, external, repo, path, branch)
        if len(rows) >= cap:
            refs = ", ".join("{}#{} ({})".format(row["repo"], row["number"], row["party"]) for row in rows)
            lines.append("{}: {}".format(path, refs))
    if not lines:
        return None
    return "guild: open PRs already touch files of this push (cap {}); merge or rebase on those first\n{}".format(
        cap, "\n".join(lines)
    )


def _red_main_checks(ctx, repo):
    red = ctx.conn.execute(
        "SELECT source, reason, updated_at FROM main_status WHERE repo = ? AND red = 1 AND external IS NULL ORDER BY source",
        (repo,),
    ).fetchall()
    if not red:
        return None
    return "; ".join(
        "{} ({}, red since {})".format(row["reason"] or "no reason given", row["source"], row["updated_at"])
        for row in red
    )


_RED_MAIN_GATE_OFF_HINT = (
    '; to turn this gate off for the project, set "allow_ready_on_red_main": true in its guild config'
)


def _red_main_gate_off(ctx, repo):
    for project in config.load_all_projects(ctx.projects_dir):
        if repo in project["github"]["repos"]:
            return project.get("allow_ready_on_red_main") is True
    return False


def _fixes_main_pr_exists(ctx, repo, number, branch):
    if number is None and not branch:
        return False
    row = ctx.conn.execute(
        "SELECT 1 FROM prs WHERE repo = ? AND fixes_main = 1 AND lifecycle NOT IN ('merged', 'closed')"
        " AND (? IS NULL OR number = ?) AND (? IS NULL OR branch = ?)",
        (repo, number, number, branch, branch),
    ).fetchone()
    return row is not None


def _red_main_push_result(ctx, target_dir, branch, open_pr):
    repo = localbase.origin_repo_slug(target_dir)
    if repo is None or _red_main_gate_off(ctx, repo):
        return None
    checks = _red_main_checks(ctx, repo)
    if checks is None:
        return None
    if _fixes_main_pr_exists(ctx, repo, None, branch):
        return None
    if open_pr is None or open_pr["isDraft"]:
        warning = "guild: main of {} is red: {}; keep iterating in draft, do not mark the PR Ready".format(repo, checks)
        return {"blocked": False, "message": None, "system_message": warning}
    message = (
        "guild: main of {} is red: {}\n"
        "pushing to Ready PR #{} would fire CI on red main: go back to draft with `gh pr ready --undo {}`,"
        " wait for main green, or flag it with `guild pr set <ref> --fixes-main` if it repairs main{}"
    ).format(repo, checks, open_pr["number"], open_pr["number"], _RED_MAIN_GATE_OFF_HINT)
    return {"blocked": True, "message": message, "system_message": None}


def _flag_value(args, flags):
    for index, token in enumerate(args):
        if token in flags and index + 1 < len(args):
            return args[index + 1]
        for flag in flags:
            if flag.startswith("--") and token.startswith(flag + "="):
                return token[len(flag) + 1 :]
    return None


_CREATE_BOOLEAN_SHORT_FLAGS = frozenset("dfw")


def _creates_draft(args):
    for token in args:
        if token == "--draft":
            return True
        bundle = token[1:]
        if token.startswith("-") and not token.startswith("--") and "d" in bundle:
            if set(bundle) <= _CREATE_BOOLEAN_SHORT_FLAGS:
                return True
    return False


def _needs_cwd(tokens):
    if _push_invocation(tokens, None) is not None:
        return True
    command = gh_pr_command(tokens)
    return command is not None and command[1] in ("ready", "create")


def _gh_red_main_result(ctx, tokens, cwd):
    command = gh_pr_command(tokens)
    if command is None:
        return None
    global_repo, verb, args = command
    if verb == "ready" and "--undo" not in args:
        target = gh_pr_target(tokens, cwd)
        way_out = "keep the PR in draft (`gh pr ready --undo <n>`) and wait for main green"
    elif verb == "create" and not _creates_draft(args):
        repo, _ = gh_pr_arguments(args)
        target = {
            "repo": repo or global_repo or localbase.origin_repo_slug(cwd),
            "number": None,
            "branch": _flag_value(args, ("-H", "--head")) or current_branch(cwd),
        }
        way_out = "create it with `--draft` and wait for main green"
    else:
        return None
    if target["repo"] is None or _red_main_gate_off(ctx, target["repo"]):
        return None
    checks = _red_main_checks(ctx, target["repo"])
    if checks is None:
        return None
    if _fixes_main_pr_exists(ctx, target["repo"], target["number"], target["branch"]):
        return None
    message = (
        "guild: main of {} is red: {}\n"
        "this PR would fire CI on red main: {}, or flag it with `guild pr set <ref> --fixes-main` if it repairs main{}"
    ).format(target["repo"], checks, way_out, _RED_MAIN_GATE_OFF_HINT)
    return {"blocked": True, "message": message, "system_message": None}


def _billing_blocked_main_warning(ctx, target_dir):
    repo = localbase.origin_repo_slug(target_dir)
    if repo is None:
        return None
    blocked = ctx.conn.execute(
        "SELECT 1 FROM main_status WHERE repo = ? AND red = 1 AND external = 'billing'", (repo,)
    ).fetchone()
    if blocked is None:
        return None
    return "guild: main of {} is blocked by billing: CI will not run".format(repo)


def _shared_areas_push_result(ctx, target_dir, paths):
    reasons = claim_shared_areas_or_reasons(ctx.with_cwd(Path(target_dir)), paths)
    if not reasons:
        return None
    return {"blocked": True, "message": "\n".join(reasons), "system_message": None}


def _unresolved_branch_result():
    return {"blocked": False, "message": None, "system_message": _UNRESOLVED_BRANCH_MESSAGE}


def pre_push(ctx, command):
    try:
        segments = push_segments(command)
    except ValueError:
        return _unresolved_branch_result()
    warnings = []
    cwd = ctx.cwd
    for tokens in segments:
        is_cd, cwd = cd_destination(tokens, cwd)
        if is_cd:
            continue
        if cwd is None and _needs_cwd(tokens):
            return _unresolved_branch_result()
        gh_result = _gh_red_main_result(ctx, tokens, cwd)
        if gh_result is not None:
            return gh_result
        invocation = _push_invocation(tokens, cwd)
        if invocation is None:
            continue
        target_dir, push_args = invocation
        if is_delete_push(push_args):
            continue
        if not Path(target_dir).is_dir():
            return _unresolved_branch_result()
        branch = resolve_push_branch(push_args, target_dir)
        if not branch:
            return _unresolved_branch_result()
        try:
            prs = github.pr_list_for_branch(target_dir, branch, ["number", "state", "url", "isDraft"])
        except github.GhCommandError as error:
            return {
                "blocked": False,
                "message": None,
                "system_message": "guild: could not verify PR state for {}: {}".format(branch, error),
            }
        has_open = any(pr["state"] == "OPEN" for pr in prs)
        has_closed_or_merged = any(pr["state"] in ("MERGED", "CLOSED") for pr in prs)
        if not has_open and has_closed_or_merged:
            merged_or_closed = next(pr for pr in prs if pr["state"] in ("MERGED", "CLOSED"))
            return {
                "blocked": True,
                "message": "guild: branch {} belongs to merged/closed PR #{}; open a new branch/PR".format(
                    branch, merged_or_closed["number"]
                ),
                "system_message": None,
            }
        open_pr = next((pr for pr in prs if pr["state"] == "OPEN"), None)
        red_main_result = _red_main_push_result(ctx, target_dir, branch, open_pr)
        if red_main_result is not None and red_main_result["blocked"]:
            return red_main_result
        paths, failure = _push_paths_or_result(target_dir)
        if failure is not None:
            return failure
        shared_areas_result = _shared_areas_push_result(ctx, target_dir, paths)
        if shared_areas_result is not None:
            return shared_areas_result
        red_main_warning = None if red_main_result is None else red_main_result["system_message"]
        warnings.extend(
            warning
            for warning in (
                red_main_warning,
                _billing_blocked_main_warning(ctx, target_dir),
                _file_cap_warning(ctx.with_cwd(Path(target_dir)), target_dir, branch, paths),
            )
            if warning is not None
        )
    system_message = "\n".join(warnings) if warnings else None
    return {"blocked": False, "message": None, "system_message": system_message}
