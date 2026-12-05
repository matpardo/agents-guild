const fs = require("fs");
const vm = require("vm");

module.exports = function loadPage(src, ctx) {
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(src, "utf8"), ctx);
};
