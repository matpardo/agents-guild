from guild import statusline_state
from guild.commands import cli_common


def _handle_doctor(ctx, args):
    from guild.commands import doctor as doctor_commands

    message, exit_code = doctor_commands.run(ctx, args.scan_prs)
    cli_common.print_text(message)
    return exit_code


def _handle_wire_settings(ctx, args):
    from guild.commands import wire_settings as wire_settings_commands

    cli_common.print_text(wire_settings_commands.run())
    return 0


def _handle_unwire_settings(ctx, args):
    from guild.commands import unwire_settings as unwire_settings_commands

    cli_common.print_text(unwire_settings_commands.run())
    return 0


def _handle_whoami(ctx, args):
    from guild.commands import whoami as whoami_commands

    cli_common.print_text(whoami_commands.run(ctx))
    return 0


def _handle_init_project(ctx, args):
    from guild.commands import init_project as init_project_commands

    cli_common.print_text(init_project_commands.run(ctx, args.name, args.config))
    return 0


def _handle_statusline(ctx, args):
    from guild.commands import statusline as statusline_commands

    if args.ctx is not None:
        statusline_state.record_ctx(ctx.state_dir, args.session, args.ctx)
        statusline_state.record_baseline_once(ctx.state_dir, args.session, args.ctx)
    cli_common.print_text(statusline_commands.render(ctx, args.session))
    return 0


def _handle_seed(ctx, args):
    from guild.commands import seed as seed_commands

    cli_common.print_text(seed_commands.run(ctx, args.file))
    return 0


def _handle_rebuild(ctx, args):
    from guild.commands import rebuild as rebuild_commands

    cli_common.print_text(rebuild_commands.run(ctx))
    return 0


def _handle_export(ctx, args):
    from guild.commands import export as export_commands

    cli_common.print_lines(export_commands.run(ctx, args.visibility))
    return 0


def _handle_migrate_export(ctx, args):
    from guild.commands import migrate as migrate_commands

    text, exit_code = migrate_commands.export(ctx, args.folder, args.allow_live)
    cli_common.print_text(text)
    return exit_code


def _handle_web(ctx, args):
    from guild.commands import web as web_commands

    return web_commands.run(args.action, args.port)


def add_whoami_parser(subparsers):
    whoami = subparsers.add_parser("whoami", help="show the session, party and project you are bound to")
    whoami.set_defaults(handler=_handle_whoami)


def add_doctor_parser(subparsers):
    doctor = subparsers.add_parser(
        "doctor", help="read-only checks of hooks, permission rules, GUILD.md and project configs"
    )
    doctor.add_argument("--scan-prs", action="store_true", help="scan open PRs for guild traces through gh")
    doctor.set_defaults(handler=_handle_doctor)


def add_wire_settings_parser(subparsers):
    wire_settings = subparsers.add_parser(
        "wire-settings", help="merge guild hooks and permission rules into ~/.claude/settings.json"
    )
    wire_settings.set_defaults(handler=_handle_wire_settings)


def add_unwire_settings_parser(subparsers):
    unwire_settings = subparsers.add_parser(
        "unwire-settings", help="remove guild hooks and permission rules from ~/.claude/settings.json"
    )
    unwire_settings.set_defaults(handler=_handle_unwire_settings)


def add_init_project_parser(subparsers):
    init_project = subparsers.add_parser("init-project", help="create a project config from a JSON file")
    init_project.add_argument("name")
    init_project.add_argument("--config", required=True, help="path of the project config JSON")
    init_project.set_defaults(handler=_handle_init_project)


def add_statusline_parser(subparsers):
    statusline = subparsers.add_parser("statusline", help="internal: statusline text for Claude Code")
    statusline.add_argument("--session", required=True, help="session id")
    statusline.add_argument("--ctx", type=int, help="context used, percent")
    statusline.set_defaults(handler=_handle_statusline)


def add_seed_parser(subparsers):
    seed = subparsers.add_parser("seed", help="internal: load state from a JSON file")
    seed.add_argument("file")
    seed.set_defaults(handler=_handle_seed)


def add_rebuild_parser(subparsers):
    rebuild = subparsers.add_parser("rebuild", help="internal: rebuild projections from the event log")
    rebuild.set_defaults(handler=_handle_rebuild)


def add_export_parser(subparsers):
    export = subparsers.add_parser("export", help="export guild-visible data")
    export.add_argument("--visibility", required=True, choices=["guild"], help="visibility to export")
    export.set_defaults(handler=_handle_export)


def add_migrate_parser(subparsers):
    migrate = subparsers.add_parser("migrate", help="move the active work to another computer")
    actions = migrate.add_subparsers(dest="migrate_action", required=True, metavar="<subcommand>")
    export = actions.add_parser("export", help="write a migration package in a folder; reads guild, changes nothing")
    export.add_argument("folder", help="folder of the package; only an earlier package is replaced")
    export.add_argument("--allow-live", action="store_true", help="export while other sessions are live")
    export.set_defaults(handler=_handle_migrate_export)


def add_web_parser(subparsers):
    web = subparsers.add_parser("web", help="serve the local board in a browser")
    web.add_argument(
        "action",
        nargs="?",
        choices=("start", "stop", "restart", "url"),
        help="start in the background, stop it, restart it, or print its URL (none: serve in the foreground)",
    )
    web.add_argument("--port", type=int, default=8765, help="port to listen on")
    web.set_defaults(handler=_handle_web)
