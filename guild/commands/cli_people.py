import os

from guild import paths, timeutil
from guild.commands import cli_common
from guild.errors import GuildError


def _handle_adventurer_start(ctx, args):
    from guild.commands import adventurer as adventurer_commands

    cli_common.print_text(
        adventurer_commands.start(ctx, args.job, args.task, args.health_job, args.reason, args.dungeon)
    )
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

    if args.done:
        cli_common.print_text(adventurer_commands.dismiss_done(ctx, adventurer_commands.done_ids(ctx)))
        return 0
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
        + memory_commands.overflow_lines(items)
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


def add_adventurer_parser(subparsers):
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
    start.add_argument("--dungeon", help="open dungeon of the project to link the task to; needs --task")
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

    dismiss = actions.add_parser("dismiss", help="remove done adventurers from the board")
    target = dismiss.add_mutually_exclusive_group(required=True)
    target.add_argument("id", type=int, nargs="?")
    target.add_argument("--done", action="store_true", help="dismiss every done adventurer")
    dismiss.set_defaults(handler=_handle_adventurer_dismiss)


def add_realm_parser(subparsers):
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


def add_memory_parser(subparsers):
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


def add_solo_parser(subparsers):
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


def add_adventurers_parser(subparsers):
    adventurers = subparsers.add_parser("adventurers", help="list adventurers, or show one in detail")
    adventurers.add_argument("adventurer_id", type=int, nargs="?")
    adventurers.set_defaults(handler=_handle_adventurers)


def add_claim_parser(subparsers):
    claim = subparsers.add_parser("claim", help="claim a shared area or task, or check a claim")
    claim.add_argument("area")
    claim.add_argument("check_area", nargs="?")
    claim.add_argument("--ttl", help="claim lifetime, e.g. 8h")
    claim.set_defaults(handler=_handle_claim)


def add_release_parser(subparsers):
    release = subparsers.add_parser("release", help="release a claimed area")
    release.add_argument("area")
    release.set_defaults(handler=_handle_release)


def add_claims_parser(subparsers):
    claims = subparsers.add_parser("claims", help="list active claims")
    claims.set_defaults(handler=_handle_claims)
