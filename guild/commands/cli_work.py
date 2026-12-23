import os
import time

from guild import background, due_jobs, timeutil
from guild.commands import cli_common


def _handle_party_start(ctx, args):
    from guild.commands import party as party_commands

    cli_common.print_text(party_commands.start(ctx, args.name, args.reason, args.goal, args.done_when))
    return 0


def _handle_party_set(ctx, args):
    from guild.commands import party as party_commands

    cli_common.print_text(party_commands.set_goal(ctx, args.name, args.goal, args.done_when))
    return 0


def _handle_party_resume(ctx, args):
    from guild.commands import party as party_commands

    cli_common.print_text(party_commands.resume(ctx, args.party, args.session, None))
    return 0


def _handle_party_park(ctx, args):
    from guild.commands import party as party_commands

    cli_common.print_text(party_commands.park(ctx, args.name, args.reason))
    return 0


def _handle_party_recap(ctx, args):
    from guild.commands import party_recap as party_recap_commands

    cli_common.print_text(party_recap_commands.run(ctx, args.name))
    return 0


def _handle_party_star(ctx, args):
    from guild.commands import party as party_commands

    cli_common.print_text(party_commands.star(ctx, args.name))
    return 0


def _handle_party_unstar(ctx, args):
    from guild.commands import party as party_commands

    cli_common.print_text(party_commands.unstar(ctx, args.name))
    return 0


def _handle_party_unpark(ctx, args):
    from guild.commands import party as party_commands

    cli_common.print_text(party_commands.unpark(ctx, args.name))
    return 0


def _handle_party_goto(ctx, args):
    from guild import tmux_windows
    from guild.commands import party_goto

    inside_tmux = bool(os.environ.get("TMUX"))
    cli_common.print_text(party_goto.goto_from_terminal(ctx, args.party, args.window, tmux_windows.Tmux(), inside_tmux))
    return 0


def _handle_party_close(ctx, args):
    from guild import lifecycle
    from guild.commands import party as party_commands

    cli_common.print_text(party_commands.close(ctx, args.name, args.force, args.pending, lifecycle.run_process))
    return 0


def _handle_quest_done(ctx, args):
    from guild.commands import quest as quest_commands

    cli_common.print_text(quest_commands.done(ctx, args.slug, args.accept_drift, args.force))
    return 0


def _handle_quest_incomplete(ctx, args):
    from guild.commands import quest as quest_commands

    cli_common.print_text(quest_commands.incomplete(ctx, args.slug, args.reason))
    return 0


def _handle_quest_add(ctx, args):
    from guild.commands import quest as quest_commands

    cli_common.print_text(
        quest_commands.add(
            ctx,
            args.slug,
            args.title,
            args.epic,
            args.tasks,
            args.titles,
            args.no_epic,
            args.followups_of,
            args.open,
            args.reason,
            args.loot,
            args.dungeon,
        )
    )
    return 0


def _handle_quest_take(ctx, args):
    from guild.commands import quest as quest_commands

    cli_common.print_text(quest_commands.take(ctx, args.slug))
    return 0


def _handle_quest_release(ctx, args):
    from guild.commands import quest as quest_commands

    cli_common.print_text(quest_commands.release(ctx, args.slug))
    return 0


def _handle_quest_order(ctx, args):
    from guild.commands import quest as quest_commands

    cli_common.print_text(quest_commands.order(ctx, args.slug, None if args.no_after else args.after))
    return 0


def _handle_dungeon_add(ctx, args):
    from guild.commands import dungeon as dungeon_commands

    cli_common.print_text(dungeon_commands.add(ctx, args.slug, args.title, args.goal, args.done_when, args.project))
    return 0


def _handle_dungeon_link(ctx, args):
    from guild.commands import dungeon as dungeon_commands

    cli_common.print_text(dungeon_commands.link(ctx, args.slug, args.ref, args.note))
    return 0


def _handle_dungeon_unlink(ctx, args):
    from guild.commands import dungeon as dungeon_commands

    cli_common.print_text(dungeon_commands.unlink(ctx, args.slug, args.ref))
    return 0


def _handle_dungeon_set_item(ctx, args):
    from guild.commands import dungeon as dungeon_commands

    cli_common.print_text(dungeon_commands.set_item(ctx, args.slug, args.ref, args.state))
    return 0


def _handle_dungeon_show(ctx, args):
    from guild.commands import dungeon as dungeon_commands

    cli_common.print_lines(
        dungeon_commands.show(ctx, args.slug, args.tree, args.open_only, cli_common.stdout_is_colored())
    )
    return 0


def _handle_dungeon_list(ctx, args):
    from guild.commands import dungeon as dungeon_commands

    cli_common.print_lines(dungeon_commands.list_dungeons(ctx, args.project))
    return 0


def _handle_dungeon_suggest(ctx, args):
    from guild.commands import dungeon as dungeon_commands

    cli_common.print_lines(dungeon_commands.suggest(ctx, args.project))
    return 0


def _handle_dungeon_clear(ctx, args):
    from guild.commands import dungeon as dungeon_commands

    cli_common.print_text(dungeon_commands.clear(ctx, args.slug, args.force))
    return 0


def _handle_quest_board(ctx, args):
    from guild.commands import quest_board

    cli_common.print_lines(quest_board.board(ctx, args.project))
    return 0


def _handle_task_add(ctx, args):
    from guild.commands import task as task_commands

    quest, tid = args.ref.split("/", 1)
    cli_common.print_text(task_commands.add(ctx, quest, tid, args.title, args.reason, args.no_sdd))
    return 0


def _handle_task_start(ctx, args):
    from guild.commands import task as task_commands

    quest, tid = args.ref.split("/", 1)
    cli_common.print_text(task_commands.start(ctx, quest, tid, args.summary))
    return 0


def _handle_task_block(ctx, args):
    from guild.commands import task as task_commands

    quest, tid = args.ref.split("/", 1)
    cli_common.print_text(task_commands.block(ctx, quest, tid, args.reason))
    return 0


def _handle_task_done(ctx, args):
    from guild.commands import task as task_commands

    quest, tid = args.ref.split("/", 1)
    cli_common.print_text(task_commands.done(ctx, quest, tid, args.summary))
    return 0


def _handle_task_discard(ctx, args):
    from guild.commands import task as task_commands

    quest, tid = args.ref.split("/", 1)
    cli_common.print_text(task_commands.discard(ctx, quest, tid, args.reason, args.force))
    return 0


def _handle_task_restore(ctx, args):
    from guild.commands import task as task_commands

    quest, tid = args.ref.split("/", 1)
    cli_common.print_text(task_commands.restore(ctx, quest, tid))
    return 0


def _handle_task_move(ctx, args):
    from guild.commands import task as task_commands

    quest, tids_csv = args.ref.split("/", 1)
    cli_common.print_text(task_commands.move(ctx, quest, tids_csv, args.to))
    return 0


def _handle_pr_track(ctx, args):
    from guild.commands import pr as pr_commands

    cli_common.print_text(
        pr_commands.track(
            ctx,
            args.ref,
            args.task,
            args.card,
            args.what,
            args.waits,
            args.needs_human_pr_review,
            args.fixes_main,
            args.fixes_flaky,
        )
    )
    return 0


def _handle_pr_set(ctx, args):
    from guild.commands import pr as pr_commands

    cli_common.print_text(
        pr_commands.set_(
            ctx,
            args.ref,
            args.lifecycle,
            args.waits,
            args.needs_ask_answer,
            args.needs_human_pr_review,
            args.fixes_main,
            args.fixes_flaky,
            args.blocked_external,
            args.no_blocked_external,
            args.task,
            args.card,
        )
    )
    return 0


def _handle_pr_untrack(ctx, args):
    from guild.commands import pr as pr_commands

    cli_common.print_text(pr_commands.untrack(ctx, args.ref))
    return 0


def _handle_pr_ack(ctx, args):
    from guild.commands import pr as pr_commands

    cli_common.print_text(pr_commands.ack_comments(ctx, args.ref))
    return 0


def _handle_pr_ready_check(ctx, args):
    from guild import lifecycle, refs
    from guild.commands import pr as pr_commands
    from guild.commands import sync as sync_commands

    repo, number = refs.parse_pr_ref(args.ref)
    failures = sync_commands.refresh_pr(ctx, repo, number, lifecycle.run_process)
    lines, exit_code = pr_commands.ready_check(ctx, args.ref, bool(failures))
    cli_common.print_lines(lines)
    return exit_code


def _handle_pr_wait(ctx, args):
    from guild.commands import pr as pr_commands

    key = background.pr_key(os.getpid())
    if ctx.session_id is not None:
        background.mark(ctx.state_dir, ctx.session_id, key, "pr {}".format(args.ref))
    try:
        line, exit_code = pr_commands.wait(
            ctx.conn,
            args.ref,
            timeutil.parse_duration(args.timeout),
            time.sleep,
            timeutil.utcnow,
            lambda: due_jobs.spawn_due(ctx.state_dir, ctx.cwd, time.time(), due_jobs.spawn_detached),
        )
    finally:
        if ctx.session_id is not None:
            background.clear(ctx.state_dir, ctx.session_id, key)
    cli_common.print_text(line)
    return exit_code


def add_party_parser(subparsers):
    parser = subparsers.add_parser("party", help="start, resume or close a party")
    actions = parser.add_subparsers(dest="party_action", required=True, metavar="<subcommand>")

    start = actions.add_parser("start", help="start a party and bind this session to it")
    start.add_argument("name")
    start.add_argument("--reason", required=True, help="why this work is a party")
    start.add_argument("--goal", required=True, help="what the party is for")
    start.add_argument("--done-when", required=True, help="the condition that ends the party")
    start.set_defaults(handler=_handle_party_start)

    resume = actions.add_parser("resume", help="resume a party in this session")
    resume.add_argument("party")
    resume.add_argument("--session", help="session name; from a human terminal only")
    resume.set_defaults(handler=_handle_party_resume)

    set_goal = actions.add_parser("set", help="change the goal or the done condition of a party")
    set_goal.add_argument("name")
    set_goal.add_argument("--goal", help="what the party is for")
    set_goal.add_argument("--done-when", help="the condition that ends the party")
    set_goal.set_defaults(handler=_handle_party_set)

    park = actions.add_parser("park", help="mark a party as waiting on something outside development")
    park.add_argument("name")
    park.add_argument("--reason", required=True, help="what the party waits on")
    park.set_defaults(handler=_handle_party_park)

    unpark = actions.add_parser("unpark", help="clear the parked mark of a party")
    unpark.add_argument("name")
    unpark.set_defaults(handler=_handle_party_unpark)

    recap = actions.add_parser(
        "recap", help="show what changed for a party since its last session activity, and what resuming costs"
    )
    recap.add_argument("name")
    recap.set_defaults(handler=_handle_party_recap)

    star = actions.add_parser("star", help="mark a party as one you are working on; the web pins it atop the sidebar")
    star.add_argument("name")
    star.set_defaults(handler=_handle_party_star)

    unstar = actions.add_parser("unstar", help="clear the starred mark of a party")
    unstar.add_argument("name")
    unstar.set_defaults(handler=_handle_party_unstar)

    goto = actions.add_parser("goto", help="jump to the tmux window of a party (human terminal only)")
    goto.add_argument("party")
    goto.add_argument("--window", default=None, help="tmux target such as guild:3; default is the current generation")
    goto.set_defaults(handler=_handle_party_goto)

    close = actions.add_parser(
        "close", help="close a party; refuses while quests are unfinished or asks or PRs are open unless --force"
    )
    close.add_argument("name", nargs="?")
    close.add_argument("--force", action="store_true", help="close despite unfinished quests, open asks or open PRs")
    close.add_argument("--pending", required=True, help="what is left pending; 'none' if nothing")
    close.set_defaults(handler=_handle_party_close)


def add_quest_parser(subparsers):
    parser = subparsers.add_parser("quest", help="add, take, release or finish quests, and list the quest board")
    actions = parser.add_subparsers(dest="quest_action", required=True, metavar="<subcommand>")

    add = actions.add_parser("add", help="add a quest, optionally with tasks")
    add.add_argument("slug")
    add.add_argument("--title", required=True)
    add.add_argument("--epic", help="epic slug the quest belongs to")
    add.add_argument("--tasks", help="comma-separated task ids")
    add.add_argument("--titles", help="comma-separated titles, one per task")
    add.add_argument("--no-epic", action="store_true", help="create a quest outside any epic")
    add.add_argument("--followups-of", help="quest this one follows up")
    add.add_argument("--open", action="store_true", help="create an open quest no party owns yet")
    add.add_argument("--reason", help="why the quest was added")
    add.add_argument(
        "--loot", action="append", default=[], help="outcome the quest delivers, <unlocks|removes|delivers>:<text>"
    )
    add.add_argument("--dungeon", help="open dungeon of the project to link the quest to")
    add.set_defaults(handler=_handle_quest_add)

    take = actions.add_parser("take", help="take an open quest of your project for your party")
    take.add_argument("slug")
    take.set_defaults(handler=_handle_quest_take)

    release = actions.add_parser("release", help="return a quest with no started task to the quest board")
    release.add_argument("slug")
    release.set_defaults(handler=_handle_quest_release)

    order = actions.add_parser("order", help="run a quest only after another quest of your party is done")
    order.add_argument("slug")
    order_choice = order.add_mutually_exclusive_group(required=True)
    order_choice.add_argument("--after", help="quest that must be done first")
    order_choice.add_argument("--no-after", action="store_true", help="clear the order")
    order.set_defaults(handler=_handle_quest_order)

    board = actions.add_parser("board", help="list open quests and the SDD tasks no quest covers")
    board.add_argument("--project", help="project to list; default is the project of the current directory")
    board.set_defaults(handler=_handle_quest_board)

    done = actions.add_parser("done", help="mark a quest done; refuses while tasks are not done unless --force")
    done.add_argument("slug")
    done.add_argument("--accept-drift", action="store_true", help="finish despite epic drift and record it")
    done.add_argument("--force", action="store_true", help="finish despite tasks not done")
    done.set_defaults(handler=_handle_quest_done)

    incomplete = actions.add_parser("incomplete", help="mark a done quest as not really finished")
    incomplete.add_argument("slug")
    incomplete.add_argument("--reason", required=True, help="why the quest was not finished")
    incomplete.set_defaults(handler=_handle_quest_incomplete)


def add_dungeon_parser(subparsers):
    parser = subparsers.add_parser("dungeon", help="track pieces of any owner in one place; it only displays")
    actions = parser.add_subparsers(dest="dungeon_action", required=True, metavar="<subcommand>")

    add = actions.add_parser("add", help="add a dungeon")
    add.add_argument("slug")
    add.add_argument("--title", required=True)
    add.add_argument("--goal", required=True)
    add.add_argument("--done-when", required=True, help="the condition that ends the dungeon")
    add.add_argument("--project", help="project of the dungeon; default is the project of the current directory")
    add.set_defaults(handler=_handle_dungeon_add)

    link = actions.add_parser("link", help="link a piece: quest:<slug>, epic:<slug>, task:<head>/<tid>, pr:<repo>#<n>")
    link.add_argument("slug")
    link.add_argument("ref", help="kind:ref with kind quest, epic, task, pr, card or item")
    link.add_argument("--note", help="text of an item; required for item refs")
    link.set_defaults(handler=_handle_dungeon_link)

    unlink = actions.add_parser("unlink", help="remove a piece from a dungeon")
    unlink.add_argument("slug")
    unlink.add_argument("ref")
    unlink.set_defaults(handler=_handle_dungeon_unlink)

    set_item = actions.add_parser("set-item", help="set the manual state of an item")
    set_item.add_argument("slug")
    set_item.add_argument("ref", help="item:<name>")
    set_item.add_argument("--state", required=True, choices=("todo", "doing", "waiting", "done"))
    set_item.set_defaults(handler=_handle_dungeon_set_item)

    show = actions.add_parser("show", help="show a dungeon with the state of every piece")
    show.add_argument("slug")
    show.add_argument("--tree", action="store_true", help="show the pieces as a tree down to tasks and PRs")
    show.add_argument("--open", dest="open_only", action="store_true", help="hide the pieces that are done")
    show.set_defaults(handler=_handle_dungeon_show)

    list_ = actions.add_parser("list", help="list the dungeons of a project")
    list_.add_argument("--project", help="project to list; default is the project of the current directory")
    list_.set_defaults(handler=_handle_dungeon_list)

    suggest = actions.add_parser("suggest", help="list candidate groups for a new dungeon")
    suggest.add_argument("--project", help="project to inspect; default is the project of the current directory")
    suggest.set_defaults(handler=_handle_dungeon_suggest)

    clear = actions.add_parser("clear", help="mark a dungeon cleared; refuses while pieces are not done unless --force")
    clear.add_argument("slug")
    clear.add_argument("--force", action="store_true", help="clear despite open pieces and record them")
    clear.set_defaults(handler=_handle_dungeon_clear)


def _handle_loot_add(ctx, args):
    from guild.commands import loot as loot_commands

    cli_common.print_text(loot_commands.add(ctx, args.owner, args.kind, args.text))
    return 0


def _handle_loot_set(ctx, args):
    from guild.commands import loot as loot_commands

    cli_common.print_text(loot_commands.set_state(ctx, args.id, args.state))
    return 0


def _handle_loot_discard(ctx, args):
    from guild.commands import loot as loot_commands

    cli_common.print_text(loot_commands.discard(ctx, args.id, args.reason))
    return 0


def _handle_loot_list(ctx, args):
    from guild.commands import loot as loot_commands

    cli_common.print_lines(loot_commands.list_loot(ctx, args.owner, args.project))
    return 0


def add_loot_parser(subparsers):
    parser = subparsers.add_parser("loot", help="declare what a quest or dungeon delivers; it only displays")
    actions = parser.add_subparsers(dest="loot_action", required=True, metavar="<subcommand>")

    add = actions.add_parser("add", help="add a loot to a quest or a dungeon")
    add.add_argument("owner", help="quest:<slug> or dungeon:<slug>")
    add.add_argument("--kind", required=True, choices=("unlocks", "removes", "delivers"))
    add.add_argument("text")
    add.set_defaults(handler=_handle_loot_add)

    set_ = actions.add_parser("set", help="set the state of a dungeon loot")
    set_.add_argument("id", type=int)
    set_.add_argument("state", choices=("promised", "dropped"))
    set_.set_defaults(handler=_handle_loot_set)

    discard = actions.add_parser("discard", help="hide a loot, with a reason")
    discard.add_argument("id", type=int)
    discard.add_argument("--reason", required=True, help="why the loot is discarded")
    discard.set_defaults(handler=_handle_loot_discard)

    list_ = actions.add_parser("list", help="list loot with its state")
    list_.add_argument("owner", nargs="?", help="quest:<slug> or dungeon:<slug>")
    list_.add_argument("--project", help="only the loot of this project")
    list_.set_defaults(handler=_handle_loot_list)


def add_task_parser(subparsers):
    parser = subparsers.add_parser("task", help="add tasks and change their state")
    actions = parser.add_subparsers(dest="task_action", required=True, metavar="<subcommand>")

    add = actions.add_parser("add", help="add a task to an open quest of your party")
    add.add_argument("ref")
    add.add_argument("--title", required=True)
    add.add_argument("--reason", help="why the task was added")
    add.add_argument("--no-sdd", action="store_true", help="housekeeping task with no entry in the epic's tasks.md")
    add.set_defaults(handler=_handle_task_add)

    start = actions.add_parser("start", help="mark a task in progress")
    start.add_argument("ref")
    start.add_argument("--summary")
    start.set_defaults(handler=_handle_task_start)

    block = actions.add_parser("block", help="mark a task blocked, with a reason")
    block.add_argument("ref")
    block.add_argument("--reason", required=True, help="why the task is blocked")
    block.set_defaults(handler=_handle_task_block)

    done = actions.add_parser("done", help="mark a task done")
    done.add_argument("ref")
    done.add_argument("--summary")
    done.set_defaults(handler=_handle_task_done)

    move = actions.add_parser("move", help="move queued or blocked tasks to another quest of the same epic")
    move.add_argument("ref", help="<quest>/<tid>[,<tid>...]")
    move.add_argument("--to", required=True, help="target quest slug")
    move.set_defaults(handler=_handle_task_move)

    discard = actions.add_parser("discard", help="discard a task created by mistake, with a reason")
    discard.add_argument("ref", help="<quest>/<tid>")
    discard.add_argument("--reason", required=True, help="why the task is discarded")
    discard.add_argument("--force", action="store_true", help="discard an active task, or one with an open PR or claim")
    discard.set_defaults(handler=_handle_task_discard)

    restore = actions.add_parser("restore", help="bring a discarded task back as queued")
    restore.add_argument("ref", help="<quest>/<tid>")
    restore.set_defaults(handler=_handle_task_restore)


def _add_flag_pair(parser, name, dest):
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--" + name, dest=dest, action="store_const", const=True)
    group.add_argument("--no-" + name, dest=dest, action="store_const", const=False)


def _handle_finding_record(ctx, args):
    from guild.commands import finding as finding_commands

    cli_common.print_text(finding_commands.record(ctx, args.ref, args.finding_class))
    return 0


def _handle_finding_list(ctx, args):
    from guild.commands import finding as finding_commands

    cli_common.print_text(finding_commands.list_classes(ctx))
    return 0


def add_finding_parser(subparsers):
    parser = subparsers.add_parser("finding", help="record recurring audit and review findings")
    actions = parser.add_subparsers(dest="finding_action", required=True, metavar="<subcommand>")

    record = actions.add_parser("record", help="count a recurring finding class once for a PR")
    record.add_argument("ref")
    record.add_argument("--class", dest="finding_class", required=True, help="finding class slug")
    record.set_defaults(handler=_handle_finding_record)

    list_parser = actions.add_parser("list", help="list finding classes of the project with PR counts")
    list_parser.set_defaults(handler=_handle_finding_list)


def add_pr_parser(subparsers):
    parser = subparsers.add_parser("pr", help="track PRs and set their state")
    actions = parser.add_subparsers(dest="pr_action", required=True, metavar="<subcommand>")

    track = actions.add_parser(
        "track",
        help="start tracking a PR against a task (party, adventurer: its own; health job: none), optionally with a card",
    )
    track.add_argument("ref")
    track.add_argument("--task", help="task as <quest>/<tid>")
    track.add_argument("--card", help="tracker card key")
    track.add_argument("--what", required=True, help="one sentence on what the PR does")
    track.add_argument("--waits", required=True, help="what the PR waits on")
    track.add_argument("--needs-human-pr-review", action="store_true", help="PR needs a human review")
    track.add_argument("--fixes-main", action="store_true", help="PR repairs a broken main; first in the queue")
    track.add_argument("--fixes-flaky", action="store_true", help="PR fixes flaky tests; first in the queue")
    track.set_defaults(handler=_handle_pr_track)

    set_parser = actions.add_parser("set", help="change the lifecycle, wait reason or flags of a tracked PR")
    set_parser.add_argument("ref")
    set_parser.add_argument("--lifecycle", choices=["draft", "converging", "ready"], help="PR lifecycle state")
    set_parser.add_argument("--waits", help="what the PR waits on")
    _add_flag_pair(set_parser, "needs-ask-answer", "needs_ask_answer")
    _add_flag_pair(set_parser, "needs-human-pr-review", "needs_human_pr_review")
    _add_flag_pair(set_parser, "fixes-main", "fixes_main")
    _add_flag_pair(set_parser, "fixes-flaky", "fixes_flaky")
    external = set_parser.add_mutually_exclusive_group()
    external.add_argument("--blocked-external", help="block the PR on a decision outside development, with a reason")
    external.add_argument("--no-blocked-external", action="store_true", help="clear the external block")
    set_parser.add_argument("--task", help="relink the PR to this task, as <quest>/<tid>")
    set_parser.add_argument("--card", help="relink the PR to this tracker card key")
    set_parser.set_defaults(handler=_handle_pr_set)

    untrack = actions.add_parser("untrack", help="stop tracking a PR")
    untrack.add_argument("ref")
    untrack.set_defaults(handler=_handle_pr_untrack)

    ack = actions.add_parser("ack", help="mark the review comments of a PR as read")
    ack.add_argument("ref")
    ack.set_defaults(handler=_handle_pr_ack)

    ready_check = actions.add_parser("ready-check", help="refresh a PR and list everything between it and a merge")
    ready_check.add_argument("ref")
    ready_check.set_defaults(handler=_handle_pr_ready_check)

    wait = actions.add_parser("wait", help="block until the PR gets a comment, finishes checks or closes")
    wait.add_argument("ref")
    wait.add_argument("--timeout", default="2h", help="give up after this long, e.g. 30m, 2h (default 2h)")
    wait.set_defaults(handler=_handle_pr_wait)
