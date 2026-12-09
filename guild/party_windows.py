from guild import session_info


def for_party(conn, sessions_dir, party_row, panes):
    if not panes:
        return []
    live_pids = session_info.live_session_pids(sessions_dir)
    rows = conn.execute(
        "SELECT generation, session_id FROM leaders WHERE party = ? ORDER BY generation ASC", (party_row["name"],)
    ).fetchall()
    found = {}
    for row in rows:
        pid = live_pids.get(row["session_id"])
        if pid is None:
            continue
        pane = session_info.tmux_pane_of(pid)
        target = panes.get(pane)
        if target is not None:
            found[target[0]] = {
                "target": target[0],
                "name": target[1],
                "generation": row["generation"],
                "current": row["generation"] == party_row["generation"],
            }
    return sorted(found.values(), key=lambda window: window["target"])
