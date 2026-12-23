import { state } from "./state.js";
import { appendAll, classedText, clear, datesAge, el, textEl } from "./dom.js";
import { explain } from "./tooltips.js";
import { partyReviveUrl } from "./api.js";
import { renderRowMenu } from "./menus.js";
import { postPartyGoto, postPartyHandoffAction, postPartyParkAction, postPartyStarAction, postReviveEntry, submitPartyGoal, submitPartyPark } from "./actions.js";
import { renderStatusBadge, renderStatusDetail } from "./notices.js";
import { ideaSummary } from "./ideas.js";
import {
  STALE_GENERATION_TEXT,
  STOPPED_WITHOUT_REPORT_TEXT,
  renderAdventurerDismiss,
  renderAdventurerRevive,
  renderOutputs,
} from "./people.js";
import { renderPrList } from "./prs.js";
import { renderPartyDrift, renderQuest } from "./work.js";
import { refreshBoard } from "./refresh.js";

function partyOpen(name) {
  return state.openParties[name] !== false;
}

export function joinInline(items) {
  var line = classedText("span", "", "inline-facts muted");
  items.forEach(function (item, index) {
    if (index > 0) {
      line.appendChild(document.createTextNode(" · "));
    }
    line.appendChild(item);
  });
  return line;
}

function dungeonLine(work) {
  var text = "dungeon: none";
  if (work.dungeons.length > 0) {
    text = "dungeon: " + work.dungeons[0];
    if (work.dungeons.length > 1) {
      text += " +" + (work.dungeons.length - 1);
    }
  }
  if (work.loot !== null) {
    text += " · next loot: " + work.loot.kind + ": " + work.loot.text;
  }
  return text;
}

function renderRoleBadge(raids) {
  var badge = el("span");
  var modifier = raids.length === 0 ? "role-solo" : "role-member";
  explain(badge, "role", modifier.slice("role-".length));
  badge.textContent =
    raids.length === 0
      ? "solo"
      : raids
          .slice()
          .sort(function (a, b) {
            return a.raid < b.raid ? -1 : a.raid > b.raid ? 1 : 0;
          })
          .map(function (raid) {
            return raid.raid;
          })
          .join(", ");
  return badge;
}

export function renderRemainingBadge(remaining) {
  if (remaining.all_done) {
    return explain(textEl("span", "all done"), "ui", "allDone");
  }
  var left = remaining.pending + remaining.extra_prs;
  var badge = textEl("span", left + " left");
  explain(badge, "ui", "remaining");
  var perQuest = remaining.quests
    .map(function (quest) {
      return quest.slug + " " + quest.done + "/" + quest.total;
    })
    .join(", ");
  badge.title = badge.title + (perQuest === "" ? "" : " " + perQuest);
  return badge;
}

function renderPartyHandoffStatus(party) {
  return classedText("span", state.partyHandoffStatuses[party.name] || "", "ask-status");
}

export function renderReviveStarred(parties) {
  var section = document.getElementById("revive-starred");
  clear(section);
  var stopped = parties.filter(function (party) {
    return party.starred && party.revivable;
  });
  if (stopped.length === 0) {
    return;
  }
  section.appendChild(textEl("h2", "revive starred (" + stopped.length + ")"));
  appendAll(
    section,
    stopped.map(function (party) {
      var article = el("article");
      article.className = "card revive-starred";
      article.appendChild(textEl("h3", party.name + " · g" + party.generation));
      article.appendChild(renderStatusBadge(party.status));
      article.appendChild(renderPartyReviveControls(party));
      return article;
    })
  );
}

function renderStoppedParty(party) {
  var row = el("div");
  row.className = "stopped-session";
  row.appendChild(textEl("strong", party.name + " · g" + party.generation));
  if (party.dates !== null) {
    row.appendChild(classedText("span", datesAge(party.dates), "muted"));
  }
  row.appendChild(renderPartyReviveControls(party));
  return row;
}

function renderStoppedAdventurer(adventurer) {
  var row = el("div");
  row.className = "stopped-session";
  row.appendChild(textEl("strong", "adventurer " + adventurer.id + " " + adventurer.job));
  row.appendChild(classedText("span", datesAge(adventurer.dates), "muted"));
  if (adventurer.revivable) {
    row.appendChild(renderAdventurerRevive(adventurer));
  }
  row.appendChild(renderAdventurerDismiss(adventurer));
  return row;
}

export function renderStoppedSessions(parties, adventurers) {
  var section = document.getElementById("stopped-sessions");
  clear(section);
  var stoppedParties = parties.filter(function (party) {
    return party.stopped_without_report && !party.starred;
  });
  var stoppedAdventurers = adventurers.filter(function (adventurer) {
    return adventurer.stopped_without_report;
  });
  var total = stoppedParties.length + stoppedAdventurers.length;
  if (total === 0) {
    return;
  }
  section.appendChild(textEl("h2", "stopped without report (" + total + ")"));
  appendAll(section, stoppedParties.map(renderStoppedParty));
  appendAll(section, stoppedAdventurers.map(renderStoppedAdventurer));
}

export function renderPartyReviveControls(party) {
  var controls = el("span");
  controls.className = "pr-block-controls";
  var button = explain(textEl("button", "Revive"), "ui", "reviveParty");
  button.type = "button";
  button.disabled = state.partyReviveBusy[party.name] === true;
  button.addEventListener("click", function () {
    postReviveEntry(partyReviveUrl(party.name), state.partyReviveStatuses, state.partyReviveBusy, party.name);
  });
  controls.appendChild(button);
  controls.appendChild(classedText("span", state.partyReviveStatuses[party.name] || "", "ask-status"));
  return controls;
}

function partyParkButton(party, label, handler) {
  var button = textEl("button", label);
  button.type = "button";
  button.disabled = state.partyParkBusy[party.name] === true;
  button.addEventListener("click", handler);
  return button;
}

function renderPartyParkInput(party) {
  var input = el("input");
  input.type = "text";
  input.className = "block-reason";
  input.placeholder = "what it waits on";
  input.value = state.partyParkDrafts[party.name] || "";
  input.disabled = state.partyParkBusy[party.name] === true;
  input.dataset.focusKey = "park|" + party.name;
  input.addEventListener("input", function () {
    state.partyParkDrafts[party.name] = input.value;
  });
  return input;
}

function renderPartyParkControls(party) {
  var controls = el("span");
  controls.className = "pr-block-controls";
  if (party.parked === null && state.partyParkOpen[party.name]) {
    controls.appendChild(renderPartyParkInput(party));
    controls.appendChild(
      partyParkButton(party, "Confirm park", function () {
        submitPartyPark(party.name);
      })
    );
  }
  var status = textEl("span", state.partyParkStatuses[party.name] || "");
  status.className = "ask-status";
  controls.appendChild(status);
  return controls;
}

function partyMenuItems(party) {
  var items = [];
  if (party.state === "active" && !party.has_live_leader) {
    items.push({
      label: "Hand off",
      danger: false,
      disabled: state.partyHandoffBusy[party.name] === true,
      handler: function () {
        postPartyHandoffAction(party.name);
      },
    });
  }
  if (party.state === "closed") {
    return items;
  }
  var parkBusy = state.partyParkBusy[party.name] === true;
  if (party.parked !== null) {
    items.push({
      label: "Unpark",
      danger: false,
      disabled: parkBusy,
      handler: function () {
        postPartyParkAction(party.name, "unpark", {});
      },
    });
  } else if (!state.partyParkOpen[party.name]) {
    items.push({
      label: "Park",
      danger: false,
      disabled: parkBusy,
      handler: function () {
        state.partyParkOpen[party.name] = true;
        refreshBoard();
      },
    });
  }
  items.push({
    label: party.starred ? "Unstar" : "Star",
    danger: false,
    disabled: state.partyStarBusy[party.name] === true,
    handler: function () {
      postPartyStarAction(party.name, party.starred ? "unstar" : "star");
    },
  });
  if (!state.partyGoalOpen[party.name]) {
    items.push({
      label: "Edit goal",
      danger: false,
      disabled: state.partyGoalBusy[party.name] === true,
      handler: function () {
        state.partyGoalOpen[party.name] = true;
        state.partyGoalDrafts[party.name] = { goal: party.goal || "", done_when: party.done_when || "" };
        refreshBoard();
      },
    });
  }
  return items;
}

function renderPartyGoalInput(party, field, placeholder) {
  var input = el("input");
  input.type = "text";
  input.className = "block-reason";
  input.placeholder = placeholder;
  input.value = state.partyGoalDrafts[party.name][field];
  input.disabled = state.partyGoalBusy[party.name] === true;
  input.dataset.focusKey = "goal-" + field + "|" + party.name;
  input.addEventListener("input", function () {
    state.partyGoalDrafts[party.name][field] = input.value;
  });
  return input;
}

function renderPartyGoalControls(party) {
  var controls = el("span");
  controls.className = "pr-block-controls";
  if (state.partyGoalOpen[party.name]) {
    controls.appendChild(renderPartyGoalInput(party, "goal", "goal"));
    controls.appendChild(renderPartyGoalInput(party, "done_when", "done when"));
    var save = textEl("button", "Save goal");
    save.type = "button";
    save.disabled = state.partyGoalBusy[party.name] === true;
    save.addEventListener("click", function () {
      submitPartyGoal(party.name);
    });
    controls.appendChild(save);
  }
  var status = textEl("span", state.partyGoalStatuses[party.name] || "");
  status.className = "ask-status";
  controls.appendChild(status);
  return controls;
}

function renderPartyActions(party) {
  var actions = el("div");
  actions.className = "party-actions";
  if (party.revivable) {
    actions.appendChild(renderPartyReviveControls(party));
  }
  actions.appendChild(renderPartyHandoffStatus(party));
  actions.appendChild(renderPartyParkControls(party));
  actions.appendChild(renderPartyGoalControls(party));
  actions.appendChild(classedText("span", state.partyStarStatuses[party.name] || "", "ask-status"));
  return actions;
}

function renderPartyWaits(waits) {
  if (waits.length === 0) {
    return null;
  }
  var line = el("p");
  line.className = "party-waits";
  line.appendChild(textEl("span", "waits on: "));
  waits.forEach(function (wait) {
    var pill = textEl("span", wait.label);
    pill.className = "pill lifecycle-converging";
    pill.dataset.waitKind = wait.kind;
    line.appendChild(explain(pill, "partyWait", wait.kind));
  });
  return line;
}

function renderPartyRecap(recap) {
  if (recap === null) {
    return null;
  }
  var block = el("div");
  block.className = "party-recap";
  block.appendChild(classedText("p", recap.idle_label + " · since you left", "muted"));
  if (recap.ready_to_resume) {
    block.appendChild(classedText("span", "may be ready to resume", "pill lifecycle-ready"));
  }
  if (recap.next !== null) {
    block.appendChild(classedText("p", "next: " + recap.next, "muted"));
  }
  var list = el("ul");
  recap.lines.forEach(function (line) {
    list.appendChild(textEl("li", line));
  });
  if (recap.lines.length === 0) {
    list.appendChild(textEl("li", "nothing changed"));
  }
  block.appendChild(list);
  if (recap.more > 0) {
    block.appendChild(classedText("p", "+" + recap.more + " more", "muted"));
  }
  if (recap.cost.length > 0) {
    var cost = recap.cost.map(function (entry) {
      return entry.ref + ": " + entry.parts.join(", ");
    });
    block.appendChild(classedText("p", "resume cost: " + cost.join("; "), "muted"));
  }
  return block;
}

function partyOrigin(party) {
  var parts = [];
  if (party.dates !== null) {
    parts.push(datesAge(party.dates));
  }
  if (party.from_adventurer !== null) {
    parts.push("from adventurer " + party.from_adventurer);
  }
  if (party.keep) {
    parts.push((party.keep.expired ? "keep expired " : "kept until ") + party.keep.until + ": " + party.keep.reason);
  }
  if (party.reason !== null) {
    parts.push("reason: " + party.reason);
  }
  if (party.goal === null) {
    parts.push("no goal");
  } else {
    parts.push("goal: " + party.goal);
  }
  if (party.done_when !== null) {
    parts.push("done when: " + party.done_when);
  }
  return parts.join(" · ");
}

function tmuxDuplicateText(windows) {
  return "in " + windows.length + " tmux windows: " + windows.map(function (window) {
    return window.target + " (gen " + window.generation + ")";
  }).join(", ");
}

function renderTmuxWindow(party, window, withGeneration) {
  var key = party.name + " " + window.target;
  var text = "tmux " + window.target + (withGeneration ? " (gen " + window.generation + ")" : "");
  var line = explain(textEl("span", text), "ui", "tmuxWindow");
  var button = explain(textEl("button", "go"), "ui", "tmuxGoto");
  button.type = "button";
  button.disabled = state.partyGotoBusy[key] === true;
  button.addEventListener("click", function () {
    postPartyGoto(party.name, window.target);
  });
  line.appendChild(button);
  line.appendChild(classedText("span", state.partyGotoStatuses[key] || "", "ask-status"));
  return line;
}

function renderParty(party) {
  var details = el("details");
  details.className = party.stopped_without_report || party.stale_generation_live || party.tmux_windows.length > 1
      ? "party is-blocked" : "party";
  details.open = partyOpen(party.name);
  details.addEventListener("toggle", function () {
    state.openParties[party.name] = details.open;
  });

  var summary = el("summary");
  summary.appendChild(textEl("strong", party.name));
  summary.appendChild(renderStatusBadge(party.status));
  if (party.stopped_without_report) {
    summary.appendChild(classedText("span", STOPPED_WITHOUT_REPORT_TEXT, "pill stopped-without-report"));
  }
  if (party.stale_generation_live) {
    summary.appendChild(classedText("span", STALE_GENERATION_TEXT, "pill stale-generation"));
  }
  if (party.tmux_windows.length > 1) {
    summary.appendChild(
      explain(classedText("span", tmuxDuplicateText(party.tmux_windows), "pill tmux-duplicate"), "ui", "tmuxDuplicate"),
    );
  }
  var facts = [renderRoleBadge(party.raids), renderRemainingBadge(party.remaining)];
  party.tmux_windows.forEach(function (window) {
    facts.push(renderTmuxWindow(party, window, party.tmux_windows.length > 1));
  });
  if (party.ctx !== null) {
    var ctxSource = party.ctx.source === "configured" ? "" : " (" + party.ctx.source + ")";
    var ctxText = textEl("span", "context " + party.ctx.pct + "% / " + party.ctx.threshold + "%" + ctxSource);
    ctxText.className = party.ctx.high ? "text-warn" : "";
    facts.push(explain(ctxText, "ui", party.ctx.high ? "ctxHigh" : "ctx"));
  }
  facts.push(explain(textEl("span", party.state), "partyState", party.state));
  facts.push(explain(textEl("span", "gen " + party.generation), "ui", "generation"));
  var leaderKey = "noLeader";
  var leaderText = "no leader";
  if (party.leader_session_name) {
    leaderKey = "leader";
    leaderText = party.leader_session_name;
  } else if (party.leader_session_id) {
    leaderKey = "unnamedLeader";
    leaderText = "unnamed session " + party.leader_session_id.slice(0, 8);
  }
  facts.push(explain(textEl("span", leaderText), "ui", leaderKey));
  summary.appendChild(joinInline(facts));
  var menuItems = partyMenuItems(party);
  if (menuItems.length > 0) {
    summary.appendChild(renderRowMenu("party|" + party.name, menuItems));
  }
  details.appendChild(summary);

  var statusDetail = renderStatusDetail(party.status);
  if (statusDetail !== null) {
    details.appendChild(statusDetail);
  }

  var origin = partyOrigin(party);
  if (origin !== null) {
    var originLine = explain(textEl("p", origin), "ui", "bindingReason");
    if (party.dates !== null) {
      originLine.title = originLine.title + " " + party.dates;
    }
    details.appendChild(originLine);
  }

  if (party.quest_order !== null) {
    var orderText = "quest order: " + party.quest_order.current;
    if (party.quest_order.next !== null) {
      orderText += " → " + party.quest_order.next;
    }
    details.appendChild(classedText("p", orderText, "muted"));
  }

  details.appendChild(classedText("p", dungeonLine(party.work), "muted"));

  var partyWaits = renderPartyWaits(party.waits);
  if (partyWaits) {
    details.appendChild(partyWaits);
  }

  var partyRecap = renderPartyRecap(party.recap);
  if (partyRecap) {
    details.appendChild(partyRecap);
  }

  if (party.resume_command !== null) {
    var resumeLine = el("p");
    resumeLine.className = "resume-command";
    resumeLine.appendChild(textEl("span", "resume: "));
    resumeLine.appendChild(textEl("code", party.resume_command));
    details.appendChild(explain(resumeLine, "ui", "resumeCommand"));
  }

  details.appendChild(renderPartyActions(party));

  if (party.caps !== null && party.caps.cap !== null) {
    details.appendChild(explain(textEl("p", "open PRs " + party.caps.open + "/" + party.caps.cap), "ui", "openPrs"));
  }
  if (party.caps !== null && party.caps.wait !== null) {
    details.appendChild(explain(classedText("p", party.caps.wait, "queue-reason"), "ui", "capWait"));
  }
  var partyDrift = renderPartyDrift(party.drift);
  if (partyDrift) {
    details.appendChild(partyDrift);
  }

  if (party.ideas.length > 0) {
    details.appendChild(textEl("p", "ideas: " + party.ideas.map(ideaSummary).join(", ")));
  }

  if (party.followups.length > 0) {
    details.appendChild(textEl("p", "left: " + party.followups.map(function (followup) {
      return followup.slug + " — " + followup.title + " (" + followup.state + ")";
    }).join(", ")));
  }

  var outputs = renderOutputs(party.outputs);
  if (outputs) {
    details.appendChild(outputs);
  }

  appendAll(details, party.quests.map(renderQuest));

  var orphanPrs = renderPrList(party.prs);
  if (orphanPrs) {
    details.appendChild(textEl("h4", "PRs outside active tasks"));
    details.appendChild(orphanPrs);
  }

  if (party.claims.length > 0) {
    var claimsText = party.claims
      .map(function (claim) {
        return claim.dates ? claim.area + " (" + datesAge(claim.dates) + ")" : claim.area;
      })
      .join(", ");
    details.appendChild(explain(textEl("p", "claims: " + claimsText), "ui", "claims"));
  }

  var raidsList = renderRaidMembershipList(party.raids);
  if (raidsList) {
    details.appendChild(textEl("h4", "raids"));
    details.appendChild(raidsList);
  }

  return details;
}

function renderRaidMembership(raid) {
  var item = el("li");
  item.className = "raid";
  item.appendChild(textEl("span", raid.raid));
  return item;
}

function renderRaidMembershipList(raids) {
  if (raids.length === 0) {
    return null;
  }
  var list = el("ul");
  list.className = "raid-list";
  appendAll(list, raids.map(renderRaidMembership));
  return list;
}

export function renderParties(parties) {
  var section = document.getElementById("parties");
  clear(section);
  section.appendChild(textEl("h2", "parties"));
  appendAll(section, parties.map(renderParty));
}
