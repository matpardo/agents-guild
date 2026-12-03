from guild import dungeon_tree, sanitize

GLYPHS = {"done": "✓", "doing": "▶", "blocked": "✗", "waiting": "…", "todo": "○", "unknown": "?"}

_RESET = "\x1b[0m"
_STATE_COLORS = {"done": "32", "doing": "36", "blocked": "31", "waiting": "33", "unknown": "2"}
_PROGRESS_STATES = ("doing", "blocked", "waiting", "todo", "unknown")


def progress_line(counts):
    if counts["total"] == 0:
        return "progress: none linked"
    parts = ["{}/{} done".format(counts["done"], counts["total"])]
    parts.extend("{} {}".format(counts[state], state) for state in _PROGRESS_STATES if counts[state])
    if counts["no_owner"]:
        parts.append("{} no owner".format(counts["no_owner"]))
    return "progress: " + ", ".join(parts)


def header_lines(tree):
    return [
        "dungeon {} ({}, {}): {}".format(tree["slug"], tree["project"], tree["state"], tree["title"]),
        "goal: " + tree["goal"],
        "done when: " + tree["done_when"],
        progress_line(tree["counts"]),
    ]


def visible(node, open_only):
    return not (open_only and node["state"] == "done")


def _text(value):
    return sanitize.strip_control_sequences(value)


def _paint(text, state, color):
    code = _STATE_COLORS.get(state)
    if not color or code is None:
        return text
    return "\x1b[{}m{}{}".format(code, text, _RESET)


def _owner_suffix(node):
    if node["owner"] is not None:
        return " [{}]".format(_text(node["owner"]))
    if dungeon_tree.has_no_owner(node):
        return " [no owner]"
    return ""


def _label(node, color):
    ref = _text(node["ref"])
    title = _text(node["title"] or "")
    label = "{} {}".format(node["kind"], ref)
    if title and title != ref:
        label += ": " + title
    label += _owner_suffix(node)
    if node["progress"] is not None:
        label += " {}/{}".format(node["progress"]["done"], node["progress"]["total"])
    if node["asks"]:
        label += " ask " + " ".join("#{}".format(ask_id) for ask_id in node["asks"])
    detail = _text(node["next_step"] or node["note"] or "")
    if detail and detail != title:
        label += " — " + detail
    return "{} {}".format(_paint(GLYPHS[node["state"]], node["state"], color), label)


def _walk(nodes, prefix, color, open_only):
    shown = [node for node in nodes if visible(node, open_only)]
    lines = []
    for index, node in enumerate(shown):
        last = index == len(shown) - 1
        lines.append(prefix + ("└── " if last else "├── ") + _label(node, color))
        lines.extend(_walk(node["children"], prefix + ("    " if last else "│   "), color, open_only))
    return lines


def render(tree, color, open_only):
    return header_lines(tree) + _walk(tree["nodes"], "", color, open_only)
