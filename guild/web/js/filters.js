import { state } from "./state.js";
import { filterDriftByParties } from "./work.js";

export function applyPartyFilter(data) {
  if (state.partyFilter === "all") {
    return data;
  }
  return {
    generated_at: data.generated_at,
    ideas: data.ideas,
    exported_ideas: data.exported_ideas,
    adventurers: data.adventurers,
    health_jobs: data.health_jobs,
    solo_players: data.solo_players,
    solo_channel: data.solo_channel,
    solo_pending: [],
    asks: data.asks.filter(function (ask) {
      return ask.party === state.partyFilter;
    }),
    notices: data.notices.filter(function (notice) {
      return notice.party === state.partyFilter;
    }),
    memory: data.memory.filter(function (item) {
      return item.party === state.partyFilter;
    }),
    blocked: data.blocked.filter(function (entry) {
      return entry.party === state.partyFilter;
    }),
    parties: data.parties.filter(function (party) {
      return party.name === state.partyFilter;
    }),
    drift: filterDriftByParties(data.drift, [state.partyFilter]),
    projects: data.projects,
    raids: data.raids,
    merge_queues: filterMergeQueuesByParty(data.merge_queues, state.partyFilter),
    ready_for_you: data.ready_for_you.filter(function (item) {
      return item.party === state.partyFilter;
    }),
    ready_for_review: data.ready_for_review.filter(function (item) {
      return item.party === state.partyFilter;
    }),
  };
}

function filterMergeQueuesByParty(queues, partyName) {
  var matches = function (entry) {
    return entry.party === partyName;
  };
  return queues
    .map(function (queue) {
      return Object.assign({}, queue, { queue: queue.queue.filter(matches) });
    })
    .filter(function (queue) {
      return queue.queue.length > 0;
    });
}

function raidMembers(raids, raidName) {
  var match = raids.filter(function (raid) {
    return raid.name === raidName;
  });
  return match.length > 0 ? match[0].members : [];
}

export function applyRaidFilter(data) {
  if (state.raidFilter === "all") {
    return data;
  }
  var members = raidMembers(data.raids, state.raidFilter);
  var scope = "raid:" + state.raidFilter;
  return {
    generated_at: data.generated_at,
    ideas: data.ideas,
    exported_ideas: data.exported_ideas,
    adventurers: data.adventurers,
    health_jobs: data.health_jobs,
    solo_players: data.solo_players,
    solo_channel: data.solo_channel,
    solo_pending: [],
    asks: data.asks.filter(function (ask) {
      return members.indexOf(ask.party) !== -1;
    }),
    notices: data.notices.filter(function (notice) {
      return notice.scope === scope;
    }),
    memory: data.memory.filter(function (item) {
      return members.indexOf(item.party) !== -1;
    }),
    blocked: data.blocked.filter(function (entry) {
      return members.indexOf(entry.party) !== -1;
    }),
    parties: data.parties.filter(function (party) {
      return members.indexOf(party.name) !== -1;
    }),
    drift: filterDriftByParties(data.drift, members),
    projects: data.projects,
    raids: data.raids,
    merge_queues: data.merge_queues.filter(function (queue) {
      return queue.scope === "raid:" + state.raidFilter;
    }),
    ready_for_you: data.ready_for_you.filter(function (item) {
      return item.scopes.indexOf(scope) !== -1;
    }),
    ready_for_review: data.ready_for_review.filter(function (item) {
      return members.indexOf(item.party) !== -1;
    }),
  };
}

export function rememberFocus() {
  var active = document.activeElement;
  state.focusedAskId = null;
  state.focusedKey = null;
  if (active && active.dataset && active.dataset.focusKey) {
    state.focusedKey = active.dataset.focusKey;
    state.focusStart = active.selectionStart;
    state.focusEnd = active.selectionEnd;
  }
  if (active && active.dataset && active.dataset.askId) {
    state.focusedAskId = active.dataset.askId;
    state.focusStart = active.selectionStart;
    state.focusEnd = active.selectionEnd;
  }
}

function restoreKeyedFocus() {
  var inputs = document.querySelectorAll("[data-focus-key]");
  Array.prototype.forEach.call(inputs, function (input) {
    if (input.dataset.focusKey === state.focusedKey && !input.disabled) {
      input.focus();
      input.setSelectionRange(state.focusStart, state.focusEnd);
    }
  });
}

export function restoreFocus() {
  if (state.focusedKey !== null) {
    restoreKeyedFocus();
  }
  if (state.focusedAskId === null) {
    return;
  }
  var areas = document.querySelectorAll("textarea.answer-field");
  Array.prototype.forEach.call(areas, function (area) {
    if (area.dataset.askId === state.focusedAskId && !area.disabled) {
      area.focus();
      area.setSelectionRange(state.focusStart, state.focusEnd);
    }
  });
}
