from guild import migrate_places, migrate_restore_config, paths, solo_players
from guild.migrate_identity import refuse

IN_USE = "this guild is in use: only active work is added"
EMPTY = "this guild is empty: full restore"
PART_PREFIX = ".restore-"
_WORK_EVENTS = (
    "SELECT 1 FROM events WHERE NOT (kind LIKE 'session.%' OR kind LIKE '%.synced'"
    " OR kind IN ('cost.sampled', 'resources.sampled', 'db.compacted', 'main.status_synced',"
    " 'dependabot.announced')) LIMIT 1"
)


def has_work_events(conn):
    return conn.execute(_WORK_EVENTS).fetchone() is not None


def _holds_work(path, packaged):
    if not path.is_file() or path.name.startswith(PART_PREFIX):
        return False
    return path.is_symlink() or not packaged.is_file() or path.read_bytes() != packaged.read_bytes()


def is_empty(conn, package_root):
    if has_work_events(conn):
        return False
    folders = (("handoffs", paths.handoffs_dir()), ("memory", paths.memory_dir()))
    return not any(
        _holds_work(path, package_root / name / path.relative_to(folder))
        for name, folder in folders
        for path in folder.rglob("*")
    )


def _files(package_root, name, target):
    folder = package_root / name
    return [
        (target / path.relative_to(folder), path.read_bytes()) for path in sorted(folder.rglob("*")) if path.is_file()
    ]


class Restore:
    def __init__(self, conn, database_problems, package, projects_dir):
        self.conn = conn
        self.package = package
        self.state = package.state
        self.problems = []
        self.warnings = []
        if not self.state["complete"]:
            self.warnings.append("the package is incomplete: some repositories were not packed")
        self.configs = migrate_restore_config.collect(package.root, projects_dir, self.problems, self.warnings)
        self.projects = {project["name"]: project for project in self.configs.projects}
        self.clones = migrate_places.clones_by_repo(self.configs.projects)
        self.fetches, fetch_warnings = migrate_places.fetches(package, self.clones)
        self.warnings.extend(fetch_warnings)
        self.handoffs = _files(package.root, "handoffs", paths.handoffs_dir())
        self.memory = _files(package.root, "memory", paths.memory_dir())
        self.parties = [self._party(party) for party in self.state["parties"]]
        self.problems.extend(database_problems)

    def _party(self, party):
        name, project = party["name"], party["project"]
        if project is not None and project not in self.projects:
            self.problems.append(f"party {name}: project '{project}' has no config here or in the package")
        cwd = migrate_places.start_folder(self, name, party)
        if party["handoff"] is not None and party["handoff"] not in self.package.handoffs:
            self.warnings.append(f"party {name}: the package has no handoff {party['handoff']}")
        return {
            "name": name,
            "project": project,
            "cwd": cwd,
            "permission_mode": migrate_places.carried_mode(self, name, party, cwd),
            "next": party["next"],
        }

    def files(self):
        return [*self.handoffs, *self.memory, *self.configs.missing]

    def claims(self):
        return [
            dict(row) for row in self.conn.execute("SELECT project, area, party FROM claims ORDER BY project, area")
        ]

    def players(self):
        return [
            {**player, "project": project["name"]}
            for project in self.configs.projects
            for player in project.get("solo_players", [])
        ]

    def players_to_pause(self):
        return [
            player
            for player in self.players()
            if not solo_players.is_paused(self.conn, solo_players.health_job_name(player["repo"], player["job"]))
        ]

    def adventurers(self):
        query = "SELECT id, job, project FROM adventurers WHERE state = 'active' ORDER BY id"
        return [dict(row) for row in self.conn.execute(query)]

    def counts(self):
        tables = ("parties", "quests", "ideas", "asks", "events")
        counted = {table: self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in tables}
        return {
            **counted,
            "handoffs": len(self.handoffs),
            "memory items": sum(1 for target, _ in self.memory if target.suffix == ".md"),
            "config files": len(self.configs.missing),
        }


def build(conn, database_problems, package, projects_dir):
    plan = Restore(conn, database_problems, package, projects_dir)
    refuse(plan.problems)
    return plan
