import textwrap

from guild import sanitize

_STYLES = {
    "bold": "1",
    "dim": "2",
    "red": "31",
    "green": "32",
    "yellow": "33",
    "cyan": "36",
    "magenta": "35",
}


FLAG_STYLES = (
    ("fixes_main", "fixes-main", "red"),
    ("fixes_flaky", "fixes-flaky", "cyan"),
    ("needs_ask_answer", "needs-ask-answer", "red"),
    ("needs_human_pr_review", "needs-human-pr-review", "yellow"),
    ("blocked_external", "blocked-external", "yellow"),
)


STATUS_STYLES = {
    "waiting-permission": "red",
    "waiting-ask": "yellow",
    "waiting-human": "yellow",
    "waiting-input": "red",
    "waiting-limit": "magenta",
    "waiting-sub-agents": "dim",
    "waiting-background": "dim",
    "stopped-with-work": "cyan",
    "working": "green",
    "done": "dim",
    "unknown": "dim",
    "idle": "dim",
    "queued": "cyan",
    "parked": "magenta",
    "blocked": "red",
    "closed": "dim",
}


LIFECYCLE_STYLES = {
    "converging": "yellow",
    "ready": "green",
    "draft": "dim",
    "merged": "magenta",
    "closed": "dim",
}


class Painter:
    def __init__(self, color, width):
        self.color = color
        self.width = width

    def paint(self, text, style):
        text = sanitize.strip_control_sequences(text)
        if not self.color:
            return text
        return "\033[{}m{}\033[0m".format(_STYLES[style], text)

    def wrap(self, text, indent):
        text = sanitize.strip_control_sequences(text)
        return textwrap.wrap(
            text,
            width=max(self.width, 40),
            initial_indent=indent,
            subsequent_indent=indent,
            break_on_hyphens=False,
        )
