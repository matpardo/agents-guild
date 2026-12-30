import argparse
import json
import os
import sys
from pathlib import Path

from guild import (
    db,
    notify,
    origin,
    paths,
    session_info,
    timeutil,
    version,
)
from guild.commands import cli_asks, cli_common, cli_people, cli_raids, cli_setup, cli_views, cli_work
from guild.commands import hook as hook_commands
from guild.commands import hook_edit as hook_edit_commands
from guild.commands import hook_guards as hook_guards_commands
from guild.commands import hook_push as hook_push_commands
from guild.context import RunContext
from guild.errors import GuildError

HOOK_NAMES = (
    "session-start",
    "prompt-submit",
    "pre-push",
    "pre-pr-owner",
    "pre-answer",
    "post-tool-use",
    "pre-edit",
    "pre-commit",
    "notification",
    "stop",
    "stop-failure",
    "subagent-start",
    "subagent-stop",
    "pre-compact",
)
_COMMANDS_NAMING_THEIR_SESSION = ("statusline",)
_HOOK_HELP = "internal: Claude Code and git hook entry points"


def _build_hook_parser():
    parser = argparse.ArgumentParser(prog="guild hook", description=_HOOK_HELP)
    parser.add_argument("hook_name", choices=HOOK_NAMES)
    return parser


def _add_hook_parser(subparsers):
    hook = subparsers.add_parser("hook", help=_HOOK_HELP)
    hook.add_argument("hook_name", choices=HOOK_NAMES)


_COMMAND_BUILDERS = {
    "whoami": cli_setup.add_whoami_parser,
    "doctor": cli_setup.add_doctor_parser,
    "wire-settings": cli_setup.add_wire_settings_parser,
    "unwire-settings": cli_setup.add_unwire_settings_parser,
    "init-project": cli_setup.add_init_project_parser,
    "party": cli_work.add_party_parser,
    "quest": cli_work.add_quest_parser,
    "dungeon": cli_work.add_dungeon_parser,
    "loot": cli_work.add_loot_parser,
    "task": cli_work.add_task_parser,
    "pr": cli_work.add_pr_parser,
    "finding": cli_work.add_finding_parser,
    "ask": cli_asks.add_ask_parser,
    "answer": cli_asks.add_answer_parser,
    "dismiss": cli_asks.add_dismiss_parser,
    "asks": cli_asks.add_asks_parser,
    "notice": cli_asks.add_notice_parser,
    "notices": cli_asks.add_notices_parser,
    "idea": cli_asks.add_idea_parser,
    "ideas": cli_asks.add_ideas_parser,
    "adventurer": cli_people.add_adventurer_parser,
    "adventurers": cli_people.add_adventurers_parser,
    "solo": cli_people.add_solo_parser,
    "claim": cli_people.add_claim_parser,
    "release": cli_people.add_release_parser,
    "claims": cli_people.add_claims_parser,
    "memory": cli_people.add_memory_parser,
    "realm": cli_people.add_realm_parser,
    "raid": cli_raids.add_raid_parser,
    "base": cli_raids.add_base_parser,
    "raids": cli_raids.add_raids_parser,
    "merge-queue": cli_raids.add_merge_queue_parser,
    "review-md": cli_raids.add_review_md_parser,
    "main": cli_raids.add_main_parser,
    "board": cli_views.add_board_parser,
    "history": cli_views.add_history_parser,
    "cost": cli_views.add_cost_parser,
    "next": cli_views.add_next_parser,
    "handoff": cli_views.add_handoff_parser,
    "outputs": cli_views.add_outputs_parser,
    "sync": cli_views.add_sync_parser,
    "lifecycle": cli_views.add_lifecycle_parser,
    "resources": cli_views.add_resources_parser,
    "compact": cli_views.add_compact_parser,
    "drift": cli_views.add_drift_parser,
    "revive": cli_views.add_revive_parser,
    "triage": cli_views.add_triage_parser,
    "officer": cli_views.add_officer_parser,
    "brief": cli_views.add_brief_parser,
    "inbox": cli_views.add_inbox_parser,
    "statusline": cli_setup.add_statusline_parser,
    "hook": _add_hook_parser,
    "seed": cli_setup.add_seed_parser,
    "rebuild": cli_setup.add_rebuild_parser,
    "export": cli_setup.add_export_parser,
    "migrate": cli_setup.add_migrate_parser,
    "web": cli_setup.add_web_parser,
}


def _new_parser():
    parser = argparse.ArgumentParser(
        prog="guild",
        description=(
            "Guild coordinates parallel Claude Code sessions. See docs/commands.md for the full reference."
            " guild --version prints the installed version."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True, metavar="<command>")
    return parser, subparsers


def build_parser():
    parser, subparsers = _new_parser()
    for builder in _COMMAND_BUILDERS.values():
        builder(subparsers)
    return parser


def _build_parser_for(argv):
    if not argv or argv[0] not in _COMMAND_BUILDERS:
        return build_parser()
    parser, subparsers = _new_parser()
    _COMMAND_BUILDERS[argv[0]](subparsers)
    return parser


def _nearest_existing_dir(path):
    while not path.is_dir() and path != path.parent:
        path = path.parent
    return path


def _current_dir():
    try:
        return Path.cwd()
    except FileNotFoundError:
        shell_pwd = os.environ.get("PWD")
        if not shell_pwd:
            raise GuildError("the current directory was deleted and PWD is not set", 1) from None
        return _nearest_existing_dir(Path(shell_pwd))


def _hook_cwd(stdin_data):
    stdin_cwd = stdin_data.get("cwd")
    if stdin_cwd is None:
        return _current_dir()
    return _nearest_existing_dir(Path(stdin_cwd))


def _build_context(session_id, cwd):
    conn = db.connect(paths.db_path())
    paths.ensure_private_dir(paths.state_dir())
    paths.ensure_private_dir(paths.handoffs_dir())
    paths.ensure_private_dir(paths.projects_config_dir())
    paths.ensure_private_dir(paths.memory_dir())
    return RunContext(
        conn,
        session_id,
        cwd,
        timeutil.utcnow(),
        origin.current_origin(),
        paths.claude_sessions_dir(),
        paths.projects_config_dir(),
        paths.state_dir(),
    )


def _run_pre_push_hook(stdin_data):
    try:
        tool_input = stdin_data.get("tool_input", {})
        command = tool_input.get("command", "")
        cwd = _hook_cwd(stdin_data)
        ctx = _build_context(stdin_data.get("session_id"), cwd)
        result = hook_push_commands.pre_push(ctx, command)
    except Exception as error:
        sys.stdout.write(json.dumps({"systemMessage": "guild hook error: {}".format(error)}) + "\n")
        return 0
    if result["system_message"] is not None:
        sys.stdout.write(json.dumps({"systemMessage": result["system_message"]}) + "\n")
        return 0
    if result["blocked"]:
        sys.stderr.write(result["message"] + "\n")
        return 2
    return 0


def _run_pre_pr_owner_hook(stdin_data):
    try:
        command = stdin_data.get("tool_input", {}).get("command", "")
        cwd = _hook_cwd(stdin_data)
        ctx = _build_context(stdin_data.get("session_id"), cwd)
        result = hook_guards_commands.pre_pr_owner(ctx, command)
    except Exception as error:
        sys.stdout.write(json.dumps({"systemMessage": "guild hook error: {}".format(error)}) + "\n")
        return 0
    if result is not None:
        sys.stdout.write(json.dumps(result) + "\n")
    return 0


def _run_pre_answer_hook(stdin_data):
    try:
        command = stdin_data.get("tool_input", {}).get("command", "")
        result = hook_guards_commands.pre_answer(command)
    except Exception as error:
        result = hook_guards_commands.deny_result("guild hook error: {}".format(error))
    if result is not None:
        sys.stdout.write(json.dumps(result) + "\n")
    return 0


def _run_pre_edit_hook(stdin_data):
    try:
        session_id = stdin_data.get("session_id")
        cwd = _hook_cwd(stdin_data)
        ctx = _build_context(session_id, cwd)
        tool_name = stdin_data.get("tool_name")
        tool_input = stdin_data.get("tool_input", {})
        agent_type = stdin_data.get("agent_type")
        result = hook_edit_commands.pre_edit(ctx, tool_name, tool_input, agent_type)
    except Exception as error:
        sys.stdout.write(json.dumps({"systemMessage": "guild hook error: {}".format(error)}) + "\n")
        return 0
    if result is not None:
        sys.stdout.write(json.dumps(result) + "\n")
    return 0


def _run_stateful_hook(hook_name, stdin_data):
    from guild import tmux_windows

    try:
        session_id = stdin_data.get("session_id")
        cwd = _hook_cwd(stdin_data)
        ctx = _build_context(session_id, cwd)
        if hook_name == "session-start":
            text = hook_commands.session_start(
                ctx,
                os.environ.get("GUILD_RESUME") or None,
                os.environ.get("GUILD_ADVENTURER_JOB") or None,
                stdin_data.get("permission_mode"),
                stdin_data.get("source"),
                tmux_windows.Tmux(),
                os.environ.get("TMUX_PANE"),
            )
        elif hook_name == "post-tool-use":
            text = hook_commands.post_tool_use(ctx, tmux_windows.Tmux())
        elif hook_name == "notification":
            hook_commands.notification(
                ctx, stdin_data.get("notification_type"), stdin_data.get("message"), notify.spawn_detached
            )
            text = None
        elif hook_name == "stop":
            hook_commands.stop(ctx, tmux_windows.Tmux(), os.environ.get("TMUX_PANE"))
            text = None
        elif hook_name == "stop-failure":
            hook_commands.stop_failure(ctx, stdin_data.get("error"), notify.spawn_detached)
            text = None
        elif hook_name == "subagent-start":
            hook_commands.subagent_start(ctx, stdin_data.get("agent_id"), stdin_data.get("transcript_path"))
            text = None
        elif hook_name == "subagent-stop":
            hook_commands.subagent_stop(ctx, stdin_data.get("agent_id"), stdin_data.get("agent_transcript_path"))
            text = None
        elif hook_name == "pre-compact":
            text = hook_commands.pre_compact(ctx)
        else:
            text = hook_commands.prompt_submit(ctx, stdin_data.get("permission_mode"), tmux_windows.Tmux())
    except Exception as error:
        sys.stdout.write("guild hook error: {}\n".format(error))
        return 0
    cli_common.print_text(text)
    return 0


def _run_pre_commit_hook():
    try:
        cwd = _current_dir()
        ctx = _build_context(session_info.current_session_id(), cwd)
        reasons = hook_edit_commands.pre_commit(ctx, hook_edit_commands.staged_paths(cwd))
    except Exception as error:
        sys.stderr.write("guild hook error: {}\n".format(error))
        return 0
    for reason in reasons:
        sys.stderr.write(reason + "\n")
    return 1 if reasons else 0


def _dispatch_hook(args):
    if args.hook_name == "pre-commit":
        return _run_pre_commit_hook()
    raw = sys.stdin.read()
    try:
        stdin_data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        stdin_data = {}
    if args.hook_name == "pre-push":
        return _run_pre_push_hook(stdin_data)
    if args.hook_name == "pre-pr-owner":
        return _run_pre_pr_owner_hook(stdin_data)
    if args.hook_name == "pre-answer":
        return _run_pre_answer_hook(stdin_data)
    if args.hook_name == "pre-edit":
        return _run_pre_edit_hook(stdin_data)
    return _run_stateful_hook(args.hook_name, stdin_data)


def main(argv):
    os.umask(0o077)
    if argv == ["--version"]:
        print("guild {}".format(version.describe(version.REPO_ROOT)))
        return 0
    if argv[:1] == ["hook"]:
        return _dispatch_hook(_build_hook_parser().parse_args(argv[1:]))
    parser = _build_parser_for(argv)
    args = parser.parse_args(argv)
    if args.command == "hook":
        return _dispatch_hook(args)
    try:
        if args.command not in _COMMANDS_NAMING_THEIR_SESSION:
            session_info.refuse_unidentified_session(paths.claude_sessions_dir())
        ctx = _build_context(session_info.current_session_id(), _current_dir())
        return args.handler(ctx, args)
    except GuildError as error:
        sys.stderr.write("guild: {}\n".format(error.message))
        return error.exit_code
