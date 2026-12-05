import { classedText, clear, el, plural, textEl } from "./dom.js";

function percentOf(done, total) {
  return total === 0 ? 0 : Math.round((done * 100) / total);
}

function progressBar(done, total) {
  var bar = el("progress");
  bar.max = total;
  bar.value = done;
  return bar;
}

function progressRow(label, done, total) {
  var row = el("div");
  row.className = "epic-progress";
  row.appendChild(textEl("span", label + " " + done + "/" + total));
  row.appendChild(progressBar(done, total));
  return row;
}

function mergedBlockedGroups(parties) {
  var byReason = {};
  parties.forEach(function (party) {
    party.blocked_groups.forEach(function (group) {
      byReason[group.reason] = (byReason[group.reason] || []).concat(group.tids);
    });
  });
  return Object.keys(byReason)
    .map(function (reason) {
      return { reason: reason, tids: byReason[reason] };
    })
    .sort(function (a, b) {
      return b.tids.length - a.tids.length || (a.reason < b.reason ? -1 : 1);
    });
}

export function renderProgress(parties) {
  var section = document.getElementById("progress");
  clear(section);
  if (parties.length === 0) {
    return;
  }
  section.appendChild(textEl("h2", "progress"));
  var quests = [];
  var counts = { active: 0, blocked: 0, queued: 0 };
  parties.forEach(function (party) {
    quests = quests.concat(party.remaining.quests);
    Object.keys(counts).forEach(function (key) {
      counts[key] += party.remaining[key];
    });
  });
  if (quests.length === 0) {
    clear(section);
    return;
  }
  var done = quests.reduce(function (sum, quest) { return sum + quest.done; }, 0);
  var total = quests.reduce(function (sum, quest) { return sum + quest.total; }, 0);
  section.appendChild(textEl("p", done + "/" + total + " " + (total === 1 ? "task" : "tasks") + " done (" + percentOf(done, total) + "%)"));
  section.appendChild(progressBar(done, total));
  quests.forEach(function (quest) {
    section.appendChild(progressRow(quest.slug, quest.done, quest.total));
  });
  section.appendChild(
    textEl("p", "active " + counts.active + " · blocked " + counts.blocked + " · queued " + counts.queued)
  );
  mergedBlockedGroups(parties).forEach(function (group) {
    var line = textEl("p", group.tids.length + " blocked — " + group.reason);
    line.title = group.tids.join(", ");
    section.appendChild(line);
  });
}

function summedDailyTasks(parties) {
  if (parties.length === 0) {
    return [];
  }
  return parties[0].daily_tasks.map(function (entry, index) {
    return parties.reduce(
      function (total, party) {
        var day = party.daily_tasks[index];
        return {
          day: entry.day,
          created: total.created + day.created,
          done: total.done + day.done,
          active: total.active || day.active,
          existed: total.existed || day.existed,
        };
      },
      { day: entry.day, created: 0, done: 0, active: false, existed: false }
    );
  });
}

var DAILY_DASH_HINT =
  "no session event this day; a session that sat idle across midnight leaves no event and also shows \u00b7";

var DAILY_X_HINT = "party did not exist yet";

function dailyTaskRow(label, days, key) {
  var row = el("tr");
  row.appendChild(textEl("th", label));
  days.forEach(function (day) {
    if (!day.existed) {
      var missing = classedText("td", "\u00b7", "muted");
      missing.title = DAILY_X_HINT;
      row.appendChild(missing);
      return;
    }
    if (!day.active && day[key] === 0) {
      var cell = classedText("td", "\u00b7", "muted");
      cell.title = DAILY_DASH_HINT;
      row.appendChild(cell);
      return;
    }
    row.appendChild(textEl("td", String(day[key])));
  });
  return row;
}

function dailyTasksTable(days) {
  var head = el("tr");
  head.appendChild(textEl("th", "day"));
  days.forEach(function (day, index) {
    head.appendChild(classedText("th", day.day.slice(5), index === days.length - 1 ? "today" : ""));
  });
  var table = el("table");
  table.className = "progress-table daily-tasks";
  table.appendChild(head);
  table.appendChild(dailyTaskRow("created", days, "created"));
  table.appendChild(dailyTaskRow("done", days, "done"));
  var scroller = el("div");
  scroller.className = "table-scroll";
  scroller.appendChild(table);
  return scroller;
}

export function renderDailyTasks(parties) {
  var section = document.getElementById("daily-tasks");
  clear(section);
  var days = summedDailyTasks(parties);
  if (days.length === 0) {
    return;
  }
  section.appendChild(textEl("h2", "tasks per day"));
  section.appendChild(dailyTasksTable(days));
}

export function renderGuildTasks(activity) {
  var section = document.getElementById("guild-tasks");
  clear(section);
  section.appendChild(textEl("h2", "guild tasks per day"));
  section.appendChild(dailyTasksTable(activity.days));
}

var SVG_NS = "http://www.w3.org/2000/svg";
var CHART_SERIES_COUNT = 8;
var CHART_BAR_STEP = 40;
var CHART_BAR_WIDTH = 28;
var CHART_PLOT_HEIGHT = 120;

function svgEl(tag) {
  return document.createElementNS(SVG_NS, tag);
}

function seriesClass(index) {
  return "series-" + (index % CHART_SERIES_COUNT);
}

function chartSegment(contributor, series, geometry, label) {
  var rect = svgEl("rect");
  rect.classList.add(seriesClass(series));
  rect.x.baseVal.value = geometry.x;
  rect.y.baseVal.value = geometry.y;
  rect.width.baseVal.value = CHART_BAR_WIDTH;
  rect.height.baseVal.value = geometry.height;
  var title = svgEl("title");
  title.textContent = contributor.name + " · " + geometry.count + " done · " + label;
  rect.appendChild(title);
  return rect;
}

function chartBar(activity, index, scale) {
  var x = index * CHART_BAR_STEP + (CHART_BAR_STEP - CHART_BAR_WIDTH) / 2;
  var label = activity.days[index].day.slice(5);
  var bottom = CHART_PLOT_HEIGHT;
  var segments = [];
  activity.contributors.forEach(function (contributor, series) {
    var count = contributor.done[index];
    if (count === 0) {
      return;
    }
    var height = count * scale;
    bottom -= height;
    segments.push(chartSegment(contributor, series, { x: x, y: bottom, height: height, count: count }, label));
  });
  return segments;
}

function chartLegend(contributors) {
  var legend = el("ul");
  legend.className = "chart-legend";
  contributors.forEach(function (contributor, series) {
    var item = el("li");
    item.appendChild(classedText("span", "", "chart-swatch " + seriesClass(series)));
    item.appendChild(textEl("span", contributor.name));
    legend.appendChild(item);
  });
  return legend;
}

function chartDayLabels(days) {
  var row = el("div");
  row.className = "chart-days";
  days.forEach(function (day) {
    row.appendChild(textEl("span", day.day.slice(5)));
  });
  return row;
}

function activityChart(activity, max) {
  var scale = CHART_PLOT_HEIGHT / max;
  var svg = svgEl("svg");
  svg.classList.add("activity-chart");
  svg.role = "img";
  svg.ariaLabel = "tasks done per day, last " + activity.days.length + " days, stacked by contributor";
  svg.width.baseVal.newValueSpecifiedUnits(SVGLength.SVG_LENGTHTYPE_PX, activity.days.length * CHART_BAR_STEP);
  svg.height.baseVal.newValueSpecifiedUnits(SVGLength.SVG_LENGTHTYPE_PX, CHART_PLOT_HEIGHT);
  activity.days.forEach(function (day, index) {
    chartBar(activity, index, scale).forEach(function (rect) {
      svg.appendChild(rect);
    });
  });
  return svg;
}

export function renderActivityChart(activity) {
  var section = document.getElementById("activity-chart");
  clear(section);
  section.appendChild(textEl("h2", "tasks done per day"));
  if (activity.contributors.length === 0) {
    section.appendChild(textEl("p", "no task done in the last " + plural(activity.days.length, "day", "days")));
    return;
  }
  var max = Math.max.apply(
    null,
    activity.days.map(function (day) {
      return day.done;
    })
  );
  section.appendChild(textEl("p", "most done in one day: " + max));
  var plot = el("div");
  plot.className = "chart-plot";
  plot.appendChild(activityChart(activity, max));
  plot.appendChild(chartDayLabels(activity.days));
  var scroller = el("div");
  scroller.className = "table-scroll";
  scroller.appendChild(plot);
  section.appendChild(scroller);
  section.appendChild(chartLegend(activity.contributors));
}
