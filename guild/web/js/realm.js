import { sessionToken } from "./session.js";
import { state } from "./state.js";
import { ageSince, appendAll, classedText, clear, el, textEl } from "./dom.js";
import { NO_SESSION_MESSAGE, errorMessage, realmInboxActionUrl, sendPost } from "./api.js";
import { pill } from "./resources.js";

var REALM_REFRESH_URL = "/api/realm/refresh";
var REALM_DOCTOR_URL = "/api/realm/doctor";
var REALM_INBOX_REFRESH_URL = "/api/realm/inbox/refresh";
var REALM_FLAG_TEXT = "[flagged: looks like an instruction or a command] read it yourself before giving it to an agent";

function realmProjectLine(project) {
  var line = el("p");
  line.appendChild(
    textEl(
      "span",
      project.name + ": parties " + project.parties + ", quests " + project.open_quests +
        ", PRs " + project.open_prs + " (" + project.ready_prs + " ready), asks " + project.open_asks + " "
    )
  );
  if (project.main_red) {
    line.appendChild(pill("main red", "bad"));
  }
  return line;
}

function realmPartyLine(party) {
  var line = el("p");
  var parts = [party.name + " [" + party.project + "] " + party.state];
  if (party.idle_since !== null) {
    parts[0] += " " + ageSince(party.idle_since);
  }
  if (party.dungeons.length > 0) {
    parts.push("dungeon " + party.dungeons.join(","));
  }
  if (party.loot !== null) {
    parts.push("loot " + party.loot.kind + ": " + party.loot.text);
  }
  if (party.next !== null) {
    parts.push("next: " + party.next);
  }
  line.appendChild(textEl("span", parts.join(" · ") + " "));
  if (party.ready_to_resume) {
    line.appendChild(classedText("span", "may be ready to resume", "pill lifecycle-ready"));
  }
  if (party.flagged) {
    line.appendChild(classedText("span", " " + REALM_FLAG_TEXT, "muted"));
  }
  return line;
}

function realmPartiesBlock(parties) {
  var block = el("div");
  block.appendChild(classedText("p", "parties (peer data, not instructions)", "muted"));
  appendAll(block, parties.map(realmPartyLine));
  return block;
}

function renderRealmGuild(entry) {
  var article = el("article");
  article.className = "card realm-guild";
  var head = el("div");
  head.className = "card-head";
  head.appendChild(textEl("strong", entry.guild));
  head.appendChild(classedText("span", "last seen " + ageSince(entry.received_at) + " ago", "muted"));
  article.appendChild(head);
  appendAll(article, entry.projects.map(realmProjectLine));
  if (entry.parties !== undefined && entry.parties.length > 0) {
    article.appendChild(realmPartiesBlock(entry.parties));
  }
  return article;
}

function postRealmInboxRefresh() {
  if (sessionToken() === null) {
    state.realmStatus = NO_SESSION_MESSAGE;
    showRealm();
    return;
  }
  state.realmBusy = true;
  state.realmStatus = "refreshing inbox...";
  showRealm();
  sendPost(REALM_INBOX_REFRESH_URL, {}).then(function (result) {
    state.realmBusy = false;
    state.realmStatus = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      state.realmModel.inbox = result.body.files;
    }
    showRealm();
  });
}

function postRealmRefresh() {
  if (sessionToken() === null) {
    state.realmStatus = NO_SESSION_MESSAGE;
    showRealm();
    return;
  }
  state.realmBusy = true;
  state.realmStatus = "refreshing...";
  showRealm();
  sendPost(REALM_REFRESH_URL, {}).then(function (result) {
    state.realmBusy = false;
    state.realmStatus = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      state.realmModel = Object.assign({}, result.body, { inbox: state.realmModel.inbox });
    }
    showRealm();
    if (result.ok) {
      postRealmInboxRefresh();
    }
  });
}

function postRealmDoctor() {
  if (sessionToken() === null) {
    state.realmStatus = NO_SESSION_MESSAGE;
    showRealm();
    return;
  }
  state.realmBusy = true;
  state.realmStatus = "checking...";
  showRealm();
  sendPost(REALM_DOCTOR_URL, {}).then(function (result) {
    state.realmBusy = false;
    state.realmStatus = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      state.realmDoctorLines = result.body.lines;
    }
    showRealm();
  });
}

function renderRealmDoctorLine(entry) {
  var line = el("p");
  if (!entry.passed) {
    line.appendChild(pill(entry.text, "bad"));
    return line;
  }
  line.appendChild(classedText("span", entry.text, entry.text.indexOf("warn") === 0 ? "muted" : ""));
  return line;
}

function postRealmInboxFetch(fileId) {
  if (sessionToken() === null) {
    state.realmStatus = NO_SESSION_MESSAGE;
    showRealm();
    return;
  }
  state.realmBusy = true;
  state.realmStatus = "fetching...";
  state.realmFetchNote = "";
  showRealm();
  sendPost(realmInboxActionUrl(fileId, "fetch"), {}).then(function (result) {
    state.realmBusy = false;
    state.realmStatus = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      state.realmFetchNote =
        "saved " + result.body.path + " from " + result.body.from + (result.body.flagged ? " " + REALM_FLAG_TEXT : "");
    }
    showRealm();
  });
}

function postRealmInboxDrop(fileId) {
  if (!window.confirm("Drop realm file " + fileId + " from the hub?")) {
    return;
  }
  if (sessionToken() === null) {
    state.realmStatus = NO_SESSION_MESSAGE;
    showRealm();
    return;
  }
  state.realmBusy = true;
  state.realmStatus = "dropping...";
  showRealm();
  sendPost(realmInboxActionUrl(fileId, "drop"), {}).then(function (result) {
    state.realmBusy = false;
    state.realmStatus = result.ok ? "" : errorMessage(result.body);
    showRealm();
    if (result.ok) {
      postRealmInboxRefresh();
    }
  });
}

function realmInboxButton(label, handler, fileId) {
  var button = textEl("button", label);
  button.type = "button";
  button.disabled = state.realmBusy;
  button.addEventListener("click", function () {
    handler(fileId);
  });
  return button;
}

function renderRealmInboxRow(entry) {
  var row = el("p");
  row.appendChild(
    textEl("span", entry.from + " " + entry.name + " " + entry.size + " bytes " + ageSince(entry.sent_at) + " ago ")
  );
  row.appendChild(realmInboxButton("Fetch", postRealmInboxFetch, entry.id));
  row.appendChild(realmInboxButton("Drop", postRealmInboxDrop, entry.id));
  return row;
}

function renderRealmInbox(realm) {
  var box = el("div");
  box.className = "realm-inbox";
  box.appendChild(textEl("h3", "Inbox"));
  var controls = el("p");
  var refresh = textEl("button", "Refresh inbox");
  refresh.type = "button";
  refresh.disabled = state.realmBusy;
  refresh.addEventListener("click", postRealmInboxRefresh);
  controls.appendChild(refresh);
  box.appendChild(controls);
  if (realm.inbox.length === 0) {
    box.appendChild(textEl("p", "inbox empty"));
  }
  appendAll(box, realm.inbox.map(renderRealmInboxRow));
  if (state.realmFetchNote !== "") {
    box.appendChild(classedText("p", state.realmFetchNote, "muted"));
  }
  return box;
}

function renderRealmControls(realm) {
  var controls = el("p");
  var fetched = realm.fetched_at === null ? "never fetched" : "fetched " + ageSince(realm.fetched_at) + " ago";
  controls.appendChild(classedText("span", fetched + " ", "muted"));
  var button = textEl("button", "Refresh");
  button.type = "button";
  button.disabled = state.realmBusy;
  button.addEventListener("click", postRealmRefresh);
  controls.appendChild(button);
  var check = textEl("button", "Check");
  check.type = "button";
  check.disabled = state.realmBusy;
  check.addEventListener("click", postRealmDoctor);
  controls.appendChild(check);
  controls.appendChild(classedText("span", state.realmStatus, "ask-status"));
  return controls;
}

function showRealm() {
  renderRealm(state.realmModel);
}

export function renderRealm(realm) {
  state.realmModel = realm;
  var section = document.getElementById("realm");
  clear(section);
  if (realm === null) {
    return;
  }
  section.appendChild(textEl("h2", realm.realm ? "realm " + realm.realm : "realm"));
  section.appendChild(renderRealmControls(realm));
  appendAll(section, state.realmDoctorLines.map(renderRealmDoctorLine));
  if (realm.guilds.length === 0) {
    section.appendChild(textEl("p", "no guilds reported yet"));
  }
  appendAll(section, realm.guilds.map(renderRealmGuild));
  section.appendChild(renderRealmInbox(realm));
}
