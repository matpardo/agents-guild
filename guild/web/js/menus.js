import { state } from "./state.js";
import { appendAll, classedText, el, textEl } from "./dom.js";

export var EMPTY_REASON_MESSAGE = "write a reason first";

export function renderRowMenu(key, items) {
  var menu = el("details");
  menu.className = "row-menu";
  menu.open = state.openRowMenu === key;
  menu.addEventListener("toggle", function () {
    if (menu.open) {
      state.openRowMenu = key;
      return;
    }
    if (state.openRowMenu === key) {
      state.openRowMenu = null;
    }
  });
  menu.addEventListener("click", function (event) {
    event.stopPropagation();
  });
  var summary = textEl("summary", "\u22ef");
  summary.ariaLabel = "actions";
  menu.appendChild(summary);
  var list = el("div");
  list.className = "row-menu-list";
  items.forEach(function (item) {
    var button = classedText("button", item.label, item.danger ? "btn-danger" : "");
    button.type = "button";
    button.disabled = item.disabled;
    button.addEventListener("click", function () {
      menu.open = false;
      state.openRowMenu = null;
      item.handler();
    });
    list.appendChild(button);
  });
  menu.appendChild(list);
  return menu;
}

export function closeRowMenus(except, focusSummary) {
  document.querySelectorAll("details.row-menu[open]").forEach(function (menu) {
    if (except !== null && menu.contains(except)) {
      return;
    }
    menu.open = false;
    if (focusSummary) {
      menu.querySelector("summary").focus();
    }
  });
}

export function confirmDialog(options) {
  var dialog = el("dialog");
  dialog.className = "confirm-dialog";
  dialog.appendChild(textEl("h3", options.title));
  dialog.appendChild(textEl("p", options.message));
  var reason = null;
  if (options.askReason) {
    reason = el("input");
    reason.type = "text";
    reason.className = "block-reason";
    reason.placeholder = "reason";
    dialog.appendChild(reason);
  }
  var force = null;
  if (options.askForce) {
    force = el("input");
    force.type = "checkbox";
    var forceLabel = el("label");
    appendAll(forceLabel, [force, textEl("span", "force")]);
    dialog.appendChild(forceLabel);
  }
  var word = null;
  if (options.askWord !== undefined) {
    word = el("input");
    word.type = "text";
    word.placeholder = "type " + options.askWord;
    word.ariaLabel = "type " + options.askWord;
    dialog.appendChild(word);
  }
  var error = classedText("p", "", "ask-status");
  dialog.appendChild(error);
  var actions = el("div");
  actions.className = "confirm-actions";
  var cancel = textEl("button", "Cancel");
  cancel.type = "button";
  cancel.autofocus = true;
  cancel.addEventListener("click", function () {
    dialog.close();
  });
  var confirm = classedText("button", options.confirmLabel, "btn-danger");
  confirm.type = "button";
  confirm.addEventListener("click", function () {
    if (reason !== null && reason.value.trim() === "") {
      error.textContent = EMPTY_REASON_MESSAGE;
      return;
    }
    dialog.close();
    options.onConfirm({
      reason: reason === null ? "" : reason.value,
      force: force !== null && force.checked,
      word: word === null ? "" : word.value,
    });
  });
  appendAll(actions, [cancel, confirm]);
  dialog.appendChild(actions);
  dialog.addEventListener("close", function () {
    document.body.removeChild(dialog);
  });
  document.body.appendChild(dialog);
  dialog.showModal();
}
