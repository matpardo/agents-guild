from guild import party_windows, tmux_windows
from guild.errors import GuildError


def _live_windows(ctx, party, tmux):
    row = ctx.conn.execute("SELECT * FROM parties WHERE name = ?", (party,)).fetchone()
    if row is None:
        raise GuildError("unknown party '{}'".format(party), 1)
    return party_windows.for_party(ctx.conn, ctx.sessions_dir, row, tmux_windows.pane_targets(tmux))


def _chosen_target(ctx, party, window, tmux):
    windows = _live_windows(ctx, party, tmux)
    if window is not None:
        if window not in [live["target"] for live in windows]:
            raise GuildError("party {} is not in window {}; refresh".format(party, window), 1)
        return window
    if not windows:
        raise GuildError("party {} has no live tmux window".format(party), 1)
    current = [live for live in windows if live["current"]]
    return (current or windows)[-1]["target"]


def _switch(tmux, client, target):
    if not tmux_windows.switch_client(tmux, client, target):
        raise GuildError("tmux could not switch to {}".format(target), 1)
    return "switched to {}".format(target)


def goto_from_board(ctx, party, window, tmux):
    target = _chosen_target(ctx, party, window, tmux)
    client = tmux_windows.latest_client(tmux)
    if client is None:
        raise GuildError("no tmux client attached: run tmux attach -t guild", 1)
    return _switch(tmux, client, target)


def goto_from_terminal(ctx, party, window, tmux, inside_tmux):
    if ctx.session_id is not None:
        raise GuildError("party goto runs from the human terminal, not inside a Claude Code session", 1)
    target = _chosen_target(ctx, party, window, tmux)
    if not inside_tmux:
        return "tmux attach -t {}".format(target)
    return _switch(tmux, None, target)
