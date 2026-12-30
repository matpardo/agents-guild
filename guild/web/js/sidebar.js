import { state } from "./state.js";
import { appendAll, classedText, clear, el, plural, textEl } from "./dom.js";
import { ctxHighCount, waitingHumanParties } from "./asks.js";
import { renderStatusBadge, renderStatusDetail } from "./notices.js";
import { STOPPED_WITHOUT_REPORT_TEXT, soloProjectNames } from "./people.js";
import { dungeonNeedsAttention } from "./dungeons.js";
import { joinInline, renderRemainingBadge } from "./parties.js";

var ATTENTION_ORDER = ["waiting-permission", "waiting-ask", "waiting-human", "ctx-high", "waiting-input", "waiting-limit", "stopped-with-work", "working", "waiting-sub-agents", "waiting-background", "queued", "parked", "blocked"];

function attentionRank(row) {
  var key = row.ctxHigh && row.status.name !== "waiting-permission" && row.status.name !== "waiting-ask" ? "ctx-high" : row.status.name;
  var index = ATTENTION_ORDER.indexOf(key);
  return index === -1 ? ATTENTION_ORDER.length : index;
}

function byAttention(left, right) {
  var diff = attentionRank(left) - attentionRank(right);
  if (diff !== 0) {
    return diff;
  }
  if (left.readyToResume !== right.readyToResume) {
    return left.readyToResume ? -1 : 1;
  }
  if (left.idleSince !== null && right.idleSince !== null && left.idleSince !== right.idleSince) {
    return left.idleSince < right.idleSince ? -1 : 1;
  }
  return left.name < right.name ? -1 : left.name > right.name ? 1 : 0;
}

function sidebarRow(party, asks) {
  return {
    name: party.name,
    status: party.status,
    remaining: party.remaining,
    asks: asks.filter(function (ask) {
      return ask.party === party.name;
    }).length,
    ctxHigh: Boolean(party.ctx && party.ctx.high),
    stoppedWithoutReport: Boolean(party.stopped_without_report),
    starred: Boolean(party.starred),
    readyToResume: party.recap !== null && party.recap.ready_to_resume,
    idleSince: party.recap === null ? null : party.recap.since,
  };
}

export function sidebarModel(data) {
  var rows = {};
  data.parties.forEach(function (party) {
    rows[party.name] = sidebarRow(party, data.asks);
  });
  return {
    asks: data.asks.length,
    ready: data.ready_for_you.length,
    review: data.ready_for_review.length,
    blocked: data.blocked.length,
    waitingHuman: waitingHumanParties(data.parties).length,
    ctxHigh: ctxHighCount(data.parties),
    starred: data.parties
      .map(function (party) {
        return rows[party.name];
      })
      .filter(function (row) {
        return row.starred;
      })
      .sort(byAttention),
    raids: data.raids.map(function (raid) {
      return {
        name: raid.name,
        paused: raid.paused,
        members: raid.members
          .filter(function (name) {
            return Object.prototype.hasOwnProperty.call(rows, name);
          })
          .map(function (name) {
            return rows[name];
          })
          .sort(byAttention),
      };
    }),
    parties: data.parties
      .filter(function (party) {
        return party.raids.length === 0;
      })
      .map(function (party) {
        return rows[party.name];
      })
      .sort(byAttention),
    adventurers: data.adventurers.filter(function (adventurer) {
      return adventurer.state === "active";
    }).length,
    soloPlayers: data.solo_players.length,
    soloProjects: soloProjectNames(data.solo_players).map(function (name) {
      return {
        name: name,
        count: data.solo_players.filter(function (player) {
          return player.project === name;
        }).length,
      };
    }),
    ideas: data.ideas.length,
    openQuests: data.quest_boards.reduce(function (total, project) {
      return total + project.open_quests.length;
    }, 0),
    officer: ["act_now", "revive", "finish", "close"].reduce(function (total, bucket) {
      return total + data.officer[bucket].rows.length + data.officer[bucket].more;
    }, 0),
    triage: ["parties", "quests", "ideas", "adventurers", "asks"].reduce(function (total, kind) {
      return total + data.triage[kind].length;
    }, 0),
    dungeons: data.dungeons.filter(function (dungeon) {
      return dungeon.state === "open";
    }).length,
    dungeonsNeedingAttention: data.dungeons.filter(dungeonNeedsAttention).length,
    newNotices: data.new_notice_count,
  };
}

function sidebarLink(hash, label, currentHash) {
  var anchor = textEl("a", label);
  anchor.href = "#" + hash;
  if (hash === currentHash) {
    anchor.ariaCurrent = "page";
  }
  return anchor;
}

function sidebarItem(child) {
  var item = el("li");
  item.appendChild(child);
  return item;
}

function sidebarPartyItem(row, currentHash) {
  var item = el("li");
  if (row.starred) {
    item.appendChild(classedText("span", "★ ", "sidebar-star"));
  }
  item.appendChild(sidebarLink("party/" + row.name, row.name, currentHash));
  var badges = el("div");
  badges.className = "sidebar-badges";
  badges.appendChild(renderStatusBadge(row.status));
  if (row.stoppedWithoutReport) {
    badges.appendChild(classedText("span", STOPPED_WITHOUT_REPORT_TEXT, "pill stopped-without-report"));
  }
  var sidebarFacts = [];
  if (row.asks > 0) {
    sidebarFacts.push(textEl("span", plural(row.asks, "ask", "asks")));
  }
  sidebarFacts.push(renderRemainingBadge(row.remaining));
  badges.appendChild(joinInline(sidebarFacts));
  item.appendChild(badges);
  var statusDetail = renderStatusDetail(row.status);
  if (statusDetail !== null) {
    item.appendChild(statusDetail);
  }
  return item;
}

function sidebarPartyList(rows, currentHash) {
  var list = el("ul");
  appendAll(
    list,
    rows.map(function (row) {
      return sidebarPartyItem(row, currentHash);
    })
  );
  return list;
}

function sidebarRaidGroup(raid, currentHash) {
  var group = el("li");
  group.className = "sidebar-group";
  var head = el("h3");
  head.appendChild(sidebarLink("raid/" + raid.name, "raid " + raid.name, currentHash));
  if (raid.paused) {
    head.appendChild(classedText("span", " paused", "muted"));
  }
  if (raid.members.length > 0) {
    head.appendChild(renderStatusBadge(raid.members[0].status));
  }
  group.appendChild(head);
  group.appendChild(sidebarPartyList(raid.members, currentHash));
  return group;
}

function needsCount(count, singular, pluralForm, type) {
  return classedText("span", plural(count, singular, pluralForm), "pill needs-" + type);
}

function sidebarNeedsCounts(model) {
  var counts = el("div");
  counts.className = "sidebar-badges";
  var buckets = [
    [model.asks, "ask", "asks", "asks"],
    [model.ready, "ready", "ready", "ready"],
    [model.review, "review", "review", "review"],
    [model.blocked, "blocked", "blocked", "blocked"],
    [model.waitingHuman, "waiting human", "waiting human", "waiting-human"],
    [model.ctxHigh, "context high", "context high", "ctx-high"],
  ];
  appendAll(
    counts,
    buckets
      .filter(function (bucket) {
        return bucket[0] > 0;
      })
      .map(function (bucket) {
        return needsCount(bucket[0], bucket[1], bucket[2], bucket[3]);
      })
  );
  return counts;
}

function sidebarSoloMenu(model, currentHash) {
  var details = el("details");
  details.open = state.soloMenuOpen;
  details.addEventListener("toggle", function () {
    state.soloMenuOpen = details.open;
  });
  var summary = el("summary");
  summary.appendChild(sidebarLink("solo-players", "solo players (" + model.soloPlayers + ")", currentHash));
  details.appendChild(summary);
  var list = el("ul");
  appendAll(
    list,
    model.soloProjects.map(function (project) {
      return sidebarItem(
        sidebarLink("solo-players/" + project.name, project.name + " (" + project.count + ")", currentHash)
      );
    })
  );
  details.appendChild(list);
  return sidebarItem(details);
}

function sidebarDungeons(model, currentHash) {
  var dungeons = sidebarItem(sidebarLink("dungeons", "dungeons (" + model.dungeons + ")", currentHash));
  if (model.dungeonsNeedingAttention > 0) {
    var attention = el("div");
    attention.className = "sidebar-badges";
    attention.appendChild(
      classedText("span", plural(model.dungeonsNeedingAttention, "needs attention", "need attention"), "pill needs-blocked")
    );
    dungeons.appendChild(attention);
  }
  return dungeons;
}

export function renderSidebar(model, currentHash) {
  var nav = document.getElementById("sidebar");
  clear(nav);
  var top = el("ul");
  var needs = sidebarItem(sidebarLink("today", "today", currentHash));
  needs.appendChild(sidebarNeedsCounts(model));
  top.appendChild(needs);
  top.appendChild(sidebarDungeons(model, currentHash));
  top.appendChild(sidebarItem(sidebarLink("adventurers", "adventurers (" + model.adventurers + ")", currentHash)));
  top.appendChild(sidebarSoloMenu(model, currentHash));
  top.appendChild(sidebarItem(sidebarLink("ideas", "ideas (" + model.ideas + ")", currentHash)));
  top.appendChild(sidebarItem(sidebarLink("quests", "quest board (" + model.openQuests + ")", currentHash)));
  top.appendChild(sidebarItem(sidebarLink("officer", "officer (" + model.officer + ")", currentHash)));
  top.appendChild(sidebarItem(sidebarLink("triage", "triage (" + model.triage + ")", currentHash)));
  top.appendChild(sidebarItem(sidebarLink("activity", "activity", currentHash)));
  top.appendChild(sidebarItem(sidebarLink("overview", "overview (" + model.newNotices + " new)", currentHash)));
  top.appendChild(sidebarItem(sidebarLink("move", "move", currentHash)));
  if (model.starred.length > 0) {
    var starred = el("li");
    starred.className = "sidebar-group";
    starred.appendChild(textEl("h3", "★ starred"));
    starred.appendChild(sidebarPartyList(model.starred, currentHash));
    top.appendChild(starred);
  }
  appendAll(
    top,
    model.raids.map(function (raid) {
      return sidebarRaidGroup(raid, currentHash);
    })
  );
  if (model.parties.length > 0) {
    var parties = el("li");
    parties.className = "sidebar-group";
    parties.appendChild(textEl("h3", "parties"));
    parties.appendChild(sidebarPartyList(model.parties, currentHash));
    top.appendChild(parties);
  }
  nav.appendChild(top);
}
