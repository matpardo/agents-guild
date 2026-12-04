(function () {
  "use strict";

  var THEME_KEY = "guild-theme";

  function readTheme() {
    try {
      return window.localStorage.getItem(THEME_KEY) === "light" ? "light" : "dark";
    } catch (error) {
      return "dark";
    }
  }

  function storeTheme(theme) {
    try {
      window.localStorage.setItem(THEME_KEY, theme);
    } catch (error) {
      console.error(error);
    }
  }

  function otherTheme(theme) {
    return theme === "light" ? "dark" : "light";
  }

  document.documentElement.dataset.theme = readTheme();

  document.addEventListener("DOMContentLoaded", function () {
    var button = document.getElementById("theme-toggle");
    button.type = "button";
    button.textContent = otherTheme(document.documentElement.dataset.theme);
    button.addEventListener("click", function () {
      var next = otherTheme(document.documentElement.dataset.theme);
      document.documentElement.dataset.theme = next;
      storeTheme(next);
      button.textContent = otherTheme(next);
    });
  });
})();
