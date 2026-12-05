import time
from pathlib import Path

from guild import ask_legibility, pii, timeutil
from guild.commands import cli_common
from guild.errors import GuildError

_DEFAULT_WAIT_TIMEOUT = "2h"


def _handle_ask_wait(ctx, args):
    from guild.commands import ask as ask_commands

    if args.context is not None or args.ref or args.option or args.recommend is not None:
        raise GuildError("`guild ask wait` takes only an id and --timeout", 1)
    if not args.wait_id.isdigit():
        raise GuildError("ask id '{}' must be an integer".format(args.wait_id), 1)
    timeout = timeutil.parse_duration(_DEFAULT_WAIT_TIMEOUT if args.timeout is None else args.timeout)
    line, exit_code = ask_commands.wait(ctx.conn, int(args.wait_id), timeout, time.sleep, timeutil.utcnow)
    cli_common.print_text(line)
    return exit_code


def _handle_ask(ctx, args):
    from guild.commands import ask as ask_commands

    if args.question == "wait" and args.wait_id is not None:
        return _handle_ask_wait(ctx, args)
    if args.wait_id is not None:
        raise GuildError("unexpected extra argument '{}'".format(args.wait_id), 1)
    if args.context is None:
        raise GuildError("--context is required", 1)
    if args.timeout is not None:
        raise GuildError("--timeout only applies to ask wait", 1)
    cli_common.print_text(
        ask_commands.create(ctx, args.question, args.context, args.ref or [], args.option or [], args.recommend)
    )
    return 0


def _handle_answer(ctx, args):
    from guild.commands import ask as ask_commands

    cli_common.print_text(ask_commands.answer(ctx, args.id, args.text))
    return 0


def _handle_dismiss(ctx, args):
    from guild.commands import ask as ask_commands

    cli_common.print_text(ask_commands.dismiss(ctx, args.id))
    return 0


def _handle_ask_detail(ctx, args):
    from guild import ask_detail, ask_share

    if args.all or args.answered or args.page is not None or args.party is not None or args.since is not None:
        raise GuildError("guild asks <id> takes no filters", 1)
    row = ctx.conn.execute("SELECT * FROM asks WHERE id = ?", (args.ask_id,)).fetchone()
    if row is None:
        raise GuildError("unknown ask #{}".format(args.ask_id), 1)
    if args.share:
        cli_common.print_text(ask_share.text(row))
        return 0
    cli_common.print_lines(ask_detail.render_lines(ask_detail.build(ctx, row)))
    return 0


def _handle_asks(ctx, args):
    from guild.commands import board_asks

    if args.ask_id is not None:
        return _handle_ask_detail(ctx, args)
    if args.share:
        raise GuildError("--share needs an ask id", 1)
    if args.all and args.answered:
        raise GuildError("--all and --answered are exclusive", 1)
    if args.page is not None and not args.answered:
        raise GuildError("--page needs --answered", 1)
    if not args.all and not args.answered:
        if args.party is not None or args.since is not None:
            raise GuildError("--party/--since need --all or --answered", 1)
        cli_common.print_lines(
            board_asks.render_asks(ctx, None, cli_common.stdout_is_colored(), cli_common.terminal_width(), True)
        )
        return 0
    since_cutoff = None
    if args.since is not None:
        since_cutoff = ctx.now - timeutil.parse_duration(args.since)
    if args.answered:
        page = 1 if args.page is None else args.page
        cli_common.print_lines(
            board_asks.render_answered_asks(
                ctx, args.party, since_cutoff, page, cli_common.stdout_is_colored(), cli_common.terminal_width()
            )
        )
        return 0
    cli_common.print_lines(
        board_asks.render_all_asks(
            ctx, args.party, since_cutoff, cli_common.stdout_is_colored(), cli_common.terminal_width()
        )
    )
    return 0


def _handle_notice_create(ctx, args):
    from guild.commands import notice as notice_commands

    cli_common.print_text(notice_commands.create(ctx, args.text, args.to, args.ttl, args.until))
    return 0


def _handle_notice_close(ctx, args):
    from guild.commands import notice as notice_commands

    cli_common.print_text(notice_commands.close(ctx, args.id))
    return 0


def _handle_notice_seen(ctx, args):
    from guild.commands import notice as notice_commands

    if args.all:
        cli_common.print_text(notice_commands.mark_all_seen(ctx))
        return 0
    cli_common.print_text(notice_commands.mark_seen(ctx, args.id))
    return 0


def _handle_notice_unseen(ctx, args):
    from guild.commands import notice as notice_commands

    cli_common.print_text(notice_commands.mark_unseen(ctx, args.id))
    return 0


def _handle_notices(ctx, args):
    from guild.commands import notice as notice_commands

    cli_common.print_lines(notice_commands.list_active(ctx))
    return 0


def _handle_idea_add(ctx, args):
    from guild.commands import idea as idea_commands

    cli_common.print_text(
        idea_commands.add(ctx, args.title, args.description, args.requester, args.deadline, args.project)
    )
    return 0


def _idea_edit_fields(args):
    fields = {
        name: getattr(args, name)
        for name in ("title", "description", "requester", "deadline", "project")
        if getattr(args, name) is not None
    }
    for name in ("requester", "deadline", "project"):
        if getattr(args, "no_" + name):
            fields[name] = None
    return fields


def _handle_idea_edit(ctx, args):
    from guild.commands import idea as idea_commands

    cli_common.print_text(idea_commands.edit(ctx, args.id, _idea_edit_fields(args)))
    return 0


def _handle_idea_delete(ctx, args):
    from guild.commands import idea as idea_commands

    cli_common.print_text(idea_commands.delete(ctx, args.id))
    return 0


def _handle_idea_link(ctx, args):
    from guild.commands import idea as idea_commands

    cli_common.print_text(idea_commands.link(ctx, args.id, args.party, args.adventurer))
    return 0


def _handle_idea_unlink(ctx, args):
    from guild.commands import idea as idea_commands

    cli_common.print_text(idea_commands.unlink(ctx, args.id, args.party, args.adventurer))
    return 0


def _handle_idea_export(ctx, args):
    from guild.commands import idea as idea_commands

    if (args.ids == []) == (args.project is None):
        raise GuildError("pass idea ids or --project, not both and not neither", 1)
    if args.project is not None:
        cli_common.print_text(idea_commands.export_project(ctx, args.project, args.to, args.out))
        return 0
    cli_common.print_text(idea_commands.export_ids(ctx, args.ids, args.to, args.out))
    return 0


def _handle_idea_unexport(ctx, args):
    from guild.commands import idea as idea_commands

    cli_common.print_text(idea_commands.unexport(ctx, args.id))
    return 0


def _read_text_file(path):
    try:
        return Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise GuildError("cannot read {}: {}".format(path, error), 1) from error


def _handle_idea_import(ctx, args):
    from guild.commands import idea as idea_commands

    cli_common.print_text(idea_commands.import_text(ctx, _read_text_file(args.file), args.receipt, args.project))
    return 0


def _handle_idea_confirm_export(ctx, args):
    from guild.commands import idea as idea_commands

    cli_common.print_text(idea_commands.confirm_export_text(ctx, _read_text_file(args.receipt)))
    return 0


def _handle_ideas(ctx, args):
    from guild.commands import idea as idea_commands

    if args.idea_id is not None:
        if args.project is not None or args.exported:
            raise GuildError("guild ideas <id> takes no filters", 1)
        cli_common.print_lines(idea_commands.show(ctx, args.idea_id))
        return 0
    cli_common.print_lines(idea_commands.list_ideas(ctx, args.project, args.exported))
    return 0


def add_notice_parser(subparsers):
    parser = subparsers.add_parser("notice", help="create and manage notices")
    actions = parser.add_subparsers(dest="notice_action", required=True, metavar="<subcommand>")

    create = actions.add_parser("create", help="create a notice for a project, guild or raid")
    create.add_argument("text")
    create.add_argument("--to", required=True, help="project:<name>, guild or raid:<name>")
    create.add_argument("--ttl", required=True, help="lifetime, e.g. 30m, 8h, 3d")
    create.add_argument("--until", help="end on pr:<owner/repo>#<n>:merged or closed")
    create.set_defaults(handler=_handle_notice_create)

    close = actions.add_parser("close", help="close a notice")
    close.add_argument("id", type=int)
    close.set_defaults(handler=_handle_notice_close)

    seen = actions.add_parser("seen", help="mark a notice, or all, as seen")
    seen_target = seen.add_mutually_exclusive_group(required=True)
    seen_target.add_argument("id", type=int, nargs="?")
    seen_target.add_argument("--all", action="store_true", help="mark every notice as seen")
    seen.set_defaults(handler=_handle_notice_seen)

    unseen = actions.add_parser("unseen", help="mark a notice as unseen")
    unseen.add_argument("id", type=int)
    unseen.set_defaults(handler=_handle_notice_unseen)


def add_idea_parser(subparsers):
    parser = subparsers.add_parser("idea", help="add, edit or delete ideas in the backlog")
    actions = parser.add_subparsers(dest="idea_action", required=True, metavar="<subcommand>")

    add = actions.add_parser("add", help="park an idea")
    add.add_argument("title")
    add.add_argument("--description", required=True)
    add.add_argument("--requester", help="who asked for it")
    add.add_argument("--deadline", help="YYYY-MM-DD")
    add.add_argument("--project", help="registered project the idea belongs to")
    add.set_defaults(handler=_handle_idea_add)

    edit = actions.add_parser("edit", help="change fields of an idea")
    edit.add_argument("id", type=int)
    edit.add_argument("--title")
    edit.add_argument("--description")
    for name in ("requester", "deadline", "project"):
        group = edit.add_mutually_exclusive_group()
        group.add_argument("--" + name)
        group.add_argument("--no-" + name, action="store_true", help="clear the {}".format(name))
    edit.set_defaults(handler=_handle_idea_edit)

    delete = actions.add_parser("delete", help="delete an idea once it became code, spec, card or quest")
    delete.add_argument("id", type=int)
    delete.set_defaults(handler=_handle_idea_delete)

    link = actions.add_parser("link", help="link an idea to the party or adventurer working on it")
    unlink = actions.add_parser("unlink", help="remove the link between an idea and a party or adventurer")
    for parser_, handler in ((link, _handle_idea_link), (unlink, _handle_idea_unlink)):
        parser_.add_argument("id", type=int)
        parser_.add_argument("--party", help="the party working on it; a session uses its own party")
        parser_.add_argument("--adventurer", type=int, help="the adventurer working on it; a session uses its own")
        parser_.set_defaults(handler=handler)

    _add_idea_transfer_parsers(actions)


def _add_idea_transfer_parsers(actions):
    export = actions.add_parser("export", help="write ideas to an md file for another guild")
    export.add_argument("ids", type=int, nargs="*")
    export.add_argument("--project", help="export every idea of this project")
    export.add_argument("--to", required=True, help="where the file goes, kept as a label")
    export.add_argument("--out", required=True, help="new .md file to write")
    export.set_defaults(handler=_handle_idea_export)

    unexport = actions.add_parser("unexport", help="bring an exported idea back")
    unexport.add_argument("id", type=int)
    unexport.set_defaults(handler=_handle_idea_unexport)

    import_ = actions.add_parser("import", help="import ideas from an export file")
    import_.add_argument("file")
    import_.add_argument("--receipt", required=True, help="new .md receipt file to write")
    import_.add_argument("--project", help="registered project for every imported idea")
    import_.set_defaults(handler=_handle_idea_import)

    confirm = actions.add_parser("confirm-export", help="delete exported ideas the other side confirmed")
    confirm.add_argument("receipt")
    confirm.set_defaults(handler=_handle_idea_confirm_export)


def add_ask_parser(subparsers):
    ask = subparsers.add_parser("ask", help="ask the human a decision", description=ask_legibility.TEMPLATE)
    ask.add_argument(
        "question", help="at most {} characters; put details in --context".format(pii.ASK_QUESTION_MAX_LENGTH)
    )
    ask.add_argument("wait_id", nargs="?", help="ask id, with `guild ask wait <id>`")
    ask.add_argument(
        "--context", help="short context for the human, at most {} characters".format(pii.ASK_CONTEXT_MAX_LENGTH)
    )
    ask.add_argument("--timeout", help="with ask wait: give up after this long (default 2h)")
    ask.add_argument("--ref", action="append", help="pr:<owner/repo>#<n>, task:<quest>/<tid> or card:<KEY>; repeatable")
    ask.add_argument("--option", action="append", help="an answer option; repeatable")
    ask.add_argument(
        "--recommend",
        help="the option you recommend and why, at most {} characters".format(pii.ASK_RECOMMEND_MAX_LENGTH),
    )
    ask.set_defaults(handler=_handle_ask)


def add_answer_parser(subparsers):
    answer = subparsers.add_parser("answer", help="answer an open ask")
    answer.add_argument("id", type=int)
    answer.add_argument("text")
    answer.set_defaults(handler=_handle_answer)


def add_dismiss_parser(subparsers):
    dismiss = subparsers.add_parser("dismiss", help="dismiss an open ask")
    dismiss.add_argument("id", type=int)
    dismiss.set_defaults(handler=_handle_dismiss)


def add_asks_parser(subparsers):
    asks = subparsers.add_parser("asks", help="list open asks, or show one in detail")
    asks.add_argument("ask_id", type=int, nargs="?")
    asks.add_argument("--all", action="store_true", help="include answered and dismissed asks")
    asks.add_argument("--answered", action="store_true", help="list answered asks")
    asks.add_argument("--page", type=int, help="page number of answered asks")
    asks.add_argument("--party", help="only asks of this party")
    asks.add_argument("--since", help="only asks created within this duration, e.g. 3d")
    asks.add_argument("--share", action="store_true", help="print the ask as text to share outside: no ids or refs")
    asks.set_defaults(handler=_handle_asks)


def add_notices_parser(subparsers):
    notices = subparsers.add_parser("notices", help="list notices addressed to you")
    notices.set_defaults(handler=_handle_notices)


def add_ideas_parser(subparsers):
    ideas = subparsers.add_parser("ideas", help="list ideas, or show one in detail")
    ideas.add_argument("idea_id", type=int, nargs="?")
    ideas.add_argument("--project", help="only ideas of this project")
    ideas.add_argument("--exported", action="store_true", help="list the exported ideas instead")
    ideas.set_defaults(handler=_handle_ideas)
