import argparse
import json
import os
import sys
import time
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
from guild.commands import cli_asks, cli_common, cli_setup, cli_work
from guild.commands import hook as hook_commands
from guild.commands import hook_edit as hook_edit_commands
from guild.commands import hook_guards as hook_guards_commands
from guild.commands import hook_push as hook_push_commands
from guild.context import RunContext
from guild.errors import GuildError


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


def _handle_adventurer_start(ctx, args):
    from guild.commands import adventurer as adventurer_commands

    cli_common.print_text(adventurer_commands.start(ctx, args.job, args.task, args.health_job, args.reason))
    return 0


def _handle_adventurer_promote(ctx, args):
    from guild.commands import adventurer as adventurer_commands

    cli_common.print_text(adventurer_commands.promote(ctx, args.party, args.reason, args.goal, args.done_when))
    return 0


def _handle_adventurer_launch(ctx, args):
    from guild import tmux_windows
    from guild.commands import adventurer as adventurer_commands

    cli_common.print_text(adventurer_commands.launch(ctx, args.name, tmux_windows.Tmux()))
    return 0


def _handle_solo_list(ctx, args):
    from guild.commands import solo as solo_commands

    cli_common.print_text(solo_commands.list_players(ctx, args.project))
    return 0


def _handle_solo_status(ctx, args):
    from guild.commands import solo as solo_commands

    cli_common.print_text(solo_commands.status(ctx, args.repo, args.job, args.project))
    return 0


def _handle_solo_stop(ctx, args):
    from guild import tmux_windows
    from guild.commands import solo as solo_commands

    cli_common.print_text(solo_commands.stop(ctx, args.repo, args.job, args.all, args.project, tmux_windows.Tmux()))
    return 0


def _handle_solo_resume(ctx, args):
    from guild.commands import solo as solo_commands

    cli_common.print_text(solo_commands.resume(ctx, args.repo, args.job, args.all, args.project))
    return 0


def _handle_solo_launch(ctx, args):
    from guild import tmux_windows
    from guild.commands import solo as solo_commands

    cli_common.print_text(solo_commands.launch(ctx, args.repo, args.job, args.all, args.project, tmux_windows.Tmux()))
    return 0


def _handle_solo_tick(ctx, args):
    from guild import tmux_windows
    from guild.commands import solo as solo_commands

    cli_common.print_text(solo_commands.tick(ctx, tmux_windows.Tmux()))
    return 0


def _handle_solo_say(ctx, args):
    from guild.commands import solo as solo_commands

    cli_common.print_text(solo_commands.say(ctx, args.text))
    return 0


def _handle_solo_channel(ctx, args):
    from guild.commands import solo as solo_commands

    cli_common.print_text(solo_commands.channel(ctx, args.limit, args.project))
    return 0


def _handle_solo_runs(ctx, args):
    from guild.commands import solo as solo_commands

    cli_common.print_text(solo_commands.runs(ctx, args.repo, args.job))
    return 0


def _handle_adventurer_done(ctx, args):
    from guild import lifecycle
    from guild.commands import adventurer as adventurer_commands

    cli_common.print_text(adventurer_commands.done(ctx, args.pending, lifecycle.run_process))
    return 0


def _handle_adventurer_dismiss(ctx, args):
    from guild.commands import adventurer as adventurer_commands

    cli_common.print_text(adventurer_commands.dismiss(ctx, args.id))
    return 0


def _handle_adventurers(ctx, args):
    from guild.commands import adventurer as adventurer_commands

    if args.adventurer_id is not None:
        cli_common.print_lines(adventurer_commands.show(ctx, args.adventurer_id))
        return 0
    cli_common.print_lines(adventurer_commands.list_adventurers(ctx))
    return 0


def _handle_claim(ctx, args):
    from guild.commands import claim as claim_commands

    if args.area == "check":
        if args.ttl is not None:
            raise GuildError("`guild claim check` does not take --ttl", 1)
        if args.check_area is None:
            raise GuildError("`guild claim check` requires an area", 1)
        message, exit_code = claim_commands.check(ctx, args.check_area)
        cli_common.print_text(message)
        return exit_code
    if args.check_area is not None:
        raise GuildError("unexpected extra argument '{}'".format(args.check_area), 1)
    if args.ttl is None:
        raise GuildError("--ttl is required", 1)
    cli_common.print_text(claim_commands.claim(ctx, args.area, args.ttl, None))
    return 0


def _handle_release(ctx, args):
    from guild.commands import claim as claim_commands

    cli_common.print_text(claim_commands.release(ctx, args.area))
    return 0


def _claim_line(row):
    line = "{} — {} until {}".format(row["area"], row["party"], row["expires_at"])
    dates = timeutil.dates_label(row["created_at"], row["updated_at"])
    if dates is None:
        return line
    return "{} ({})".format(line, dates)


def _handle_claims(ctx, args):
    from guild.commands import claim as claim_commands

    rows = claim_commands.list_claims(ctx.conn, ctx.now)
    cli_common.print_lines([_claim_line(row) for row in rows])
    return 0


def _handle_memory_add(ctx, args):
    from guild.commands import memory as memory_commands

    cli_common.print_text(memory_commands.add(ctx, args.text))
    return 0


def _handle_memory_list(ctx, args):
    from guild import pii
    from guild.commands import memory as memory_commands

    items = memory_commands.all_items(args.party)
    cli_common.print_lines(
        [
            "{}: {}{}".format(
                item["id"],
                item["text"],
                "  " + pii.INSTRUCTION_LIKE_FLAG if memory_commands.flagged(item["text"]) else "",
            )
            for item in items
        ]
    )
    return 0


def _handle_memory_rm(ctx, args):
    from guild.commands import memory as memory_commands

    cli_common.print_text(memory_commands.rm(ctx, args.item_id))
    return 0


def _handle_realm_init(ctx, args):
    from guild.commands import realm as realm_commands

    cli_common.print_text(realm_commands.init(args.name, args.bind, args.port, os.environ.get("CLAUDECODE")))
    return 0


def _handle_realm_serve(ctx, args):
    from guild.commands import realm as realm_commands

    return realm_commands.serve(os.environ.get("CLAUDECODE"))


def _handle_realm_member_add(ctx, args):
    from guild.commands import realm as realm_commands

    cli_common.print_text(realm_commands.member_add(args.name, os.environ.get("CLAUDECODE")))
    return 0


def _handle_realm_member_list(ctx, args):
    from guild.commands import realm as realm_commands

    cli_common.print_lines(realm_commands.member_list(os.environ.get("CLAUDECODE")))
    return 0


def _handle_realm_member_remove(ctx, args):
    from guild.commands import realm as realm_commands

    cli_common.print_text(realm_commands.member_remove(args.name, os.environ.get("CLAUDECODE")))
    return 0


def _handle_realm_join(ctx, args):
    from guild.commands import realm as realm_commands

    cli_common.print_text(realm_commands.join(args.url, args.fingerprint, args.force, os.environ.get("CLAUDECODE")))
    return 0


def _handle_realm_push(ctx, args):
    from guild.commands import realm as realm_commands

    cli_common.print_text(realm_commands.push(ctx, os.environ.get("CLAUDECODE")))
    return 0


def _handle_realm_status(ctx, args):
    from guild.commands import realm as realm_commands

    cli_common.print_text(realm_commands.show_status(ctx, args.cached))
    return 0


def _handle_realm_doctor(ctx, args):
    from guild.commands import realm as realm_commands

    lines = realm_commands.doctor_lines(ctx)
    cli_common.print_lines([line for _, line in lines])
    return 0 if all(passed for passed, _ in lines) else 1


def _handle_realm_send(ctx, args):
    from guild.commands import realm as realm_commands

    cli_common.print_text(realm_commands.send(args.guild, args.file, os.environ.get("CLAUDECODE")))
    return 0


def _handle_realm_inbox(ctx, args):
    from guild.commands import realm as realm_commands

    model = realm_commands.inbox_model(ctx, os.environ.get("CLAUDECODE"))
    cli_common.print_text(realm_commands.render_inbox(model, ctx.now))
    return 0


def _handle_realm_fetch(ctx, args):
    from guild.commands import realm as realm_commands

    cli_common.print_text(
        realm_commands.render_fetch(realm_commands.fetch(args.id, args.out, os.environ.get("CLAUDECODE")))
    )
    return 0


def _handle_realm_drop(ctx, args):
    from guild.commands import realm as realm_commands

    cli_common.print_text(realm_commands.drop(args.id, os.environ.get("CLAUDECODE")))
    return 0


def _handle_raid_join(ctx, args):
    from guild.commands import raid as raid_commands

    cli_common.print_text(raid_commands.join(ctx, args.name, args.ttl, args.until_leave))
    return 0


def _handle_raid_leave(ctx, args):
    from guild.commands import raid as raid_commands

    cli_common.print_text(raid_commands.leave(ctx, args.name))
    return 0


def _handle_base_pause(ctx, args):
    from guild.commands import base_pause as base_pause_commands

    cli_common.print_text(base_pause_commands.pause(ctx, args.repo))
    return 0


def _handle_base_resume(ctx, args):
    from guild.commands import base_pause as base_pause_commands

    cli_common.print_text(base_pause_commands.resume(ctx, args.repo))
    return 0


def _handle_raid_pause(ctx, args):
    from guild.commands import raid_pause as raid_pause_commands

    cli_common.print_text(raid_pause_commands.pause(ctx, args.name))
    return 0


def _handle_raid_resume(ctx, args):
    from guild.commands import raid_pause as raid_pause_commands

    cli_common.print_text(raid_pause_commands.resume(ctx, args.name))
    return 0


def _handle_raids(ctx, args):
    from guild.commands import raid as raid_commands

    cli_common.print_lines(raid_commands.list_raids(ctx))
    return 0


def _handle_merge_queue(ctx, args):
    from guild.commands import merge_queue as merge_queue_commands

    if args.head:
        cli_common.print_text(merge_queue_commands.head_line(ctx, args.raid, args.party))
        return 0
    cli_common.print_lines(merge_queue_commands.run(ctx, args.raid, args.party))
    return 0


def _handle_review_md(ctx, args):
    from guild.commands import merge_queue as merge_queue_commands

    cli_common.print_lines(merge_queue_commands.review_md(ctx, args.raid, args.party))
    return 0


def _handle_merge_queue_pin(ctx, args):
    from guild.commands import merge_queue as merge_queue_commands

    cli_common.print_text(merge_queue_commands.pin(ctx, args.ref, args.before))
    return 0


def _handle_merge_queue_unpin(ctx, args):
    from guild.commands import merge_queue as merge_queue_commands

    cli_common.print_text(merge_queue_commands.unpin(ctx, args.ref, args.before))
    return 0


def _handle_main_red(ctx, args):
    from guild.commands import main_status as main_status_commands

    cli_common.print_text(main_status_commands.red(ctx, args.repo, args.reason))
    return 0


def _handle_main_green(ctx, args):
    from guild.commands import main_status as main_status_commands

    cli_common.print_text(main_status_commands.green(ctx, args.repo))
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
    from guild.commands import board_text

    cli_common.print_lines(
        board_text.render_board(ctx, args.party, args.raid, cli_common.stdout_is_colored(), cli_common.terminal_width())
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
    if args.in_flight is None:
        raise GuildError("--in-flight is required", 1)
    if args.learned is None:
        raise GuildError("--learned is required", 1)
    tmux = tmux_windows.Tmux()
    text, pane_to_close = handoff_commands.run(
        ctx,
        args.in_flight,
        args.learned,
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


def _add_adventurer_parser(subparsers):
    parser = subparsers.add_parser("adventurer", help="start or finish a one-job session")
    actions = parser.add_subparsers(dest="adventurer_action", required=True, metavar="<subcommand>")

    start = actions.add_parser("start", help="register this session as an adventurer")
    start.add_argument("job", nargs="?", help="what this session does; omit with --job")
    start.add_argument(
        "--task",
        help="required without --job: <epic>/<tid> (synced, or new in a synced epic) or <quest>/<tid> of a no-epic open quest",
    )
    start.add_argument("--job", dest="health_job", help="health job of the project config, instead of a job text")
    start.add_argument("--reason", required=True, help="why this work is an adventurer")
    start.set_defaults(handler=_handle_adventurer_start)

    promote = actions.add_parser("promote", help="turn this adventurer into a party led by this session")
    promote.add_argument("party")
    promote.add_argument("--reason", required=True, help="why the work outgrew one job")
    promote.add_argument("--goal", required=True, help="what the party is for")
    promote.add_argument("--done-when", required=True, help="the condition that ends the party")
    promote.set_defaults(handler=_handle_adventurer_promote)

    launch = actions.add_parser("launch", help="open a tmux window running a health job (human terminal only)")
    launch.add_argument("name", help="health job name")
    launch.set_defaults(handler=_handle_adventurer_launch)

    done = actions.add_parser("done", help="end the adventurer and report what is pending")
    done.add_argument("--pending", required=True, help="what is left to do, or none")
    done.set_defaults(handler=_handle_adventurer_done)

    dismiss = actions.add_parser("dismiss", help="remove a done adventurer from the board")
    dismiss.add_argument("id", type=int)
    dismiss.set_defaults(handler=_handle_adventurer_dismiss)


def _add_realm_parser(subparsers):
    parser = subparsers.add_parser("realm", help="run a realm hub, join one and see every guild's status")
    actions = parser.add_subparsers(dest="realm_action", required=True, metavar="<subcommand>")

    init = actions.add_parser("init", help="create the hub config and a pinned self-signed certificate")
    init.add_argument("--name", required=True)
    init.add_argument("--bind", required=True)
    init.add_argument("--port", type=int, required=True)
    init.set_defaults(handler=_handle_realm_init)

    serve = actions.add_parser("serve", help="serve the realm hub over https")
    serve.set_defaults(handler=_handle_realm_serve)

    join = actions.add_parser("join", help="join a realm hub (token is read from the prompt)")
    join.add_argument("url")
    join.add_argument("--fingerprint", required=True)
    join.add_argument("--force", action="store_true")
    join.set_defaults(handler=_handle_realm_join)

    push = actions.add_parser("push", help="send this guild's counts to the realm hub")
    push.set_defaults(handler=_handle_realm_push)

    send = actions.add_parser("send", help="send an md file to another guild's inbox")
    send.add_argument("guild")
    send.add_argument("file")
    send.set_defaults(handler=_handle_realm_send)

    inbox = actions.add_parser("inbox", help="list the files waiting in this guild's realm inbox")
    inbox.set_defaults(handler=_handle_realm_inbox)

    fetch = actions.add_parser("fetch", help="save an inbox file to disk for you to read first")
    fetch.add_argument("id")
    fetch.add_argument("--out", default=str(paths.realm_files_dir()), help="directory to save into")
    fetch.set_defaults(handler=_handle_realm_fetch)

    drop = actions.add_parser("drop", help="delete a file from the realm inbox")
    drop.add_argument("id")
    drop.set_defaults(handler=_handle_realm_drop)

    realm_status = actions.add_parser("status", help="show every guild's counts")
    realm_status.add_argument("--cached", action="store_true", help="print the last fetched status without network")
    realm_status.set_defaults(handler=_handle_realm_status)

    realm_doctor = actions.add_parser("doctor", help="check the link to the realm hub and the hub itself")
    realm_doctor.set_defaults(handler=_handle_realm_doctor)

    member = actions.add_parser("member", help="add, list or remove hub members")
    member_actions = member.add_subparsers(dest="member_action", required=True, metavar="<subcommand>")

    member_add = member_actions.add_parser("add", help="add a member and print its token once")
    member_add.add_argument("name")
    member_add.set_defaults(handler=_handle_realm_member_add)

    member_list = member_actions.add_parser("list", help="list member names")
    member_list.set_defaults(handler=_handle_realm_member_list)

    member_remove = member_actions.add_parser("remove", help="remove a member and its status")
    member_remove.add_argument("name")
    member_remove.set_defaults(handler=_handle_realm_member_remove)


def _add_memory_parser(subparsers):
    parser = subparsers.add_parser("memory", help="add, list or remove items in a party's memory")
    actions = parser.add_subparsers(dest="memory_action", required=True, metavar="<subcommand>")

    add = actions.add_parser("add", help="add a memory item for your bound party")
    add.add_argument("text")
    add.set_defaults(handler=_handle_memory_add)

    list_parser = actions.add_parser("list", help="list memory items")
    list_parser.add_argument("--party", help="only this party")
    list_parser.set_defaults(handler=_handle_memory_list)

    rm = actions.add_parser("rm", help="remove a memory item")
    rm.add_argument("item_id")
    rm.set_defaults(handler=_handle_memory_rm)


def _add_raid_parser(subparsers):
    parser = subparsers.add_parser("raid", help="join, leave, pause or resume a raid")
    actions = parser.add_subparsers(dest="raid_action", required=True, metavar="<subcommand>")

    join = actions.add_parser("join", help="join a raid")
    join.add_argument("name")
    join_mode = join.add_mutually_exclusive_group(required=True)
    join_mode.add_argument("--ttl", help="membership lifetime, e.g. 8h")
    join_mode.add_argument("--until-leave", action="store_true", help="stay until raid leave or party close")
    join.set_defaults(handler=_handle_raid_join)

    leave = actions.add_parser("leave", help="leave a raid")
    leave.add_argument("name")
    leave.set_defaults(handler=_handle_raid_leave)

    pause = actions.add_parser("pause", help="ask every member party of a raid to stop")
    pause.add_argument("name")
    pause.set_defaults(handler=_handle_raid_pause)

    resume = actions.add_parser("resume", help="lift a raid pause")
    resume.add_argument("name")
    resume.set_defaults(handler=_handle_raid_resume)


def _add_base_parser(subparsers):
    parser = subparsers.add_parser("base", help="pause or resume the bases fetch of a repo")
    actions = parser.add_subparsers(dest="base_action", required=True, metavar="<subcommand>")

    pause = actions.add_parser("pause", help="stop fetching the base of a repo")
    pause.add_argument("repo", help="owner/repo")
    pause.set_defaults(handler=_handle_base_pause)

    resume = actions.add_parser("resume", help="fetch the base of a repo again")
    resume.add_argument("repo", help="owner/repo")
    resume.set_defaults(handler=_handle_base_resume)


def _add_merge_queue_parser(subparsers):
    parser = subparsers.add_parser("merge-queue", help="read-only: PRs in the order to merge by hand")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--raid", help="only PRs of this raid")
    scope.add_argument("--party", help="only PRs of this party")
    parser.add_argument("--head", action="store_true", help="print only the PR to merge now")
    parser.set_defaults(handler=_handle_merge_queue)
    actions = parser.add_subparsers(dest="merge_queue_action", required=False, metavar="<subcommand>")

    pin = actions.add_parser("pin", help="pin a PR to merge before another")
    pin.add_argument("ref")
    pin.add_argument("--before", required=True, help="PR that must merge after")
    pin.set_defaults(handler=_handle_merge_queue_pin)

    unpin = actions.add_parser("unpin", help="remove a merge order pin")
    unpin.add_argument("ref")
    unpin.add_argument("--before", required=True, help="PR the pin was before")
    unpin.set_defaults(handler=_handle_merge_queue_unpin)


def _add_review_md_parser(subparsers):
    parser = subparsers.add_parser("review-md", help="read-only: markdown list of the PRs ready for the person")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--raid", help="only PRs of this raid")
    scope.add_argument("--party", help="only PRs of this party")
    parser.set_defaults(handler=_handle_review_md)


def _add_solo_parser(subparsers):
    parser = subparsers.add_parser("solo", help="list or launch the built-in per-repo solo players")
    actions = parser.add_subparsers(dest="solo_action", required=True, metavar="<subcommand>")

    list_ = actions.add_parser("list", help="print every solo player with its trigger and state")
    list_.add_argument("--project", default=None, help="only the solo players of this project")
    list_.set_defaults(handler=_handle_solo_list)

    status = actions.add_parser("status", help="print solo players: all, one project or one player with runs")
    status.add_argument("repo", nargs="?", default=None, help="repo of the solo player, owner/name")
    status.add_argument("job", nargs="?", default=None, help="solo player job: red-main or dependabot")
    status.add_argument("--project", default=None, help="only the solo players of this project")
    status.set_defaults(handler=_handle_solo_status)

    launch = actions.add_parser("launch", help="open a tmux window running a solo player (human terminal only)")
    launch.add_argument("repo", nargs="?", default=None, help="repo of the solo player, owner/name")
    launch.add_argument("job", nargs="?", default=None, help="solo player job: red-main or dependabot")
    launch.add_argument("--all", action="store_true", help="launch every configured solo player")
    launch.add_argument("--project", default=None, help="launch every solo player of this project")
    launch.set_defaults(handler=_handle_solo_launch)

    stop = actions.add_parser("stop", help="stop and pause solo players (human terminal only)")
    resume = actions.add_parser("resume", help="resume paused solo players (human terminal only)")
    for parser_, verb in ((stop, "stop"), (resume, "resume")):
        parser_.add_argument("repo", nargs="?", default=None, help="repo of the solo player, owner/name")
        parser_.add_argument("job", nargs="?", default=None, help="solo player job: red-main or dependabot")
        parser_.add_argument("--all", action="store_true", help="{} every configured solo player".format(verb))
        parser_.add_argument("--project", default=None, help="{} every solo player of this project".format(verb))
    stop.set_defaults(handler=_handle_solo_stop)
    resume.set_defaults(handler=_handle_solo_resume)

    tick = actions.add_parser("tick", help="launch every due solo player (background job, human terminal only)")
    tick.set_defaults(handler=_handle_solo_tick)

    say = actions.add_parser("say", help="post an important message to the solo channel (solo player session only)")
    say.add_argument("text", help="message, at most 300 characters")
    say.set_defaults(handler=_handle_solo_say)

    channel = actions.add_parser("channel", help="print the latest solo player messages, newest first")
    channel.add_argument("--limit", type=int, default=20, help="how many messages to print (default 20)")
    channel.add_argument("--project", default=None, help="only the messages of this project")
    channel.set_defaults(handler=_handle_solo_channel)

    runs = actions.add_parser("runs", help="print the recent runs of a solo player")
    runs.add_argument("repo", help="repo of the solo player, owner/name")
    runs.add_argument("job", help="solo player job: red-main or dependabot")
    runs.set_defaults(handler=_handle_solo_runs)


def _add_main_parser(subparsers):
    parser = subparsers.add_parser("main", help="mark a repo main branch red or green by hand")
    actions = parser.add_subparsers(dest="main_action", required=True, metavar="<subcommand>")

    red = actions.add_parser("red", help="mark a repo main branch red")
    red.add_argument("repo")
    red.add_argument("--reason", required=True, help="why main is red")
    red.set_defaults(handler=_handle_main_red)

    green = actions.add_parser("green", help="clear the manual red mark")
    green.add_argument("repo")
    green.set_defaults(handler=_handle_main_green)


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
_HOOK_HELP = "internal: Claude Code and git hook entry points"


def _build_hook_parser():
    parser = argparse.ArgumentParser(prog="guild hook", description=_HOOK_HELP)
    parser.add_argument("hook_name", choices=HOOK_NAMES)
    return parser


def _add_adventurers_parser(subparsers):
    adventurers = subparsers.add_parser("adventurers", help="list adventurers, or show one in detail")
    adventurers.add_argument("adventurer_id", type=int, nargs="?")
    adventurers.set_defaults(handler=_handle_adventurers)


def _add_claim_parser(subparsers):
    claim = subparsers.add_parser("claim", help="claim a shared area or task, or check a claim")
    claim.add_argument("area")
    claim.add_argument("check_area", nargs="?")
    claim.add_argument("--ttl", help="claim lifetime, e.g. 8h")
    claim.set_defaults(handler=_handle_claim)


def _add_release_parser(subparsers):
    release = subparsers.add_parser("release", help="release a claimed area")
    release.add_argument("area")
    release.set_defaults(handler=_handle_release)


def _add_claims_parser(subparsers):
    claims = subparsers.add_parser("claims", help="list active claims")
    claims.set_defaults(handler=_handle_claims)


def _add_raids_parser(subparsers):
    raids = subparsers.add_parser("raids", help="list raids")
    raids.set_defaults(handler=_handle_raids)


def _add_board_parser(subparsers):
    board = subparsers.add_parser("board", help="show the human board")
    board_filter = board.add_mutually_exclusive_group()
    board_filter.add_argument("--party", help="only this party")
    board_filter.add_argument("--raid", help="only this raid")
    board.set_defaults(handler=_handle_board)


def _add_history_parser(subparsers):
    history = subparsers.add_parser("history", help="read-only: quests, raids and totals over time")
    history.add_argument("--party", help="only this party")
    history.add_argument("--raid", help="only this raid")
    history.add_argument("--project", help="only this project")
    history.set_defaults(handler=_handle_history)


def _add_cost_parser(subparsers):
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


def _add_next_parser(subparsers):
    next_parser = subparsers.add_parser("next", help="show the next action for your party")
    next_parser.add_argument("--all", action="store_true", help="show the full queue without changing state")
    next_parser.set_defaults(handler=_handle_next)


def _add_handoff_parser(subparsers):
    handoff = subparsers.add_parser("handoff", help="write the resume state for a fresh session, or prune old handoffs")
    handoff.add_argument("action", nargs="?", choices=["prune"], help="prune: delete old handoff files")
    handoff.add_argument("--in-flight", help="work still running")
    handoff.add_argument("--learned", help="what the next session should know")
    handoff.add_argument("--parked", help="what the party waits on outside development; the board shows it as parked")
    handoff.add_argument("--model", help="model for the next session")
    handoff.add_argument("--dry-run", action="store_true", help="with prune: list what would be deleted")
    handoff.add_argument("--respawn", action="store_true", help="launch the next session in a new tmux window")
    handoff.add_argument("--close", action="store_true", help="close this pane if it is the window guild launched")
    handoff.add_argument("--party", help="hand off a party whose leader session is gone (terminal only)")
    handoff.set_defaults(handler=_handle_handoff)


def _add_sync_parser(subparsers):
    sync = subparsers.add_parser("sync", help="refresh state from GitHub, the SDD or the tracker")
    sync.add_argument("--source", required=True, choices=["gh", "sdd", "tracker", "bases"], help="what to refresh from")
    sync.add_argument("--all-projects", action="store_true", help="every project config (sdd and tracker)")
    sync.set_defaults(handler=_handle_sync)


def _add_lifecycle_parser(subparsers):
    lifecycle_parser = subparsers.add_parser("lifecycle", help="run project lifecycle commands")
    lifecycle_actions = lifecycle_parser.add_subparsers(dest="lifecycle_action", required=True, metavar="<subcommand>")
    lifecycle_run = lifecycle_actions.add_parser("run", help="run a project lifecycle command by hand")
    lifecycle_run.add_argument("event", choices=["on_pr_merged", "on_pr_closed"])
    lifecycle_run.add_argument("--repo", help="owner/repo to run for")
    lifecycle_run.add_argument("--dry-run", action="store_true", help="show what would run")
    lifecycle_run.set_defaults(handler=_handle_lifecycle_run)


def _add_resources_parser(subparsers):
    resources = subparsers.add_parser("resources", help="read-only: what each project costs the machine in disk")
    resources.add_argument("--project", help="only this project")
    resources.add_argument("--since", default="1d", help="growth window, e.g. 1d")
    resources.set_defaults(handler=_handle_resources)
    resources_actions = resources.add_subparsers(dest="resources_action", required=False, metavar="<subcommand>")
    resources_actions.add_parser("collect", help="measure and record disk usage per project")


def _add_compact_parser(subparsers):
    compact = subparsers.add_parser(
        "compact", help="back up the database, then drop duplicate sync events and old resource samples"
    )
    compact.add_argument("--dry-run", action="store_true", help="list what would be deleted; no backup, no changes")
    compact.set_defaults(handler=_handle_compact)


def _add_drift_parser(subparsers):
    drift = subparsers.add_parser("drift", help="check SDD drift of epics")
    drift_scope = drift.add_mutually_exclusive_group()
    drift_scope.add_argument("--epic", help="check this epic")
    drift_scope.add_argument("--all", action="store_true", help="check every epic")
    drift.set_defaults(handler=_handle_drift)


def _add_revive_parser(subparsers):
    revive = subparsers.add_parser("revive", help="relaunch active parties and stopped adventurers after a reboot")
    revive.add_argument("--party", action="append", default=[], help="relaunch this party; repeatable")
    revive.add_argument(
        "--adventurer", action="append", default=[], type=int, help="relaunch this stopped adventurer; repeatable"
    )
    revive.add_argument("--all", action="store_true", help="relaunch every active party and stopped adventurer")
    revive.add_argument("--starred", action="store_true", help="relaunch every starred party")
    revive.add_argument("--list", action="store_true", help="print copy-paste commands instead of launching")
    revive.set_defaults(handler=_handle_revive)


def _add_brief_parser(subparsers):
    brief = subparsers.add_parser("brief", help="show the per-session view, or a budgeted brief for a task")
    brief.add_argument("task", nargs="?")
    brief.set_defaults(handler=_handle_brief)


def _add_inbox_parser(subparsers):
    inbox = subparsers.add_parser("inbox", help="show events since you last looked")
    inbox.add_argument("--since-last", action="store_true", help="only events since the last call")
    inbox.set_defaults(handler=_handle_inbox)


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
    "adventurer": _add_adventurer_parser,
    "adventurers": _add_adventurers_parser,
    "solo": _add_solo_parser,
    "claim": _add_claim_parser,
    "release": _add_release_parser,
    "claims": _add_claims_parser,
    "memory": _add_memory_parser,
    "realm": _add_realm_parser,
    "raid": _add_raid_parser,
    "base": _add_base_parser,
    "raids": _add_raids_parser,
    "merge-queue": _add_merge_queue_parser,
    "review-md": _add_review_md_parser,
    "main": _add_main_parser,
    "board": _add_board_parser,
    "history": _add_history_parser,
    "cost": _add_cost_parser,
    "next": _add_next_parser,
    "handoff": _add_handoff_parser,
    "sync": _add_sync_parser,
    "lifecycle": _add_lifecycle_parser,
    "resources": _add_resources_parser,
    "compact": _add_compact_parser,
    "drift": _add_drift_parser,
    "revive": _add_revive_parser,
    "brief": _add_brief_parser,
    "inbox": _add_inbox_parser,
    "statusline": cli_setup.add_statusline_parser,
    "hook": _add_hook_parser,
    "seed": cli_setup.add_seed_parser,
    "rebuild": cli_setup.add_rebuild_parser,
    "export": cli_setup.add_export_parser,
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
        ctx = _build_context(session_info.current_session_id(), _current_dir())
        return args.handler(ctx, args)
    except GuildError as error:
        sys.stderr.write("guild: {}\n".format(error.message))
        return error.exit_code
