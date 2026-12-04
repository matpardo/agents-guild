(function () {
  "use strict";

  var THEME_KEY = "guild-theme";

  var NEXT_THEME = { dark: "light", light: "guild", guild: "dark" };
  var THEME_ICON = { light: "\u2600", guild: "\u2694", dark: "\u263e" };

  function readTheme() {
    try {
      var stored = window.localStorage.getItem(THEME_KEY);
      return Object.prototype.hasOwnProperty.call(NEXT_THEME, stored) ? stored : "guild";
    } catch (error) {
      return "guild";
    }
  }

  function storeTheme(theme) {
    try {
      window.localStorage.setItem(THEME_KEY, theme);
    } catch (error) {
      console.error(error);
    }
  }

  function showToggle(button, theme) {
    var next = NEXT_THEME[theme];
    button.textContent = THEME_ICON[next];
    button.setAttribute("aria-label", "switch to " + next + " theme");
    button.title = "switch to " + next + " theme";
  }

  document.documentElement.dataset.theme = readTheme();

  document.addEventListener("DOMContentLoaded", function () {
    var button = document.getElementById("theme-toggle");
    button.type = "button";
    showToggle(button, document.documentElement.dataset.theme);
    button.addEventListener("click", function () {
      var next = NEXT_THEME[document.documentElement.dataset.theme];
      document.documentElement.dataset.theme = next;
      storeTheme(next);
      showToggle(button, next);
    });
  });
})();
