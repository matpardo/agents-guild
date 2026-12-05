import { sessionToken } from "./session.js";
import { state } from "./state.js";
import { NO_SESSION_MESSAGE, adventurerDismissUrl, errorMessage, memoryUrl, partyHandoffUrl, prUrl, sendPost, taskMoveUrl } from "./api.js";
import { EMPTY_REASON_MESSAGE } from "./menus.js";
import { fetchBoard } from "./board.js";
import { fetchResources, showResources } from "./resources.js";

var COMPACT_URL = "/api/compact";

var COLLECT_URL = "/api/resources/collect";

var EMPTY_GOAL_MESSAGE = "write the goal and the done condition first";

var TMUX_ATTACH_HINT = "open it in a terminal: tmux attach -t guild, then Ctrl-b w picks the window";

export function postMemoryAction(party, seq) {
  var itemId = party + "/" + seq;
  if (sessionToken() === null) {
    state.memoryStatuses[itemId] = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  state.memoryBusy[itemId] = true;
  state.memoryStatuses[itemId] = "sending...";
  fetchBoard();
  sendPost(memoryUrl(party, seq), {}).then(function (result) {
    delete state.memoryBusy[itemId];
    if (result.ok) {
      delete state.memoryStatuses[itemId];
    } else {
      state.memoryStatuses[itemId] = errorMessage(result.body);
    }
    fetchBoard();
  });
}

export function postPartyHandoffAction(partyName) {
  if (sessionToken() === null) {
    state.partyHandoffStatuses[partyName] = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  state.partyHandoffBusy[partyName] = true;
  state.partyHandoffStatuses[partyName] = "sending...";
  fetchBoard();
  sendPost(partyHandoffUrl(partyName), {}).then(function (result) {
    delete state.partyHandoffBusy[partyName];
    if (result.ok) {
      delete state.partyHandoffStatuses[partyName];
    } else {
      state.partyHandoffStatuses[partyName] = errorMessage(result.body);
    }
    fetchBoard();
  });
}

function reviveStatus(message) {
  var firstLine = message.split("\n")[0];
  if (message.indexOf("tmux attach -t guild") === -1) {
    return firstLine;
  }
  return firstLine + " · " + TMUX_ATTACH_HINT;
}

export function postReviveEntry(url, statuses, busy, key) {
  if (sessionToken() === null) {
    statuses[key] = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  busy[key] = true;
  statuses[key] = "sending...";
  fetchBoard();
  sendPost(url, {}).then(function (result) {
    delete busy[key];
    if (result.ok) {
      statuses[key] = reviveStatus(result.body.message);
    } else {
      statuses[key] = errorMessage(result.body);
    }
    fetchBoard();
  });
}

export function postReviveAll(url) {
  if (sessionToken() === null) {
    state.reviveAll.status = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  state.reviveAll.confirm = "";
  state.reviveAll.busy = true;
  state.reviveAll.status = "sending...";
  state.reviveAll.result = "";
  fetchBoard();
  sendPost(url, {}).then(function (result) {
    state.reviveAll.busy = false;
    if (result.ok) {
      state.reviveAll.status = "";
      state.reviveAll.result = result.body.message;
    } else {
      state.reviveAll.status = errorMessage(result.body);
    }
    fetchBoard();
  });
}

export function postPartyParkAction(partyName, action, payload) {
  if (sessionToken() === null) {
    state.partyParkStatuses[partyName] = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  state.partyParkBusy[partyName] = true;
  state.partyParkStatuses[partyName] = "sending...";
  fetchBoard();
  sendPost("/api/parties/" + partyName + "/" + action, payload).then(function (result) {
    delete state.partyParkBusy[partyName];
    if (result.ok) {
      delete state.partyParkOpen[partyName];
      delete state.partyParkDrafts[partyName];
      delete state.partyParkStatuses[partyName];
    } else {
      state.partyParkStatuses[partyName] = errorMessage(result.body);
    }
    fetchBoard();
  });
}

export function postPartyStarAction(partyName, action) {
  if (sessionToken() === null) {
    state.partyStarStatuses[partyName] = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  state.partyStarBusy[partyName] = true;
  state.partyStarStatuses[partyName] = "sending...";
  fetchBoard();
  sendPost("/api/parties/" + partyName + "/" + action, {}).then(function (result) {
    delete state.partyStarBusy[partyName];
    if (result.ok) {
      delete state.partyStarStatuses[partyName];
    } else {
      state.partyStarStatuses[partyName] = errorMessage(result.body);
    }
    fetchBoard();
  });
}

export function submitPartyPark(partyName) {
  var text = state.partyParkDrafts[partyName] || "";
  if (text.trim() === "") {
    state.partyParkStatuses[partyName] = EMPTY_REASON_MESSAGE;
    fetchBoard();
    return;
  }
  postPartyParkAction(partyName, "park", { reason: text });
}

function postPartyGoal(partyName, payload) {
  if (sessionToken() === null) {
    state.partyGoalStatuses[partyName] = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  state.partyGoalBusy[partyName] = true;
  state.partyGoalStatuses[partyName] = "sending...";
  fetchBoard();
  sendPost("/api/parties/" + partyName + "/goal", payload).then(function (result) {
    delete state.partyGoalBusy[partyName];
    if (result.ok) {
      delete state.partyGoalOpen[partyName];
      delete state.partyGoalDrafts[partyName];
      delete state.partyGoalStatuses[partyName];
    } else {
      state.partyGoalStatuses[partyName] = errorMessage(result.body);
    }
    fetchBoard();
  });
}

export function submitPartyGoal(partyName) {
  var draft = state.partyGoalDrafts[partyName];
  if (draft.goal.trim() === "" || draft.done_when.trim() === "") {
    state.partyGoalStatuses[partyName] = EMPTY_GOAL_MESSAGE;
    fetchBoard();
    return;
  }
  postPartyGoal(partyName, { goal: draft.goal, done_when: draft.done_when });
}

export function postAdventurerDismiss(adventurerId) {
  if (sessionToken() === null) {
    state.adventurerStatuses[adventurerId] = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  state.adventurerBusy[adventurerId] = true;
  state.adventurerStatuses[adventurerId] = "sending...";
  fetchBoard();
  sendPost(adventurerDismissUrl(adventurerId), {}).then(function (result) {
    delete state.adventurerBusy[adventurerId];
    if (result.ok) {
      delete state.adventurerStatuses[adventurerId];
    } else {
      state.adventurerStatuses[adventurerId] = errorMessage(result.body);
    }
    fetchBoard();
  });
}

function compactResultText(body) {
  return body.message.split("\n").join("; ");
}

export function postCompact() {
  if (sessionToken() === null) {
    state.compactStatus = NO_SESSION_MESSAGE;
    showResources();
    return;
  }
  state.compactBusy = true;
  state.compactStatus = "compacting...";
  showResources();
  sendPost(COMPACT_URL, {}).then(function (result) {
    state.compactBusy = false;
    state.compactStatus = result.ok ? compactResultText(result.body) : errorMessage(result.body);
    showResources();
    fetchResources();
  });
}

export function postCollect() {
  if (sessionToken() === null) {
    state.collectStatus = NO_SESSION_MESSAGE;
    showResources();
    return;
  }
  state.collectBusy = true;
  state.collectStatus = "sampling...";
  showResources();
  sendPost(COLLECT_URL, {}).then(function (result) {
    state.collectBusy = false;
    state.collectStatus = result.ok ? result.body.message : errorMessage(result.body);
    showResources();
    fetchResources();
  });
}

export function postTaskMove(quest, tid, target) {
  var key = quest + "/" + tid;
  if (sessionToken() === null) {
    state.taskMoveStatuses[key] = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  state.taskMoveStatuses[key] = "sending...";
  fetchBoard();
  sendPost(taskMoveUrl(quest, tid), { to: target }).then(function (result) {
    if (result.ok) {
      delete state.taskMoveStatuses[key];
    } else {
      state.taskMoveStatuses[key] = errorMessage(result.body);
    }
    fetchBoard();
  });
}

export function postTaskDiscard(quest, tid, action, payload) {
  var key = quest + "/" + tid;
  if (sessionToken() === null) {
    state.taskDiscardStatuses[key] = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  state.taskDiscardStatuses[key] = "sending...";
  fetchBoard();
  sendPost("/api/quests/" + quest + "/tasks/" + tid + "/" + action, payload).then(function (result) {
    if (result.ok) {
      delete state.taskDiscardStatuses[key];
    } else {
      state.taskDiscardStatuses[key] = errorMessage(result.body);
    }
    fetchBoard();
  });
}

export function postBaseAction(repo, action) {
  if (sessionToken() === null) {
    state.baseStatuses[repo] = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  state.baseStatuses[repo] = "sending...";
  fetchBoard();
  sendPost("/api/bases/" + repo + "/" + action, {}).then(function (result) {
    if (result.ok) {
      delete state.baseStatuses[repo];
    } else {
      state.baseStatuses[repo] = errorMessage(result.body);
    }
    fetchBoard();
  });
}

export function postPrAction(location, ref, action, payload) {
  var key = location + "|" + ref;
  if (sessionToken() === null) {
    state.prStatuses[key] = NO_SESSION_MESSAGE;
    fetchBoard();
    return;
  }
  state.prBusy[key] = true;
  state.prStatuses[key] = "sending...";
  fetchBoard();
  sendPost(prUrl(ref, action), payload).then(function (result) {
    delete state.prBusy[key];
    if (result.ok) {
      delete state.prBlockOpen[key];
      delete state.prRelinkOpen[key];
      delete state.prRelinkDrafts[key];
      delete state.prDrafts[key];
      delete state.prStatuses[key];
    } else {
      state.prStatuses[key] = errorMessage(result.body);
    }
    fetchBoard();
  });
}
