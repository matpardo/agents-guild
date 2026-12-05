const fs = require("fs");
const path = require("path");
const vm = require("vm");

module.exports = async function loadPage(src, ctx) {
  vm.createContext(ctx);
  const modules = new Map();
  function load(identifier) {
    if (!modules.has(identifier)) {
      modules.set(identifier, new vm.SourceTextModule(fs.readFileSync(identifier, "utf8"), { context: ctx, identifier }));
    }
    return modules.get(identifier);
  }
  const entry = load(src);
  await entry.link((specifier, referencing) => load(path.resolve(path.dirname(referencing.identifier), specifier)));
  await entry.evaluate();
};
