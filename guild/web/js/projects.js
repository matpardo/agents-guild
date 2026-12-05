import { appendAll, classedText, clear, el, textEl } from "./dom.js";
import { explain } from "./tooltips.js";

function renderProject(project) {
  var article = el("article");
  article.className = "card project";
  article.appendChild(textEl("h3", project.name));
  if (project.max_open_prs !== null) {
    article.appendChild(explain(
      textEl("p", "open PRs " + project.open_prs + "/" + project.max_open_prs),
      "ui",
      "projectOpenPrs"
    ));
  }
  if (project.wait !== null) {
    article.appendChild(explain(classedText("p", project.wait, "queue-reason"), "ui", "capWait"));
  }
  if (project.hot_files.length > 0) {
    article.appendChild(explain(textEl("h4", "hot files (" + project.hot_files.length + ")"), "ui", "hotFiles"));
    var hot = el("ul");
    appendAll(hot, project.hot_files.map(function (file) {
      return textEl("li", file.repo + " " + file.path + ": " + file.prs.join(", "));
    }));
    article.appendChild(hot);
  }
  if (project.finding_classes.length > 0) {
    article.appendChild(explain(textEl("h4", "finding classes"), "ui", "findingClasses"));
    var classes = el("ul");
    appendAll(classes, project.finding_classes.map(function (entry) {
      var threshold = entry.threshold === null ? "" : "/" + entry.threshold;
      var item = textEl("li", entry.class + ": " + entry.count + threshold + " " + (entry.count === 1 ? "PR" : "PRs") + (entry.at_threshold ? " \u2014 guard" : ""));
      if (entry.at_threshold) {
        item.className = "finding-guard";
      }
      return item;
    }));
    article.appendChild(classes);
  }
  var fresh = Object.keys(project.freshness).map(function (name) {
    var age = project.freshness[name];
    return name + " synced " + (age === null ? "never" : age + " ago");
  });
  article.appendChild(explain(classedText("p", fresh.join(", "), "muted"), "ui", "syncFreshness"));
  return article;
}

export function renderProjects(projects) {
  var section = document.getElementById("projects");
  clear(section);
  if (projects.length === 0) {
    return;
  }
  section.appendChild(textEl("h2", "projects"));
  appendAll(section, projects.map(renderProject));
}
