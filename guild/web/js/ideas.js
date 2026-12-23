import { sessionToken } from "./session.js";
import { state } from "./state.js";
import { appendAll, classedText, clear, datesAge, el, option, textEl } from "./dom.js";
import { explain } from "./tooltips.js";
import { NO_SESSION_MESSAGE, errorMessage, sendPost } from "./api.js";
import { confirmDialog, renderRowMenu } from "./menus.js";
import { refreshBoard } from "./refresh.js";

function ideaPayload(draft) {
  return {
    title: draft.title,
    description: draft.description,
    requester: draft.requester === "" ? null : draft.requester,
    deadline: draft.deadline === "" ? null : draft.deadline,
    project: draft.project === "" ? null : draft.project,
  };
}

function postIdea(url, payload, key, onSuccess) {
  if (sessionToken() === null) {
    state.ideaStatuses[key] = NO_SESSION_MESSAGE;
    refreshBoard();
    return;
  }
  state.ideaBusy[key] = true;
  state.ideaStatuses[key] = "sending...";
  refreshBoard();
  sendPost(url, payload).then(function (result) {
    delete state.ideaBusy[key];
    state.ideaStatuses[key] = result.ok ? "" : errorMessage(result.body);
    if (result.ok) {
      onSuccess(result.body);
    }
    refreshBoard();
  });
}

function ideaInput(draft, key, field, type, placeholder, disabled) {
  var input = el("input");
  input.dataset.focusKey = "idea-" + key + "-" + field;
  input.type = type;
  input.className = "block-reason idea-" + field;
  input.placeholder = placeholder;
  input.value = draft[field];
  input.disabled = disabled;
  input.addEventListener("input", function () {
    draft[field] = input.value;
  });
  return input;
}

function ideaDescriptionArea(draft, key, disabled) {
  var area = el("textarea");
  area.dataset.focusKey = "idea-" + key + "-description";
  area.rows = 3;
  area.className = "answer-field idea-description";
  area.placeholder = "description";
  area.value = draft.description;
  area.disabled = disabled;
  area.addEventListener("input", function () {
    draft.description = area.value;
  });
  return area;
}

function ideaProjectSelect(draft, projectNames, disabled) {
  var select = el("select");
  [""].concat(projectNames).forEach(function (name) {
    var node = option(name);
    if (name === "") {
      node.textContent = "no project";
    }
    select.appendChild(node);
  });
  select.value = draft.project;
  select.disabled = disabled;
  select.addEventListener("change", function () {
    draft.project = select.value;
  });
  return select;
}

function renderIdeaFields(draft, key, projectNames, busy) {
  var fields = el("div");
  fields.className = "notice-actions idea-fields";
  fields.appendChild(ideaInput(draft, key, "title", "text", "title", busy));
  fields.appendChild(ideaDescriptionArea(draft, key, busy));
  fields.appendChild(ideaInput(draft, key, "requester", "text", "requester (optional)", busy));
  fields.appendChild(ideaInput(draft, key, "deadline", "text", "deadline YYYY-MM-DD", busy));
  fields.appendChild(ideaProjectSelect(draft, projectNames, busy));
  return fields;
}

function ideaTextArea(draft, key, placeholder, disabled) {
  var area = el("textarea");
  area.dataset.focusKey = "idea-" + key + "-text";
  area.rows = 4;
  area.className = "answer-field idea-description";
  area.placeholder = placeholder;
  area.value = draft.text;
  area.disabled = disabled;
  area.addEventListener("input", function () {
    draft.text = area.value;
  });
  return area;
}

export function ideaActionButton(label, variant, busy, handler) {
  var button = textEl("button", label);
  button.className = variant;
  button.type = "button";
  button.disabled = busy;
  button.addEventListener("click", handler);
  return button;
}

function renderIdeaForm(projectNames) {
  var busy = state.ideaBusy.new === true;
  var form = el("div");
  form.className = "idea-form";
  form.appendChild(renderIdeaFields(state.ideaForm, "new", projectNames, busy));
  var actions = el("div");
  actions.className = "notice-actions";
  actions.appendChild(
    ideaActionButton("Add idea", "btn-primary", busy, function () {
      postIdea("/api/ideas/create", ideaPayload(state.ideaForm), "new", function () {
        state.ideaForm = { title: "", description: "", requester: "", deadline: "", project: "" };
      });
    })
  );
  actions.appendChild(classedText("span", state.ideaStatuses.new || "", "ask-status"));
  form.appendChild(actions);
  return form;
}

function ideaMeta(idea) {
  var parts = [];
  if (idea.project !== null) {
    parts.push(idea.project);
  }
  if (idea.requester !== null) {
    parts.push("from " + idea.requester);
  }
  if (idea.deadline !== null) {
    parts.push("due " + idea.deadline + (idea.overdue ? " (overdue)" : ""));
  }
  if (idea.dates) {
    parts.push(datesAge(idea.dates));
  }
  return parts.join(" · ");
}

export function ideaSummary(idea) {
  return "#" + idea.id + " " + idea.title;
}

function ideaPartyLabel(party) {
  return party.state === "closed" ? party.name + " (closed)" : party.name;
}

function ideaAdventurerLabel(adventurer) {
  var label = "adventurer " + adventurer.id;
  return adventurer.state === "active" ? label : label + " (" + adventurer.state + ")";
}

function renderIdeaHolder(idea, label, unlinkPayload, hasPrs, busy) {
  var item = el("span");
  item.className = "idea-party";
  var text = textEl("span", label);
  item.appendChild(text);
  if (hasPrs) {
    explain(text, "ui", "ideaLinkedForGood");
    return item;
  }
  item.appendChild(
    ideaActionButton("Unlink", "btn-danger", busy, function () {
      postIdea("/api/ideas/" + idea.id + "/unlink", unlinkPayload, idea.id, function () {});
    })
  );
  return item;
}

function ideaHolderChoices(idea, partyNames, adventurerIds) {
  var linkedParties = idea.parties.map(function (party) {
    return party.name;
  });
  var linkedAdventurers = idea.adventurers.map(function (adventurer) {
    return adventurer.id;
  });
  var parties = partyNames
    .filter(function (name) {
      return linkedParties.indexOf(name) === -1;
    })
    .map(function (name) {
      return { value: "party:" + name, label: name };
    });
  var adventurers = adventurerIds
    .filter(function (id) {
      return linkedAdventurers.indexOf(id) === -1;
    })
    .map(function (id) {
      return { value: "adventurer:" + id, label: "adventurer " + id };
    });
  return parties.concat(adventurers);
}

function renderIdeaLinkSelect(idea, choices, busy) {
  var select = el("select");
  select.dataset.focusKey = "idea-" + idea.id + "-link";
  choices.forEach(function (choice) {
    var opt = option(choice.value);
    opt.textContent = choice.label;
    select.appendChild(opt);
  });
  var values = choices.map(function (choice) {
    return choice.value;
  });
  if (values.indexOf(state.ideaLinkChoices[idea.id]) !== -1) {
    select.value = state.ideaLinkChoices[idea.id];
  }
  select.disabled = busy || choices.length === 0;
  select.addEventListener("change", function () {
    state.ideaLinkChoices[idea.id] = select.value;
  });
  return select;
}

function ideaLinkPayload(choice) {
  var separator = choice.indexOf(":");
  var kind = choice.slice(0, separator);
  var holder = choice.slice(separator + 1);
  return kind === "adventurer" ? { adventurer: Number(holder) } : { party: holder };
}

function renderIdeaLinks(idea, partyNames, adventurerIds) {
  var busy = state.ideaBusy[idea.id] === true;
  var links = el("div");
  links.className = "notice-actions idea-links";
  var linked = idea.parties.length + idea.adventurers.length;
  if (linked > 0) {
    links.appendChild(textEl("span", "worked by:"));
  }
  if (linked === 0) {
    links.appendChild(classedText("span", "not linked yet", "muted"));
  }
  appendAll(
    links,
    idea.parties.map(function (party) {
      return renderIdeaHolder(idea, ideaPartyLabel(party), { party: party.name }, party.has_prs, busy);
    })
  );
  appendAll(
    links,
    idea.adventurers.map(function (adventurer) {
      return renderIdeaHolder(
        idea,
        ideaAdventurerLabel(adventurer),
        { adventurer: adventurer.id },
        adventurer.has_prs,
        busy
      );
    })
  );
  var select = renderIdeaLinkSelect(idea, ideaHolderChoices(idea, partyNames, adventurerIds), busy);
  links.appendChild(select);
  links.appendChild(
    ideaActionButton("Link", "btn-primary", select.disabled, function () {
      var choice = state.ideaLinkChoices[idea.id] || select.value;
      postIdea("/api/ideas/" + idea.id + "/link", ideaLinkPayload(choice), idea.id, function () {
        delete state.ideaLinkChoices[idea.id];
      });
    })
  );
  return links;
}

function exportIdea(idea) {
  var destination = state.ideaExportDraft.destination;
  postIdea("/api/ideas/export", { ids: [idea.id], destination: destination }, "transfer", function (body) {
    state.ideaNotes.transfer = body.message;
  });
}

export function ideaDeleteItem(idea, busy) {
  return {
    label: "Delete",
    danger: true,
    disabled: busy,
    handler: function () {
      confirmDialog({
        title: "Delete idea #" + idea.id,
        message: "Delete idea #" + idea.id + " " + idea.title + ".",
        askReason: false,
        askForce: false,
        confirmLabel: "Delete",
        onConfirm: function () {
          postIdea("/api/ideas/" + idea.id + "/delete", {}, idea.id, function () {});
        },
      });
    },
  };
}

function renderIdeaView(article, idea, partyNames, adventurerIds) {
  var busy = state.ideaBusy[idea.id] === true;
  article.appendChild(textEl("h3", "#" + idea.id + " " + idea.title));
  article.appendChild(classedText("p", ideaMeta(idea), "muted"));
  article.appendChild(classedText("p", idea.description, "idea-description"));
  article.appendChild(renderIdeaLinks(idea, partyNames, adventurerIds));
  var actions = el("div");
  actions.className = "notice-actions";
  actions.appendChild(
    ideaActionButton("Edit", "", busy, function () {
      state.ideaDrafts[idea.id] = {
        title: idea.title,
        description: idea.description,
        requester: idea.requester === null ? "" : idea.requester,
        deadline: idea.deadline === null ? "" : idea.deadline,
        project: idea.project === null ? "" : idea.project,
      };
      refreshBoard();
    })
  );
  actions.appendChild(
    renderRowMenu("idea|" + idea.id, [
      {
        label: "Export",
        danger: false,
        disabled: busy,
        handler: function () {
          exportIdea(idea);
        },
      },
      ideaDeleteItem(idea, busy),
    ])
  );
  actions.appendChild(classedText("span", state.ideaStatuses[idea.id] || "", "ask-status"));
  article.appendChild(actions);
}

function renderIdeaEdit(article, idea, projectNames) {
  var draft = state.ideaDrafts[idea.id];
  var busy = state.ideaBusy[idea.id] === true;
  article.appendChild(renderIdeaFields(draft, idea.id, projectNames, busy));
  var actions = el("div");
  actions.className = "notice-actions";
  actions.appendChild(
    ideaActionButton("Save", "btn-primary", busy, function () {
      postIdea("/api/ideas/" + idea.id + "/edit", ideaPayload(draft), idea.id, function () {
        delete state.ideaDrafts[idea.id];
      });
    })
  );
  actions.appendChild(
    ideaActionButton("Cancel", "", busy, function () {
      delete state.ideaDrafts[idea.id];
      refreshBoard();
    })
  );
  actions.appendChild(classedText("span", state.ideaStatuses[idea.id] || "", "ask-status"));
  article.appendChild(actions);
}

function renderIdea(idea, projectNames, partyNames, adventurerIds) {
  var article = el("article");
  article.className = idea.overdue ? "card idea idea-overdue" : "card idea";
  if (state.ideaDrafts[idea.id] === undefined) {
    renderIdeaView(article, idea, partyNames, adventurerIds);
    return article;
  }
  renderIdeaEdit(article, idea, projectNames);
  return article;
}

function renderExportedIdea(idea) {
  var busy = state.ideaBusy[idea.id] === true;
  var article = el("article");
  article.className = "card idea";
  article.appendChild(textEl("h3", "#" + idea.id + " " + idea.title));
  article.appendChild(classedText("p", "exported to " + idea.exported_to + " · " + ideaMeta(idea), "muted"));
  var actions = el("div");
  actions.className = "notice-actions";
  actions.appendChild(
    ideaActionButton("Unexport", "", busy, function () {
      postIdea("/api/ideas/" + idea.id + "/unexport", {}, idea.id, function (body) {
        state.ideaNotes.transfer = body.message;
      });
    })
  );
  actions.appendChild(renderRowMenu("idea|" + idea.id, [ideaDeleteItem(idea, busy)]));
  actions.appendChild(classedText("span", state.ideaStatuses[idea.id] || "", "ask-status"));
  article.appendChild(actions);
  return article;
}

function renderExportedIdeas(exportedIdeas) {
  var details = el("details");
  details.className = "ideas-section";
  details.open = state.exportedIdeasOpen;
  details.addEventListener("toggle", function () {
    state.exportedIdeasOpen = details.open;
  });
  var summary = el("summary");
  summary.appendChild(textEl("h3", "exported (" + exportedIdeas.length + ")"));
  details.appendChild(summary);
  appendAll(details, exportedIdeas.map(renderExportedIdea));
  return details;
}

function ideaTransferRow(children) {
  var row = el("div");
  row.className = "notice-actions";
  appendAll(row, children);
  return row;
}

function renderIdeaTransfer(projectNames) {
  var busy = state.ideaBusy.transfer === true;
  var panel = el("div");
  panel.className = "idea-form";
  var exportDraft = state.ideaExportDraft;
  panel.appendChild(
    ideaTransferRow([
      ideaInput(exportDraft, "transfer", "destination", "text", "export destination", busy),
      ideaProjectSelect(exportDraft, projectNames, busy),
      ideaActionButton("Export project", "", busy, function () {
        postIdea(
          "/api/ideas/export-project",
          { project: exportDraft.project, destination: exportDraft.destination },
          "transfer",
          function (body) {
            state.ideaNotes.transfer = body.message;
          }
        );
      }),
    ])
  );
  var importDraft = state.ideaImportDraft;
  panel.appendChild(ideaTextArea(importDraft, "import", "paste an idea export file", busy));
  panel.appendChild(
    ideaTransferRow([
      ideaProjectSelect(importDraft, projectNames, busy),
      ideaActionButton("Import", "", busy, function () {
        var payload = { text: importDraft.text, project: importDraft.project === "" ? null : importDraft.project };
        postIdea("/api/ideas/import", payload, "transfer", function (body) {
          importDraft.text = "";
          state.ideaNotes.transfer = body.message;
        });
      }),
    ])
  );
  var confirmDraft = state.ideaConfirmDraft;
  panel.appendChild(ideaTextArea(confirmDraft, "confirm", "paste an idea receipt file", busy));
  panel.appendChild(
    ideaTransferRow([
      ideaActionButton("Confirm export", "", busy, function () {
        if (!window.confirm("Delete the exported ideas listed in this receipt? This cannot be undone.")) {
          return;
        }
        postIdea("/api/ideas/confirm-export", { text: confirmDraft.text }, "transfer", function (body) {
          confirmDraft.text = "";
          state.ideaNotes.transfer = body.message;
        });
      }),
      classedText("span", state.ideaStatuses.transfer || "", "ask-status"),
    ])
  );
  if (state.ideaNotes.transfer) {
    panel.appendChild(classedText("pre", state.ideaNotes.transfer, "idea-note"));
  }
  return panel;
}

export function renderIdeas(ideas, exportedIdeas, projectNames, partyNames, adventurerIds) {
  var section = document.getElementById("ideas");
  clear(section);
  var details = el("details");
  details.className = "ideas-section";
  details.open = state.ideasOpen;
  details.addEventListener("toggle", function () {
    state.ideasOpen = details.open;
  });
  var summary = el("summary");
  summary.appendChild(textEl("h2", "ideas (" + ideas.length + ")"));
  details.appendChild(summary);
  details.appendChild(renderIdeaForm(projectNames));
  details.appendChild(renderIdeaTransfer(projectNames));
  appendAll(
    details,
    ideas.map(function (idea) {
      return renderIdea(idea, projectNames, partyNames, adventurerIds);
    })
  );
  details.appendChild(renderExportedIdeas(exportedIdeas));
  section.appendChild(details);
}
