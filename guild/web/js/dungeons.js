import { sessionToken } from "./session.js";
import { state } from "./state.js";
import { appendAll, classedText, clear, el, option, plural, textEl } from "./dom.js";
import { NO_SESSION_MESSAGE, errorMessage, sendPost } from "./api.js";
import { ideaActionButton } from "./ideas.js";
import { lootFraction, renderLootAddForm, renderLootSection } from "./loot.js";
import { questFormInput } from "./quest_board.js";
import { partyColorIndex } from "./queues.js";
import { refreshBoard } from "./refresh.js";

var DUNGEON_GLYPHS = {
  done: "✓",
  doing: "▶",
  blocked: "✗",
  waiting: "…",
  todo: "○",
  unknown: "?",
};
var DUNGEON_STATES = ["done", "doing", "blocked", "waiting", "todo", "unknown"];
var DUNGEON_ITEM_STATES = ["todo", "doing", "waiting", "done"];
var DUNGEON_OWNED_KINDS = ["quest", "epic", "task", "pr"];
var DUNGEON_LINK_KINDS = ["quest", "epic", "task", "pr", "card", "item"];

function postDungeon(url, payload, key, onSuccess) {
  if (sessionToken() === null) {
    state.dungeonStatuses[key] = NO_SESSION_MESSAGE;
    refreshBoard();
    return;
  }
  state.dungeonBusy[key] = true;
  state.dungeonStatuses[key] = "sending...";
  refreshBoard();
  sendPost(url, payload).then(function (result) {
    delete state.dungeonBusy[key];
    state.dungeonStatuses[key] = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      onSuccess();
    }
    refreshBoard();
  });
}

function dungeonForm(formKey, fields) {
  if (state.dungeonForms[formKey] === undefined) {
    state.dungeonForms[formKey] = fields;
  }
  return state.dungeonForms[formKey];
}

function dungeonNodeKey(parentKey, node) {
  return parentKey + "/" + node.kind + ":" + node.ref;
}

function dungeonHasNoOwner(node) {
  return node.state !== "done" && DUNGEON_OWNED_KINDS.indexOf(node.kind) !== -1 && node.owner === null;
}

function dungeonOwnerMatches(node) {
  if (state.dungeonOwner === "all") {
    return true;
  }
  if (state.dungeonOwner === "no owner") {
    return dungeonHasNoOwner(node);
  }
  return node.owner !== null && node.owner.split(", ").indexOf(state.dungeonOwner) !== -1;
}

function dungeonStateMatches(node) {
  if (state.dungeonState === "all") {
    return true;
  }
  if (state.dungeonState === "open") {
    return node.state !== "done";
  }
  return node.state === state.dungeonState;
}

function dungeonVisible(node) {
  return (dungeonStateMatches(node) && dungeonOwnerMatches(node)) || node.children.some(dungeonVisible);
}

function dungeonCollectOwners(nodes, owners) {
  nodes.forEach(function (node) {
    if (node.owner !== null) {
      node.owner.split(", ").forEach(function (owner) {
        owners[owner] = true;
      });
    }
    dungeonCollectOwners(node.children, owners);
  });
}

function dungeonCountNodes(nodes, predicate) {
  return nodes.reduce(function (total, node) {
    return total + (predicate(node) ? 1 : 0) + dungeonCountNodes(node.children, predicate);
  }, 0);
}

export function dungeonNeedsAttention(dungeon) {
  return (
    dungeon.state === "open" &&
    (dungeon.counts.no_owner > 0 ||
      dungeonCountNodes(dungeon.nodes, function (node) {
        return node.state === "blocked";
      }) > 0)
  );
}

function dungeonGlyph(stateName) {
  var glyph = classedText("span", DUNGEON_GLYPHS[stateName], "dungeon-glyph dungeon-" + stateName);
  glyph.title = stateName;
  return glyph;
}

function renderDungeonOwner(node) {
  if (node.owner !== null) {
    return classedText("span", node.owner, "pill party-pill party-color-" + partyColorIndex(node.owner));
  }
  if (dungeonHasNoOwner(node)) {
    return classedText("span", "no owner", "pill dungeon-no-owner");
  }
  return null;
}

function renderDungeonProgress(progress) {
  var wrap = classedText("span", progress.done + "/" + progress.total, "dungeon-progress");
  var bar = el("progress");
  bar.className = "dungeon-mini-bar";
  bar.max = progress.total;
  bar.value = progress.done;
  wrap.appendChild(bar);
  return wrap;
}

function renderDungeonAskLink(id) {
  var anchor = textEl("a", "#" + id);
  anchor.href = "#today";
  anchor.title = "open ask #" + id + " in today";
  return anchor;
}

function renderDungeonAsks(ids) {
  var line = textEl("p", "asks: ");
  ids.forEach(function (id) {
    line.appendChild(renderDungeonAskLink(id));
    line.appendChild(document.createTextNode(" "));
  });
  return line;
}

function renderDungeonItemState(slug, node, busy) {
  var select = el("select");
  select.dataset.focusKey = "dungeon-" + slug + "-" + node.ref;
  DUNGEON_ITEM_STATES.forEach(function (name) {
    select.appendChild(option(name));
  });
  select.value = node.state;
  select.disabled = busy;
  select.addEventListener("change", function () {
    postDungeon(
      "/api/dungeons/" + slug + "/set-item",
      { ref: "item:" + node.ref, state: select.value },
      slug,
      function () {}
    );
  });
  return select;
}

function renderDungeonUnlink(dungeon, node, busy) {
  return ideaActionButton("Unlink", "btn-danger", busy, function () {
    postDungeon(
      "/api/dungeons/" + dungeon.slug + "/unlink",
      { ref: node.kind + ":" + node.ref },
      dungeon.slug,
      function () {}
    );
  });
}

function renderDungeonDetail(dungeon, node, depth) {
  var busy = state.dungeonBusy[dungeon.slug] === true;
  var detail = el("div");
  detail.className = "dungeon-detail muted";
  detail.appendChild(textEl("p", "owner: " + (node.owner === null ? "none" : node.owner)));
  if (node.asks.length > 0) {
    detail.appendChild(renderDungeonAsks(node.asks));
  }
  if (node.next_step !== null) {
    detail.appendChild(textEl("p", "next step: " + node.next_step));
  }
  if (node.note !== null) {
    detail.appendChild(textEl("p", "note: " + node.note));
  }
  if (node.added_by !== null) {
    detail.appendChild(textEl("p", "added by " + node.added_by + " at " + node.added_at));
  }
  if (dungeon.state !== "open") {
    return detail;
  }
  var controls = el("div");
  controls.className = "dungeon-controls";
  if (node.kind === "item") {
    controls.appendChild(renderDungeonItemState(dungeon.slug, node, busy));
  }
  if (depth === 0) {
    controls.appendChild(renderDungeonUnlink(dungeon, node, busy));
  }
  detail.appendChild(controls);
  return detail;
}

function renderDungeonLabel(node, onSelect) {
  var label = el("span");
  label.className = "dungeon-label";
  label.appendChild(classedText("span", node.kind, "pill dungeon-kind"));
  var ref = textEl("button", node.ref);
  ref.type = "button";
  ref.className = "dungeon-ref";
  ref.addEventListener("click", onSelect);
  label.appendChild(ref);
  if (node.title !== null && node.title !== node.ref) {
    label.appendChild(classedText("span", node.title, "dungeon-title"));
  }
  var owner = renderDungeonOwner(node);
  if (owner !== null) {
    label.appendChild(owner);
  }
  if (node.progress !== null) {
    label.appendChild(renderDungeonProgress(node.progress));
  }
  if (node.loot.length > 0) {
    label.appendChild(classedText("span", "loot " + lootFraction(node.loot), "pill dungeon-loot"));
  }
  if (node.after !== null) {
    label.appendChild(classedText("span", "after " + node.after, "muted dungeon-after"));
  }
  if (node.next_step !== null) {
    label.appendChild(classedText("span", "waits on " + node.next_step, "muted dungeon-waits"));
  }
  return label;
}

function renderDungeonNode(dungeon, parentKey, node, depth) {
  var key = dungeonNodeKey(parentKey, node);
  var item = el("div");
  item.className = "dungeon-node";
  var row = el("div");
  row.className = "dungeon-row";
  if (node.children.length > 0) {
    var collapsed = state.dungeonCollapsed[key] === true;
    var toggle = textEl("button", collapsed ? "▸" : "▾");
    toggle.type = "button";
    toggle.className = "dungeon-toggle";
    toggle.addEventListener("click", function () {
      state.dungeonCollapsed[key] = !collapsed;
      refreshBoard();
    });
    row.appendChild(toggle);
  }
  row.appendChild(dungeonGlyph(node.state));
  row.appendChild(
    renderDungeonLabel(node, function () {
      state.dungeonSelected = state.dungeonSelected === key ? null : key;
      refreshBoard();
    })
  );
  item.appendChild(row);
  if (state.dungeonSelected === key) {
    item.appendChild(renderDungeonDetail(dungeon, node, depth));
  }
  if (node.children.length > 0 && state.dungeonCollapsed[key] !== true) {
    item.appendChild(renderDungeonNodes(dungeon, key, node.children, depth + 1));
  }
  return item;
}

function renderDungeonNodes(dungeon, parentKey, nodes, depth) {
  var list = el("div");
  list.className = depth === 0 ? "dungeon-tree" : "dungeon-children";
  appendAll(
    list,
    nodes.filter(dungeonVisible).map(function (node) {
      return renderDungeonNode(dungeon, parentKey, node, depth);
    })
  );
  return list;
}

export function dungeonKnownRefs(data) {
  var refs = { quest: {}, epic: {}, task: {}, pr: {} };
  data.quest_boards.forEach(function (board) {
    board.open_quests.forEach(function (quest) {
      refs.quest[quest.slug] = true;
      if (quest.epic !== null) {
        refs.epic[quest.epic] = true;
      }
      quest.tasks.forEach(function (task) {
        refs.task[quest.slug + "/" + task.tid] = true;
      });
    });
    board.free_tasks.forEach(function (group) {
      refs.epic[group.epic] = true;
      group.tasks.forEach(function (task) {
        refs.task[group.epic + "/" + task.tid] = true;
      });
    });
  });
  data.parties.forEach(function (party) {
    party.prs.forEach(function (pr) {
      refs.pr[pr.repo + "#" + pr.number] = true;
    });
    party.quests.forEach(function (quest) {
      refs.quest[quest.slug] = true;
      quest.tasks.forEach(function (task) {
        refs.task[quest.slug + "/" + task.tid] = true;
        task.prs.forEach(function (pr) {
          refs.pr[pr.repo + "#" + pr.number] = true;
        });
      });
    });
  });
  var known = {};
  Object.keys(refs).forEach(function (kind) {
    known[kind] = Object.keys(refs[kind]).sort();
  });
  return known;
}

function renderDungeonRefList(slug, kind, knownRefs) {
  var list = el("datalist");
  list.id = "dungeon-refs-" + slug;
  knownRefs[kind].forEach(function (ref) {
    list.appendChild(option(ref));
  });
  return list;
}

function renderDungeonKindSelect(form, slug, busy) {
  var select = el("select");
  select.dataset.focusKey = "dungeon-link-kind-" + slug;
  DUNGEON_LINK_KINDS.forEach(function (kind) {
    select.appendChild(option(kind));
  });
  select.value = form.kind;
  select.disabled = busy;
  select.addEventListener("change", function () {
    form.kind = select.value;
    form.ref = "";
    refreshBoard();
  });
  return select;
}

function renderDungeonLinkForm(dungeon, knownRefs) {
  var busy = state.dungeonBusy[dungeon.slug] === true;
  var formKey = "link-" + dungeon.slug;
  var form = dungeonForm(formKey, { kind: "quest", ref: "", note: "" });
  var actions = el("div");
  actions.className = "notice-actions";
  actions.appendChild(renderDungeonKindSelect(form, dungeon.slug, busy));
  var refInput = questFormInput(form, formKey, "ref", "ref", busy);
  actions.appendChild(refInput);
  if (knownRefs[form.kind] !== undefined && knownRefs[form.kind].length > 0) {
    var listAttribute = document.createAttribute("list");
    listAttribute.value = "dungeon-refs-" + dungeon.slug;
    refInput.attributes.setNamedItem(listAttribute);
    actions.appendChild(renderDungeonRefList(dungeon.slug, form.kind, knownRefs));
  }
  actions.appendChild(questFormInput(form, formKey, "note", "note (items)", busy));
  actions.appendChild(
    ideaActionButton("Link piece", "btn-primary", busy, function () {
      var payload = { ref: form.kind + ":" + form.ref, note: form.note === "" ? null : form.note };
      postDungeon("/api/dungeons/" + dungeon.slug + "/link", payload, dungeon.slug, function () {
        delete state.dungeonForms[formKey];
      });
    })
  );
  return actions;
}

function dungeonOpenPieces(dungeon) {
  return dungeon.nodes.filter(function (node) {
    return node.state !== "done";
  }).length;
}

function renderDungeonClear(dungeon) {
  var busy = state.dungeonBusy[dungeon.slug] === true;
  return ideaActionButton("Clear dungeon", "btn-danger", busy, function () {
    var open = dungeonOpenPieces(dungeon);
    if (open > 0 && !window.confirm("Clear " + dungeon.slug + " with " + plural(open, "open piece", "open pieces") + "?")) {
      return;
    }
    postDungeon("/api/dungeons/" + dungeon.slug + "/clear", { force: open > 0 }, dungeon.slug, function () {});
  });
}

function renderDungeonBar(counts) {
  var bar = el("progress");
  bar.className = "dungeon-bar";
  bar.max = counts.total;
  bar.value = counts.done;
  return bar;
}

function renderDungeonChips(dungeon) {
  var chips = el("span");
  chips.className = "dungeon-chips";
  DUNGEON_STATES.forEach(function (name) {
    if (dungeon.counts[name] > 0) {
      chips.appendChild(classedText("span", dungeon.counts[name] + " " + name, "pill dungeon-chip dungeon-" + name));
    }
  });
  var noOwner = dungeon.counts.no_owner;
  if (noOwner > 0) {
    chips.appendChild(classedText("span", noOwner + " no owner", "pill dungeon-no-owner"));
  }
  return chips;
}

function renderDungeonHead(dungeon) {
  var expanded = state.dungeonExpanded[dungeon.slug] === true;
  var head = el("div");
  head.className = "dungeon-head";
  var toggle = textEl("button", (expanded ? "▾ " : "▸ ") + dungeon.title);
  toggle.type = "button";
  toggle.className = "dungeon-card-toggle";
  toggle.addEventListener("click", function () {
    state.dungeonExpanded[dungeon.slug] = !expanded;
    refreshBoard();
  });
  head.appendChild(toggle);
  head.appendChild(classedText("span", dungeon.slug + " · " + dungeon.project + " · " + dungeon.state, "muted"));
  head.appendChild(renderDungeonBar(dungeon.counts));
  head.appendChild(
    classedText("span", dungeon.counts.done + "/" + dungeon.counts.total + " done", "muted")
  );
  head.appendChild(renderDungeonChips(dungeon));
  if (dungeon.loot.length > 0) {
    head.appendChild(classedText("span", "loot " + lootFraction(dungeon.loot), "pill dungeon-loot"));
  }
  return head;
}

function renderDungeonLegend() {
  var legend = el("p");
  legend.className = "dungeon-legend muted";
  DUNGEON_STATES.forEach(function (name) {
    var entry = el("span");
    entry.appendChild(dungeonGlyph(name));
    entry.appendChild(document.createTextNode(" " + name));
    legend.appendChild(entry);
  });
  return legend;
}

function renderDungeonVerdict(verdict) {
  var line = el("p");
  line.className = "dungeon-verdict dungeon-verdict-" + verdict.mode;
  line.appendChild(textEl("strong", verdict.mode === "raid" ? "Verdict: raid" : "Verdict: run in parallel"));
  line.appendChild(document.createTextNode(" — " + verdict.reason));
  return line;
}

function renderDungeon(dungeon, owners, knownRefs) {
  var article = el("article");
  article.className = "card dungeon";
  article.appendChild(renderDungeonHead(dungeon));
  if (state.dungeonExpanded[dungeon.slug] === true) {
    article.appendChild(textEl("p", "goal: " + dungeon.goal));
    article.appendChild(textEl("p", "done when: " + dungeon.done_when));
    article.appendChild(renderDungeonVerdict(dungeon.verdict));
    article.appendChild(renderDungeonFilters(owners));
    article.appendChild(renderDungeonLegend());
    article.appendChild(renderDungeonNodes(dungeon, dungeon.slug, dungeon.nodes, 0));
    article.appendChild(renderLootSection(dungeon.loot, "dungeon:" + dungeon.slug, dungeon.state === "open"));
    if (dungeon.state === "open") {
      article.appendChild(renderLootAddForm("dungeon:" + dungeon.slug));
      article.appendChild(renderDungeonLinkForm(dungeon, knownRefs));
      article.appendChild(renderDungeonClear(dungeon));
    }
  }
  article.appendChild(classedText("span", state.dungeonStatuses[dungeon.slug] || "", "ask-status"));
  return article;
}

function dungeonFilterSelect(focusKey, values, current, onChange) {
  var select = el("select");
  select.dataset.focusKey = focusKey;
  values.forEach(function (value) {
    select.appendChild(option(value));
  });
  select.value = current;
  select.addEventListener("change", function () {
    onChange(select.value);
    refreshBoard();
  });
  return select;
}

function renderDungeonFilters(owners) {
  var filters = el("div");
  filters.className = "filters";
  filters.appendChild(
    dungeonFilterSelect("dungeon-state", ["open", "all"].concat(DUNGEON_STATES), state.dungeonState, function (value) {
      state.dungeonState = value;
    })
  );
  filters.appendChild(
    dungeonFilterSelect("dungeon-owner", ["all", "no owner"].concat(owners), state.dungeonOwner, function (value) {
      state.dungeonOwner = value;
    })
  );
  return filters;
}

function renderDungeonAddForm(projectNames) {
  var busy = state.dungeonBusy.add === true;
  var form = dungeonForm("add", { project: "", slug: "", title: "", goal: "", done_when: "" });
  var actions = el("div");
  actions.className = "notice-actions";
  var select = el("select");
  select.dataset.focusKey = "dungeon-add-project";
  projectNames.forEach(function (name) {
    select.appendChild(option(name));
  });
  select.value = form.project || projectNames[0];
  select.disabled = busy;
  select.addEventListener("change", function () {
    form.project = select.value;
  });
  actions.appendChild(select);
  ["slug", "title", "goal", "done_when"].forEach(function (field) {
    actions.appendChild(questFormInput(form, "add", field, field.replace("_", " "), busy));
  });
  actions.appendChild(
    ideaActionButton("Add dungeon", "btn-primary", busy || projectNames.length === 0, function () {
      var payload = {
        project: form.project || projectNames[0],
        slug: form.slug,
        title: form.title,
        goal: form.goal,
        done_when: form.done_when,
      };
      postDungeon("/api/dungeons/add", payload, "add", function () {
        delete state.dungeonForms.add;
      });
    })
  );
  actions.appendChild(classedText("span", state.dungeonStatuses.add || "", "ask-status"));
  return actions;
}

function dungeonDetails(summaryText, isOpen, onToggle) {
  var details = el("details");
  details.open = isOpen;
  details.appendChild(textEl("summary", summaryText));
  details.addEventListener("toggle", function () {
    onToggle(details.open);
  });
  return details;
}

function renderDungeonAddSection(projectNames) {
  var details = dungeonDetails("new dungeon", state.dungeonAddOpen, function (open) {
    state.dungeonAddOpen = open;
  });
  details.appendChild(renderDungeonAddForm(projectNames));
  return details;
}

function renderDungeonSuggestionLine(project, line) {
  var row = el("div");
  row.className = "dungeon-suggestion";
  row.appendChild(classedText("span", line, "muted"));
  row.appendChild(
    ideaActionButton("New dungeon", "btn-primary", false, function () {
      dungeonForm("add", { project: "", slug: "", title: "", goal: "", done_when: "" }).project = project;
      state.dungeonAddOpen = true;
      refreshBoard();
    })
  );
  return row;
}

function renderDungeonSuggestions(suggestions) {
  var count = suggestions.reduce(function (total, suggestion) {
    return total + suggestion.lines.length;
  }, 0);
  var details = dungeonDetails("suggestions (" + count + ")", state.dungeonSuggestionsOpen, function (open) {
    state.dungeonSuggestionsOpen = open;
  });
  suggestions.forEach(function (suggestion) {
    details.appendChild(classedText("p", suggestion.project, "muted"));
    suggestion.lines.forEach(function (line) {
      details.appendChild(renderDungeonSuggestionLine(suggestion.project, line));
    });
  });
  return details;
}

export function renderDungeons(dungeons, projectNames, suggestions, knownRefs) {
  var section = document.getElementById("dungeons");
  clear(section);
  section.appendChild(textEl("h2", "dungeons"));
  section.appendChild(renderDungeonAddSection(projectNames));
  if (suggestions.length > 0) {
    section.appendChild(renderDungeonSuggestions(suggestions));
  }
  var owners = {};
  dungeons.forEach(function (dungeon) {
    dungeonCollectOwners(dungeon.nodes, owners);
  });
  var ownerNames = Object.keys(owners).sort();
  appendAll(
    section,
    dungeons.map(function (dungeon) {
      return renderDungeon(dungeon, ownerNames, knownRefs);
    })
  );
}
