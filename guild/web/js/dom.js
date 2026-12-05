export function el(tag) {
  return document.createElement(tag);
}

export function textEl(tag, value) {
  var node = el(tag);
  node.textContent = value;
  return node;
}

export function classedText(tag, value, className) {
  var node = textEl(tag, value);
  node.className = className;
  return node;
}

export function clear(node) {
  while (node.firstChild) {
    node.removeChild(node.firstChild);
  }
}

export function appendAll(node, children) {
  children.forEach(function (child) {
    node.appendChild(child);
  });
}

export function link(href, label) {
  var anchor = el("a");
  anchor.href = href;
  anchor.textContent = label;
  anchor.target = "_blank";
  anchor.rel = "noopener noreferrer";
  return anchor;
}

export function shortLocalDate(iso) {
  var date = new Date(iso);
  if (isNaN(date.getTime())) {
    return iso;
  }
  function pad(value) {
    return String(value).padStart(2, "0");
  }
  return (
    date.getFullYear() + "-" + pad(date.getMonth() + 1) + "-" + pad(date.getDate()) +
    " " + pad(date.getHours()) + ":" + pad(date.getMinutes())
  );
}

export function ageSince(iso) {
  var seconds = Math.max(0, Math.floor((Date.now() - Date.parse(iso)) / 1000));
  if (isNaN(seconds)) {
    return iso;
  }
  if (seconds < 60) {
    return seconds + "s";
  }
  if (seconds < 3600) {
    return Math.floor(seconds / 60) + "m";
  }
  if (seconds < 86400) {
    return Math.floor(seconds / 3600) + "h";
  }
  return Math.floor(seconds / 86400) + "d";
}

export function agoLabel(iso) {
  var age = ageSince(iso);
  return age === iso ? iso : age + " ago";
}

var DATES_PATTERN = /^created (\S+ \S+)(?: · updated (\S+ \S+))?$/;

export function datesAge(dates) {
  var match = DATES_PATTERN.exec(dates);
  if (match === null) {
    return dates;
  }
  if (match[2] === undefined) {
    return "created " + agoLabel(match[1].replace(" ", "T"));
  }
  return "updated " + agoLabel(match[2].replace(" ", "T"));
}

export function datesEl(tag, dates) {
  var element = classedText(tag, datesAge(dates), "muted");
  element.title = dates;
  return element;
}

export function timestampLine(prefix, iso) {
  var line = classedText("p", prefix + " " + agoLabel(iso), "muted");
  line.title = iso;
  return line;
}

export function option(value) {
  var node = el("option");
  node.value = value;
  node.textContent = value;
  return node;
}

export function plural(count, singular, pluralForm) {
  return count + " " + (count === 1 ? singular : pluralForm);
}
