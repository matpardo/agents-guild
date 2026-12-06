import re
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parent.parent / "guild" / "web"
_IMPORT_RE = re.compile(r"""^\s*import\s+(?:[^'";]*?\s+from\s+)?["'](\.{1,2}/[^"']+)["']""", re.MULTILINE)


def module_graph(entry_path):
    ordered = []
    _visit(entry_path.resolve(), set(), ordered)
    return ordered


def _visit(path, seen, ordered):
    if path in seen:
        return
    seen.add(path)
    for specifier in _IMPORT_RE.findall(path.read_text()):
        _visit((path.parent / specifier).resolve(), seen, ordered)
    ordered.append(path)


def page_js(name):
    return "".join(path.read_text() for path in module_graph(WEB_DIR / name))


def import_cycle(entry_path):
    return _find_cycle(entry_path.resolve(), [])


def _find_cycle(path, trail):
    if path in trail:
        return trail[trail.index(path) :] + [path]
    for specifier in _IMPORT_RE.findall(path.read_text()):
        cycle = _find_cycle((path.parent / specifier).resolve(), trail + [path])
        if cycle:
            return cycle
    return None
