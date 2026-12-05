from guild.commands import cli_common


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


def add_raid_parser(subparsers):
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


def add_base_parser(subparsers):
    parser = subparsers.add_parser("base", help="pause or resume the bases fetch of a repo")
    actions = parser.add_subparsers(dest="base_action", required=True, metavar="<subcommand>")

    pause = actions.add_parser("pause", help="stop fetching the base of a repo")
    pause.add_argument("repo", help="owner/repo")
    pause.set_defaults(handler=_handle_base_pause)

    resume = actions.add_parser("resume", help="fetch the base of a repo again")
    resume.add_argument("repo", help="owner/repo")
    resume.set_defaults(handler=_handle_base_resume)


def add_merge_queue_parser(subparsers):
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


def add_review_md_parser(subparsers):
    parser = subparsers.add_parser("review-md", help="read-only: markdown list of the PRs ready for the person")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--raid", help="only PRs of this raid")
    scope.add_argument("--party", help="only PRs of this party")
    parser.set_defaults(handler=_handle_review_md)


def add_main_parser(subparsers):
    parser = subparsers.add_parser("main", help="mark a repo main branch red or green by hand")
    actions = parser.add_subparsers(dest="main_action", required=True, metavar="<subcommand>")

    red = actions.add_parser("red", help="mark a repo main branch red")
    red.add_argument("repo")
    red.add_argument("--reason", required=True, help="why main is red")
    red.set_defaults(handler=_handle_main_red)

    green = actions.add_parser("green", help="clear the manual red mark")
    green.add_argument("repo")
    green.set_defaults(handler=_handle_main_green)


def add_raids_parser(subparsers):
    raids = subparsers.add_parser("raids", help="list raids")
    raids.set_defaults(handler=_handle_raids)
