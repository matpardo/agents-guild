import { state } from "./state.js";
import { appendAll, classedText, clear, datesAge, el, link, shortLocalDate, textEl } from "./dom.js";
import { explain } from "./tooltips.js";
import { adventurerReviveUrl } from "./api.js";
import { postAdventurerDismiss, postDismissDone, postReviveEntry } from "./actions.js";
import { confirmDialog } from "./menus.js";
import { ideaSummary } from "./ideas.js";
import { renderPrList } from "./prs.js";

export var STOPPED_WITHOUT_REPORT_TEXT = "stopped without report";
export var STALE_GENERATION_TEXT = "stale generation active";

function adventurerMeta(adventurer) {
  var parts = [adventurer.project, adventurer.state];
  if (adventurer.task !== null) {
    parts.push("task " + adventurer.task);
  }
  parts.push(adventurer.live ? "live" : "stopped");
  parts.push(datesAge(adventurer.dates));
  return parts.join(" · ");
}

export function renderAdventurerDismiss(adventurer) {
  var actions = el("div");
  actions.className = "notice-actions";
  var button = textEl("button", "Dismiss");
  button.type = "button";
  button.disabled = state.adventurerBusy[adventurer.id] === true;
  button.addEventListener("click", function () {
    postAdventurerDismiss(adventurer.id);
  });
  actions.appendChild(button);
  actions.appendChild(classedText("span", state.adventurerStatuses[adventurer.id] || "", "ask-status"));
  return actions;
}

export function renderAdventurerRevive(adventurer) {
  var actions = el("div");
  actions.className = "notice-actions";
  var button = explain(textEl("button", "Revive"), "ui", "reviveAdventurer");
  button.type = "button";
  button.disabled = state.adventurerReviveBusy[adventurer.id] === true;
  button.addEventListener("click", function () {
    postReviveEntry(
      adventurerReviveUrl(adventurer.id),
      state.adventurerReviveStatuses,
      state.adventurerReviveBusy,
      adventurer.id
    );
  });
  actions.appendChild(button);
  actions.appendChild(classedText("span", state.adventurerReviveStatuses[adventurer.id] || "", "ask-status"));
  return actions;
}

function adventurerStateClass(adventurer) {
  if (adventurer.stopped_without_report) {
    return " is-blocked";
  }
  return adventurer.state === "done" ? " is-ready" : "";
}

export function renderOutputs(outputs) {
  if (outputs.files.length === 0) {
    return null;
  }
  var details = el("details");
  details.className = "outputs";
  details.appendChild(textEl("summary", "outputs (" + outputs.files.length + ")"));
  details.appendChild(classedText("p", outputs.dir, "muted outputs-dir"));
  var list = el("ul");
  appendAll(
    list,
    outputs.files.map(function (file) {
      return textEl("li", file.name);
    })
  );
  details.appendChild(list);
  return details;
}

function renderAdventurer(adventurer) {
  var article = el("article");
  article.className = "card adventurer" + adventurerStateClass(adventurer);
  article.appendChild(textEl("h3", "adventurer " + adventurer.id + " " + adventurer.job));
  var meta = classedText("p", adventurerMeta(adventurer), "muted");
  meta.title = adventurer.dates;
  article.appendChild(meta);
  if (adventurer.reason !== null) {
    article.appendChild(explain(textEl("p", "reason: " + adventurer.reason), "ui", "bindingReason"));
  }
  if (adventurer.stopped_without_report) {
    article.appendChild(classedText("span", STOPPED_WITHOUT_REPORT_TEXT, "pill stopped-without-report"));
  }
  if (adventurer.revivable) {
    article.appendChild(renderAdventurerRevive(adventurer));
  }
  if (adventurer.ideas.length > 0) {
    article.appendChild(textEl("p", "ideas: " + adventurer.ideas.map(ideaSummary).join(", ")));
  }
  if (adventurer.state === "done") {
    article.appendChild(textEl("p", "pending: " + adventurer.pending));
    article.appendChild(renderAdventurerDismiss(adventurer));
  }
  var prs = renderPrList(adventurer.prs);
  if (prs) {
    article.appendChild(prs);
  }
  var outputs = renderOutputs(adventurer.outputs);
  if (outputs) {
    article.appendChild(outputs);
  }
  return article;
}

var NOTHING_PENDING = /^none\b/i;

function renderDoneAdventurersHead(done, pendingCount) {
  var head = el("div");
  head.className = "section-head";
  head.appendChild(textEl("h2", "done adventurers (" + done.length + ")"));
  var actions = el("div");
  actions.className = "notice-actions";
  var button = textEl("button", "Dismiss all");
  button.type = "button";
  button.disabled = state.dismissDoneBusy;
  button.addEventListener("click", function () {
    confirmDialog({
      title: "Dismiss " + done.length + " done adventurers",
      message: pendingCount + " of them left something pending. Their reports stay in guild adventurers <id>.",
      askReason: false,
      askForce: false,
      confirmLabel: "Dismiss all",
      onConfirm: function () {
        postDismissDone(
          done.map(function (adventurer) {
            return adventurer.id;
          })
        );
      },
    });
  });
  actions.appendChild(button);
  actions.appendChild(classedText("span", state.dismissDoneStatus, "ask-status"));
  head.appendChild(actions);
  return head;
}

export function renderDoneAdventurers(adventurers) {
  var section = document.getElementById("done-adventurers");
  clear(section);
  var done = adventurers.filter(function (adventurer) {
    return adventurer.state === "done";
  });
  if (done.length === 0) {
    return;
  }
  var withPending = done.filter(function (adventurer) {
    return !NOTHING_PENDING.test(adventurer.pending);
  });
  section.appendChild(renderDoneAdventurersHead(done, withPending.length));
  var idle = done.filter(function (adventurer) {
    return NOTHING_PENDING.test(adventurer.pending);
  });
  appendAll(section, withPending.map(renderDoneAdventurerRow));
  if (idle.length === 0) {
    return;
  }
  var details = el("details");
  details.open = state.doneAdventurersIdleOpen;
  details.addEventListener("toggle", function () {
    state.doneAdventurersIdleOpen = details.open;
  });
  details.appendChild(textEl("summary", idle.length + " with nothing pending"));
  appendAll(details, idle.map(renderDoneAdventurerRow));
  section.appendChild(details);
}

function renderDoneAdventurerRow(adventurer) {
  var row = el("div");
  row.className = "done-adventurer";
  row.appendChild(textEl("strong", "adventurer " + adventurer.id + " " + adventurer.job));
  row.appendChild(classedText("span", "pending: " + adventurer.pending, "muted"));
  row.appendChild(renderAdventurerDismiss(adventurer));
  return row;
}

export function renderAdventurers(adventurers) {
  var section = document.getElementById("adventurers");
  clear(section);
  if (adventurers.length === 0) {
    return;
  }
  section.appendChild(textEl("h2", "adventurers (" + adventurers.length + ")"));
  appendAll(section, adventurers.map(renderAdventurer));
}

function healthJobMeta(job) {
  var parts = [job.project, job.state, "every " + job.every];
  parts.push("last done " + (job.last_done === null ? "never" : job.last_done));
  return parts.join(" \u00b7 ");
}

function renderHealthJob(job) {
  var article = el("article");
  article.className = "card health-job";
  article.appendChild(textEl("h3", job.name));
  article.appendChild(classedText("p", healthJobMeta(job), "muted"));
  if (job.state === "due") {
    article.appendChild(classedText("code", job.launch, "launch-command"));
  }
  return article;
}

export function renderHealthJobs(jobs) {
  var section = document.getElementById("health-jobs");
  clear(section);
  var pending = jobs.filter(function (job) {
    return job.state !== "ok";
  });
  if (pending.length === 0) {
    return;
  }
  section.appendChild(textEl("h2", "health jobs (" + pending.length + ")"));
  appendAll(section, pending.map(renderHealthJob));
}

function soloNextRun(player) {
  if (player.next_run_at !== null) {
    return shortLocalDate(player.next_run_at);
  }
  return player.state === "due" ? "next tick" : "none";
}

function soloPlayerMeta(player) {
  var state = player.state;
  if (player.stalled_adventurer !== null) {
    state += ": session gone, run guild adventurer dismiss " + player.stalled_adventurer;
  } else if (player.retry_at !== null) {
    state += ": same trigger";
  } else if (player.waits_on.length > 0) {
    state += ": waits on " + player.waits_on.join(", ");
  }
  var parts = [player.class, player.repo, state, "on " + player.schedule, player.trigger === null ? "no trigger" : player.trigger];
  if (player.retry_after !== null) {
    parts.push("retry after " + player.retry_after);
  }
  parts.push("next run " + soloNextRun(player));
  parts.push("last done " + (player.last_done === null ? "never" : shortLocalDate(player.last_done)));
  parts.push("last pending " + (player.last_pending === null ? "none" : player.last_pending));
  return parts.join(" \u00b7 ");
}

function renderSoloToMerge(entries) {
  var list = el("div");
  list.className = "solo-to-merge";
  list.appendChild(classedText("p", "to merge", "muted"));
  appendAll(
    list,
    entries.map(function (entry) {
      var row = el("p");
      row.appendChild(link(entry.url, entry.ref));
      row.appendChild(textEl("span", " " + entry.title));
      return row;
    })
  );
  return list;
}

function renderSoloPlayer(player) {
  var article = el("article");
  article.className = "card solo-player";
  article.appendChild(textEl("h3", player.name));
  article.appendChild(classedText("p", soloPlayerMeta(player), "muted"));
  if (player.state === "due" || player.state === "idle" || player.state === "paused") {
    article.appendChild(classedText("code", player.launch, "launch-command"));
  }
  if (player.to_merge.length > 0) {
    article.appendChild(renderSoloToMerge(player.to_merge));
  }
  if (player.runs.length > 0) {
    article.appendChild(renderSoloRuns(player.runs));
  }
  return article;
}

function soloRunLine(run) {
  var parts = [shortLocalDate(run.started_at), run.state];
  if (run.duration !== null) {
    parts.push(Math.round(run.duration / 60) + "m");
  }
  if (run.pending !== null) {
    parts.push(run.pending);
  }
  if (run.prs.length > 0) {
    parts.push(
      "PRs: " +
        run.prs
          .map(function (pr) {
            return pr.ref + " " + pr.lifecycle;
          })
          .join(", ")
    );
  }
  return parts.join(" \u00b7 ");
}

function renderSoloRuns(runs) {
  var details = el("details");
  details.appendChild(textEl("summary", "runs (" + runs.length + ")"));
  appendAll(
    details,
    runs.map(function (run) {
      return classedText("p", soloRunLine(run), "muted");
    })
  );
  return details;
}

function soloChannelLine(message) {
  var who = message.class === "" ? message.name : message.name + " [" + message.class + "]";
  return classedText("p", shortLocalDate(message.ts) + " \u00b7 " + who + " \u00b7 " + message.text, "solo-message");
}

export function soloProjectNames(players) {
  var names = [];
  players.forEach(function (player) {
    if (names.indexOf(player.project) === -1) {
      names.push(player.project);
    }
  });
  return names.sort();
}

function renderSoloPanel(project, players, channel) {
  var panel = el("div");
  panel.className = "solo-project";
  panel.role = "tabpanel";
  appendAll(
    panel,
    players
      .filter(function (player) {
        return player.project === project;
      })
      .map(renderSoloPlayer)
  );
  panel.appendChild(textEl("h3", "channel"));
  var messages = channel.filter(function (message) {
    return message.project === project;
  });
  if (messages.length === 0) {
    panel.appendChild(classedText("p", "no messages yet", "muted"));
  }
  appendAll(panel, messages.map(soloChannelLine));
  return panel;
}

function renderSoloTabs(names, selected) {
  var bar = el("div");
  bar.className = "solo-tabs";
  bar.role = "tablist";
  appendAll(
    bar,
    names.map(function (name) {
      var tab = textEl("button", name);
      tab.type = "button";
      tab.role = "tab";
      tab.ariaSelected = name === selected ? "true" : "false";
      tab.addEventListener("click", function () {
        window.location.hash = "#solo-players/" + name;
      });
      return tab;
    })
  );
  return bar;
}

export function renderSoloPlayers(players, channel, project) {
  var section = document.getElementById("solo-players");
  clear(section);
  if (players.length === 0) {
    return;
  }
  var names = soloProjectNames(players);
  var selected = names.indexOf(project) === -1 ? names[0] : project;
  section.appendChild(textEl("h2", "solo players (" + players.length + ")"));
  section.appendChild(renderSoloTabs(names, selected));
  section.appendChild(renderSoloPanel(selected, players, channel));
}
