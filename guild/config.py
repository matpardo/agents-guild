import fnmatch
import json
import os
from pathlib import Path

from guild import names, solo_players, timeutil
from guild.errors import GuildError

_REQUIRED_KEYS = ("name", "paths", "github")
TRACKER_KINDS = ("jira-acli",)
_TRACKER_BROWSE_URL_PREFIX = "https://"
_LIFECYCLE_EVENTS = ("on_pr_merged", "on_pr_closed")
_LIFECYCLE_REQUIRED_KEYS = {"command", "timeout_minutes"}
_LIFECYCLE_ENTRY_KEYS = _LIFECYCLE_REQUIRED_KEYS | {"ok_exit_codes"}
_LIFECYCLE_MAX_EXIT_CODE = 255
_LIFECYCLE_MAX_TIMEOUT_MINUTES = 1440
_HANDOFF_RETENTION_MAX_DAYS = 3650
_RESOURCE_RETENTION_MAX_DAYS = 3650
DEFAULT_RESOURCE_RETENTION_DAYS = 90
_TRACE_VALIDATOR_MAX_TIMEOUT_SECONDS = 300


def _validate_tracker_config(tracker_config):
    if not isinstance(tracker_config, dict):
        raise GuildError("project config 'tracker' must be an object", 1)
    if tracker_config.get("kind") not in TRACKER_KINDS:
        raise GuildError(
            "project config 'tracker.kind' is required and must be one of {}".format(", ".join(TRACKER_KINDS)),
            1,
        )
    browse_url = tracker_config.get("browse_url")
    if browse_url is None:
        return
    if not isinstance(browse_url, str) or not browse_url.startswith(_TRACKER_BROWSE_URL_PREFIX):
        raise GuildError(
            "project config 'tracker.browse_url' must start with '{}'".format(_TRACKER_BROWSE_URL_PREFIX),
            1,
        )


def _validate_notify_config(notify_config):
    if not isinstance(notify_config, dict):
        raise GuildError("project config 'notify' must be an object", 1)
    if set(notify_config) != {"command"}:
        raise GuildError("project config 'notify' must have exactly the key 'command'", 1)
    command = notify_config["command"]
    if not isinstance(command, list) or not command:
        raise GuildError("project config 'notify.command' must be a non-empty list of strings", 1)
    if not all(isinstance(item, str) and item for item in command):
        raise GuildError("project config 'notify.command' must be a non-empty list of strings", 1)


def _validate_shared_areas_config(data):
    shared_areas = data.get("shared_areas")
    if shared_areas is None:
        return
    if not isinstance(shared_areas, list) or not all(isinstance(item, str) for item in shared_areas):
        raise GuildError("project config 'shared_areas' must be a list of strings", 1)
    ttl = data.get("shared_area_claim_ttl")
    if ttl is None:
        raise GuildError("project config 'shared_area_claim_ttl' is required when 'shared_areas' is set", 1)
    timeutil.parse_duration(ttl)


def _validate_migration_paths_config(data):
    migration_paths = data.get("migration_paths")
    if migration_paths is None:
        return
    if not isinstance(migration_paths, list) or not all(isinstance(item, str) for item in migration_paths):
        raise GuildError("project config 'migration_paths' must be a list of strings", 1)


def _validate_state_path(value):
    label = "project config 'state_paths' entry '{}'".format(value)
    if not value.startswith(("/", "~/")):
        raise GuildError("{} must be an absolute path or start with '~/'".format(label), 1)
    if any(mark in value for mark in "*?[\x00"):
        raise GuildError("{} must be a plain path: globs and NUL bytes are not allowed".format(label), 1)
    expanded = Path(os.path.normpath(os.path.expanduser(value)))
    if expanded == expanded.parent or expanded == Path.home():
        raise GuildError("{} must not be '/' or the home folder".format(label), 1)


def _validate_state_paths_config(data):
    state_paths = data.get("state_paths")
    if state_paths is None:
        return
    if not isinstance(state_paths, list) or not all(isinstance(item, str) and item for item in state_paths):
        raise GuildError("project config 'state_paths' must be a list of non-empty strings", 1)
    for value in state_paths:
        _validate_state_path(value)
    if len({os.path.normpath(os.path.expanduser(value)) for value in state_paths}) != len(state_paths):
        raise GuildError("project config 'state_paths' entries must be unique", 1)


def _validate_fast_forward_base_config(data):
    fast_forward_base = data.get("fast_forward_base")
    if fast_forward_base is None:
        return
    if not isinstance(fast_forward_base, bool):
        raise GuildError("project config 'fast_forward_base' must be a boolean", 1)


def _validate_allow_ready_on_red_main_config(data):
    allow = data.get("allow_ready_on_red_main")
    if allow is None:
        return
    if not isinstance(allow, bool):
        raise GuildError("project config 'allow_ready_on_red_main' must be a boolean", 1)


def _validate_max_open_prs_config(data, key):
    cap = data.get(key)
    if cap is None:
        return
    if isinstance(cap, bool) or not isinstance(cap, int) or cap <= 0:
        raise GuildError("project config '{}' must be a positive integer".format(key), 1)


def _validate_next_config(data):
    next_config = data.get("next")
    if next_config is None:
        return
    if not isinstance(next_config, dict):
        raise GuildError("project config 'next' must be an object", 1)
    if "stale_hours" not in next_config:
        return
    stale_hours = next_config["stale_hours"]
    if isinstance(stale_hours, bool) or not isinstance(stale_hours, int) or stale_hours <= 0:
        raise GuildError("project config 'next.stale_hours' must be a positive integer", 1)


def _validate_trace_validator(validator):
    if not isinstance(validator, dict):
        raise GuildError("project config 'human_ready.trace_validator' must be an object", 1)
    for key in validator:
        if key not in ("command", "timeout_seconds"):
            raise GuildError("project config 'human_ready.trace_validator' has unknown key '{}'".format(key), 1)
    command = validator.get("command")
    if not isinstance(command, list) or not command or not all(isinstance(part, str) and part for part in command):
        raise GuildError(
            "project config 'human_ready.trace_validator.command' must be a non-empty list of non-empty strings",
            1,
        )
    if any("\x00" in part for part in command):
        raise GuildError("project config 'human_ready.trace_validator.command' must not contain NUL bytes", 1)
    timeout = validator.get("timeout_seconds")
    if type(timeout) is not int or not 1 <= timeout <= _TRACE_VALIDATOR_MAX_TIMEOUT_SECONDS:
        raise GuildError(
            "project config 'human_ready.trace_validator.timeout_seconds' must be an integer from 1 to {}".format(
                _TRACE_VALIDATOR_MAX_TIMEOUT_SECONDS
            ),
            1,
        )


def _validate_notice_comments(rules):
    key = "project config 'human_ready.notice_comments'"
    if not isinstance(rules, list):
        raise GuildError("{} must be a list".format(key), 1)
    for rule in rules:
        if not isinstance(rule, dict) or set(rule) != {"author", "text"}:
            raise GuildError("{} entries must be objects with exactly 'author' and 'text'".format(key), 1)
        if not all(isinstance(value, str) and value for value in rule.values()):
            raise GuildError("{} 'author' and 'text' must be non-empty strings".format(key), 1)


def _validate_human_ready_config(data):
    human_ready = data.get("human_ready")
    if human_ready is None:
        return
    if not isinstance(human_ready, dict):
        raise GuildError("project config 'human_ready' must be an object", 1)
    for key in human_ready:
        if key not in ("ci_label", "trace_validator", "notice_comments"):
            raise GuildError("project config 'human_ready' has unknown key '{}'".format(key), 1)
    ci_label = human_ready.get("ci_label")
    if "ci_label" in human_ready and (not isinstance(ci_label, str) or not ci_label):
        raise GuildError("project config 'human_ready.ci_label' must be a non-empty string", 1)
    if "trace_validator" in human_ready:
        _validate_trace_validator(human_ready["trace_validator"])
    if "notice_comments" in human_ready:
        _validate_notice_comments(human_ready["notice_comments"])


def _validate_handoff_retention_config(data):
    days = data.get("handoff_retention_days")
    if days is None:
        return
    if isinstance(days, bool) or not isinstance(days, int) or days <= 0:
        raise GuildError("project config 'handoff_retention_days' must be a positive integer", 1)
    if days > _HANDOFF_RETENTION_MAX_DAYS:
        raise GuildError(
            "project config 'handoff_retention_days' must be at most {}".format(_HANDOFF_RETENTION_MAX_DAYS), 1
        )


def _validate_lifecycle_command(event, command):
    label = "project config 'lifecycle.{}.command' must be a non-empty list of strings".format(event)
    if not isinstance(command, list) or not command:
        raise GuildError(label, 1)
    if not all(isinstance(item, str) and item for item in command):
        raise GuildError(label, 1)


def _validate_lifecycle_timeout(event, timeout):
    if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout <= 0:
        raise GuildError("project config 'lifecycle.{}.timeout_minutes' must be a positive integer".format(event), 1)
    if timeout > _LIFECYCLE_MAX_TIMEOUT_MINUTES:
        raise GuildError(
            "project config 'lifecycle.{}.timeout_minutes' must be at most {}".format(
                event, _LIFECYCLE_MAX_TIMEOUT_MINUTES
            ),
            1,
        )


def _validate_lifecycle_ok_exit_codes(event, codes):
    label = "project config 'lifecycle.{}.ok_exit_codes' must be a non-empty list of unique integers from 1 to {}"
    message = label.format(event, _LIFECYCLE_MAX_EXIT_CODE)
    if not isinstance(codes, list) or not codes:
        raise GuildError(message, 1)
    for code in codes:
        if isinstance(code, bool) or not isinstance(code, int) or not 1 <= code <= _LIFECYCLE_MAX_EXIT_CODE:
            raise GuildError(message, 1)
    if len(set(codes)) != len(codes):
        raise GuildError(message, 1)


def _validate_lifecycle_entry(event, entry):
    if not isinstance(entry, dict):
        raise GuildError(
            "project config 'lifecycle.{}' must be an object with 'command' and 'timeout_minutes'".format(event),
            1,
        )
    if not _LIFECYCLE_REQUIRED_KEYS <= set(entry) <= _LIFECYCLE_ENTRY_KEYS:
        raise GuildError(
            "project config 'lifecycle.{}' must have exactly the keys 'command' and 'timeout_minutes'"
            " plus optionally 'ok_exit_codes'".format(event),
            1,
        )
    _validate_lifecycle_command(event, entry["command"])
    _validate_lifecycle_timeout(event, entry["timeout_minutes"])
    if "ok_exit_codes" in entry:
        _validate_lifecycle_ok_exit_codes(event, entry["ok_exit_codes"])


def _validate_lifecycle_config(data):
    lifecycle = data.get("lifecycle")
    if lifecycle is None:
        return
    if not isinstance(lifecycle, dict):
        raise GuildError("project config 'lifecycle' must be an object", 1)
    for event in lifecycle:
        if event not in _LIFECYCLE_EVENTS:
            raise GuildError(
                "project config 'lifecycle' has unknown event '{}': allowed are {}".format(
                    event, ", ".join(_LIFECYCLE_EVENTS)
                ),
                1,
            )
    for event, entry in lifecycle.items():
        _validate_lifecycle_entry(event, entry)


def _validate_health_command(command):
    if not isinstance(command, str) or not command.strip() or command.startswith("-"):
        raise GuildError("'command' must be a non-empty string that does not start with '-'", 1)


def _validate_health_job(job):
    if not isinstance(job, dict) or set(job) != {"name", "command", "every"}:
        raise GuildError("entries must be objects with exactly 'name', 'command' and 'every'", 1)
    if not isinstance(job["name"], str) or not job["name"]:
        raise GuildError("'name' must be a non-empty string", 1)
    names.validate_name(job["name"], "health job name")
    _validate_health_command(job["command"])
    if not isinstance(job["every"], str):
        raise GuildError("'every' must be a duration like 12h or 3d", 1)
    timeutil.parse_duration(job["every"])


def _validate_health_jobs_config(data):
    jobs = data.get("health_jobs")
    if jobs is None:
        return
    if not isinstance(jobs, list):
        raise GuildError("project config 'health_jobs' must be a list", 1)
    for job in jobs:
        try:
            _validate_health_job(job)
        except GuildError as error:
            raise GuildError("project config 'health_jobs': {}".format(error.message), 1) from error
    job_names = [job["name"] for job in jobs]
    if len(set(job_names)) != len(job_names):
        raise GuildError("project config 'health_jobs' names must be unique", 1)


_SOLO_PLAYER_KEYS = {"repo", "job", "name", "class", "command", "trigger", "retry_after"}
_SOLO_PLAYER_CUSTOM_KEYS = ("command", "trigger", "class")
_SOLO_TRIGGER_KINDS = ("main-red", "dependabot")


def _validate_solo_trigger(trigger):
    if trigger in _SOLO_TRIGGER_KINDS:
        return
    if not isinstance(trigger, str) or not trigger.startswith("every "):
        raise GuildError("'trigger' must be main-red, dependabot or 'every <duration>'", 1)
    if timeutil.parse_duration(trigger[len("every ") :]) < timeutil.parse_duration(solo_players.COOLDOWN):
        raise GuildError("'trigger' interval must be at least {}".format(solo_players.COOLDOWN), 1)


def _validate_solo_custom_player(player):
    missing = [key for key in _SOLO_PLAYER_CUSTOM_KEYS if key not in player]
    if missing:
        raise GuildError("custom job '{}' requires {}".format(player["job"], ", ".join(missing)), 1)
    names.validate_name(player["job"], "solo player job")
    _validate_health_command(player["command"])
    _validate_solo_trigger(player["trigger"])


def _validate_solo_retry_after(player):
    if "retry_after" not in player:
        return
    if not isinstance(player["retry_after"], str):
        raise GuildError("'retry_after' must be a duration like 4h or 1d", 1)
    if timeutil.parse_duration(player["retry_after"]) < timeutil.parse_duration(solo_players.COOLDOWN):
        raise GuildError("'retry_after' must be at least {}".format(solo_players.COOLDOWN), 1)
    if solo_players.player_retry_after(player) is None:
        raise GuildError("'retry_after' does not apply to an 'every' trigger", 1)


def _validate_solo_player(player, repos):
    if not isinstance(player, dict) or not {"repo", "job"} <= set(player) <= _SOLO_PLAYER_KEYS:
        raise GuildError(
            "entries must be objects with 'repo', 'job' and optionally"
            " 'name', 'class', 'command', 'trigger', 'retry_after'",
            1,
        )
    if not isinstance(player["job"], str):
        raise GuildError("'job' must be a string", 1)
    if player["job"] in solo_players.BUILTIN:
        if "command" in player or "trigger" in player:
            raise GuildError("built-in job '{}' does not take 'command' or 'trigger'".format(player["job"]), 1)
    else:
        _validate_solo_custom_player(player)
    _validate_solo_retry_after(player)
    if player["repo"] not in repos:
        raise GuildError("'repo' must be one of the project's github.repos", 1)
    for key in ("name", "class"):
        if key in player and (not isinstance(player[key], str) or not player[key].strip()):
            raise GuildError("'{}' must be a non-empty string".format(key), 1)


def _validate_solo_players_config(data):
    players = data.get("solo_players")
    if players is None:
        return
    if not isinstance(players, list):
        raise GuildError("project config 'solo_players' must be a list", 1)
    for player in players:
        try:
            _validate_solo_player(player, data["github"]["repos"])
        except GuildError as error:
            raise GuildError("project config 'solo_players': {}".format(error.message), 1) from error
    identities = [(player["repo"], player["job"]) for player in players]
    if len(set(identities)) != len(identities):
        raise GuildError("project config 'solo_players' (repo, job) pairs must be unique", 1)


def validate_project_config(data):
    for key in _REQUIRED_KEYS:
        if key not in data:
            raise GuildError("project config missing required key '{}'".format(key), 1)
    if not isinstance(data["name"], str) or not data["name"]:
        raise GuildError("project config 'name' must be a non-empty string", 1)
    names.validate_name(data["name"], "project name")
    if not isinstance(data["paths"], list) or not data["paths"]:
        raise GuildError("project config 'paths' must be a non-empty list", 1)
    if not isinstance(data["github"], dict) or not isinstance(data["github"].get("repos"), list):
        raise GuildError("project config 'github.repos' must be a list", 1)
    tracker_config = data.get("tracker")
    if tracker_config is not None:
        _validate_tracker_config(tracker_config)
    notify_config = data.get("notify")
    if notify_config is not None:
        _validate_notify_config(notify_config)
    _validate_shared_areas_config(data)
    _validate_migration_paths_config(data)
    _validate_state_paths_config(data)
    _validate_fast_forward_base_config(data)
    _validate_allow_ready_on_red_main_config(data)
    _validate_lifecycle_config(data)
    _validate_next_config(data)
    _validate_human_ready_config(data)
    _validate_handoff_retention_config(data)
    _validate_health_jobs_config(data)
    _validate_solo_players_config(data)
    _validate_max_open_prs_config(data, "max_open_prs")
    _validate_max_open_prs_config(data, "max_open_prs_per_party")
    _validate_max_open_prs_config(data, "max_open_prs_per_file")
    _validate_max_open_prs_config(data, "finding_guard_threshold")


def _validate_resource_retention_config(data):
    days = data.get("resource_retention_days")
    if days is None:
        return
    if isinstance(days, bool) or not isinstance(days, int) or days <= 0:
        raise GuildError("global config 'resource_retention_days' must be a positive integer", 1)
    if days > _RESOURCE_RETENTION_MAX_DAYS:
        raise GuildError(
            "global config 'resource_retention_days' must be at most {}".format(_RESOURCE_RETENTION_MAX_DAYS), 1
        )


def _validate_outputs_dir(value):
    if not isinstance(value, str) or not value.strip():
        raise GuildError("global config 'outputs_dir' must be a non-empty string", 1)
    if not os.path.isabs(os.path.expanduser(value)):
        raise GuildError("global config 'outputs_dir' must be an absolute path or start with ~", 1)


def _validate_global_name(name):
    if not isinstance(name, str):
        raise GuildError("global config 'name' must be a string", 1)
    names.validate_name(name, "global config 'name'")


def load_global(config_file):
    if not config_file.is_file():
        return {}
    try:
        data = json.loads(config_file.read_text())
    except (OSError, json.JSONDecodeError) as error:
        raise GuildError("invalid global config '{}': {}".format(config_file, error), 1) from error
    if not isinstance(data, dict):
        raise GuildError("invalid global config '{}': must be a JSON object".format(config_file), 1)
    margin = data.get("handoff_margin")
    if margin is not None and (isinstance(margin, bool) or not isinstance(margin, int) or not 0 <= margin <= 100):
        raise GuildError("global config 'handoff_margin' must be an integer from 0 to 100", 1)
    _validate_resource_retention_config(data)
    if "name" in data:
        _validate_global_name(data["name"])
    if "outputs_dir" in data:
        _validate_outputs_dir(data["outputs_dir"])
    return data


def load_project_file(config_file):
    try:
        raw = config_file.read_text()
    except OSError as error:
        raise GuildError("cannot read config file '{}': {}".format(config_file, error), 1) from error
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as error:
        raise GuildError("invalid JSON in '{}': {}".format(config_file, error), 1) from error
    validate_project_config(data)
    return data


def load_all_projects(projects_dir):
    if not projects_dir.is_dir():
        return []
    projects = []
    for entry in sorted(projects_dir.glob("*.json")):
        projects.append(load_project_file(entry))
    return projects


def _known_projects_label(projects_dir):
    project_names = sorted(project["name"] for project in load_all_projects(projects_dir))
    if not project_names:
        return "none"
    return ", ".join(project_names)


def load_project(projects_dir, name):
    names.validate_name(name, "project name")
    config_file = projects_dir / "{}.json".format(name)
    if not config_file.is_file():
        raise GuildError(
            "unknown project '{}': known projects are {}".format(name, _known_projects_label(projects_dir)),
            1,
        )
    return load_project_file(config_file)


def _ancestors(cwd):
    current = cwd
    seen = [current]
    while current.parent != current:
        current = current.parent
        seen.append(current)
    return seen


def resolve_project(cwd, projects):
    for project in projects:
        for pattern in project["paths"]:
            expanded = str(Path(pattern).expanduser())
            for ancestor in _ancestors(cwd):
                if fnmatch.fnmatch(str(ancestor), expanded):
                    return project["name"]
    return None


def require_project(cwd, projects_dir):
    projects = load_all_projects(projects_dir)
    name = resolve_project(cwd, projects)
    if name is None:
        raise GuildError(
            "no project config matches '{}': known projects are {} (run guild init-project)".format(
                cwd, _known_projects_label(projects_dir)
            ),
            1,
        )
    return name
