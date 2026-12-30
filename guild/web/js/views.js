

var VIEW_SECTIONS = {
  today: ["revive-starred", "stopped-sessions", "asks", "ready-for-you", "ready-for-review", "merge-queues", "answered-asks", "done-adventurers"],
  activity: ["guild-tasks", "activity-chart"],
  party: ["merge-queues", "asks", "parties", "progress", "daily-tasks", "memory"],
  raid: ["merge-queues", "asks", "parties", "progress", "daily-tasks", "memory"],
  adventurers: ["adventurers", "health-jobs"],
  "solo-players": ["solo-players"],
  ideas: ["ideas"],
  quests: ["quest-board"],
  officer: ["officer"],
  triage: ["triage"],
  dungeons: ["dungeons"],
  move: ["move"],
  overview: ["notices", "raids", "drift", "projects", "realm"],
};
var ALL_SECTION_IDS = [
  "revive-starred", "stopped-sessions", "done-adventurers", "asks", "ready-for-you", "ready-for-review", "answered-asks", "notices", "ideas", "adventurers", "health-jobs", "solo-players",
  "memory", "raids", "drift", "projects", "quest-board", "officer", "triage", "dungeons", "merge-queues", "progress", "daily-tasks", "parties", "realm",
  "guild-tasks", "activity-chart", "move",
];
var PR_FILTER_VIEWS = ["party", "raid", "adventurers", "quests"];
var DEFAULT_VIEW = { kind: "today", name: "", hash: "today" };

export function currentView() {
  var hash = window.location.hash.replace(/^#/, "");
  var slash = hash.indexOf("/");
  var kind = slash === -1 ? hash : hash.slice(0, slash);
  var name = slash === -1 ? "" : hash.slice(slash + 1);
  if (!VIEW_SECTIONS.hasOwnProperty(kind)) {
    return DEFAULT_VIEW;
  }
  var named = kind === "party" || kind === "raid";
  if (kind !== "solo-players" && named !== (name !== "")) {
    return DEFAULT_VIEW;
  }
  return { kind: kind, name: name, hash: hash };
}

export function applyView(view) {
  var shown = VIEW_SECTIONS[view.kind];
  ALL_SECTION_IDS.forEach(function (id) {
    document.getElementById(id).hidden = shown.indexOf(id) === -1;
  });
  document.getElementById("board-main").className = "view-" + view.kind;
  document.getElementById("pr-filter").hidden = PR_FILTER_VIEWS.indexOf(view.kind) === -1;
}

export function partyViewQueues(data, partyName) {
  var party = data.parties.filter(function (candidate) {
    return candidate.name === partyName;
  });
  if (party.length === 0) {
    return [];
  }
  var scopes = party[0].raids.length > 0
    ? party[0].raids.map(function (membership) {
        return "raid:" + membership.raid;
      })
    : ["party:" + partyName];
  return data.merge_queues.filter(function (queue) {
    return scopes.indexOf(queue.scope) !== -1;
  });
}
