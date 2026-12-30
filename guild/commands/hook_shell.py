import re
import shlex
import subprocess
from pathlib import Path

from guild import localbase

_GIT_VALUE_GLOBAL_OPTIONS = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env")


ASSIGNMENT_TOKEN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")


def tokenize_command(command):
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    return list(lexer)


def push_segments(command):
    return [tokens for tokens in hook_segments(command) if tokens]


def _strip_ref_prefix(ref):
    prefix = "refs/heads/"
    if ref.startswith(prefix):
        return ref[len(prefix) :]
    return ref


def current_branch(cwd):
    try:
        result = subprocess.run(["git", "branch", "--show-current"], cwd=str(cwd), capture_output=True, text=True)
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


def git_global_options(tokens, default_cwd):
    target_dir = default_cwd
    index = 0
    while index < len(tokens) and tokens[index].startswith("-"):
        token = tokens[index]
        takes_value = token in _GIT_VALUE_GLOBAL_OPTIONS
        if token == "-C" and index + 1 < len(tokens):
            target_dir = tokens[index + 1]
        index += 2 if takes_value else 1
    return target_dir, tokens[index:]


def is_delete_push(push_args):
    if "--delete" in push_args or "-d" in push_args:
        return True
    refspecs = [tok for tok in push_args if not tok.startswith("-")][1:]
    return any(refspec.startswith(":") for refspec in refspecs)


def resolve_push_branch(push_args, target_dir):
    non_flag = [tok for tok in push_args if not tok.startswith("-")]
    if len(non_flag) >= 2:
        refspec = non_flag[1]
        source = refspec.split(":", 1)[0]
        return current_branch(target_dir) if source == "HEAD" else _strip_ref_prefix(source)
    return current_branch(target_dir)


def cd_destination(tokens, cwd):
    if not tokens or tokens[0] != "cd":
        return False, cwd
    if len(tokens) != 2 or tokens[1] == "-" or cwd is None:
        return True, None
    destination = Path(cwd) / Path(tokens[1]).expanduser()
    return True, destination if destination.is_dir() else None


_SEGMENT_BREAKS = frozenset(("&&", "||", ";", ";;", "|", "|&", "&", "(", ")", "{", "}", "!", "$("))


COMMAND_WRAPPERS = ("nohup", "time", "exec", "xargs", "env", "command", "sudo", "timeout", "nice", "stdbuf")


_WRAPPER_VALUE_FLAGS = ("-s", "-k", "--signal", "--kill-after")


_WRAPPER_NUMBER_RE = re.compile(r"\d+(\.\d+)?[smhd]?")


SHELLS = ("bash", "sh", "zsh", "dash")


def _skip_wrappers(tokens):
    while tokens:
        if ASSIGNMENT_TOKEN_RE.match(tokens[0]):
            tokens = tokens[1:]
            continue
        if Path(tokens[0]).name not in COMMAND_WRAPPERS:
            return tokens
        tokens = tokens[1:]
        while tokens and (tokens[0].startswith("-") or _WRAPPER_NUMBER_RE.fullmatch(tokens[0])):
            tokens = tokens[2:] if tokens[0] in _WRAPPER_VALUE_FLAGS else tokens[1:]
    return tokens


def _is_shell_c_cluster(token):
    return token.startswith("-") and not token.startswith("--") and "c" in token[1:]


def command_segments(command):
    segments = []
    current = []
    for token in tokenize_command(command) + [";"]:
        if token in _SEGMENT_BREAKS or set(token) <= set("&|;()"):
            segments.append(current)
            current = []
            continue
        current.append(token.lstrip("`"))
    return segments


def shell_script(tokens):
    if len(tokens) < 3 or Path(tokens[0]).name not in SHELLS:
        return None
    cluster = next((index for index, token in enumerate(tokens[1:], 1) if _is_shell_c_cluster(token)), None)
    if cluster is None or cluster + 1 >= len(tokens):
        return None
    return tokens[cluster + 1]


def hook_segments(command):
    expanded = []
    for raw in command_segments(command):
        tokens = _skip_wrappers(raw)
        script = shell_script(tokens)
        if script is not None:
            expanded.extend(hook_segments(script))
            continue
        expanded.append(tokens)
    return expanded


_GH_PR_WRITE_VERBS = ("checkout", "comment", "review", "edit", "ready", "close", "merge")


_GH_PR_VALUE_FLAGS = ("-R", "--repo", "-b", "--body", "-F", "--body-file", "-t", "--title", "-B", "--base")


_GH_REPO_FLAGS = ("-R", "--repo")


_PR_NUMBER_RE = re.compile(r"^\d+$")


_PR_URL_RE = re.compile(r"github\.com/([^/]+/[^/]+)/pull/(\d+)")


def gh_pr_arguments(args):
    repo = None
    positional = None
    index = 0
    while index < len(args):
        token = args[index]
        if token in _GH_PR_VALUE_FLAGS:
            if token in _GH_REPO_FLAGS and index + 1 < len(args):
                repo = args[index + 1]
            index += 2
            continue
        if token.startswith("--repo="):
            repo = token[len("--repo=") :]
        if not token.startswith("-") and positional is None:
            positional = token
        index += 1
    return repo, positional


def gh_pr_command(tokens):
    if len(tokens) < 3 or Path(tokens[0]).name != "gh":
        return None
    global_repo = None
    index = 1
    while index + 1 < len(tokens):
        if tokens[index] in _GH_REPO_FLAGS:
            global_repo = tokens[index + 1]
            index += 2
        elif tokens[index].startswith("--repo="):
            global_repo = tokens[index][len("--repo=") :]
            index += 1
        else:
            break
    if index + 1 >= len(tokens) or tokens[index] != "pr":
        return None
    return global_repo, tokens[index + 1], tokens[index + 2 :]


def gh_pr_target(tokens, default_cwd):
    command = gh_pr_command(tokens)
    if command is None:
        return None
    global_repo, verb, args = command
    if verb not in _GH_PR_WRITE_VERBS:
        return None
    repo, positional = gh_pr_arguments(args)
    repo = repo or global_repo or localbase.origin_repo_slug(default_cwd)
    if positional is None:
        return {"repo": repo, "number": None, "branch": current_branch(default_cwd)}
    if _PR_NUMBER_RE.match(positional):
        return {"repo": repo, "number": int(positional), "branch": None}
    url_match = _PR_URL_RE.search(positional)
    if url_match:
        return {"repo": url_match.group(1), "number": int(url_match.group(2)), "branch": None}
    return {"repo": repo, "number": None, "branch": positional}
