import { sessionToken } from "./session.js";
import { answered, state } from "./state.js";
import { agoLabel, clear, el, textEl } from "./dom.js";
import { apiGet } from "./api.js";
import { fetchAnsweredAsks, renderAsks } from "./asks.js";
import { renderNotices, renderRaids } from "./notices.js";
import { renderIdeas } from "./ideas.js";
import { renderAdventurers, renderDoneAdventurers, renderHealthJobs, renderSoloPlayers } from "./people.js";
import { renderDrift, renderMemory } from "./work.js";
import { renderQuestBoard } from "./quest_board.js";
import { renderOfficer } from "./officer.js";
import { renderTriage } from "./triage.js";
import { dungeonKnownRefs, renderDungeons } from "./dungeons.js";
import { renderMergeQueues, renderReadyForReview, renderReadyForYou } from "./queues.js";
import { renderActivityChart, renderDailyTasks, renderGuildTasks, renderProgress } from "./activity.js";
import { renderParties, renderReviveStarred, renderStoppedSessions } from "./parties.js";
import { applyPartyFilter, applyRaidFilter, rememberFocus, restoreFocus } from "./filters.js";
import { renderRealm } from "./realm.js";
import { renderMove } from "./move.js";
import { renderProjects } from "./projects.js";
import { applyView, currentView, partyViewQueues } from "./views.js";
import { renderSidebar, sidebarModel } from "./sidebar.js";
import { renderBases, renderReviveAll, reviveAllModel } from "./bases.js";

export var REFRESH_INTERVAL_MS = 10000;
var BOARD_URL = "/api/board";
var MISSING_LINK_LEAD = "This board needs its session link.";
var STALE_LINK_LEAD = "This board's session link is out of date.";

function renderSection(id, args, renderFn, onlyIfChanged) {
  var key = JSON.stringify(args);
  if (onlyIfChanged && state.sectionKeys[id] === key) {
    return;
  }
  state.sectionKeys[id] = key;
  renderFn.apply(null, args);
}

function activeAdventurerIds(adventurers) {
  return adventurers
    .filter(function (adventurer) {
      return adventurer.state === "active";
    })
    .map(function (adventurer) {
      return adventurer.id;
    });
}

function activePartyNames(parties) {
  return parties
    .filter(function (party) {
      return party.state === "active";
    })
    .map(function (party) {
      return party.name;
    });
}

function render(data, onlyIfChanged) {
  rememberFocus();
  var generatedAt = document.getElementById("generated-at");
  generatedAt.textContent = "generated " + agoLabel(data.generated_at);
  generatedAt.title = data.generated_at;
  document.getElementById("board-title").textContent = data.guild_name ? "guild board · " + data.guild_name : "guild board";
  document.getElementById("guild-version").textContent = data.version || "";
  var view = currentView();
  applyView(view);
  if (view.hash !== state.renderedHash && view.kind === "solo-players" && view.name !== "") {
    state.soloMenuOpen = true;
  }
  state.renderedHash = view.hash;
  state.partyFilter = view.kind === "party" ? view.name : "all";
  state.raidFilter = view.kind === "raid" ? view.name : "all";
  var filtered = applyRaidFilter(applyPartyFilter(data));
  if (view.kind === "party") {
    filtered.merge_queues = partyViewQueues(data, view.name);
  }
  renderSection("bases", [data.bases], renderBases, onlyIfChanged);
  renderSection("revive-all", [reviveAllModel(data)], renderReviveAll, onlyIfChanged);
  renderSection("sidebar", [sidebarModel(data), view.hash], renderSidebar, onlyIfChanged);
  renderSection(
    "asks",
    [
      filtered.asks,
      filtered.blocked,
      filtered.parties,
      filtered.solo_pending,
      view.kind === "today" && filtered.ready_for_you.length === 0 && filtered.ready_for_review.length === 0,
    ],
    renderAsks,
    onlyIfChanged
  );
  renderSection("ready", [filtered.ready_for_you], renderReadyForYou, onlyIfChanged);
  renderSection("ready-review", [filtered.ready_for_review], renderReadyForReview, onlyIfChanged);
  renderSection("notices", [filtered.notices, filtered.projects, filtered.raids], renderNotices, onlyIfChanged);
  renderSection(
    "ideas",
    [
      filtered.ideas,
      filtered.exported_ideas,
      data.project_names,
      activePartyNames(data.parties), activeAdventurerIds(data.adventurers),
    ],
    renderIdeas,
    onlyIfChanged
  );
  renderSection("adventurers", [filtered.adventurers], renderAdventurers, onlyIfChanged);
  renderSection("done-adventurers", [filtered.adventurers], renderDoneAdventurers, onlyIfChanged);
  renderSection("revive-starred", [filtered.parties], renderReviveStarred, onlyIfChanged);
  renderSection("stopped-sessions", [filtered.parties, filtered.adventurers], renderStoppedSessions, onlyIfChanged);
  renderSection("health-jobs", [filtered.health_jobs], renderHealthJobs, onlyIfChanged);
  renderSection(
    "solo-players",
    [filtered.solo_players, filtered.solo_channel, view.kind === "solo-players" ? view.name : ""],
    renderSoloPlayers,
    onlyIfChanged
  );
  renderSection("memory", [filtered.memory, state.memoryShowAll], renderMemory, onlyIfChanged);
  renderSection("raids", [filtered.raids], renderRaids, onlyIfChanged);
  renderSection(
    "merge-queues",
    [filtered.merge_queues, view.kind === "party" ? view.name : ""],
    renderMergeQueues,
    onlyIfChanged
  );
  renderSection("progress", [filtered.parties], renderProgress, onlyIfChanged);
  renderSection("daily-tasks", [filtered.parties], renderDailyTasks, onlyIfChanged);
  renderSection("guild-tasks", [data.guild_activity], renderGuildTasks, onlyIfChanged);
  renderSection("activity-chart", [data.guild_activity], renderActivityChart, onlyIfChanged);
  renderSection("drift", [filtered.drift], renderDrift, onlyIfChanged);
  renderSection("projects", [filtered.projects], renderProjects, onlyIfChanged);
  renderSection("quest-board", [data.quest_boards], renderQuestBoard, onlyIfChanged);
  renderSection("officer", [data.officer], renderOfficer, onlyIfChanged);
  renderSection(
    "triage",
    [data.triage, activePartyNames(data.parties)],
    renderTriage,
    onlyIfChanged
  );
  renderSection(
    "dungeons",
    [data.dungeons, data.project_names, data.dungeon_suggestions, dungeonKnownRefs(data)],
    renderDungeons,
    onlyIfChanged
  );
  renderSection("parties", [filtered.parties], renderParties, onlyIfChanged);
  renderSection("realm", [data.realm], renderRealm, onlyIfChanged);
  renderSection("move", [data.migration || { export: null, import: null }], renderMove, onlyIfChanged);
  restoreFocus();
}

function sessionLinkMessage(lead) {
  var message = el("span");
  message.appendChild(document.createTextNode(lead + " Run "));
  message.appendChild(textEl("code", "guild web"));
  message.appendChild(document.createTextNode(" and open the URL it prints (it ends in #t=…)."));
  return message;
}

export function showStateScreen(content) {
  var screen = document.getElementById("state-screen");
  screen.hidden = content === null;
  clear(screen);
  if (content !== null) {
    screen.appendChild(content);
  }
  document.getElementById("board-main").hidden = content !== null;
  document.getElementById("bases-row").hidden = content !== null;
}

function loadBoard(onlyIfChanged) {
  apiGet(BOARD_URL)
    .then(function (response) {
      if (response.status === 403) {
        document.getElementById("generated-at").textContent = "";
        showStateScreen(sessionLinkMessage(sessionToken() === null ? MISSING_LINK_LEAD : STALE_LINK_LEAD));
        return null;
      }
      if (!response.ok) {
        var unavailable = "board unavailable (" + response.status + ")";
        document.getElementById("generated-at").textContent = unavailable;
        var screen = document.getElementById("state-screen");
        if (!screen.hidden) {
          screen.textContent = unavailable;
        }
        return null;
      }
      return response.json();
    })
    .then(function (data) {
      if (data === null) {
        return;
      }
      showStateScreen(null);
      render(data, onlyIfChanged);
    })
    .catch(function (error) {
      console.error(error);
    });
}

export function fetchBoard() {
  loadBoard(false);
}

export function pollBoard() {
  if (!answered.open) {
    fetchAnsweredAsks();
  }
  loadBoard(true);
}
