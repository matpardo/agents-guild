const loadPage = require("./web_loader");
const readline = require("readline");
let byId = {};
function mk(tag) {
  const o = { tag, children: [], _text: "", value: "all", options: [], style: {}, dataset: {}, attrs: {},
    classList: { add() {}, remove() {}, toggle() {}, contains() { return false; } } };
  Object.defineProperty(o, "textContent", {
    get() { return o._text + o.children.map((c) => c.textContent).join(" "); },
    set(v) { o._text = v; o.children = []; o.options = []; },
  });
  o.appendChild = (c) => { o.children.push(c); if (tag === "select") o.options.push(c);  return c; };
  o.removeChild = (c) => { o.options = o.options.filter((x) => x !== c); o.children = o.children.filter((x) => x !== c); };
  o.setAttribute = (k, v) => { o.attrs[k] = v; };
  o.attributes = { setNamedItem: (attribute) => { o.attrs[attribute.name] = attribute.value; } };
  o.addEventListener = (n, f) => { (o.h = o.h || {})[n] = f; };
  o.focus = () => {};
  o.showModal = () => { o.open = true; };
  o.close = () => { o.open = false; if (o.h && o.h.close) o.h.close(); };
  Object.defineProperty(o, "id", { get() { return o._id; }, set(v) { o._id = v; byId[v] = o; } });
  Object.defineProperty(o, "firstChild", { get() { return o.children[0] || null; } });
  return o;
}
const SVG_LENGTHTYPE_PX = 5;
function svgLength(relative) {
  let value = 0;
  return {
    get value() { return value; },
    set value(v) { if (relative) throw new Error("NotSupportedError: Could not resolve relative length."); value = v; },
    newValueSpecifiedUnits(unit, v) { if (unit !== SVG_LENGTHTYPE_PX) throw new Error("unexpected unit " + unit); relative = false; value = v; },
  };
}
function svgNode(tag) {
  const o = mk(tag);
  for (const k of ["x", "y", "width", "height"]) o[k] = { baseVal: svgLength(tag === "svg" && (k === "width" || k === "height")) };
  o.classList = { add(c) { o.className = (o.className ? o.className + " " : "") + c; } };
  return o;
}
const geometry = (n) => (n.x ? { x: n.x.baseVal.value, y: n.y.baseVal.value, width: n.width.baseVal.value, height: n.height.baseVal.value } : null);
const tree = (n) => ({ tag: n.tag, className: n.className || "", type: n.type || "", value: n.value, placeholder: n.placeholder || "", title: n.title || "", text: n._text, children: n.children.map(tree), open: n.open === true, checked: n.checked === true, disabled: n.disabled === true, hidden: n.hidden === true, attrs: { list: n.attrs.list, role: n.role, "aria-selected": n.ariaSelected }, geometry: geometry(n), aria: n.ariaLabel || "", id: n._id || "", dataset: n.dataset });
const tick = () => new Promise((resolve) => setImmediate(resolve));
const walk = (n) => [n].concat(...n.children.map(walk));
async function openDetails(root, summaries) {
  for (const node of walk(root)) {
    if (node.tag === "details" && node.children[0] && summaries.includes(node.children[0]._text)) {
      node.open = true;
      node.h.toggle();
      await tick();
      await tick();
    }
  }
}
async function clickButtons(roots, label) {
  for (const node of [].concat(...roots.map(walk))) if (node.tag === "button" && node._text === label) node.h.click();
  await tick();
  await tick();
}
async function changeField(out, key, value) {
  const field = walk(out).find((n) => n.dataset.focusKey === key);
  field.value = value;
  (field.h.change || field.h.input)();
  await tick();
  await tick();
}
async function render({ src, data, hash, outId, mode, responses, open, click, change, actions, steps, token, boardStatus, boardPending, theme }) {
  byId = {};
  const doc = {
    getElementById: (id) => (byId[id] = byId[id] || mk(id.endsWith("-filter") ? "select" : id === "theme-toggle" ? "button" : "div")),
    createElement: mk, createAttribute: (name) => ({ name }), createElementNS: (ns, tag) => svgNode(tag), createTextNode: (t) => { const n = mk("#text"); n._text = t; return n; },
    addEventListener: (n, f) => { doc.h = f; },
    body: mk("body"), documentElement: mk("html"), activeElement: null, querySelector: () => null, querySelectorAll: () => [],
  };
  const intervals = [];
  const clipboardWrites = [];
  const posts = [];
  let storedTheme = null;
  const ctx = { document: doc, window: {}, SVGLength: { SVG_LENGTHTYPE_PX }, location: { hash }, addEventListener(n, f) { ctx.hashchange = f; }, console, Blob: class { constructor(parts) { this.text = parts[0]; } }, ClipboardItem: class { constructor(items) { this.items = items; } },
    navigator: { clipboard: { write: (items) => { clipboardWrites.push(items[0].items); return Promise.resolve(); } } }, setInterval(f) { intervals.push(f); }, setTimeout() {}, sessionStorage: { getItem: () => (token === undefined ? "t" : token || null) },
    localStorage: { getItem: () => theme || null, setItem: (k, v) => { storedTheme = k + "=" + v; } },
    fetch: (url, options) => { if (boardPending && url === "/api/board") return new Promise(() => {}); if (options && options.method === "POST") posts.push([url, JSON.parse(options.body)]); return Promise.resolve({ ok: !(url === "/api/board" && boardStatus), status: url === "/api/board" && boardStatus ? boardStatus : 200, json: () => Promise.resolve(responses && url in responses ? responses[url] : url === "/api/board" ? (boardStatus ? { error: "forbidden" } : data) : { token: "t" }) }); } };
  ctx.window = ctx;
  await loadPage(src, ctx);
  doc.h();
  await tick();
  await tick();
  const out = doc.getElementById(outId);
  for (const step of steps || []) {
    if (step === "poll") intervals[0]();
    else if (step === "close-details") { const d = walk(out).find((n) => n.tag === "details"); d.open = false; d.h.toggle(); }
    else { ctx.location.hash = step; ctx.hashchange(); }
    await tick();
    await tick();
  }
  for (const action of actions || []) {
    if (action.click !== undefined) await clickButtons([out], action.click);
    else if (action.clickDialog !== undefined) await clickButtons([doc.body], action.clickDialog);
    else if (action.fill !== undefined) { for (const node of walk(doc.body)) if (node.tag === "input" && node.type === "text") node.value = action.fill; }
    else if (action.check !== undefined) { for (const node of walk(doc.body).concat(walk(out))) if (node.tag === "input" && node.type === "checkbox") { node.checked = action.check; if (node.h && node.h.change) node.h.change(); } }
    else if (action.choose !== undefined) { const radio = walk(out).filter((n) => n.tag === "input" && n.type === "radio")[action.choose]; radio.checked = true; radio.h.change(); await tick(); await tick(); }
    else if (action.type !== undefined) { const area = walk(out).find((n) => n.tag === "textarea"); area.value = action.type; area.h.input(); await tick(); await tick(); }
    else if (action.open !== undefined) await openDetails(out, action.open);
    else await changeField(out, action.change.key, action.change.value);
  }
  if (open) await openDetails(out, open);
  if (click) for (const node of walk(out)) if (node.tag === "button" && node._text === click) node.h.click();
  if (click) { await tick(); await tick(); }
  if (change) {
    const select = walk(out).find((n) => n.dataset.focusKey === change.key);
    select.value = change.value;
    select.h.change();
    await tick();
    await tick();
  }
  if (mode === "clipboard") return JSON.stringify(Object.keys(clipboardWrites[0] || {}).sort().map((type) => [type, clipboardWrites[0][type].text]));
  if (mode === "theme") return JSON.stringify({ theme: doc.documentElement.dataset.theme, stored: storedTheme, label: out._text, aria: out.attrs["aria-label"] });
  if (mode === "title") return out.title;
  if (mode === "hash") return ctx.location.hash;
  if (mode === "dialogs") return JSON.stringify(tree(doc.body));
  if (mode === "posts") return JSON.stringify(posts);
  if (mode === "hidden") return JSON.stringify(Object.keys(byId).filter((id) => byId[id].hidden === true).sort());
  return mode === "tree" ? JSON.stringify(tree(out)) : out.textContent;
}
readline.createInterface({ input: process.stdin }).on("line", async (line) => {
  console.log(JSON.stringify(await render(JSON.parse(line))));
});
