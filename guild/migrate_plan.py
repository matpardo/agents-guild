from guild import handoff_sections, migrate_checks, migrate_identity, migrate_places, pii, sanitize
from guild.ids import next_id
from guild.migrate_fields import LABEL_MAX_LENGTH, Trimmer, cut, one_line

_IMPORTED_NEXT = "read the handoff, then run guild next"
_IMPORTED_IN_FLIGHT = "nothing runs: the party was imported"
_IMPORTED_LEARNED = "none (imported party)"
_CARRIED_MODES = ("default", "acceptEdits", "plan")
_UNTITLED_MAX_LENGTH = pii.REASON_MAX_LENGTH


class Plan:
    def __init__(self, conn, projects, package, renames):
        self.conn = conn
        self.package = package
        self.state = package.state
        self.projects = {project["name"]: project for project in projects}
        self.clones = migrate_places.clones_by_repo(projects)
        self.problems = []
        self.skipped = []
        self.warnings = []
        self.review = []
        self.trim = Trimmer(self.review)
        self.records = []
        self.parties = []
        self.quests = []
        self.orders = []
        self.prs = []
        self.asks = []
        self.ideas = []
        self.dungeons = []
        self.loot = []
        self.memory = {}
        self.identity = migrate_identity.Identity(conn, self.state)
        self.local_quests = {row["slug"] for row in conn.execute("SELECT slug FROM quests")}
        self.moved_quests = {quest["slug"] for quest in self.state["quests"]}
        self.new = self.identity.new
        self.names = migrate_identity.assign_names(conn, self.identity, renames, self.problems)
        self.closed = {row["name"] for row in conn.execute("SELECT name FROM parties WHERE state = 'closed'")}
        self.fetches, fetch_warnings = migrate_places.fetches(package, self.clones)
        self.warnings.extend(fetch_warnings)
        if not self.state["complete"]:
            self.warnings.append("the package is incomplete: some repositories were not packed")
        self._plan_parties()
        self._plan_quests()
        self._plan_prs()
        self._plan_asks()
        self._plan_ideas()
        self._plan_adventurers()
        self._plan_dungeons()
        self._plan_loot()
        migrate_checks.plan_memory(self)
        migrate_checks.check_projects(self)
        migrate_checks.check_leftovers(self)
        migrate_checks.review_texts(self)
        self.changed = self.identity.changed

    def _record(self, kind, item, new, project):
        payload = {
            "uid": item["uid"],
            "kind": kind,
            "old": migrate_identity.old_key(kind, item),
            "new": new,
            "digest": migrate_identity.digest(item),
            "source": one_line(f"{self.state['origin']} {self.state['created_at']}"),
        }
        self.records.append((project, payload))

    def digest(self, item):
        return migrate_identity.digest(item)

    def _label(self, where, who):
        return self.trim.line(where, migrate_identity.label(self.names["party"], who), LABEL_MAX_LENGTH)

    def _lands_elsewhere(self, head):
        return head not in self.moved_quests and head in self.local_quests

    def _quest_name(self, slug):
        return self.names["quest"].get(slug, slug)

    def _task_ref(self, ref):
        quest, _, tid = ref.partition("/")
        return f"{self._quest_name(quest)}/{tid}"

    def _permission_mode(self, name, party, cwd):
        mode = party["permission_mode"]
        if mode is None:
            return None
        if cwd is not None and mode in _CARRIED_MODES:
            return mode
        self.warnings.append(
            f"party {name}: permission mode {one_line(mode)} is not carried over, choose the mode when you start it"
        )
        return None

    def _handoff(self, name, party):
        filename = party["handoff"]
        if filename is None:
            return None, _IMPORTED_IN_FLIGHT, _IMPORTED_LEARNED
        content = self.package.handoffs.get(filename)
        if content is None:
            self.warnings.append(f"party {name}: the package has no handoff {filename}")
            return None, _IMPORTED_IN_FLIGHT, _IMPORTED_LEARNED
        lines = sanitize.strip_control_sequences(content).splitlines()
        texts = []
        for title, fallback in (
            (handoff_sections.IN_FLIGHT_TITLE, _IMPORTED_IN_FLIGHT),
            (handoff_sections.LEARNED_TITLE, _IMPORTED_LEARNED),
        ):
            body = "\n".join(handoff_sections.section_body(lines, title)).strip()
            where = f"party {name} handoff {title}"
            texts.append(self.trim.block(where, body, pii.HANDOFF_FIELD_MAX_LENGTH) or fallback)
        return self.package.root / "handoffs" / filename, *texts

    def _folder(self, name, party):
        project = self.projects.get(party["project"])
        repos = [] if project is None else project["github"]["repos"]
        cwd = migrate_places.party_cwd(party, self.state["home"], self.clones, repos)
        if cwd is None and project is not None:
            self.problems.append(
                f"party {name}: no clone of its project here to start in: clone {' or '.join(repos)}"
                f" where the paths of project {project['name']} find it"
            )
        elif cwd is None:
            self.warnings.append(f"party {name}: it has no project and no folder: guild revive cannot start it")
        elif party["cwd"] is not None and not migrate_places.is_same_place(party, self.state["home"], cwd):
            self.warnings.append(f"party {name}: it starts in {cwd}, not in {party['cwd']}")
        return cwd

    def _plan_parties(self):
        for party in self.new["party"]:
            name = self.names["party"][party["name"]]
            cwd = self._folder(name, party)
            handoff, in_flight, learned = self._handoff(name, party)
            texts = {
                field: self.trim.line(f"party {name} {field}", party[field], pii.REASON_MAX_LENGTH)
                for field in ("reason", "goal", "done_when", "parked", "next")
            }
            texts["next"] = texts["next"] or _IMPORTED_NEXT
            self.parties.append(
                {
                    "name": name,
                    "project": party["project"],
                    "session_name": None,
                    **texts,
                    "cwd": cwd,
                    "permission_mode": self._permission_mode(name, party, cwd),
                    "starred": party["starred"],
                    "handoff": handoff,
                    "in_flight": in_flight,
                    "learned": learned,
                }
            )
            self._record("party", party, name, party["project"])

    def _quest_party(self, quest, slug):
        party = None if quest["party"] is None else self.names["party"][quest["party"]]
        if party not in self.closed:
            return party, self._label(f"quest {slug} left_by", quest["left_by"])
        self.warnings.append(f"quest {slug}: party {party} is closed here, it is imported as an open quest")
        return None, party

    def _warn_shared_tasks(self, quest, slug):
        if quest["epic"] is None:
            return
        query = (
            "SELECT quest_tasks.quest AS quest, quest_tasks.tid AS tid FROM quest_tasks"
            " JOIN quests ON quests.slug = quest_tasks.quest"
            " WHERE quests.state = 'active' AND quests.project IS ? AND quests.epic = ?"
        )
        moved = {task["tid"] for task in quest["tasks"]}
        self.warnings.extend(
            f"quest {slug}: task {quest['epic']}/{row['tid']} is also in quest {row['quest']}"
            for row in self.conn.execute(query, (quest["project"], quest["epic"]))
            if row["tid"] in moved
        )

    def _plan_order(self, quest, slug):
        after = quest["after"]
        if after is None:
            return
        if after not in self.moved_quests:
            self.warnings.append(f"quest {slug}: it ran after {after}, which does not move: the order is dropped")
            return
        self.orders.append({"slug": slug, "after": self._quest_name(after), "project": quest["project"]})

    def _task(self, slug, task):
        where = f"quest {slug} task {task['tid']}"
        texts = {
            field: self.trim.line(f"{where} {field}", task[field], _UNTITLED_MAX_LENGTH)
            for field in ("title", "summary", "blocked_reason")
        }
        return {**task, **texts, "reason": texts["blocked_reason"] or ""}

    def _plan_quests(self):
        for quest in self.new["quest"]:
            slug = self.names["quest"][quest["slug"]]
            party, left_by = self._quest_party(quest, slug)
            self.quests.append(
                {
                    "slug": slug,
                    "project": quest["project"],
                    "party": party,
                    "epic": quest["epic"],
                    "title": self.trim.line(f"quest {slug} title", quest["title"], _UNTITLED_MAX_LENGTH),
                    "left_by": left_by,
                    "tasks": [self._task(slug, task) for task in quest["tasks"]],
                }
            )
            self._warn_shared_tasks(quest, slug)
            self._plan_order(quest, slug)
            self._record("quest", quest, slug, quest["project"])

    def _tracked_by(self, repo, number):
        row = self.conn.execute("SELECT party FROM prs WHERE repo = ? AND number = ?", (repo, number)).fetchone()
        return None if row is None else row["party"]

    def _pr_skip_reason(self, pr):
        tracked = self._tracked_by(pr["repo"], pr["number"])
        if tracked is not None:
            return f"already tracked here by {tracked or 'an adventurer'}"
        if pr["party"] not in {party["name"] for party in self.state["parties"]}:
            owner = "its party does not move" if pr["adventurer"] is None else "it belongs to an adventurer"
            return f"not tracked, {owner}"
        if self.names["party"][pr["party"]] in self.closed:
            return f"not tracked, party {self.names['party'][pr['party']]} is closed here"
        return None

    def _pr_task(self, pr):
        quest = pr["task_quest"]
        if quest is None:
            return None, None
        if quest in self.moved_quests:
            return self._quest_name(quest), pr["task_tid"]
        ref = f"{pr['repo']}#{pr['number']}"
        self.warnings.append(f"PR {ref}: its task {quest}/{pr['task_tid']} does not move: it is tracked without it")
        return None, None

    def _plan_prs(self):
        for pr in self.new["pr"]:
            ref = f"{pr['repo']}#{pr['number']}"
            reason = self._pr_skip_reason(pr)
            if reason is not None:
                self.skipped.append(f"PR {ref}: {reason}")
                continue
            party = self.names["party"][pr["party"]]
            quest, tid = self._pr_task(pr)
            flags = ("needs_ask_answer", "needs_human_pr_review", "fixes_main", "fixes_flaky")
            texts = {
                field: self.trim.line(f"PR {ref} {field}", pr[field], _UNTITLED_MAX_LENGTH)
                for field in ("what", "waits", "title", "blocked_external")
            }
            self.prs.append(
                {
                    **pr,
                    **texts,
                    **{flag: bool(pr[flag]) for flag in flags},
                    "party": party,
                    "task_quest": quest,
                    "task_tid": tid,
                }
            )
            self._record("pr", pr, party, pr["project"])

    def _ask_ref(self, ref):
        kind, _, rest = ref.partition(":")
        return f"task:{self._task_ref(rest)}" if kind == "task" else ref

    def _ask_refs(self, ask):
        refs = []
        for ref in ask["refs"]:
            kind, _, rest = ref.partition(":")
            if kind == "task" and self._lands_elsewhere(rest.partition("/")[0]):
                self.warnings.append(f"ask {ask['id']}: {ref} does not move: the ref is dropped")
                continue
            refs.append(self._ask_ref(ref))
        return refs

    def _ask_texts(self, ask):
        where = f"ask {ask['id']}"
        return {
            "question": self.trim.line(f"{where} question", ask["question"], pii.ASK_QUESTION_MAX_LENGTH),
            "context": self.trim.block(f"{where} context", ask["context"], pii.ASK_CONTEXT_MAX_LENGTH),
            "options": [
                self.trim.line(f"{where} option", option, pii.ASK_RECOMMEND_MAX_LENGTH) for option in ask["options"]
            ],
            "recommend": self.trim.line(f"{where} recommend", ask["recommend"], pii.ASK_RECOMMEND_MAX_LENGTH),
        }

    def _plan_asks(self):
        for ask in self.new["ask"]:
            party = self._label(f"ask {ask['id']} party", ask["party"])
            if party in self.closed:
                self.skipped.append(f"ask {ask['id']}: party {party} is closed here")
                continue
            number = next_id(self.conn, "asks") + len(self.asks)
            self.asks.append({**ask, **self._ask_texts(ask), "party": party, "refs": self._ask_refs(ask)})
            self._record("ask", ask, number, ask["project"])

    def _next_idea(self):
        return next_id(self.conn, "ideas") + len(self.ideas)

    def _plan_ideas(self):
        for idea in self.new["idea"]:
            row = self.conn.execute("SELECT id FROM ideas WHERE uuid = ?", (idea["uuid"],)).fetchone()
            if row is not None:
                self.skipped.append(f"idea {idea['id']}: it is already here as idea #{row['id']}")
                continue
            number = self._next_idea()
            linked = [self.names["party"].get(name) for name in idea["parties"]]
            where = f"idea {idea['id']}"
            texts = {
                "title": self.trim.line(f"{where} title", idea["title"], pii.IDEA_TITLE_MAX_LENGTH),
                "requester": self.trim.line(f"{where} requester", idea["requester"], pii.IDEA_REQUESTER_MAX_LENGTH),
                "description": self.trim.block(
                    f"{where} description", idea["description"], pii.IDEA_DESCRIPTION_MAX_LENGTH
                ),
            }
            parties = [name for name in linked if name and name not in self.closed]
            self.ideas.append({**idea, **texts, "id": number, "parties": parties})
            self._record("idea", idea, number, idea["project"])

    def _adventurer_description(self, adventurer):
        where = f"adventurer {adventurer['id']}"
        origin = cut(one_line(self.state["origin"]), LABEL_MAX_LENGTH)
        pending = self.trim.line(f"{where} pending", adventurer["pending"], pii.REASON_MAX_LENGTH)
        lines = [f"Imported adventurer {adventurer['id']} of {origin}.", f"Pending: {pending or 'none recorded'}"]
        if adventurer["task"] is not None:
            lines.append(f"Task: {self._task_ref(adventurer['task'])}")
        prs = [f"{pr['repo']}#{pr['number']}" for pr in self.state["prs"] if pr["adventurer"] == adventurer["id"]]
        if prs:
            lines.append("PRs: " + ", ".join(prs))
        return self.trim.block(f"{where} description", "\n".join(lines), pii.IDEA_DESCRIPTION_MAX_LENGTH)

    def _plan_adventurers(self):
        for adventurer in self.new["adventurer"]:
            number = self._next_idea()
            title = self.trim.line(
                f"adventurer {adventurer['id']} job", adventurer["job"], pii.ADVENTURER_JOB_MAX_LENGTH
            )
            self.ideas.append(
                {
                    "id": number,
                    "uuid": None,
                    "title": title,
                    "description": self._adventurer_description(adventurer),
                    "requester": None,
                    "deadline": None,
                    "project": adventurer["project"],
                    "parties": [],
                }
            )
            self._record("adventurer", adventurer, number, adventurer["project"])

    def _task_moves(self, dungeon, ref):
        head, _, tid = ref.partition("/")
        quests = {quest["slug"]: quest for quest in self.state["quests"]}
        if head in quests:
            return tid in {task["tid"] for task in quests[head]["tasks"]}
        if self._lands_elsewhere(head):
            return False
        query = "SELECT 1 FROM tasks WHERE project = ? AND epic = ? AND tid = ?"
        return self.conn.execute(query, (dungeon["project"], head, tid)).fetchone() is not None

    def _item_ref(self, dungeon, item):
        kind, ref = item["kind"], item["ref"]
        if kind == "quest":
            moved = ref in {quest["slug"] for quest in self.state["quests"]}
            return self._quest_name(ref) if moved else None
        if kind == "task":
            return self._task_ref(ref) if self._task_moves(dungeon, ref) else None
        if kind == "pr":
            planned = {f"{pr['repo']}#{pr['number']}" for pr in self.prs}
            repo, number = ref.rsplit("#", 1)
            return ref if ref in planned or self._tracked_by(repo, int(number)) is not None else None
        return ref

    def _dungeon_items(self, dungeon, slug):
        items = []
        for item in dungeon["items"]:
            ref = self._item_ref(dungeon, item)
            if ref is None:
                self.skipped.append(f"dungeon {slug}: {item['kind']} {item['ref']} does not move")
                continue
            where = f"dungeon {slug} {ref}"
            note = self.trim.line(f"{where} note", item["note"], pii.DUNGEON_TEXT_MAX_LENGTH)
            added_by = self._label(f"{where} added_by", item["added_by"])
            items.append({**item, "ref": ref, "note": note, "added_by": added_by})
        return items

    def _plan_dungeons(self):
        for dungeon in self.new["dungeon"]:
            slug = self.names["dungeon"][dungeon["slug"]]
            texts = {
                field: self.trim.line(f"dungeon {slug} {field}", dungeon[field], pii.DUNGEON_TEXT_MAX_LENGTH)
                for field in ("title", "goal", "done_when")
            }
            self.dungeons.append(
                {
                    **dungeon,
                    **texts,
                    "slug": slug,
                    "created_by": self._label(f"dungeon {slug} created_by", dungeon["created_by"]),
                    "items": self._dungeon_items(dungeon, slug),
                }
            )
            self._record("dungeon", dungeon, slug, dungeon["project"])

    def _plan_loot(self):
        for entry in self.new["loot"]:
            number = next_id(self.conn, "loot") + len(self.loot)
            owner = self.names[entry["owner_kind"]][entry["owner"]]
            text = self.trim.line(f"loot {entry['id']} text", entry["text"], pii.DUNGEON_TEXT_MAX_LENGTH)
            added_by = self._label(f"loot {entry['id']} added_by", entry["added_by"])
            self.loot.append({**entry, "id": number, "owner": owner, "text": text, "added_by": added_by})
            self._record("loot", entry, number, entry["project"])


def build(conn, projects, package, renames):
    plan = Plan(conn, projects, package, renames)
    migrate_identity.refuse(plan.problems)
    return plan
