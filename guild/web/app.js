import { TOKEN_HASH_PATTERN, refreshToken } from "./js/session.js";
import { state } from "./js/state.js";
import { textEl } from "./js/dom.js";
import { closeRowMenus } from "./js/menus.js";
import { fetchAnsweredAsks, renderAnsweredAsks } from "./js/asks.js";
import { fetchResources } from "./js/resources.js";
import { setBoardRefresh } from "./js/refresh.js";
import { REFRESH_INTERVAL_MS, fetchBoard, pollBoard, showStateScreen } from "./js/board.js";

setBoardRefresh(fetchBoard);

document.addEventListener("DOMContentLoaded", function () {
  document.addEventListener("click", function (event) {
    closeRowMenus(event.target, false);
  }, true);
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape") {
      closeRowMenus(null, true);
    }
  });
  window.addEventListener("hashchange", function () {
    if (TOKEN_HASH_PATTERN.test(window.location.hash)) {
      refreshToken();
      fetchResources();
    }
    fetchBoard();
  });
  document.getElementById("state-filter").addEventListener("change", function (event) {
    state.stateFilter = event.target.value;
    fetchBoard();
  });
  showStateScreen(textEl("span", "loading…"));
  renderAnsweredAsks();
  fetchAnsweredAsks();
  fetchBoard();
  fetchResources();
  setInterval(pollBoard, REFRESH_INTERVAL_MS);
  setInterval(fetchResources, REFRESH_INTERVAL_MS);
});
