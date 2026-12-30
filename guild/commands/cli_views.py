import os
import sys
import time

from guild import db, paths, triage
from guild.commands import cli_common
from guild.errors import GuildError


def _handle_triage(ctx, args):
    from guild.commands import triage as triage_commands

    cli_common.print_text(triage_commands.run(ctx, args.days))
    return 0


def _handle_officer(ctx, args):
    import json

    from guild import tmux_windows
    from guild.commands import board
    from guild.commands import officer as officer_commands

    model = board.board_model(ctx, tmux_windows.Tmux())["officer"]
    if args.json:
        cli_common.print_text(json.dumps(model, indent=2))
        return 0
    cli_common.print_text(officer_commands.render(model))
    return 0


def _handle_officer_keep(ctx, args):
    from guild.commands import officer as officer_commands

    cli_common.print_text(officer_commands.keep(ctx, args.party, args.reason, args.until))
    return 0


def _handle_officer_unkeep(ctx, args):
    from guild.commands import officer as officer_commands

    cli_common.print_text(officer_commands.unkeep(ctx, args.party))
    return 0


def _handle_officer_resolve(ctx, args):
    from guild.commands import officer as officer_commands

    cli_common.print_text(officer_commands.resolve(ctx, args.ref, args.reason))
    return 0


def _handle_officer_reopen(ctx, args):
    from guild.commands import officer as officer_commands

    cli_common.print_text(officer_commands.reopen(ctx, args.ref))
    return 0


def _handle_revive(ctx, args):
    from guild import tmux_windows
    from guild.commands import revive as revive_commands

    ask_numbers = input if sys.stdin.isatty() else None
    cli_common.print_text(
        revive_commands.run(
            ctx,
            args.party,
            args.adventurer,
            args.all,
            args.starred,
            args.list,
            paths.claude_projects_dir(),
            tmux_windows.Tmux(),
            ask_numbers,
        )
    )
    return 0


def _handle_history(ctx, args):
    from guild.commands import history as history_commands

    cli_common.print_lines(history_commands.run(ctx, args.party, args.raid, args.project))
    return 0


def _handle_cost(ctx, args):
    from guild.commands import cost as cost_commands

    cli_common.print_lines(cost_commands.run(ctx, args.since, args.by, args.project))
    return 0


def _handle_board(ctx, args):
    from guild import tmux_windows
    from guild.commands import board_text

    cli_common.print_lines(
        board_text.render_board(
            ctx,
            tmux_windows.Tmux(),
            args.party,
            args.raid,
            cli_common.stdout_is_colored(),
            cli_common.terminal_width(),
        )
    )
    return 0


def _handle_handoff(ctx, args):
    from guild import tmux_windows
    from guild.commands import handoff as handoff_commands

    if args.party is not None:
        provided = (
            ("prune", args.action is not None),
            ("--in-flight", args.in_flight is not None),
            ("--learned", args.learned is not None),
            ("--next", args.next is not None),
            ("--parked", args.parked is not None),
            ("--model", args.model is not None),
            ("--dry-run", args.dry_run),
            ("--respawn", args.respawn),
            ("--close", args.close),
        )
        for flag, given in provided:
            if given:
                raise GuildError("--party cannot be combined with {}".format(flag), 1)
        if ctx.session_id is not None:
            raise GuildError("--party cannot be used from inside a Claude Code session", 1)
        cli_common.print_text(handoff_commands.run_for_party(ctx, args.party))
        return 0
    if args.action == "prune":
        provided = (
            ("--in-flight", args.in_flight is not None),
            ("--learned", args.learned is not None),
            ("--next", args.next is not None),
            ("--parked", args.parked is not None),
            ("--model", args.model is not None),
            ("--respawn", args.respawn),
            ("--close", args.close),
        )
        for flag, given in provided:
            if given:
                raise GuildError("handoff prune does not take {}".format(flag), 1)
        cli_common.print_text(handoff_commands.run_prune(ctx, args.dry_run))
        return 0
    if args.dry_run:
        raise GuildError("--dry-run only applies to handoff prune", 1)
    required = (("--in-flight", args.in_flight), ("--learned", args.learned), ("--next", args.next))
    missing = [flag for flag, value in required if value is None]
    if missing:
        raise GuildError("{} {} required".format(", ".join(missing), "is" if len(missing) == 1 else "are"), 1)
    tmux = tmux_windows.Tmux()
    text, pane_to_close = handoff_commands.run(
        ctx,
        args.in_flight,
        args.learned,
        args.next,
        args.parked,
        args.model,
        args.respawn,
        args.close,
        tmux,
        os.environ.get("TMUX_PANE"),
        time.sleep,
    )
    cli_common.print_text(text)
    sys.stdout.flush()
    if pane_to_close is not None:
        tmux_windows.kill_pane(tmux, pane_to_close)
    return 0


def _handle_next(ctx, args):
    from guild import identity
    from guild.commands import next as next_commands

    binding = identity.require_binding(ctx.conn, ctx.session_id)
    cli_common.print_lines(next_commands.run(ctx, binding, args.all, not args.all))
    return 0


def _handle_sync(ctx, args):
    from guild import lifecycle
    from guild.commands import sync as sync_commands

    failures = sync_commands.run(ctx, args.source, args.all_projects, lifecycle.run_process)
    for failure in failures:
        sys.stderr.write("guild: sync failed for {}\n".format(failure))
    return 1 if failures else 0


def _handle_lifecycle_run(ctx, args):
    from guild import lifecycle
    from guild.commands import lifecycle as lifecycle_commands

    cli_common.print_text(
        lifecycle_commands.run_manual(ctx, args.event, args.repo, args.dry_run, lifecycle.run_process)
    )
    return 0


def _handle_resources(ctx, args):
    from guild.commands import resources as resources_commands

    if args.resources_action == "collect":
        cli_common.print_text(resources_commands.run_collect(ctx))
        return 0
    cli_common.print_lines(resources_commands.run_report(ctx, args.project, args.since))
    return 0


def _handle_drift(ctx, args):
    from guild import config
    from guild.commands import drift as drift_commands

    project = config.require_project(ctx.cwd, ctx.projects_dir)
    cli_common.print_lines(drift_commands.run(ctx, project, args.epic, args.all))
    return 0


def _handle_brief(ctx, args):
    from guild.commands import brief as brief_commands
    from guild.commands import task_brief

    if args.task is None:
        cli_common.print_lines(brief_commands.render_brief(ctx))
        return 0
    cli_common.print_lines(task_brief.render_from_ref(ctx, args.task))
    return 0


def _handle_inbox(ctx, args):
    from guild import identity
    from guild.commands import inbox as inbox_commands

    binding = identity.resolve_binding(ctx.conn, ctx.session_id)
    lines, seq = inbox_commands.new_lines(ctx, binding)
    cli_common.print_lines(lines)
    with db.writing(ctx.conn):
        inbox_commands.advance_cursor(ctx.conn, identity.cursor_key(ctx.session_id), seq)
    return 0


def _handle_compact(ctx, args):
    from guild.commands import compact as compact_commands

    cli_common.print_text(compact_commands.run(ctx, args.dry_run))
    return 0


def add_board_parser(subparsers):
    board = subparsers.add_parser("board", help="show the human board")
    board_filter = board.add_mutually_exclusive_group()
    board_filter.add_argument("--party", help="only this party")
    board_filter.add_argument("--raid", help="only this raid")
    board.set_defaults(handler=_handle_board)


def add_history_parser(subparsers):
    history = subparsers.add_parser("history", help="read-only: quests, raids and totals over time")
    history.add_argument("--party", help="only this party")
    history.add_argument("--raid", help="only this raid")
    history.add_argument("--project", help="only this project")
    history.set_defaults(handler=_handle_history)


def add_cost_parser(subparsers):
    cost = subparsers.add_parser("cost", help="token usage from Claude Code transcripts")
    cost.add_argument("--since", default=None, help="only usage within this duration, e.g. 3d")
    cost.add_argument(
        "--by",
        choices=("session", "party", "model", "quest", "task"),
        default="session",
        help="group usage by this field",
    )
    cost.add_argument("--project", default=None, help="only this project")
    cost.set_defaults(handler=_handle_cost)


def add_next_parser(subparsers):
    next_parser = subparsers.add_parser("next", help="show the next action for your party")
    next_parser.add_argument("--all", action="store_true", help="show the full queue without changing state")
    next_parser.set_defaults(handler=_handle_next)


def add_handoff_parser(subparsers):
    handoff = subparsers.add_parser("handoff", help="write the resume state for a fresh session, or prune old handoffs")
    handoff.add_argument("action", nargs="?", choices=["prune"], help="prune: delete old handoff files")
    required = handoff.add_argument_group("required to write a handoff")
    required.add_argument("--in-flight", help="work still running")
    required.add_argument("--learned", help="what the next session should know")
    required.add_argument("--next", help="one line: the first thing the next session does")
    handoff.add_argument("--parked", help="what the party waits on outside development; the board shows it as parked")
    handoff.add_argument("--model", help="model for the next session")
    handoff.add_argument("--dry-run", action="store_true", help="with prune: list what would be deleted")
    handoff.add_argument("--respawn", action="store_true", help="launch the next session in a new tmux window")
    handoff.add_argument("--close", action="store_true", help="close this pane if it is the window guild launched")
    handoff.add_argument("--party", help="hand off a party whose leader session is gone (terminal only)")
    handoff.set_defaults(handler=_handle_handoff)


def _handle_outputs(ctx, args):
    from guild.commands import outputs as outputs_commands

    if args.action == "path":
        if args.project is not None or args.owner is not None:
            raise GuildError("outputs path does not take --project or --owner", 1)
        cli_common.print_text(outputs_commands.path(ctx))
        return 0
    cli_common.print_text("\n".join(outputs_commands.list_lines(args.project, args.owner)))
    return 0


def add_outputs_parser(subparsers):
    outputs_parser = subparsers.add_parser(
        "outputs", help="list the files sessions made for you, or print this session's folder"
    )
    outputs_parser.add_argument(
        "action", nargs="?", choices=["path"], help="path: create and print this session's folder"
    )
    outputs_parser.add_argument("--project", help="only this project")
    outputs_parser.add_argument("--owner", help="only this party or adventurer-<id>")
    outputs_parser.set_defaults(handler=_handle_outputs)


def add_sync_parser(subparsers):
    sync = subparsers.add_parser("sync", help="refresh state from GitHub, the SDD or the tracker")
    sync.add_argument("--source", required=True, choices=["gh", "sdd", "tracker", "bases"], help="what to refresh from")
    sync.add_argument("--all-projects", action="store_true", help="every project config (sdd and tracker)")
    sync.set_defaults(handler=_handle_sync)


def add_lifecycle_parser(subparsers):
    lifecycle_parser = subparsers.add_parser("lifecycle", help="run project lifecycle commands")
    lifecycle_actions = lifecycle_parser.add_subparsers(dest="lifecycle_action", required=True, metavar="<subcommand>")
    lifecycle_run = lifecycle_actions.add_parser("run", help="run a project lifecycle command by hand")
    lifecycle_run.add_argument("event", choices=["on_pr_merged", "on_pr_closed"])
    lifecycle_run.add_argument("--repo", help="owner/repo to run for")
    lifecycle_run.add_argument("--dry-run", action="store_true", help="show what would run")
    lifecycle_run.set_defaults(handler=_handle_lifecycle_run)


def add_resources_parser(subparsers):
    resources = subparsers.add_parser("resources", help="read-only: what each project costs the machine in disk")
    resources.add_argument("--project", help="only this project")
    resources.add_argument("--since", default="1d", help="growth window, e.g. 1d")
    resources.set_defaults(handler=_handle_resources)
    resources_actions = resources.add_subparsers(dest="resources_action", required=False, metavar="<subcommand>")
    resources_actions.add_parser("collect", help="measure and record disk usage per project")


def add_compact_parser(subparsers):
    compact = subparsers.add_parser(
        "compact", help="back up the database, then drop duplicate sync events and old resource samples"
    )
    compact.add_argument("--dry-run", action="store_true", help="list what would be deleted; no backup, no changes")
    compact.set_defaults(handler=_handle_compact)


def add_drift_parser(subparsers):
    drift = subparsers.add_parser("drift", help="check SDD drift of epics")
    drift_scope = drift.add_mutually_exclusive_group()
    drift_scope.add_argument("--epic", help="check this epic")
    drift_scope.add_argument("--all", action="store_true", help="check every epic")
    drift.set_defaults(handler=_handle_drift)


def add_triage_parser(subparsers):
    triage_parser = subparsers.add_parser(
        "triage", help="list work idle for a while: parties, quests, ideas, adventurers, asks"
    )
    triage_parser.add_argument(
        "--days", type=int, default=triage.TRIAGE_DAYS, help="idle at least this many days (default 14)"
    )
    triage_parser.set_defaults(handler=_handle_triage)


def add_officer_parser(subparsers):
    officer = subparsers.add_parser(
        "officer", help="rank what to do next on this computer: asks, PRs, parties to revive, finish, close or drop"
    )
    officer.add_argument("--json", action="store_true", help="print the model as JSON")
    officer.set_defaults(handler=_handle_officer)
    officer_sub = officer.add_subparsers(dest="officer_command")
    keep = officer_sub.add_parser("keep", help="keep a party out of the drop list until a date")
    keep.add_argument("party", help="party name")
    keep.add_argument("--reason", required=True, help="why the party stays")
    keep.add_argument("--until", required=True, help="last day to keep it, YYYY-MM-DD (UTC)")
    keep.set_defaults(handler=_handle_officer_keep)
    unkeep = officer_sub.add_parser("unkeep", help="remove the keep of a party")
    unkeep.add_argument("party", help="party name")
    unkeep.set_defaults(handler=_handle_officer_unkeep)
    resolve = officer_sub.add_parser("resolve", help="mark a leftover pending as handled")
    resolve.add_argument("ref", help="party:<party>/g<generation> or adventurer:<id>")
    resolve.add_argument("--reason", required=True, help="how it was handled")
    resolve.set_defaults(handler=_handle_officer_resolve)
    reopen = officer_sub.add_parser("reopen", help="bring a resolved pending back")
    reopen.add_argument("ref", help="party:<party>/g<generation> or adventurer:<id>")
    reopen.set_defaults(handler=_handle_officer_reopen)


def add_revive_parser(subparsers):
    revive = subparsers.add_parser("revive", help="relaunch active parties and stopped adventurers after a reboot")
    revive.add_argument("--party", action="append", default=[], help="relaunch this party; repeatable")
    revive.add_argument(
        "--adventurer", action="append", default=[], type=int, help="relaunch this stopped adventurer; repeatable"
    )
    revive.add_argument("--all", action="store_true", help="relaunch every active party and stopped adventurer")
    revive.add_argument("--starred", action="store_true", help="relaunch every starred party")
    revive.add_argument("--list", action="store_true", help="print copy-paste commands instead of launching")
    revive.set_defaults(handler=_handle_revive)


def add_brief_parser(subparsers):
    brief = subparsers.add_parser("brief", help="show the per-session view, or a budgeted brief for a task")
    brief.add_argument("task", nargs="?")
    brief.set_defaults(handler=_handle_brief)


def add_inbox_parser(subparsers):
    inbox = subparsers.add_parser("inbox", help="show events since you last looked")
    inbox.add_argument("--since-last", action="store_true", help="only events since the last call")
    inbox.set_defaults(handler=_handle_inbox)
