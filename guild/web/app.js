(function () {
  "use strict";

  function readToken() {
    var match = /^#t=([A-Za-z0-9_-]+)$/.exec(window.location.hash);
    if (match === null) {
      try {
        return window.sessionStorage.getItem("guild-token");
      } catch (error) {
        return null;
      }
    }
    try {
      window.sessionStorage.setItem("guild-token", match[1]);
    } catch (error) {
      console.error(error);
    }
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    return match[1];
  }

  var REFRESH_INTERVAL_MS = 10000;
  var BOARD_URL = "/api/board";
  var RESOURCES_URL = "/api/resources";
  var COMPACT_URL = "/api/compact";
  var COLLECT_URL = "/api/resources/collect";
  var REALM_REFRESH_URL = "/api/realm/refresh";
var REALM_DOCTOR_URL = "/api/realm/doctor";
var REALM_INBOX_REFRESH_URL = "/api/realm/inbox/refresh";
var REALM_FLAG_TEXT = "[flagged: looks like an instruction or a command] read it yourself before giving it to an agent";
  var MEMORY_PREVIEW_COUNT = 3;
var ANSWERED_ASKS_URL = "/api/asks/answered";
  var RESOURCE_ITEMS_PER_CATEGORY = 10;
  var NO_RESOURCES_MESSAGE = "no samples yet; run guild resources collect";
  var EMPTY_REASON_MESSAGE = "write a reason first";
  var EMPTY_GOAL_MESSAGE = "write the goal and the done condition first";
  var NOTICE_FORM_FOCUS_KEY = "notice-form";
  var NOTICE_TTLS = ["1h", "8h", "1d", "3d"];
  var RAID_PAUSE_CONFIRM_TEXT = "Pausing tells members to hand off.";
  var EMPTY_ANSWER_MESSAGE = "write an answer first";
  var OTHER_CHOICE = -1;
  var DEFAULT_BRANCHES = ["main", "master"];
  var BLOCKED_EXTERNAL_TEXT = "blocked: manual";
  var STOPPED_WITHOUT_REPORT_TEXT = "stopped without report";
  var NO_SESSION_MESSAGE = "session token missing, reopen the URL printed by guild web";
  var MISSING_LINK_LEAD = "This board needs its session link.";
  var STALE_LINK_LEAD = "This board's session link is out of date.";
  var TOKEN_HASH_PATTERN = /^#t=[A-Za-z0-9_-]+$/;
  var TMUX_ATTACH_HINT = "open it in a terminal: tmux attach -t guild, then Ctrl-b w picks the window";
  var sessionToken = readToken();

  var answered = {
    open: false,
    page: 1,
    model: null,
    error: null,
    details: null,
  };

  var state = {
    memoryShowAll: false,
    basesOpen: false,
    partyFilter: "all",
    stateFilter: "all",
    raidFilter: "all",
    openParties: {},
    resourcesOpen: false,
    resourcesPanelOpen: false,
    soloMenuOpen: false,
    renderedHash: "",
    resourcesModel: null,
    realmModel: null,
    realmBusy: false,
    realmStatus: "",
realmFetchNote: "",
realmDoctorLines: [],
    noticesOpen: true,
    queueDetailOpen: {},
    openResourceProjects: {},
    openContexts: {},
    drafts: {},
    choices: {},
    statuses: {},
    busy: {},
    prBlockOpen: {},
    prRelinkOpen: {},
    prRelinkDrafts: {},
    prDrafts: {},
    prStatuses: {},
    prBusy: {},
    focusedKey: null,
    sectionKeys: {},
    noticeStatuses: {},
    noticeBusy: {},
    memoryStatuses: {},
    memoryBusy: {},
    noticeAllStatus: "",
    noticeForm: { text: "", to: "", ttl: "1d" },
    noticeFormStatus: "",
    noticeFormBusy: false,
    ideasOpen: true,
    ideaForm: { title: "", description: "", requester: "", deadline: "", project: "" },
    ideaDrafts: {},
    ideaStatuses: {},
    ideaBusy: {},
    ideaNotes: {},
    ideaExportDraft: { destination: "", project: "" },
    ideaImportDraft: { text: "", project: "" },
    ideaConfirmDraft: { text: "" },
    exportedIdeasOpen: false,
    ideaLinkChoices: {},
    questForms: {},
    questStatuses: {},
    questBusy: {},
    questTakeChoices: {},
    dungeonCollapsed: {},
    dungeonExpanded: {},
    dungeonAddOpen: false,
    dungeonSuggestionsOpen: false,
    dungeonOwner: "all",
    dungeonState: "open",
    dungeonSelected: null,
    dungeonForms: {},
    dungeonStatuses: {},
    dungeonBusy: {},
    adventurerStatuses: {},
    adventurerBusy: {},
    raidPauseOpen: {},
    raidStatuses: {},
    raidBusy: {},
    baseStatuses: {},
    partyHandoffStatuses: {},
    partyHandoffBusy: {},
    partyReviveStatuses: {},
    partyReviveBusy: {},
    adventurerReviveStatuses: {},
    adventurerReviveBusy: {},
    reviveAll: { confirm: "", busy: false, status: "", result: "" },
    partyParkOpen: {},
    partyParkDrafts: {},
    partyParkStatuses: {},
    partyStarStatuses: {},
    partyStarBusy: {},
    partyParkBusy: {},
    partyGoalOpen: {},
    partyGoalDrafts: {},
    partyGoalStatuses: {},
    partyGoalBusy: {},
    compactStatus: "",
    compactBusy: false,
    collectStatus: "",
    collectBusy: false,
    taskMoveStatuses: {},
    taskMoveOpen: {},
    openRowMenu: null,
    taskDiscardStatuses: {},
    focusedAskId: null,
    focusStart: 0,
    focusEnd: 0,
  };

  function el(tag) {
    return document.createElement(tag);
  }

  function textEl(tag, value) {
    var node = el(tag);
    node.textContent = value;
    return node;
  }

  function appendBold(parent, line) {
    var pattern = /\*\*(.+?)\*\*/g;
    var last = 0;
    var match = pattern.exec(line);
    while (match !== null) {
      parent.appendChild(document.createTextNode(line.slice(last, match.index)));
      parent.appendChild(textEl("strong", match[1]));
      last = match.index + match[0].length;
      match = pattern.exec(line);
    }
    parent.appendChild(document.createTextNode(line.slice(last)));
  }

  function renderAskText(text) {
    var container = el("div");
    container.className = "ask-text";
    text.split("\n\n").forEach(function (paragraph) {
      var node = el("p");
      paragraph.split("\n").forEach(function (line, index) {
        if (index > 0) {
          node.appendChild(el("br"));
        }
        appendBold(node, line);
      });
      container.appendChild(node);
    });
    return container;
  }

  function classedText(tag, value, className) {
    var node = textEl(tag, value);
    node.className = className;
    return node;
  }

  function clear(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function appendAll(node, children) {
    children.forEach(function (child) {
      node.appendChild(child);
    });
  }

  function deepFreeze(value) {
    Object.keys(value).forEach(function (key) {
      if (typeof value[key] === "object") {
        deepFreeze(value[key]);
      }
    });
    return Object.freeze(value);
  }

  var TOOLTIPS = deepFreeze({
    partyStatus: {
      "waiting-permission": "The leader session is blocked on a Claude Code permission prompt or dialog; respond to it in that session.",
      "waiting-ask": "The party has an open ask and its leader is not working; answer the ask below.",
      "waiting-input": "The leader session is idle and waiting for you to type something in it.",
      "waiting-limit": "The leader session hit a usage or billing limit; it resumes when the limit lifts or you fix billing.",
      "waiting-sub-agents": "The leader is waiting on its own subagents; nothing for you to do.",
      "waiting-background": "The leader is waiting on its own PR wait; nothing for you to do.",
      "waiting-human": "The leader waits on a person: merge, review or an external block; act on the PR.",
      "stopped-with-work": "The leader session stopped but the party still has unfinished work; resume it.",
      working: "The leader session is running.",
      done: "The leader session stopped and the party has no work left.",
      unknown: "A running leader session never reported its status.",
      idle: "The party has no live session and nothing to do.",
      queued: "The party has no live session but has work waiting; start a fresh session from its brief.",
      parked: "The party handed off to wait on something outside development; resume it once that is resolved.",
      blocked: "The party has no live session and all its work left is blocked tasks.",
      closed: "The party is closed and its work is over.",
    },
    partyState: {
      active: "The party has a leader session bound to it.",
      "awaiting-leader": "The party lost its leader and waits for a new session to take over.",
      closed: "The party was closed.",
    },
    lifecycle: {
      draft: "The PR is a draft; mark it ready for review when the work is complete.",
      converging: "The PR is a draft that is being polished toward ready for review.",
      ready: "The PR is ready for review and can be merged once its checks pass.",
      merged: "The PR was merged.",
      closed: "The PR was closed without merging.",
    },
    flag: {
      "fixes-main": "The PR repairs a broken main branch; it goes first so everyone is unblocked.",
      "fixes-flaky": "The PR fixes flaky tests; it goes first so the suite stops lying to everyone.",
      "needs-ask-answer": "The PR is stopped on an open ask; answer it so work can resume.",
      "needs-human-pr-review": "The PR touches something sensitive and needs a human review before merging.",
      "review first": "A human must review this PR before it is merged.",
      "blocked-external": "A person marked this PR as blocked manually; it waits on something outside development, do not try to fix it.",
    },
    checks: {
      failing: "Number of failing CI checks; red when above zero.",
      passing: "Number of passing CI checks.",
      pending: "Number of CI checks still running.",
      none: "No CI checks were reported for this PR.",
    },
    taskState: {
      queued: "The task is waiting to be started.",
      active: "The task is being worked on.",
      blocked: "The task cannot move forward; see the reason shown below it.",
      done: "The task is finished.",
    },
    queueState: {
      ready: "Nothing stands in the way of this PR.",
      "ready (CI pending)": "Ready for you, but CI has not run on the head (billing or the CI label); check CI before merging.",
      waiting: "The PR is waiting on checks that are still running.",
      blocked: "Something must be fixed before this PR can merge.",
    },
    reason: {
      threads: "Review threads on this PR are still unresolved.",
      "changes requested": "A reviewer asked for changes on this PR.",
      "behind base": "The PR branch is behind its base branch and needs an update.",
      "merge conflict": "The PR conflicts with its base branch and cannot merge until resolved.",
      "checks failing": "Some checks of this PR are failing.",
      "checks pending": "Some checks of this PR are still running.",
      "needs ask answer": "The party is stopped on an ask; answer it first.",
      "manual block": "A person blocked this PR manually; it waits on something outside development.",
      "waits on task": "The PR waits on a task that is not done yet.",
    },
    queueAction: {
      merge: "Merge this PR by hand; guild never merges.",
      promote: "Mark this draft ready for review with gh pr ready.",
      review: "A human must review this PR, then merge it by hand.",
      fix: "Fix the listed problems; the party named is the one to do it.",
      wait: "Wait for the listed checks to finish.",
    },
    scope: {
      guild: "Delivered to every party.",
      project: "Delivered to every party of that project.",
      raid: "Delivered to the members of that raid.",
    },
    role: {
      solo: "The party is not in any raid.",
      member: "The party is a member of the raid listed.",
    },
    partyWait: {
      "checks-pending": "A PR of this party is waiting for its checks to finish.",
      "checks-failing": "Checks fail on a PR of this party; the leader must fix them.",
      conflict: "A PR of this party has a merge conflict.",
      behind: "A PR of this party is behind its base branch.",
      "changes-requested": "A reviewer requested changes on a PR of this party.",
      threads: "A PR of this party has unresolved review threads.",
      "human-review": "A PR of this party needs a human review before merging.",
      "human-merge": "A PR of this party is ready to merge; merge it by hand.",
      "draft-green": "A draft PR of this party has green checks; mark it ready for review.",
      "ask-open": "The party has an open ask waiting for your answer.",
      "ask-answered-unseen": "An ask of this party was answered and its leader has not read the answer yet.",
      "notices-unread": "A notice for this party was issued and its leader has not read it yet.",
      "limit-reset": "The leader hit its usage limit; resume it by hand once the limit resets.",
    },
    blockedWait: {
      permission: "The session is blocked on a Claude Code permission prompt or dialog; respond to it in that session.",
    },
    drift: {
      "merged PR, task not done": "A PR was merged but its task is not marked done.",
      "tracker and SDD disagree": "The tracker card and the SDD task show different states.",
      "SDD task without card": "An SDD task has no tracker card.",
      "card not under its epic": "A card exists that is not under its epic in the tracker.",
      "PR open, card not started": "A PR is open but its card was never started.",
      "PR merged, card not done": "A PR was merged but its card is not done in the tracker.",
      "task started, card not started": "A task is in progress but its card was never started.",
      "PR closed unmerged": "A PR was closed without merging while its task is still open.",
      "party has no running leader": "A party with open work has no running leader session.",
      "session leads several parties": "One session leads more than one active party.",
      "epic done with open work": "The epic is marked done but still has open work.",
      "quest task not in SDD": "A quest task has no matching task in the SDD.",
      "task done, SDD not done": "A task is done in guild but not in the SDD.",
      "discarded task in SDD": "A task was discarded in guild but the SDD still lists it.",
      "adventurer task not in SDD": "An adventurer's PR merged but its task id never appeared in the epic's SDD tasks.",
    },
    resourceCategory: {
      worktree: "Disk used by a git checkout of the project; worktrees nested inside it are counted on their own.",
      docker_container: "Writable layer of a Docker container tied to the project through its compose label.",
      docker_image: "Unique size of a Docker image; layers shared with other images are not included, so the sum is approximate.",
      docker_volume: "Docker volume tied to the project through its compose label.",
      claude_scratch: "Claude Code scratchpad files created while working in the checkout.",
      claude_transcripts: "Claude Code session transcripts stored for the checkout.",
      docker: "Docker could not be read; the detail says why.",
    },
    resourceFlag: {
      merged: "The PR of this branch was merged but the worktree is still on disk.",
      closed: "The PR of this branch was closed but the worktree is still on disk.",
      orphaned: "The compose project of this object no longer has a working directory or a checkout.",
      dangling: "A Docker image with no name and no tag.",
      unused: "A Docker image that no container uses.",
    },
    ui: {
      closeBlocked: "Every task is done but the epic drift gate blocks quest done; drift of other parties must be fixed by them, or pass --accept-drift.",
      openPrs: "Open PRs of this party against its cap (max_open_prs_per_party); PRs blocked externally are not counted.",
      projectOpenPrs: "Open PRs of the whole project against its cap (max_open_prs); PRs blocked externally are not counted.",
      capWait: "The cap is reached: merge the PR named before opening another.",
      hotFiles: "Files touched by as many open PRs as max_open_prs_per_file allows; expect merge conflicts.",
      findingClasses: "Review finding classes with the number of distinct PRs; at the threshold the class should become an architecture guard.",
      syncFreshness: "How long ago the SDD and the tracker were last synced successfully.",
      ideaLinkedForGood: "Linked for good: the holder tracks a PR.",
      noticeNew: "You have not marked this notice as seen yet.",
      noticeFlagged: "Non-human text matching an instruction or command pattern; shown as a caution, never blocked.",
      issued: "When the notice was issued, in local time.",
      timeLeft: "How long until the notice expires.",
      askBlocks: "How many references (tasks, PRs) still wait on this ask; 0 may mean the list is stale.",
      mainRed: "The main branch of this repo is failing; fix it before merging anything else.",
      mainBlocked: "CI cannot run on main because of an external cause; re-run main once it is fixed.",
      bindingReason: "Why the session chose this role when it started; recorded by the session itself.",
      generation: "How many times the party's leader session was replaced.",
      ctxHigh: "The leader session is near its context limit and should run guild handoff soon.",
      ctx: "Context used by the leader session / the percentage at which it is nudged to run guild handoff.",
      remaining: "Tasks not done in the party's active quests plus open PRs outside them; the tooltip lists done/total per quest.",
      allDone: "Every task of the party's active quests is done and no open PR is left outside them.",
      reviveStarred: "Relaunch every starred party that has no live session, each in its own tmux window. Open them with tmux attach -t guild.",
      reviveAll: "Relaunch every active party and stopped adventurer that has no live session, each in its own tmux window. Open them with tmux attach -t guild.",
      reviveParty: "Relaunch this party in a tmux window; it resumes its session or starts the next generation. Open it with tmux attach -t guild.",
      reviveAdventurer: "Relaunch this stopped adventurer in a tmux window by resuming its session. Open it with tmux attach -t guild.",
      resumeCommand: "Run this to start the next generation of this party; it waits for a new leader.",
      leader: "The leader session of the party.",
      noLeader: "The party has no leader session right now.",
      unnamedLeader: "The leader session has no name yet; the party is still led.",
      claims: "Areas this party has reserved so other parties do not edit them.",
      synced: "How fresh the PR data from GitHub is.",
      baseBranch: "The PR targets this branch instead of the default one, so it is stacked on another change.",
      nextToMerge: "The first PR in this queue that is ready to merge by hand.",
      noMergeReady: "No PR in this queue is ready to merge right now.",
      queueDetail: "What stands between this PR and a merge: blockers, waits and gates.",
    },
  });

  function explain(node, group, key) {
    if (Object.prototype.hasOwnProperty.call(TOOLTIPS[group], key)) {
      node.title = TOOLTIPS[group][key];
    }
    return node;
  }

  function explainLabel(node, label) {
    explain(node, "lifecycle", label);
    return explain(node, "flag", label);
  }

  function scopeKind(scope) {
    if (scope === "guild") {
      return "guild";
    }
    if (scope.indexOf("project:") === 0) {
      return "project";
    }
    if (scope.indexOf("raid:") === 0) {
      return "raid";
    }
    return "";
  }

  function actionKind(action) {
    return action.split(":")[0];
  }

  function partyOpen(name) {
    return state.openParties[name] !== false;
  }

  function contextOpen(id) {
    return state.openContexts[id] === true;
  }

  function link(href, label) {
    var anchor = el("a");
    anchor.href = href;
    anchor.textContent = label;
    anchor.target = "_blank";
    anchor.rel = "noopener noreferrer";
    return anchor;
  }

  function blocksText(ask) {
    if (ask.blocked > 0) {
      return "blocks " + ask.blocked + " of " + ask.total_refs;
    }
    return "blocks 0 of " + ask.total_refs + " (may be stale)";
  }

  function askUrl(askId, action) {
    return "/api/asks/" + askId + "/" + action;
  }

  function prUrl(ref, action) {
    var parts = ref.split("#");
    return "/api/prs/" + parts[0] + "/" + parts[1] + "/" + action;
  }

  function noticeUrl(noticeId, action) {
    return "/api/notices/" + noticeId + "/" + action;
  }

  function memoryUrl(party, seq) {
    return "/api/memory/" + party + "/" + seq + "/rm";
  }

  function adventurerDismissUrl(adventurerId) {
    return "/api/adventurers/" + adventurerId + "/dismiss";
  }

  function partyHandoffUrl(party) {
    return "/api/parties/" + party + "/hand-off";
  }

  function partyReviveUrl(party) {
    return "/api/parties/" + party + "/revive";
  }

  function adventurerReviveUrl(adventurerId) {
    return "/api/adventurers/" + adventurerId + "/revive";
  }

  function errorMessage(body) {
    if (body && typeof body.error === "string") {
      return body.error;
    }
    return "request failed";
  }

  function apiGet(url) {
    if (sessionToken === null) {
      return Promise.resolve({ ok: false, status: 403 });
    }
    return fetch(url, { headers: { "X-Guild-Token": sessionToken } });
  }

  function sendPost(url, payload) {
    return fetch(url, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Guild-Token": sessionToken,
      },
      body: JSON.stringify(payload),
    })
      .then(function (response) {
        return response.json().then(
          function (body) {
            return { ok: response.ok, body: body };
          },
          function () {
            return { ok: false, body: null };
          }
        );
      })
      .catch(function () {
        return { ok: false, body: null };
      });
  }

  function postNoticeAction(noticeId, action) {
    if (sessionToken === null) {
      state.noticeStatuses[noticeId] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.noticeBusy[noticeId] = true;
    state.noticeStatuses[noticeId] = "sending...";
    fetchBoard();
    sendPost(noticeUrl(noticeId, action), {}).then(function (result) {
      delete state.noticeBusy[noticeId];
      if (result.ok) {
        delete state.noticeStatuses[noticeId];
      } else {
        state.noticeStatuses[noticeId] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function postMemoryAction(party, seq) {
    var itemId = party + "/" + seq;
    if (sessionToken === null) {
      state.memoryStatuses[itemId] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.memoryBusy[itemId] = true;
    state.memoryStatuses[itemId] = "sending...";
    fetchBoard();
    sendPost(memoryUrl(party, seq), {}).then(function (result) {
      delete state.memoryBusy[itemId];
      if (result.ok) {
        delete state.memoryStatuses[itemId];
      } else {
        state.memoryStatuses[itemId] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function postPartyHandoffAction(partyName) {
    if (sessionToken === null) {
      state.partyHandoffStatuses[partyName] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.partyHandoffBusy[partyName] = true;
    state.partyHandoffStatuses[partyName] = "sending...";
    fetchBoard();
    sendPost(partyHandoffUrl(partyName), {}).then(function (result) {
      delete state.partyHandoffBusy[partyName];
      if (result.ok) {
        delete state.partyHandoffStatuses[partyName];
      } else {
        state.partyHandoffStatuses[partyName] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function reviveStatus(message) {
    var firstLine = message.split("\n")[0];
    if (message.indexOf("tmux attach -t guild") === -1) {
      return firstLine;
    }
    return firstLine + " · " + TMUX_ATTACH_HINT;
  }

  function postReviveEntry(url, statuses, busy, key) {
    if (sessionToken === null) {
      statuses[key] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    busy[key] = true;
    statuses[key] = "sending...";
    fetchBoard();
    sendPost(url, {}).then(function (result) {
      delete busy[key];
      if (result.ok) {
        statuses[key] = reviveStatus(result.body.message);
      } else {
        statuses[key] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function postReviveAll(url) {
    if (sessionToken === null) {
      state.reviveAll.status = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.reviveAll.confirm = "";
    state.reviveAll.busy = true;
    state.reviveAll.status = "sending...";
    state.reviveAll.result = "";
    fetchBoard();
    sendPost(url, {}).then(function (result) {
      state.reviveAll.busy = false;
      if (result.ok) {
        state.reviveAll.status = "";
        state.reviveAll.result = result.body.message;
      } else {
        state.reviveAll.status = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function postPartyParkAction(partyName, action, payload) {
    if (sessionToken === null) {
      state.partyParkStatuses[partyName] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.partyParkBusy[partyName] = true;
    state.partyParkStatuses[partyName] = "sending...";
    fetchBoard();
    sendPost("/api/parties/" + partyName + "/" + action, payload).then(function (result) {
      delete state.partyParkBusy[partyName];
      if (result.ok) {
        delete state.partyParkOpen[partyName];
        delete state.partyParkDrafts[partyName];
        delete state.partyParkStatuses[partyName];
      } else {
        state.partyParkStatuses[partyName] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function postPartyStarAction(partyName, action) {
    if (sessionToken === null) {
      state.partyStarStatuses[partyName] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.partyStarBusy[partyName] = true;
    state.partyStarStatuses[partyName] = "sending...";
    fetchBoard();
    sendPost("/api/parties/" + partyName + "/" + action, {}).then(function (result) {
      delete state.partyStarBusy[partyName];
      if (result.ok) {
        delete state.partyStarStatuses[partyName];
      } else {
        state.partyStarStatuses[partyName] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function submitPartyPark(partyName) {
    var text = state.partyParkDrafts[partyName] || "";
    if (text.trim() === "") {
      state.partyParkStatuses[partyName] = EMPTY_REASON_MESSAGE;
      fetchBoard();
      return;
    }
    postPartyParkAction(partyName, "park", { reason: text });
  }

  function postPartyGoal(partyName, payload) {
    if (sessionToken === null) {
      state.partyGoalStatuses[partyName] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.partyGoalBusy[partyName] = true;
    state.partyGoalStatuses[partyName] = "sending...";
    fetchBoard();
    sendPost("/api/parties/" + partyName + "/goal", payload).then(function (result) {
      delete state.partyGoalBusy[partyName];
      if (result.ok) {
        delete state.partyGoalOpen[partyName];
        delete state.partyGoalDrafts[partyName];
        delete state.partyGoalStatuses[partyName];
      } else {
        state.partyGoalStatuses[partyName] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function submitPartyGoal(partyName) {
    var draft = state.partyGoalDrafts[partyName];
    if (draft.goal.trim() === "" || draft.done_when.trim() === "") {
      state.partyGoalStatuses[partyName] = EMPTY_GOAL_MESSAGE;
      fetchBoard();
      return;
    }
    postPartyGoal(partyName, { goal: draft.goal, done_when: draft.done_when });
  }

  function postAdventurerDismiss(adventurerId) {
    if (sessionToken === null) {
      state.adventurerStatuses[adventurerId] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.adventurerBusy[adventurerId] = true;
    state.adventurerStatuses[adventurerId] = "sending...";
    fetchBoard();
    sendPost(adventurerDismissUrl(adventurerId), {}).then(function (result) {
      delete state.adventurerBusy[adventurerId];
      if (result.ok) {
        delete state.adventurerStatuses[adventurerId];
      } else {
        state.adventurerStatuses[adventurerId] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function compactResultText(body) {
    return body.message.split("\n").join("; ");
  }

  function postCompact() {
    if (sessionToken === null) {
      state.compactStatus = NO_SESSION_MESSAGE;
      showResources();
      return;
    }
    state.compactBusy = true;
    state.compactStatus = "compacting...";
    showResources();
    sendPost(COMPACT_URL, {}).then(function (result) {
      state.compactBusy = false;
      state.compactStatus = result.ok ? compactResultText(result.body) : errorMessage(result.body);
      showResources();
      fetchResources();
    });
  }

  function postCollect() {
    if (sessionToken === null) {
      state.collectStatus = NO_SESSION_MESSAGE;
      showResources();
      return;
    }
    state.collectBusy = true;
    state.collectStatus = "sampling...";
    showResources();
    sendPost(COLLECT_URL, {}).then(function (result) {
      state.collectBusy = false;
      state.collectStatus = result.ok ? result.body.message : errorMessage(result.body);
      showResources();
      fetchResources();
    });
  }

  function taskMoveUrl(quest, tid) {
    return "/api/quests/" + quest + "/tasks/" + tid + "/move";
  }

  function renderRowMenu(key, items) {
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

  function closeRowMenus(except, focusSummary) {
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

  function confirmDialog(options) {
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
      options.onConfirm({ reason: reason === null ? "" : reason.value, force: force !== null && force.checked });
    });
    appendAll(actions, [cancel, confirm]);
    dialog.appendChild(actions);
    dialog.addEventListener("close", function () {
      document.body.removeChild(dialog);
    });
    document.body.appendChild(dialog);
    dialog.showModal();
  }

  function postTaskMove(quest, tid, target) {
    var key = quest + "/" + tid;
    if (sessionToken === null) {
      state.taskMoveStatuses[key] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.taskMoveStatuses[key] = "sending...";
    fetchBoard();
    sendPost(taskMoveUrl(quest, tid), { to: target }).then(function (result) {
      if (result.ok) {
        delete state.taskMoveStatuses[key];
      } else {
        state.taskMoveStatuses[key] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function postTaskDiscard(quest, tid, action, payload) {
    var key = quest + "/" + tid;
    if (sessionToken === null) {
      state.taskDiscardStatuses[key] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.taskDiscardStatuses[key] = "sending...";
    fetchBoard();
    sendPost("/api/quests/" + quest + "/tasks/" + tid + "/" + action, payload).then(function (result) {
      if (result.ok) {
        delete state.taskDiscardStatuses[key];
      } else {
        state.taskDiscardStatuses[key] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function postSeenAll() {
    if (sessionToken === null) {
      state.noticeAllStatus = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.noticeBusy.all = true;
    state.noticeAllStatus = "sending...";
    fetchBoard();
    sendPost("/api/notices/seen-all", {}).then(function (result) {
      delete state.noticeBusy.all;
      state.noticeAllStatus = result.ok ? "" : errorMessage(result.body);
      fetchBoard();
    });
  }

  function postNoticeCreate() {
    if (sessionToken === null) {
      state.noticeFormStatus = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.noticeFormBusy = true;
    state.noticeFormStatus = "sending...";
    fetchBoard();
    sendPost("/api/notices/create", state.noticeForm).then(function (result) {
      state.noticeFormBusy = false;
      state.noticeFormStatus = result.ok ? "" : errorMessage(result.body);
      if (result.ok) {
        state.noticeForm = { text: "", to: state.noticeForm.to, ttl: state.noticeForm.ttl };
      }
      fetchBoard();
    });
  }

  function postRaidAction(raidName, action) {
    if (sessionToken === null) {
      state.raidStatuses[raidName] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.raidBusy[raidName] = true;
    state.raidStatuses[raidName] = "sending...";
    fetchBoard();
    sendPost("/api/raids/" + raidName + "/" + action, {}).then(function (result) {
      delete state.raidBusy[raidName];
      if (result.ok) {
        delete state.raidPauseOpen[raidName];
        delete state.raidStatuses[raidName];
      } else {
        state.raidStatuses[raidName] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function postBaseAction(repo, action) {
    if (sessionToken === null) {
      state.baseStatuses[repo] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.baseStatuses[repo] = "sending...";
    fetchBoard();
    sendPost("/api/bases/" + repo + "/" + action, {}).then(function (result) {
      if (result.ok) {
        delete state.baseStatuses[repo];
      } else {
        state.baseStatuses[repo] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function postPrAction(location, ref, action, payload) {
    var key = location + "|" + ref;
    if (sessionToken === null) {
      state.prStatuses[key] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.prBusy[key] = true;
    state.prStatuses[key] = "sending...";
    fetchBoard();
    sendPost(prUrl(ref, action), payload).then(function (result) {
      delete state.prBusy[key];
      if (result.ok) {
        delete state.prBlockOpen[key];
        delete state.prRelinkOpen[key];
        delete state.prRelinkDrafts[key];
        delete state.prDrafts[key];
        delete state.prStatuses[key];
      } else {
        state.prStatuses[key] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function submitBlock(location, ref) {
    var key = location + "|" + ref;
    var text = state.prDrafts[key] || "";
    if (text.trim() === "") {
      state.prStatuses[key] = EMPTY_REASON_MESSAGE;
      fetchBoard();
      return;
    }
    postPrAction(location, ref, "block", { reason: text });
  }

  function prButton(location, ref, label, handler) {
    var button = textEl("button", label);
    button.type = "button";
    button.disabled = state.prBusy[location + "|" + ref] === true;
    button.addEventListener("click", handler);
    return button;
  }

  function renderBlockInput(ref, location) {
    var key = location + "|" + ref;
    var input = el("input");
    input.type = "text";
    input.className = "block-reason";
    input.placeholder = "reason";
    input.value = state.prDrafts[key] || "";
    input.disabled = state.prBusy[key] === true;
    input.dataset.focusKey = key;
    input.addEventListener("input", function () {
      state.prDrafts[key] = input.value;
    });
    return input;
  }

  function relinkPayload(key) {
    var draft = state.prRelinkDrafts[key] || {};
    var payload = {};
    if ((draft.task || "").trim() !== "") {
      payload.task = draft.task.trim();
    }
    if ((draft.card || "").trim() !== "") {
      payload.card = draft.card.trim();
    }
    return payload;
  }

  function submitRelink(location, ref) {
    var key = location + "|" + ref;
    var payload = relinkPayload(key);
    if (payload.task === undefined && payload.card === undefined) {
      state.prStatuses[key] = "enter a task or a card";
      fetchBoard();
      return;
    }
    postPrAction(location, ref, "relink", payload);
  }

  function renderRelinkInput(location, ref, field, placeholder) {
    var key = location + "|" + ref;
    var input = el("input");
    input.type = "text";
    input.className = "block-reason";
    input.placeholder = placeholder;
    input.value = (state.prRelinkDrafts[key] || {})[field] || "";
    input.disabled = state.prBusy[key] === true;
    input.dataset.focusKey = key + "|" + field;
    input.addEventListener("input", function () {
      var draft = state.prRelinkDrafts[key] || {};
      draft[field] = input.value;
      state.prRelinkDrafts[key] = draft;
    });
    return input;
  }

  function prMenuItems(ref, blockedExternal, location) {
    var key = location + "|" + ref;
    var busy = state.prBusy[key] === true;
    var items = [];
    if (isManuallyBlocked(blockedExternal)) {
      items.push({
        label: "Unblock",
        danger: false,
        disabled: busy,
        handler: function () {
          postPrAction(location, ref, "unblock", {});
        },
      });
    } else if (!state.prBlockOpen[key]) {
      items.push({
        label: "Block manually",
        danger: false,
        disabled: busy,
        handler: function () {
          state.prBlockOpen[key] = true;
          fetchBoard();
        },
      });
    }
    if (!state.prRelinkOpen[key]) {
      items.push({
        label: "Relink",
        danger: false,
        disabled: busy,
        handler: function () {
          state.prRelinkOpen[key] = true;
          fetchBoard();
        },
      });
    }
    items.push({
      label: "Untrack",
      danger: true,
      disabled: busy,
      handler: function () {
        confirmDialog({
          title: "Untrack " + ref,
          message: "Stop tracking " + ref + " on the board.",
          askReason: false,
          askForce: false,
          confirmLabel: "Untrack",
          onConfirm: function () {
            postPrAction(location, ref, "untrack", {});
          },
        });
      },
    });
    return items;
  }

  function renderPrMenu(ref, blockedExternal, location) {
    return renderRowMenu(location + "|" + ref, prMenuItems(ref, blockedExternal, location));
  }

  function renderPrBlockControls(ref, blockedExternal, location) {
    var key = location + "|" + ref;
    var controls = el("span");
    controls.className = "pr-block-controls";
    if (state.prBlockOpen[key] && !isManuallyBlocked(blockedExternal)) {
      controls.appendChild(renderBlockInput(ref, location));
      controls.appendChild(
        prButton(location, ref, "Confirm block", function () {
          submitBlock(location, ref);
        })
      );
    }
    if (state.prRelinkOpen[key]) {
      controls.appendChild(renderRelinkInput(location, ref, "task", "quest/tid"));
      controls.appendChild(renderRelinkInput(location, ref, "card", "card key"));
      controls.appendChild(
        prButton(location, ref, "Confirm relink", function () {
          submitRelink(location, ref);
        })
      );
    }
    var status = textEl("span", state.prStatuses[key] || "");
    status.className = "ask-status";
    controls.appendChild(status);
    return controls;
  }

  function isManuallyBlocked(reason) {
    return typeof reason === "string" && reason !== "";
  }

  function renderBlockedExternalPill(reason) {
    var pill = textEl("span", BLOCKED_EXTERNAL_TEXT);
    pill.className = "pill lifecycle-blocked-external";
    explain(pill, "flag", "blocked-external");
    if (isManuallyBlocked(reason)) {
      pill.title = pill.title + " Set by a person. Reason: " + reason;
    }
    return pill;
  }

  function postAskAction(askId, action, payload) {
    if (sessionToken === null) {
      state.statuses[askId] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.busy[askId] = true;
    state.statuses[askId] = "sending...";
    fetchBoard();
    sendPost(askUrl(askId, action), payload).then(function (result) {
      delete state.busy[askId];
      if (result.ok) {
        delete state.drafts[askId];
        delete state.choices[askId];
        delete state.statuses[askId];
      } else {
        state.statuses[askId] = errorMessage(result.body);
      }
      fetchBoard();
    });
  }

  function answerText(ask) {
    var choice = state.choices[ask.id];
    if (choice !== undefined && choice !== OTHER_CHOICE) {
      return ask.options[choice];
    }
    return state.drafts[ask.id] || "";
  }

  function submitAnswer(ask) {
    var text = answerText(ask);
    if (text.trim() === "") {
      state.statuses[ask.id] = EMPTY_ANSWER_MESSAGE;
      fetchBoard();
      return;
    }
    postAskAction(ask.id, "answer", { answer: text });
  }

  function submitDismiss(askId) {
    confirmDialog({
      title: "Dismiss ask #" + askId,
      message: "Close ask #" + askId + " without answering it.",
      askReason: false,
      askForce: false,
      confirmLabel: "Dismiss",
      onConfirm: function () {
        postAskAction(askId, "dismiss", {});
      },
    });
  }

  function recommendedIndex(ask) {
    if (ask.recommend === null) {
      return -1;
    }
    var recommend = ask.recommend.trim().toLowerCase();
    var best = -1;
    var bestAt = recommend.length;
    ask.options.forEach(function (optionText, index) {
      var needle = optionText.trim().toLowerCase();
      var at = needle === "" ? -1 : recommend.indexOf(needle);
      if (at !== -1 && at < bestAt) {
        best = index;
        bestAt = at;
      }
    });
    return best;
  }

  function showsOther(ask) {
    return ask.options.length === 0 || state.choices[ask.id] === OTHER_CHOICE;
  }

  function renderChoice(ask, index, label, tagged, onChange) {
    var card = el("label");
    card.className = "option-card";
    var radio = el("input");
    radio.type = "radio";
    radio.name = "ask-choice-" + ask.id;
    radio.checked = state.choices[ask.id] === index;
    radio.disabled = state.busy[ask.id] === true;
    radio.addEventListener("change", function () {
      state.choices[ask.id] = index;
      onChange();
    });
    card.appendChild(radio);
    card.appendChild(textEl("span", label));
    if (tagged) {
      card.appendChild(classedText("span", "recommended", "muted"));
    }
    return card;
  }

  function renderOptionGroup(ask, onChange) {
    var group = el("fieldset");
    group.className = "ask-options";
    group.role = "radiogroup";
    group.ariaLabel = "Answer options";
    var recommended = recommendedIndex(ask);
    ask.options.forEach(function (optionText, index) {
      group.appendChild(renderChoice(ask, index, optionText, index === recommended, onChange));
    });
    group.appendChild(renderChoice(ask, OTHER_CHOICE, "Other…", false, onChange));
    return group;
  }

  function renderAnswerArea(ask) {
    var area = el("textarea");
    area.className = "answer-field";
    area.rows = 3;
    area.value = state.drafts[ask.id] || "";
    area.disabled = state.busy[ask.id] === true;
    area.hidden = !showsOther(ask);
    area.dataset.askId = String(ask.id);
    return area;
  }

  function renderActionButton(ask, label, variant, handler) {
    var button = textEl("button", label);
    button.className = variant;
    button.type = "button";
    button.disabled = state.busy[ask.id] === true;
    button.addEventListener("click", handler);
    return button;
  }

  function copyShare(share, onDone) {
    var item = new ClipboardItem({
      "text/html": new Blob([share.html], { type: "text/html" }),
      "text/plain": new Blob([share.text], { type: "text/plain" }),
    });
    navigator.clipboard.write([item]).then(
      function () {
        onDone("copied");
      },
      function () {
        onDone("copy failed");
      }
    );
  }

  function renderCopyButton(ask, onDone) {
    var button = renderActionButton(ask, "Copy", "", function () {
      copyShare(ask.share, onDone);
    });
    button.title = "Copy question, context, options and recommendation to paste in a doc or message";
    return button;
  }

  function renderAskControls(ask) {
    var controls = el("div");
    controls.className = "ask-controls";
    var area = renderAnswerArea(ask);
    var answer = renderActionButton(ask, "Answer", "btn-primary", function () {
      submitAnswer(ask);
    });
    function sync() {
      area.hidden = !showsOther(ask);
      answer.disabled = state.busy[ask.id] === true || answerText(ask).trim() === "";
    }
    area.addEventListener("input", function () {
      state.drafts[ask.id] = area.value;
      sync();
    });
    if (ask.options.length > 0) {
      controls.appendChild(renderOptionGroup(ask, sync));
    }
    controls.appendChild(area);
    sync();
    var actions = el("div");
    actions.className = "ask-actions";
    actions.appendChild(answer);
    actions.appendChild(
      renderRowMenu("ask|" + ask.id, [
        {
          label: "Dismiss",
          danger: true,
          disabled: state.busy[ask.id] === true,
          handler: function () {
            submitDismiss(ask.id);
          },
        },
      ])
    );
    actions.appendChild(
      renderCopyButton(ask, function (message) {
        state.statuses[ask.id] = message;
        fetchBoard();
      })
    );
    var status = textEl("span", state.statuses[ask.id] || "");
    status.className = "ask-status";
    actions.appendChild(status);
    controls.appendChild(actions);
    return controls;
  }

  var askDetails = { open: {}, cache: {} };

  function detailText(tag, value, tooltip) {
    var node = textEl(tag, value);
    node.title = tooltip;
    return node;
  }

  function detailLink(url, label, tooltip) {
    if (typeof url !== "string" || url.indexOf("https://") !== 0) {
      return detailText("span", label, tooltip);
    }
    var anchor = link(url, label);
    anchor.title = tooltip;
    return anchor;
  }

  function detailLine(parts) {
    var line = el("p");
    line.className = "ask-detail-line";
    appendAll(line, parts);
    return line;
  }

  function renderTaskRef(ref) {
    if (ref.missing) {
      return [detailLine([detailText("strong", "task " + ref.quest + "/" + ref.tid, "Quest task the ask points at"), detailText("span", " (not found)", "The task no longer exists in the local database")])];
    }
    var lines = [
      detailLine([
        detailText("strong", "task " + ref.quest + "/" + ref.tid, "Quest task the ask points at"),
        detailText("span", " " + ref.title + " [" + ref.state + "]", "Task title and current state"),
        detailText("span", ref.epic ? " epic: " + ref.epic : "", "SDD epic the task belongs to"),
      ]),
    ];
    return lines;
  }

  function renderTaskPaths(ref) {
    var lines = [];
    if (ref.missing || ref.kind !== "task") {
      return lines;
    }
    if (ref.spec) {
      lines.push(detailLine([detailText("span", "spec: ", "Path of the epic spec"), detailText("code", ref.spec, "Path of the epic spec")]));
    }
    if (ref.tasks) {
      lines.push(detailLine([detailText("span", "tasks: ", "Path of the epic task list"), detailText("code", ref.tasks, "Path of the epic task list")]));
    }
    return lines;
  }

  function renderCardRef(ref) {
    if (ref.missing) {
      return [detailLine([detailText("strong", "card " + ref.key, "Tracker card the ask points at"), detailText("span", " (not found)", "The card is not known locally")])];
    }
    return [
      detailLine([
        detailText("strong", "card " + ref.key, "Tracker card the ask points at"),
        detailText("span", ref.status ? " " + ref.status : "", "Card status at the last tracker sync"),
        ref.url ? detailLink(ref.url, " open card", "Open the card in the tracker") : detailText("span", "", "No tracker link configured"),
      ]),
    ];
  }

  function renderPrRef(ref) {
    var name = ref.ref.slice("pr:".length);
    if (ref.missing) {
      return [detailLine([detailLink(ref.url, "PR " + name, "Open the pull request on GitHub"), detailText("span", " (not found)", "The PR is not tracked locally")])];
    }
    var checks = ref.checks_passing + " passing, " + ref.checks_failing + " failing, " + ref.checks_pending + " pending";
    var parts = [
      detailLink(ref.url, "PR " + name, "Open the pull request on GitHub"),
      detailText("span", " lifecycle: " + ref.lifecycle, "Guild lifecycle of the PR"),
      detailText("span", " checks: " + checks, "CI checks at the last sync"),
    ];
    if (ref.waits) {
      parts.push(detailText("span", " waits: " + ref.waits, "What the PR waits on"));
    }
    return [detailLine(parts)];
  }

  function renderRefDetail(ref) {
    if (ref.kind === "task") {
      return renderTaskRef(ref);
    }
    if (ref.kind === "card") {
      return renderCardRef(ref);
    }
    return renderPrRef(ref);
  }

  function renderOriginDetail(origin) {
    if (origin === null) {
      return [detailLine([detailText("span", "origin: not recorded", "The ask predates origin snapshots")])];
    }
    var session = origin.session_name ? origin.session_id + " (" + origin.session_name + ")" : origin.session_id;
    var tasks = origin.in_progress.map(function (task) {
      return task.quest + "/" + task.tid + " " + task.title;
    });
    var lines = [
      detailLine([detailText("strong", "origin (at creation)", "State of the asking party when the ask was created")]),
      detailLine([detailText("span", "session: " + session, "Session that created the ask")]),
      detailLine([detailText("span", "in progress: " + (tasks.join(", ") || "none"), "Tasks in progress at creation")]),
    ];
    if (origin.handoff_path) {
      lines.push(detailLine([detailText("span", "handoff: ", "Latest handoff file of the party"), detailText("code", origin.handoff_path, "Latest handoff file of the party")]));
    }
    return lines;
  }

  function renderDigIn(model) {
    var dig = el("details");
    dig.className = "ask-dig-in";
    dig.appendChild(detailText("summary", "dig in", "Spec paths, origin session and resume command"));
    model.refs.forEach(function (ref) {
      appendAll(dig, renderTaskPaths(ref));
    });
    appendAll(dig, renderOriginDetail(model.origin));
    if (model.resume) {
      dig.appendChild(detailLine([detailText("span", "resume: ", "Command that reopens the asking session"), detailText("code", model.resume, "Command that reopens the asking session")]));
    }
    return dig;
  }

  function renderAskDetail(model) {
    var wrapper = el("div");
    wrapper.className = "ask-detail";
    model.refs.forEach(function (ref) {
      appendAll(wrapper, renderRefDetail(ref));
    });
    if (model.answer !== null) {
      wrapper.appendChild(detailLine([detailText("span", "answer:", "Answer given to the ask")]));
      wrapper.appendChild(renderAskText(model.answer));
    }
    wrapper.appendChild(renderDigIn(model));
    return wrapper;
  }

  function showAskDetail(container, askId) {
    clear(container);
    var model = askDetails.cache[askId];
    if (model === undefined) {
      container.appendChild(detailText("p", "loading...", "Detail is being fetched"));
      return;
    }
    container.appendChild(renderAskDetail(model));
  }

  function fetchAskDetail(askId, container) {
    apiGet("/api/asks/" + askId)
      .then(function (response) {
        return response.json();
      })
      .then(function (model) {
        if (typeof model.error === "string") {
          clear(container);
          container.appendChild(detailText("p", model.error, "Why the detail could not load"));
          return;
        }
        askDetails.cache[askId] = model;
        showAskDetail(container, askId);
      })
      .catch(function () {
        clear(container);
        container.appendChild(detailText("p", "detail request failed", "Why the detail could not load"));
      });
  }

  function renderAskDetailControl(ask) {
    var details = el("details");
    details.className = "ask-detail-control";
    details.open = askDetails.open[ask.id] === true;
    details.appendChild(detailText("summary", "detail", "Task, card and PR behind this ask, and a dig in section with the origin session"));
    var container = el("div");
    details.appendChild(container);
    if (details.open) {
      showAskDetail(container, ask.id);
      fetchAskDetail(ask.id, container);
    }
    details.addEventListener("toggle", function () {
      askDetails.open[ask.id] = details.open;
      if (details.open) {
        showAskDetail(container, ask.id);
        fetchAskDetail(ask.id, container);
      }
    });
    return details;
  }

  function renderAskMeta(ask) {
    var meta = el("p");
    meta.className = "muted ask-meta";
    meta.appendChild(textEl("span", ["#" + ask.id, ask.party].concat(ask.refs).join(" · ")));
    if (ask.dates !== null) {
      meta.appendChild(textEl("span", " · "));
      meta.appendChild(datesEl("span", ask.dates));
    }
    meta.appendChild(textEl("span", " · "));
    meta.appendChild(explain(textEl("span", blocksText(ask)), "ui", "askBlocks"));
    return meta;
  }

  function renderAsk(ask) {
    var article = el("article");
    article.className = "card ask";
    article.appendChild(textEl("strong", ask.question));
    article.appendChild(renderAskMeta(ask));

    if (ask.recommend !== null) {
      var recommend = el("div");
      recommend.className = "ask-recommend";
      recommend.appendChild(textEl("strong", "recommended:"));
      recommend.appendChild(renderAskText(ask.recommend));
      article.appendChild(recommend);
    }

    var details = el("details");
    details.open = contextOpen(ask.id);
    details.appendChild(textEl("summary", "context"));
    details.appendChild(renderAskText(ask.context));
    details.addEventListener("toggle", function () {
      state.openContexts[ask.id] = details.open;
    });
    var disclosures = el("div");
    disclosures.className = "ask-disclosures";
    disclosures.appendChild(details);
    disclosures.appendChild(renderAskDetailControl(ask));
    article.appendChild(disclosures);
    article.appendChild(renderAskControls(ask));

    return article;
  }

  function renderBlocked(entry) {
    var line = el("p");
    line.className = "blocked-session";
    line.appendChild(textEl("strong", entry.party));
    line.appendChild(document.createTextNode(" · "));
    line.appendChild(explain(textEl("span", entry.label), "blockedWait", entry.wait));
    if (entry.detail) {
      line.appendChild(document.createTextNode(" · "));
      line.appendChild(textEl("code", entry.detail));
    }
    return line;
  }

  function ctxHighCount(parties) {
    return parties.filter(function (party) {
      return party.ctx !== null && party.ctx.high;
    }).length;
  }

  function waitingHumanParties(parties) {
    return parties.filter(function (party) {
      return party.status.name === "waiting-human";
    });
  }

  function renderWaitingHuman(party) {
    var line = el("p");
    line.className = "blocked-session";
    line.appendChild(textEl("strong", party.name));
    line.appendChild(document.createTextNode(" · " + party.status.label + " · "));
    line.appendChild(textEl("code", party.status.detail));
    return line;
  }

  function renderSoloPending(entry) {
    var line = el("p");
    line.className = "blocked-session";
    line.appendChild(textEl("strong", entry.name));
    line.appendChild(document.createTextNode(" [" + entry.class + "] " + entry.repo + " · "));
    line.appendChild(textEl("code", entry.pending));
    return line;
  }

  function needsHeading(asks, blocked, waitingHuman, ctxHigh, solo) {
    var buckets = [
      ["asks", asks],
      ["blocked", blocked],
      ["waiting human", waitingHuman],
      ["context high", ctxHigh],
      ["solo", solo],
    ];
    var shown = buckets
      .filter(function (bucket) {
        return bucket[1] > 0;
      })
      .map(function (bucket) {
        return bucket[0] + " (" + bucket[1] + ")";
      });
    return shown.length === 0 ? "needs you" : shown.join(" · ");
  }

  function renderAsks(asks, blocked, parties, soloPending, allClear) {
    var section = document.getElementById("asks");
    var ctxHigh = ctxHighCount(parties);
    var waitingHuman = waitingHumanParties(parties);
    clear(section);
    if (asks.length === 0 && blocked.length === 0 && waitingHuman.length === 0 && ctxHigh === 0 && soloPending.length === 0) {
      if (allClear) {
        section.appendChild(classedText("p", "all clear — nothing needs you", "muted"));
      }
      return;
    }
    section.appendChild(textEl("h2", needsHeading(asks.length, blocked.length, waitingHuman.length, ctxHigh, soloPending.length)));
    appendAll(section, blocked.map(renderBlocked));
    appendAll(section, waitingHuman.map(renderWaitingHuman));
    appendAll(section, soloPending.map(renderSoloPending));
    appendAll(section, asks.map(renderAsk));
  }

  function renderAnsweredAsk(ask) {
    var article = el("article");
    article.className = "card answered-ask";
    var head = el("div");
    head.className = "card-head";
    head.appendChild(textEl("span", "#" + ask.id));
    head.appendChild(textEl("span", ask.party));
    head.appendChild(textEl("strong", ask.question));
    article.appendChild(head);
    if (ask.answer !== null) {
      article.appendChild(textEl("strong", "answer:"));
      article.appendChild(renderAskText(ask.answer));
    }
    if (ask.dates !== null) {
      article.appendChild(datesEl("p", ask.dates));
    }
    var status = classedText("span", "", "ask-status");
    article.appendChild(
      renderCopyButton(ask, function (message) {
        status.textContent = message;
      })
    );
    article.appendChild(status);
    return article;
  }

  function renderAnsweredPager(model) {
    var pager = el("p");
    pager.className = "answered-pager";
    var previous = textEl("button", "newer");
    previous.type = "button";
    previous.disabled = model.page <= 1;
    previous.addEventListener("click", function () {
      answered.page = model.page - 1;
      fetchAnsweredAsks();
    });
    var next = textEl("button", "older");
    next.type = "button";
    next.disabled = model.page >= model.page_count;
    next.addEventListener("click", function () {
      answered.page = model.page + 1;
      fetchAnsweredAsks();
    });
    pager.appendChild(previous);
    pager.appendChild(textEl("span", "page " + model.page + "/" + model.page_count));
    pager.appendChild(next);
    return pager;
  }

  function syncAnsweredVisibility() {
    answered.details.hidden = answered.model !== null && answered.model.total === 0;
  }

  function renderAnsweredBody(container) {
    clear(container);
    if (answered.error !== null) {
      container.appendChild(textEl("p", answered.error));
      return;
    }
    if (answered.model === null) {
      container.appendChild(textEl("p", "loading"));
      return;
    }
    if (answered.model.total === 0) {
      container.appendChild(textEl("p", "no answered asks"));
      return;
    }
    appendAll(container, answered.model.asks.map(renderAnsweredAsk));
    container.appendChild(renderAnsweredPager(answered.model));
  }

  function fetchAnsweredAsks() {
    var container = document.getElementById("answered-asks-body");
    apiGet(ANSWERED_ASKS_URL + "?page=" + answered.page)
      .then(function (response) {
        return response.json();
      })
      .then(function (model) {
        answered.error = typeof model.error === "string" ? model.error : null;
        answered.model = answered.error === null ? model : null;
        syncAnsweredVisibility();
        renderAnsweredBody(container);
      })
      .catch(function () {
        answered.error = "answered asks request failed";
        renderAnsweredBody(container);
      });
  }

  function renderAnsweredAsks() {
    var section = document.getElementById("answered-asks");
    var details = el("details");
    answered.details = details;
    details.open = answered.open;
    details.appendChild(textEl("summary", "answered asks"));
    var container = el("div");
    container.id = "answered-asks-body";
    details.appendChild(container);
    details.addEventListener("toggle", function () {
      answered.open = details.open;
      if (details.open) {
        renderAnsweredBody(container);
        fetchAnsweredAsks();
      }
    });
    section.appendChild(details);
    if (details.open) {
      renderAnsweredBody(container);
    }
  }

  function renderStatusBadge(status) {
    var badge = textEl("span", status.label);
    badge.className = "status-badge status-" + status.name;
    return explain(badge, "partyStatus", status.name);
  }

  function renderStatusDetail(status) {
    if ((status.name !== "parked" && status.name !== "blocked" && status.name !== "waiting-human") || status.detail === null) {
      return null;
    }
    var detail = textEl("span", status.detail);
    detail.className = "status-detail";
    detail.title = status.detail;
    return detail;
  }

  function renderNotice(notice) {
    var article = el("article");
    article.className = "card notice";
    var head = el("div");
    head.className = "card-head";
    head.appendChild(textEl("span", "#" + notice.id));
    head.appendChild(textEl("span", notice.author));
    head.appendChild(explain(textEl("span", notice.issued), "ui", "issued"));
    head.appendChild(explain(textEl("span", notice.scope), "scope", scopeKind(notice.scope)));
    head.appendChild(explain(textEl("span", notice.time_left), "ui", "timeLeft"));
    if (!notice.seen) {
      var badge = textEl("span", "new");
      badge.className = "badge notice-new";
      head.appendChild(explain(badge, "ui", "noticeNew"));
    }
    if (notice.flagged) {
      var flagBadge = textEl("span", "flagged");
      flagBadge.className = "badge notice-flagged";
      head.appendChild(explain(flagBadge, "ui", "noticeFlagged"));
    }
    article.appendChild(head);
    article.appendChild(textEl("p", notice.text));
    article.appendChild(renderNoticeActions(notice));
    return article;
  }

  function renderNoticeActions(notice) {
    var actions = el("div");
    actions.className = "notice-actions";
    var label = notice.seen ? "Mark unseen" : "Mark seen";
    var action = notice.seen ? "unseen" : "seen";
    var button = textEl("button", label);
    button.type = "button";
    button.className = notice.seen ? "notice-unseen-button" : "notice-seen-button";
    button.disabled = state.noticeBusy[notice.id] === true;
    button.addEventListener("click", function () {
      postNoticeAction(notice.id, action);
    });
    actions.appendChild(button);
    var status = textEl("span", state.noticeStatuses[notice.id] || "");
    status.className = "ask-status";
    actions.appendChild(status);
    return actions;
  }

  function renderSeenAllControls(newCount) {
    var controls = el("div");
    controls.className = "notice-actions";
    var button = textEl("button", "Mark all seen");
    button.type = "button";
    button.disabled = state.noticeBusy.all === true || newCount === 0;
    button.addEventListener("click", postSeenAll);
    controls.appendChild(button);
    var status = textEl("span", state.noticeAllStatus);
    status.className = "ask-status";
    controls.appendChild(status);
    return controls;
  }

  function noticeTargets(projects, raids) {
    return projects
      .map(function (project) {
        return "project:" + project.name;
      })
      .concat(
        raids.map(function (raid) {
          return "raid:" + raid.name;
        })
      );
  }

  function noticeSelect(values, current, onChange) {
    var select = el("select");
    values.forEach(function (value) {
      select.appendChild(option(value));
    });
    select.value = current;
    select.disabled = state.noticeFormBusy;
    select.addEventListener("change", function () {
      onChange(select.value);
    });
    return select;
  }

  function renderNoticeForm(projects, raids) {
    var targets = noticeTargets(projects, raids);
    if (targets.indexOf(state.noticeForm.to) === -1) {
      state.noticeForm.to = targets.length > 0 ? targets[0] : "";
    }
    var form = el("div");
    form.className = "notice-actions notice-form";
    var input = el("input");
    input.type = "text";
    input.className = "block-reason notice-text";
    input.placeholder = "new notice";
    input.value = state.noticeForm.text;
    input.disabled = state.noticeFormBusy;
    input.dataset.focusKey = NOTICE_FORM_FOCUS_KEY;
    input.addEventListener("input", function () {
      state.noticeForm.text = input.value;
    });
    form.appendChild(input);
    form.appendChild(
      noticeSelect(targets, state.noticeForm.to, function (value) {
        state.noticeForm.to = value;
      })
    );
    form.appendChild(
      noticeSelect(NOTICE_TTLS, state.noticeForm.ttl, function (value) {
        state.noticeForm.ttl = value;
      })
    );
    var button = classedText("button", "Create notice", "btn-primary");
    button.type = "button";
    button.disabled = state.noticeFormBusy;
    button.addEventListener("click", postNoticeCreate);
    form.appendChild(button);
    var status = textEl("span", state.noticeFormStatus);
    status.className = "ask-status";
    form.appendChild(status);
    return form;
  }

  function renderRaidControls(raid) {
    var controls = el("span");
    controls.className = "pr-block-controls";
    var busy = state.raidBusy[raid.name] === true;
    var addButton = function (label, handler) {
      var button = textEl("button", label);
      button.type = "button";
      button.disabled = busy;
      button.addEventListener("click", handler);
      controls.appendChild(button);
    };
    if (raid.paused) {
      addButton("Resume raid", function () {
        postRaidAction(raid.name, "resume");
      });
    } else if (state.raidPauseOpen[raid.name]) {
      controls.appendChild(textEl("span", RAID_PAUSE_CONFIRM_TEXT));
      addButton("Confirm pause", function () {
        postRaidAction(raid.name, "pause");
      });
    } else {
      addButton("Pause raid", function () {
        state.raidPauseOpen[raid.name] = true;
        fetchBoard();
      });
    }
    var status = textEl("span", state.raidStatuses[raid.name] || "");
    status.className = "ask-status";
    controls.appendChild(status);
    return controls;
  }

  function renderRaid(raid) {
    var article = el("article");
    article.className = "card raid-card";
    article.appendChild(textEl("h3", raid.name));
    if (raid.paused) {
      article.appendChild(classedText("span", "paused", "pill lifecycle-blocked-external"));
    }
    article.appendChild(renderRaidControls(raid));
    return article;
  }

  function renderRaids(raids) {
    var section = document.getElementById("raids");
    clear(section);
    if (raids.length === 0) {
      return;
    }
    section.appendChild(textEl("h2", "raids"));
    appendAll(section, raids.map(renderRaid));
  }

  function renderNotices(notices, projects, raids) {
    var section = document.getElementById("notices");
    clear(section);
    var newCount = notices.filter(function (notice) {
      return !notice.seen;
    }).length;
    var details = el("details");
    details.className = "notices-section";
    details.open = state.noticesOpen;
    details.addEventListener("toggle", function () {
      state.noticesOpen = details.open;
    });
    var summary = el("summary");
    summary.appendChild(textEl("h2", "notices (" + notices.length + ") · " + newCount + " new"));
    details.appendChild(summary);
    details.appendChild(renderNoticeForm(projects, raids));
    details.appendChild(renderSeenAllControls(newCount));
    appendAll(details, notices.map(renderNotice));
    section.appendChild(details);
  }

  function ideaPayload(draft) {
    return {
      title: draft.title,
      description: draft.description,
      requester: draft.requester === "" ? null : draft.requester,
      deadline: draft.deadline === "" ? null : draft.deadline,
      project: draft.project === "" ? null : draft.project,
    };
  }

  function postIdea(url, payload, key, onSuccess) {
    if (sessionToken === null) {
      state.ideaStatuses[key] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.ideaBusy[key] = true;
    state.ideaStatuses[key] = "sending...";
    fetchBoard();
    sendPost(url, payload).then(function (result) {
      delete state.ideaBusy[key];
      state.ideaStatuses[key] = result.ok ? "" : errorMessage(result.body);
      if (result.ok) {
        onSuccess(result.body);
      }
      fetchBoard();
    });
  }

  function ideaInput(draft, key, field, type, placeholder, disabled) {
    var input = el("input");
    input.dataset.focusKey = "idea-" + key + "-" + field;
    input.type = type;
    input.className = "block-reason idea-" + field;
    input.placeholder = placeholder;
    input.value = draft[field];
    input.disabled = disabled;
    input.addEventListener("input", function () {
      draft[field] = input.value;
    });
    return input;
  }

  function ideaDescriptionArea(draft, key, disabled) {
    var area = el("textarea");
    area.dataset.focusKey = "idea-" + key + "-description";
    area.rows = 3;
    area.className = "answer-field idea-description";
    area.placeholder = "description";
    area.value = draft.description;
    area.disabled = disabled;
    area.addEventListener("input", function () {
      draft.description = area.value;
    });
    return area;
  }

  function ideaProjectSelect(draft, projectNames, disabled) {
    var select = el("select");
    [""].concat(projectNames).forEach(function (name) {
      var node = option(name);
      if (name === "") {
        node.textContent = "no project";
      }
      select.appendChild(node);
    });
    select.value = draft.project;
    select.disabled = disabled;
    select.addEventListener("change", function () {
      draft.project = select.value;
    });
    return select;
  }

  function renderIdeaFields(draft, key, projectNames, busy) {
    var fields = el("div");
    fields.className = "notice-actions idea-fields";
    fields.appendChild(ideaInput(draft, key, "title", "text", "title", busy));
    fields.appendChild(ideaDescriptionArea(draft, key, busy));
    fields.appendChild(ideaInput(draft, key, "requester", "text", "requester (optional)", busy));
    fields.appendChild(ideaInput(draft, key, "deadline", "text", "deadline YYYY-MM-DD", busy));
    fields.appendChild(ideaProjectSelect(draft, projectNames, busy));
    return fields;
  }

  function ideaTextArea(draft, key, placeholder, disabled) {
    var area = el("textarea");
    area.dataset.focusKey = "idea-" + key + "-text";
    area.rows = 4;
    area.className = "answer-field idea-description";
    area.placeholder = placeholder;
    area.value = draft.text;
    area.disabled = disabled;
    area.addEventListener("input", function () {
      draft.text = area.value;
    });
    return area;
  }

  function ideaActionButton(label, variant, busy, handler) {
    var button = textEl("button", label);
    button.className = variant;
    button.type = "button";
    button.disabled = busy;
    button.addEventListener("click", handler);
    return button;
  }

  function renderIdeaForm(projectNames) {
    var busy = state.ideaBusy.new === true;
    var form = el("div");
    form.className = "idea-form";
    form.appendChild(renderIdeaFields(state.ideaForm, "new", projectNames, busy));
    var actions = el("div");
    actions.className = "notice-actions";
    actions.appendChild(
      ideaActionButton("Add idea", "btn-primary", busy, function () {
        postIdea("/api/ideas/create", ideaPayload(state.ideaForm), "new", function () {
          state.ideaForm = { title: "", description: "", requester: "", deadline: "", project: "" };
        });
      })
    );
    actions.appendChild(classedText("span", state.ideaStatuses.new || "", "ask-status"));
    form.appendChild(actions);
    return form;
  }

  function ideaMeta(idea) {
    var parts = [];
    if (idea.project !== null) {
      parts.push(idea.project);
    }
    if (idea.requester !== null) {
      parts.push("from " + idea.requester);
    }
    if (idea.deadline !== null) {
      parts.push("due " + idea.deadline + (idea.overdue ? " (overdue)" : ""));
    }
    if (idea.dates) {
      parts.push(datesAge(idea.dates));
    }
    return parts.join(" · ");
  }

  function ideaSummary(idea) {
    return "#" + idea.id + " " + idea.title;
  }

  function ideaPartyLabel(party) {
    return party.state === "closed" ? party.name + " (closed)" : party.name;
  }

  function ideaAdventurerLabel(adventurer) {
    var label = "adventurer " + adventurer.id;
    return adventurer.state === "active" ? label : label + " (" + adventurer.state + ")";
  }

  function renderIdeaHolder(idea, label, unlinkPayload, hasPrs, busy) {
    var item = el("span");
    item.className = "idea-party";
    var text = textEl("span", label);
    item.appendChild(text);
    if (hasPrs) {
      explain(text, "ui", "ideaLinkedForGood");
      return item;
    }
    item.appendChild(
      ideaActionButton("Unlink", "btn-danger", busy, function () {
        postIdea("/api/ideas/" + idea.id + "/unlink", unlinkPayload, idea.id, function () {});
      })
    );
    return item;
  }

  function ideaHolderChoices(idea, partyNames, adventurerIds) {
    var linkedParties = idea.parties.map(function (party) {
      return party.name;
    });
    var linkedAdventurers = idea.adventurers.map(function (adventurer) {
      return adventurer.id;
    });
    var parties = partyNames
      .filter(function (name) {
        return linkedParties.indexOf(name) === -1;
      })
      .map(function (name) {
        return { value: "party:" + name, label: name };
      });
    var adventurers = adventurerIds
      .filter(function (id) {
        return linkedAdventurers.indexOf(id) === -1;
      })
      .map(function (id) {
        return { value: "adventurer:" + id, label: "adventurer " + id };
      });
    return parties.concat(adventurers);
  }

  function renderIdeaLinkSelect(idea, choices, busy) {
    var select = el("select");
    select.dataset.focusKey = "idea-" + idea.id + "-link";
    choices.forEach(function (choice) {
      var opt = option(choice.value);
      opt.textContent = choice.label;
      select.appendChild(opt);
    });
    var values = choices.map(function (choice) {
      return choice.value;
    });
    if (values.indexOf(state.ideaLinkChoices[idea.id]) !== -1) {
      select.value = state.ideaLinkChoices[idea.id];
    }
    select.disabled = busy || choices.length === 0;
    select.addEventListener("change", function () {
      state.ideaLinkChoices[idea.id] = select.value;
    });
    return select;
  }

  function ideaLinkPayload(choice) {
    var separator = choice.indexOf(":");
    var kind = choice.slice(0, separator);
    var holder = choice.slice(separator + 1);
    return kind === "adventurer" ? { adventurer: Number(holder) } : { party: holder };
  }

  function renderIdeaLinks(idea, partyNames, adventurerIds) {
    var busy = state.ideaBusy[idea.id] === true;
    var links = el("div");
    links.className = "notice-actions idea-links";
    var linked = idea.parties.length + idea.adventurers.length;
    if (linked > 0) {
      links.appendChild(textEl("span", "worked by:"));
    }
    if (linked === 0) {
      links.appendChild(classedText("span", "not linked yet", "muted"));
    }
    appendAll(
      links,
      idea.parties.map(function (party) {
        return renderIdeaHolder(idea, ideaPartyLabel(party), { party: party.name }, party.has_prs, busy);
      })
    );
    appendAll(
      links,
      idea.adventurers.map(function (adventurer) {
        return renderIdeaHolder(
          idea,
          ideaAdventurerLabel(adventurer),
          { adventurer: adventurer.id },
          adventurer.has_prs,
          busy
        );
      })
    );
    var select = renderIdeaLinkSelect(idea, ideaHolderChoices(idea, partyNames, adventurerIds), busy);
    links.appendChild(select);
    links.appendChild(
      ideaActionButton("Link", "btn-primary", select.disabled, function () {
        var choice = state.ideaLinkChoices[idea.id] || select.value;
        postIdea("/api/ideas/" + idea.id + "/link", ideaLinkPayload(choice), idea.id, function () {
          delete state.ideaLinkChoices[idea.id];
        });
      })
    );
    return links;
  }

  function exportIdea(idea) {
    var destination = state.ideaExportDraft.destination;
    postIdea("/api/ideas/export", { ids: [idea.id], destination: destination }, "transfer", function (body) {
      state.ideaNotes.transfer = body.message;
    });
  }

  function ideaDeleteItem(idea, busy) {
    return {
      label: "Delete",
      danger: true,
      disabled: busy,
      handler: function () {
        confirmDialog({
          title: "Delete idea #" + idea.id,
          message: "Delete idea #" + idea.id + " " + idea.title + ".",
          askReason: false,
          askForce: false,
          confirmLabel: "Delete",
          onConfirm: function () {
            postIdea("/api/ideas/" + idea.id + "/delete", {}, idea.id, function () {});
          },
        });
      },
    };
  }

  function renderIdeaView(article, idea, partyNames, adventurerIds) {
    var busy = state.ideaBusy[idea.id] === true;
    article.appendChild(textEl("h3", "#" + idea.id + " " + idea.title));
    article.appendChild(classedText("p", ideaMeta(idea), "muted"));
    article.appendChild(classedText("p", idea.description, "idea-description"));
    article.appendChild(renderIdeaLinks(idea, partyNames, adventurerIds));
    var actions = el("div");
    actions.className = "notice-actions";
    actions.appendChild(
      ideaActionButton("Edit", "", busy, function () {
        state.ideaDrafts[idea.id] = {
          title: idea.title,
          description: idea.description,
          requester: idea.requester === null ? "" : idea.requester,
          deadline: idea.deadline === null ? "" : idea.deadline,
          project: idea.project === null ? "" : idea.project,
        };
        fetchBoard();
      })
    );
    actions.appendChild(
      renderRowMenu("idea|" + idea.id, [
        {
          label: "Export",
          danger: false,
          disabled: busy,
          handler: function () {
            exportIdea(idea);
          },
        },
        ideaDeleteItem(idea, busy),
      ])
    );
    actions.appendChild(classedText("span", state.ideaStatuses[idea.id] || "", "ask-status"));
    article.appendChild(actions);
  }

  function renderIdeaEdit(article, idea, projectNames) {
    var draft = state.ideaDrafts[idea.id];
    var busy = state.ideaBusy[idea.id] === true;
    article.appendChild(renderIdeaFields(draft, idea.id, projectNames, busy));
    var actions = el("div");
    actions.className = "notice-actions";
    actions.appendChild(
      ideaActionButton("Save", "btn-primary", busy, function () {
        postIdea("/api/ideas/" + idea.id + "/edit", ideaPayload(draft), idea.id, function () {
          delete state.ideaDrafts[idea.id];
        });
      })
    );
    actions.appendChild(
      ideaActionButton("Cancel", "", busy, function () {
        delete state.ideaDrafts[idea.id];
        fetchBoard();
      })
    );
    actions.appendChild(classedText("span", state.ideaStatuses[idea.id] || "", "ask-status"));
    article.appendChild(actions);
  }

  function renderIdea(idea, projectNames, partyNames, adventurerIds) {
    var article = el("article");
    article.className = idea.overdue ? "card idea idea-overdue" : "card idea";
    if (state.ideaDrafts[idea.id] === undefined) {
      renderIdeaView(article, idea, partyNames, adventurerIds);
      return article;
    }
    renderIdeaEdit(article, idea, projectNames);
    return article;
  }

  function renderExportedIdea(idea) {
    var busy = state.ideaBusy[idea.id] === true;
    var article = el("article");
    article.className = "card idea";
    article.appendChild(textEl("h3", "#" + idea.id + " " + idea.title));
    article.appendChild(classedText("p", "exported to " + idea.exported_to + " · " + ideaMeta(idea), "muted"));
    var actions = el("div");
    actions.className = "notice-actions";
    actions.appendChild(
      ideaActionButton("Unexport", "", busy, function () {
        postIdea("/api/ideas/" + idea.id + "/unexport", {}, idea.id, function (body) {
          state.ideaNotes.transfer = body.message;
        });
      })
    );
    actions.appendChild(renderRowMenu("idea|" + idea.id, [ideaDeleteItem(idea, busy)]));
    actions.appendChild(classedText("span", state.ideaStatuses[idea.id] || "", "ask-status"));
    article.appendChild(actions);
    return article;
  }

  function renderExportedIdeas(exportedIdeas) {
    var details = el("details");
    details.className = "ideas-section";
    details.open = state.exportedIdeasOpen;
    details.addEventListener("toggle", function () {
      state.exportedIdeasOpen = details.open;
    });
    var summary = el("summary");
    summary.appendChild(textEl("h3", "exported (" + exportedIdeas.length + ")"));
    details.appendChild(summary);
    appendAll(details, exportedIdeas.map(renderExportedIdea));
    return details;
  }

  function ideaTransferRow(children) {
    var row = el("div");
    row.className = "notice-actions";
    appendAll(row, children);
    return row;
  }

  function renderIdeaTransfer(projectNames) {
    var busy = state.ideaBusy.transfer === true;
    var panel = el("div");
    panel.className = "idea-form";
    var exportDraft = state.ideaExportDraft;
    panel.appendChild(
      ideaTransferRow([
        ideaInput(exportDraft, "transfer", "destination", "text", "export destination", busy),
        ideaProjectSelect(exportDraft, projectNames, busy),
        ideaActionButton("Export project", "", busy, function () {
          postIdea(
            "/api/ideas/export-project",
            { project: exportDraft.project, destination: exportDraft.destination },
            "transfer",
            function (body) {
              state.ideaNotes.transfer = body.message;
            }
          );
        }),
      ])
    );
    var importDraft = state.ideaImportDraft;
    panel.appendChild(ideaTextArea(importDraft, "import", "paste an idea export file", busy));
    panel.appendChild(
      ideaTransferRow([
        ideaProjectSelect(importDraft, projectNames, busy),
        ideaActionButton("Import", "", busy, function () {
          var payload = { text: importDraft.text, project: importDraft.project === "" ? null : importDraft.project };
          postIdea("/api/ideas/import", payload, "transfer", function (body) {
            importDraft.text = "";
            state.ideaNotes.transfer = body.message;
          });
        }),
      ])
    );
    var confirmDraft = state.ideaConfirmDraft;
    panel.appendChild(ideaTextArea(confirmDraft, "confirm", "paste an idea receipt file", busy));
    panel.appendChild(
      ideaTransferRow([
        ideaActionButton("Confirm export", "", busy, function () {
          if (!window.confirm("Delete the exported ideas listed in this receipt? This cannot be undone.")) {
            return;
          }
          postIdea("/api/ideas/confirm-export", { text: confirmDraft.text }, "transfer", function (body) {
            confirmDraft.text = "";
            state.ideaNotes.transfer = body.message;
          });
        }),
        classedText("span", state.ideaStatuses.transfer || "", "ask-status"),
      ])
    );
    if (state.ideaNotes.transfer) {
      panel.appendChild(classedText("pre", state.ideaNotes.transfer, "idea-note"));
    }
    return panel;
  }

  function renderIdeas(ideas, exportedIdeas, projectNames, partyNames, adventurerIds) {
    var section = document.getElementById("ideas");
    clear(section);
    var details = el("details");
    details.className = "ideas-section";
    details.open = state.ideasOpen;
    details.addEventListener("toggle", function () {
      state.ideasOpen = details.open;
    });
    var summary = el("summary");
    summary.appendChild(textEl("h2", "ideas (" + ideas.length + ")"));
    details.appendChild(summary);
    details.appendChild(renderIdeaForm(projectNames));
    details.appendChild(renderIdeaTransfer(projectNames));
    appendAll(
      details,
      ideas.map(function (idea) {
        return renderIdea(idea, projectNames, partyNames, adventurerIds);
      })
    );
    details.appendChild(renderExportedIdeas(exportedIdeas));
    section.appendChild(details);
  }

  function adventurerMeta(adventurer) {
    var parts = [adventurer.project, adventurer.state];
    if (adventurer.task !== null) {
      parts.push("task " + adventurer.task);
    }
    parts.push(adventurer.live ? "live" : "stopped");
    parts.push(datesAge(adventurer.dates));
    return parts.join(" · ");
  }

  function renderAdventurerDismiss(adventurer) {
    var actions = el("div");
    actions.className = "notice-actions";
    actions.appendChild(
      renderRowMenu("adventurer|" + adventurer.id, [
        {
          label: "Dismiss",
          danger: true,
          disabled: state.adventurerBusy[adventurer.id] === true,
          handler: function () {
            confirmDialog({
              title: "Dismiss adventurer " + adventurer.id,
              message: "Remove the finished adventurer " + adventurer.id + " from the board.",
              askReason: false,
              askForce: false,
              confirmLabel: "Dismiss",
              onConfirm: function () {
                postAdventurerDismiss(adventurer.id);
              },
            });
          },
        },
      ])
    );
    actions.appendChild(classedText("span", state.adventurerStatuses[adventurer.id] || "", "ask-status"));
    return actions;
  }

  function renderAdventurerRevive(adventurer) {
    var actions = el("div");
    actions.className = "notice-actions";
    var button = explain(textEl("button", "Revive"), "ui", "reviveAdventurer");
    button.type = "button";
    button.disabled = state.adventurerReviveBusy[adventurer.id] === true;
    button.addEventListener("click", function () {
      postReviveEntry(
        adventurerReviveUrl(adventurer.id),
        state.adventurerReviveStatuses,
        state.adventurerReviveBusy,
        adventurer.id
      );
    });
    actions.appendChild(button);
    actions.appendChild(classedText("span", state.adventurerReviveStatuses[adventurer.id] || "", "ask-status"));
    return actions;
  }

  function adventurerStateClass(adventurer) {
    if (adventurer.stopped_without_report) {
      return " is-blocked";
    }
    return adventurer.state === "done" ? " is-ready" : "";
  }

  function renderAdventurer(adventurer) {
    var article = el("article");
    article.className = "card adventurer" + adventurerStateClass(adventurer);
    article.appendChild(textEl("h3", "adventurer " + adventurer.id + " " + adventurer.job));
    var meta = classedText("p", adventurerMeta(adventurer), "muted");
    meta.title = adventurer.dates;
    article.appendChild(meta);
    if (adventurer.reason !== null) {
      article.appendChild(explain(textEl("p", "reason: " + adventurer.reason), "ui", "bindingReason"));
    }
    if (adventurer.stopped_without_report) {
      article.appendChild(classedText("span", STOPPED_WITHOUT_REPORT_TEXT, "pill stopped-without-report"));
    }
    if (adventurer.revivable) {
      article.appendChild(renderAdventurerRevive(adventurer));
    }
    if (adventurer.ideas.length > 0) {
      article.appendChild(textEl("p", "ideas: " + adventurer.ideas.map(ideaSummary).join(", ")));
    }
    if (adventurer.state === "done") {
      article.appendChild(textEl("p", "pending: " + adventurer.pending));
      article.appendChild(renderAdventurerDismiss(adventurer));
    }
    var prs = renderPrList(adventurer.prs);
    if (prs) {
      article.appendChild(prs);
    }
    return article;
  }

  function renderAdventurers(adventurers) {
    var section = document.getElementById("adventurers");
    clear(section);
    if (adventurers.length === 0) {
      return;
    }
    section.appendChild(textEl("h2", "adventurers (" + adventurers.length + ")"));
    appendAll(section, adventurers.map(renderAdventurer));
  }

  function healthJobMeta(job) {
    var parts = [job.project, job.state, "every " + job.every];
    parts.push("last done " + (job.last_done === null ? "never" : job.last_done));
    return parts.join(" \u00b7 ");
  }

  function renderHealthJob(job) {
    var article = el("article");
    article.className = "card health-job";
    article.appendChild(textEl("h3", job.name));
    article.appendChild(classedText("p", healthJobMeta(job), "muted"));
    if (job.state === "due") {
      article.appendChild(classedText("code", job.launch, "launch-command"));
    }
    return article;
  }

  function renderHealthJobs(jobs) {
    var section = document.getElementById("health-jobs");
    clear(section);
    var pending = jobs.filter(function (job) {
      return job.state !== "ok";
    });
    if (pending.length === 0) {
      return;
    }
    section.appendChild(textEl("h2", "health jobs (" + pending.length + ")"));
    appendAll(section, pending.map(renderHealthJob));
  }

  function shortLocalDate(iso) {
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

  function soloNextRun(player) {
    if (player.next_run_at !== null) {
      return shortLocalDate(player.next_run_at);
    }
    return player.state === "due" ? "next tick" : "none";
  }

  function soloPlayerMeta(player) {
    var state = player.state;
    if (player.stalled_adventurer !== null) {
      state += ": session gone, run guild adventurer dismiss " + player.stalled_adventurer;
    } else if (player.retry_at !== null) {
      state += ": same trigger";
    } else if (player.waits_on.length > 0) {
      state += ": waits on " + player.waits_on.join(", ");
    }
    var parts = [player.class, player.repo, state, "on " + player.schedule, player.trigger === null ? "no trigger" : player.trigger];
    if (player.retry_after !== null) {
      parts.push("retry after " + player.retry_after);
    }
    parts.push("next run " + soloNextRun(player));
    parts.push("last done " + (player.last_done === null ? "never" : shortLocalDate(player.last_done)));
    parts.push("last pending " + (player.last_pending === null ? "none" : player.last_pending));
    return parts.join(" \u00b7 ");
  }

  function renderSoloToMerge(entries) {
    var list = el("div");
    list.className = "solo-to-merge";
    list.appendChild(classedText("p", "to merge", "muted"));
    appendAll(
      list,
      entries.map(function (entry) {
        var row = el("p");
        row.appendChild(link(entry.url, entry.ref));
        row.appendChild(textEl("span", " " + entry.title));
        return row;
      })
    );
    return list;
  }

  function renderSoloPlayer(player) {
    var article = el("article");
    article.className = "card solo-player";
    article.appendChild(textEl("h3", player.name));
    article.appendChild(classedText("p", soloPlayerMeta(player), "muted"));
    if (player.state === "due" || player.state === "idle" || player.state === "paused") {
      article.appendChild(classedText("code", player.launch, "launch-command"));
    }
    if (player.to_merge.length > 0) {
      article.appendChild(renderSoloToMerge(player.to_merge));
    }
    if (player.runs.length > 0) {
      article.appendChild(renderSoloRuns(player.runs));
    }
    return article;
  }

  function soloRunLine(run) {
    var parts = [shortLocalDate(run.started_at), run.state];
    if (run.duration !== null) {
      parts.push(Math.round(run.duration / 60) + "m");
    }
    if (run.pending !== null) {
      parts.push(run.pending);
    }
    if (run.prs.length > 0) {
      parts.push(
        "PRs: " +
          run.prs
            .map(function (pr) {
              return pr.ref + " " + pr.lifecycle;
            })
            .join(", ")
      );
    }
    return parts.join(" \u00b7 ");
  }

  function renderSoloRuns(runs) {
    var details = el("details");
    details.appendChild(textEl("summary", "runs (" + runs.length + ")"));
    appendAll(
      details,
      runs.map(function (run) {
        return classedText("p", soloRunLine(run), "muted");
      })
    );
    return details;
  }

  function soloChannelLine(message) {
    var who = message.class === "" ? message.name : message.name + " [" + message.class + "]";
    return classedText("p", shortLocalDate(message.ts) + " \u00b7 " + who + " \u00b7 " + message.text, "solo-message");
  }

  function soloProjectNames(players) {
    var names = [];
    players.forEach(function (player) {
      if (names.indexOf(player.project) === -1) {
        names.push(player.project);
      }
    });
    return names.sort();
  }

  function renderSoloPanel(project, players, channel) {
    var panel = el("div");
    panel.className = "solo-project";
    panel.role = "tabpanel";
    appendAll(
      panel,
      players
        .filter(function (player) {
          return player.project === project;
        })
        .map(renderSoloPlayer)
    );
    panel.appendChild(textEl("h3", "channel"));
    var messages = channel.filter(function (message) {
      return message.project === project;
    });
    if (messages.length === 0) {
      panel.appendChild(classedText("p", "no messages yet", "muted"));
    }
    appendAll(panel, messages.map(soloChannelLine));
    return panel;
  }

  function renderSoloTabs(names, selected) {
    var bar = el("div");
    bar.className = "solo-tabs";
    bar.role = "tablist";
    appendAll(
      bar,
      names.map(function (name) {
        var tab = textEl("button", name);
        tab.type = "button";
        tab.role = "tab";
        tab.ariaSelected = name === selected ? "true" : "false";
        tab.addEventListener("click", function () {
          window.location.hash = "#solo-players/" + name;
        });
        return tab;
      })
    );
    return bar;
  }

  function renderSoloPlayers(players, channel, project) {
    var section = document.getElementById("solo-players");
    clear(section);
    if (players.length === 0) {
      return;
    }
    var names = soloProjectNames(players);
    var selected = names.indexOf(project) === -1 ? names[0] : project;
    section.appendChild(textEl("h2", "solo players (" + players.length + ")"));
    section.appendChild(renderSoloTabs(names, selected));
    section.appendChild(renderSoloPanel(selected, players, channel));
  }

  function renderMemoryItem(item, collapsed) {
    var article = el("article");
    article.className = "card memory";
    var head = el("div");
    head.className = "card-head";
    head.appendChild(textEl("span", item.id));
    if (item.flagged) {
      var flagBadge = textEl("span", "flagged");
      flagBadge.className = "badge memory-flagged";
      head.appendChild(flagBadge);
    }
    head.appendChild(
      renderRowMenu("memory|" + item.id, [
        {
          label: "Remove",
          danger: true,
          disabled: state.memoryBusy[item.id] === true,
          handler: function () {
            confirmDialog({
              title: "Remove memory " + item.id,
              message: "Remove this memory item from " + item.party + ": " + item.text,
              askReason: false,
              askForce: false,
              confirmLabel: "Remove",
              onConfirm: function () {
                postMemoryAction(item.party, item.id.split("/")[1]);
              },
            });
          },
        },
      ])
    );
    article.appendChild(head);
    var text = textEl("p", item.text);
    text.className = collapsed ? "memory-text memory-clamped" : "memory-text";
    article.appendChild(text);
    var status = textEl("span", state.memoryStatuses[item.id] || "");
    status.className = "ask-status";
    article.appendChild(status);
    return article;
  }

  function renderMemory(items, showAll) {
    var section = document.getElementById("memory");
    clear(section);
    if (items.length === 0) {
      return;
    }
    section.appendChild(textEl("h2", "memory (" + items.length + ")"));
    var collapsed = !showAll && items.length > MEMORY_PREVIEW_COUNT;
    var shown = collapsed ? items.slice(0, MEMORY_PREVIEW_COUNT) : items;
    appendAll(
      section,
      shown.map(function (item) {
        return renderMemoryItem(item, collapsed);
      })
    );
    if (items.length <= MEMORY_PREVIEW_COUNT) {
      return;
    }
    var toggle = textEl("button", showAll ? "show fewer" : "show all " + items.length);
    toggle.type = "button";
    toggle.addEventListener("click", function () {
      state.memoryShowAll = !state.memoryShowAll;
      fetchBoard();
    });
    section.appendChild(toggle);
  }

  function renderDriftEntry(entry) {
    var article = el("article");
    article.className = "card drift";
    article.appendChild(textEl("h3", entry.project));
    article.appendChild(explain(textEl("p", entry.scope), "scope", scopeKind(entry.scope)));
    var ruleNames = Object.keys(entry.findings);
    if (ruleNames.length === 0) {
      article.appendChild(textEl("p", "no drift"));
      return article;
    }
    ruleNames.forEach(function (rule) {
      var findings = entry.findings[rule];
      article.appendChild(explain(textEl("h4", rule + " (" + findings.length + ")"), "drift", rule));
      var list = el("ul");
      findings.forEach(function (finding) {
        list.appendChild(textEl("li", finding.text));
      });
      article.appendChild(list);
    });
    return article;
  }

  function renderPartyDrift(partyDrift) {
    if (partyDrift.findings.length === 0) {
      return null;
    }
    var block = el("div");
    block.className = "party-drift";
    block.appendChild(textEl("h4", "drift"));
    var list = el("ul");
    partyDrift.findings.forEach(function (finding) {
      list.appendChild(textEl("li", finding));
    });
    block.appendChild(list);
    if (partyDrift.more > 0) {
      block.appendChild(textEl("p", partyDrift.more + " more"));
    }
    return block;
  }

  function filterDriftByParties(drift, parties) {
    return drift.map(function (entry) {
      var findings = {};
      Object.keys(entry.findings).forEach(function (rule) {
        var kept = entry.findings[rule].filter(function (finding) {
          return finding.party !== null && parties.indexOf(finding.party) !== -1;
        });
        if (kept.length > 0) {
          findings[rule] = kept;
        }
      });
      return { project: entry.project, scope: entry.scope, findings: findings };
    });
  }

  function renderDrift(drift) {
    var section = document.getElementById("drift");
    clear(section);
    if (drift.length === 0) {
      return;
    }
    section.appendChild(textEl("h2", "drift"));
    appendAll(section, drift.map(renderDriftEntry));
  }

  function postQuest(url, payload, key, onSuccess) {
    if (sessionToken === null) {
      state.questStatuses[key] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.questBusy[key] = true;
    state.questStatuses[key] = "sending...";
    fetchBoard();
    sendPost(url, payload).then(function (result) {
      delete state.questBusy[key];
      state.questStatuses[key] = result.ok ? "" : errorMessage(result.body);
      if (result.ok) {
        onSuccess();
      }
      fetchBoard();
    });
  }

  function questTaskText(task) {
    var text = task.tid + " " + task.title;
    return task.adventurer === null ? text : text + " (held by adventurer " + task.adventurer + ")";
  }

  function renderQuestAssign(quest, parties) {
    var busy = state.questBusy[quest.slug] === true;
    var actions = el("div");
    actions.className = "notice-actions";
    var select = el("select");
    select.dataset.focusKey = "quest-" + quest.slug + "-party";
    parties.forEach(function (name) {
      select.appendChild(option(name));
    });
    if (parties.indexOf(state.questTakeChoices[quest.slug]) !== -1) {
      select.value = state.questTakeChoices[quest.slug];
    }
    select.disabled = busy || parties.length === 0;
    select.addEventListener("change", function () {
      state.questTakeChoices[quest.slug] = select.value;
    });
    actions.appendChild(select);
    actions.appendChild(
      ideaActionButton("Assign", "", select.disabled, function () {
        var party = state.questTakeChoices[quest.slug] || select.value;
        postQuest("/api/quests/" + quest.slug + "/take", { party: party }, quest.slug, function () {
          delete state.questTakeChoices[quest.slug];
        });
      })
    );
    actions.appendChild(classedText("span", state.questStatuses[quest.slug] || "", "ask-status"));
    return actions;
  }

  function renderOpenQuest(quest, parties) {
    var article = el("article");
    article.className = "card open-quest";
    article.appendChild(textEl("h4", quest.slug + " \u2014 " + quest.title));
    article.appendChild(classedText("p", quest.epic === null ? "no epic" : "epic " + quest.epic, "muted"));
    if (quest.dates) {
      article.appendChild(datesEl("p", quest.dates));
    }
    if (quest.left_by !== null) {
      article.appendChild(classedText("p", "left by " + quest.left_by, "muted"));
    }
    if (quest.dungeons.length > 0) {
      article.appendChild(classedText("p", "dungeon: " + quest.dungeons.join(", "), "muted"));
    }
    var list = el("ul");
    list.className = "task-list";
    appendAll(
      list,
      quest.tasks.map(function (task) {
        return textEl("li", questTaskText(task));
      })
    );
    article.appendChild(list);
    article.appendChild(renderQuestAssign(quest, parties));
    return article;
  }

  function questForm(formKey) {
    if (state.questForms[formKey] === undefined) {
      state.questForms[formKey] = { slug: "", title: "", tids: {} };
    }
    return state.questForms[formKey];
  }

  function questFormInput(form, formKey, field, placeholder, disabled) {
    var input = el("input");
    input.dataset.focusKey = "quest-" + formKey + "-" + field;
    input.type = "text";
    input.className = "block-reason quest-" + field;
    input.placeholder = placeholder;
    input.value = form[field];
    input.disabled = disabled;
    input.addEventListener("input", function () {
      form[field] = input.value;
    });
    return input;
  }

  function renderFreeTask(form, formKey, task, disabled) {
    var label = el("label");
    label.className = "free-task";
    var box = el("input");
    box.type = "checkbox";
    box.dataset.focusKey = "quest-" + formKey + "-" + task.tid;
    box.checked = form.tids[task.tid] === true;
    box.disabled = disabled;
    box.addEventListener("change", function () {
      form.tids[task.tid] = box.checked;
    });
    label.appendChild(box);
    label.appendChild(textEl("span", task.tid + " " + task.title));
    return label;
  }

  function renderFreeEpic(project, entry) {
    var formKey = project.name + "/" + entry.epic;
    var form = questForm(formKey);
    var busy = state.questBusy[formKey] === true;
    var block = el("div");
    block.className = "free-epic";
    block.appendChild(textEl("h4", "free tasks \u2014 " + entry.epic));
    appendAll(
      block,
      entry.tasks.map(function (task) {
        return renderFreeTask(form, formKey, task, busy);
      })
    );
    var actions = el("div");
    actions.className = "notice-actions";
    actions.appendChild(questFormInput(form, formKey, "slug", "quest slug", busy));
    actions.appendChild(questFormInput(form, formKey, "title", "title", busy));
    actions.appendChild(
      ideaActionButton("Create open quest", "btn-primary", busy, function () {
        var tids = entry.tasks
          .map(function (task) {
            return task.tid;
          })
          .filter(function (tid) {
            return form.tids[tid] === true;
          });
        var payload = { project: project.name, slug: form.slug, title: form.title, epic: entry.epic, tasks: tids };
        postQuest("/api/quests/create-open", payload, formKey, function () {
          delete state.questForms[formKey];
        });
      })
    );
    actions.appendChild(classedText("span", state.questStatuses[formKey] || "", "ask-status"));
    block.appendChild(actions);
    return block;
  }

  function renderProjectQuestBoard(project) {
    var article = el("article");
    article.className = "card quest-board";
    article.appendChild(textEl("h3", project.name));
    appendAll(
      article,
      project.open_quests.map(function (quest) {
        return renderOpenQuest(quest, project.parties);
      })
    );
    appendAll(
      article,
      project.free_tasks.map(function (entry) {
        return renderFreeEpic(project, entry);
      })
    );
    return article;
  }

  function renderQuestBoard(projects) {
    var section = document.getElementById("quest-board");
    clear(section);
    if (projects.length === 0) {
      return;
    }
    section.appendChild(textEl("h2", "quest board"));
    appendAll(section, projects.map(renderProjectQuestBoard));
  }

  var DUNGEON_GLYPHS = {
    done: "✓",
    doing: "▶",
    blocked: "✗",
    waiting: "…",
    todo: "○",
    unknown: "?",
  };
  var DUNGEON_STATES = ["done", "doing", "blocked", "waiting", "todo", "unknown"];
  var DUNGEON_ITEM_STATES = ["todo", "doing", "waiting", "done"];
  var DUNGEON_OWNED_KINDS = ["quest", "epic", "task", "pr"];
  var DUNGEON_LINK_KINDS = ["quest", "epic", "task", "pr", "card", "item"];

  function postDungeon(url, payload, key, onSuccess) {
    if (sessionToken === null) {
      state.dungeonStatuses[key] = NO_SESSION_MESSAGE;
      fetchBoard();
      return;
    }
    state.dungeonBusy[key] = true;
    state.dungeonStatuses[key] = "sending...";
    fetchBoard();
    sendPost(url, payload).then(function (result) {
      delete state.dungeonBusy[key];
      state.dungeonStatuses[key] = result.ok ? "" : errorMessage(result.body);
      if (result.ok) {
        onSuccess();
      }
      fetchBoard();
    });
  }

  function dungeonForm(formKey, fields) {
    if (state.dungeonForms[formKey] === undefined) {
      state.dungeonForms[formKey] = fields;
    }
    return state.dungeonForms[formKey];
  }

  function dungeonNodeKey(parentKey, node) {
    return parentKey + "/" + node.kind + ":" + node.ref;
  }

  function dungeonHasNoOwner(node) {
    return node.state !== "done" && DUNGEON_OWNED_KINDS.indexOf(node.kind) !== -1 && node.owner === null;
  }

  function dungeonOwnerMatches(node) {
    if (state.dungeonOwner === "all") {
      return true;
    }
    if (state.dungeonOwner === "no owner") {
      return dungeonHasNoOwner(node);
    }
    return node.owner !== null && node.owner.split(", ").indexOf(state.dungeonOwner) !== -1;
  }

  function dungeonStateMatches(node) {
    if (state.dungeonState === "all") {
      return true;
    }
    if (state.dungeonState === "open") {
      return node.state !== "done";
    }
    return node.state === state.dungeonState;
  }

  function dungeonVisible(node) {
    return (dungeonStateMatches(node) && dungeonOwnerMatches(node)) || node.children.some(dungeonVisible);
  }

  function dungeonCollectOwners(nodes, owners) {
    nodes.forEach(function (node) {
      if (node.owner !== null) {
        node.owner.split(", ").forEach(function (owner) {
          owners[owner] = true;
        });
      }
      dungeonCollectOwners(node.children, owners);
    });
  }

  function dungeonCountNodes(nodes, predicate) {
    return nodes.reduce(function (total, node) {
      return total + (predicate(node) ? 1 : 0) + dungeonCountNodes(node.children, predicate);
    }, 0);
  }

  function dungeonNeedsAttention(dungeon) {
    return (
      dungeon.state === "open" &&
      (dungeon.counts.no_owner > 0 ||
        dungeonCountNodes(dungeon.nodes, function (node) {
          return node.state === "blocked";
        }) > 0)
    );
  }

  function dungeonGlyph(stateName) {
    var glyph = classedText("span", DUNGEON_GLYPHS[stateName], "dungeon-glyph dungeon-" + stateName);
    glyph.title = stateName;
    return glyph;
  }

  function renderDungeonOwner(node) {
    if (node.owner !== null) {
      return classedText("span", node.owner, "pill party-pill party-color-" + partyColorIndex(node.owner));
    }
    if (dungeonHasNoOwner(node)) {
      return classedText("span", "no owner", "pill dungeon-no-owner");
    }
    return null;
  }

  function renderDungeonProgress(progress) {
    var wrap = classedText("span", progress.done + "/" + progress.total, "dungeon-progress");
    var bar = el("progress");
    bar.className = "dungeon-mini-bar";
    bar.max = progress.total;
    bar.value = progress.done;
    wrap.appendChild(bar);
    return wrap;
  }

  function renderDungeonAskLink(id) {
    var anchor = textEl("a", "#" + id);
    anchor.href = "#needs-you";
    anchor.title = "open ask #" + id + " in needs you";
    return anchor;
  }

  function renderDungeonAsks(ids) {
    var line = textEl("p", "asks: ");
    ids.forEach(function (id) {
      line.appendChild(renderDungeonAskLink(id));
      line.appendChild(document.createTextNode(" "));
    });
    return line;
  }

  function renderDungeonItemState(slug, node, busy) {
    var select = el("select");
    select.dataset.focusKey = "dungeon-" + slug + "-" + node.ref;
    DUNGEON_ITEM_STATES.forEach(function (name) {
      select.appendChild(option(name));
    });
    select.value = node.state;
    select.disabled = busy;
    select.addEventListener("change", function () {
      postDungeon(
        "/api/dungeons/" + slug + "/set-item",
        { ref: "item:" + node.ref, state: select.value },
        slug,
        function () {}
      );
    });
    return select;
  }

  function renderDungeonUnlink(dungeon, node, busy) {
    return ideaActionButton("Unlink", "btn-danger", busy, function () {
      postDungeon(
        "/api/dungeons/" + dungeon.slug + "/unlink",
        { ref: node.kind + ":" + node.ref },
        dungeon.slug,
        function () {}
      );
    });
  }

  function renderDungeonDetail(dungeon, node, depth) {
    var busy = state.dungeonBusy[dungeon.slug] === true;
    var detail = el("div");
    detail.className = "dungeon-detail muted";
    detail.appendChild(textEl("p", "owner: " + (node.owner === null ? "none" : node.owner)));
    if (node.asks.length > 0) {
      detail.appendChild(renderDungeonAsks(node.asks));
    }
    if (node.next_step !== null) {
      detail.appendChild(textEl("p", "next step: " + node.next_step));
    }
    if (node.note !== null) {
      detail.appendChild(textEl("p", "note: " + node.note));
    }
    if (node.added_by !== null) {
      detail.appendChild(textEl("p", "added by " + node.added_by + " at " + node.added_at));
    }
    if (dungeon.state !== "open") {
      return detail;
    }
    var controls = el("div");
    controls.className = "dungeon-controls";
    if (node.kind === "item") {
      controls.appendChild(renderDungeonItemState(dungeon.slug, node, busy));
    }
    if (depth === 0) {
      controls.appendChild(renderDungeonUnlink(dungeon, node, busy));
    }
    detail.appendChild(controls);
    return detail;
  }

  function renderDungeonLabel(node, onSelect) {
    var label = el("span");
    label.className = "dungeon-label";
    label.appendChild(classedText("span", node.kind, "pill dungeon-kind"));
    var ref = textEl("button", node.ref);
    ref.type = "button";
    ref.className = "dungeon-ref";
    ref.addEventListener("click", onSelect);
    label.appendChild(ref);
    if (node.title !== null && node.title !== node.ref) {
      label.appendChild(classedText("span", node.title, "dungeon-title"));
    }
    var owner = renderDungeonOwner(node);
    if (owner !== null) {
      label.appendChild(owner);
    }
    if (node.progress !== null) {
      label.appendChild(renderDungeonProgress(node.progress));
    }
    return label;
  }

  function renderDungeonNode(dungeon, parentKey, node, depth) {
    var key = dungeonNodeKey(parentKey, node);
    var item = el("div");
    item.className = "dungeon-node";
    var row = el("div");
    row.className = "dungeon-row";
    if (node.children.length > 0) {
      var collapsed = state.dungeonCollapsed[key] === true;
      var toggle = textEl("button", collapsed ? "▸" : "▾");
      toggle.type = "button";
      toggle.className = "dungeon-toggle";
      toggle.addEventListener("click", function () {
        state.dungeonCollapsed[key] = !collapsed;
        fetchBoard();
      });
      row.appendChild(toggle);
    }
    row.appendChild(dungeonGlyph(node.state));
    row.appendChild(
      renderDungeonLabel(node, function () {
        state.dungeonSelected = state.dungeonSelected === key ? null : key;
        fetchBoard();
      })
    );
    item.appendChild(row);
    if (state.dungeonSelected === key) {
      item.appendChild(renderDungeonDetail(dungeon, node, depth));
    }
    if (node.children.length > 0 && state.dungeonCollapsed[key] !== true) {
      item.appendChild(renderDungeonNodes(dungeon, key, node.children, depth + 1));
    }
    return item;
  }

  function renderDungeonNodes(dungeon, parentKey, nodes, depth) {
    var list = el("div");
    list.className = depth === 0 ? "dungeon-tree" : "dungeon-children";
    appendAll(
      list,
      nodes.filter(dungeonVisible).map(function (node) {
        return renderDungeonNode(dungeon, parentKey, node, depth);
      })
    );
    return list;
  }

  function dungeonKnownRefs(data) {
    var refs = { quest: {}, epic: {}, task: {}, pr: {} };
    data.quest_boards.forEach(function (board) {
      board.open_quests.forEach(function (quest) {
        refs.quest[quest.slug] = true;
        if (quest.epic !== null) {
          refs.epic[quest.epic] = true;
        }
        quest.tasks.forEach(function (task) {
          refs.task[quest.slug + "/" + task.tid] = true;
        });
      });
      board.free_tasks.forEach(function (group) {
        refs.epic[group.epic] = true;
        group.tasks.forEach(function (task) {
          refs.task[group.epic + "/" + task.tid] = true;
        });
      });
    });
    data.parties.forEach(function (party) {
      party.prs.forEach(function (pr) {
        refs.pr[pr.repo + "#" + pr.number] = true;
      });
      party.quests.forEach(function (quest) {
        refs.quest[quest.slug] = true;
        quest.tasks.forEach(function (task) {
          refs.task[quest.slug + "/" + task.tid] = true;
          task.prs.forEach(function (pr) {
            refs.pr[pr.repo + "#" + pr.number] = true;
          });
        });
      });
    });
    var known = {};
    Object.keys(refs).forEach(function (kind) {
      known[kind] = Object.keys(refs[kind]).sort();
    });
    return known;
  }

  function renderDungeonRefList(slug, kind, knownRefs) {
    var list = el("datalist");
    list.id = "dungeon-refs-" + slug;
    knownRefs[kind].forEach(function (ref) {
      list.appendChild(option(ref));
    });
    return list;
  }

  function renderDungeonKindSelect(form, slug, busy) {
    var select = el("select");
    select.dataset.focusKey = "dungeon-link-kind-" + slug;
    DUNGEON_LINK_KINDS.forEach(function (kind) {
      select.appendChild(option(kind));
    });
    select.value = form.kind;
    select.disabled = busy;
    select.addEventListener("change", function () {
      form.kind = select.value;
      form.ref = "";
      fetchBoard();
    });
    return select;
  }

  function renderDungeonLinkForm(dungeon, knownRefs) {
    var busy = state.dungeonBusy[dungeon.slug] === true;
    var formKey = "link-" + dungeon.slug;
    var form = dungeonForm(formKey, { kind: "quest", ref: "", note: "" });
    var actions = el("div");
    actions.className = "notice-actions";
    actions.appendChild(renderDungeonKindSelect(form, dungeon.slug, busy));
    var refInput = questFormInput(form, formKey, "ref", "ref", busy);
    actions.appendChild(refInput);
    if (knownRefs[form.kind] !== undefined && knownRefs[form.kind].length > 0) {
      var listAttribute = document.createAttribute("list");
      listAttribute.value = "dungeon-refs-" + dungeon.slug;
      refInput.attributes.setNamedItem(listAttribute);
      actions.appendChild(renderDungeonRefList(dungeon.slug, form.kind, knownRefs));
    }
    actions.appendChild(questFormInput(form, formKey, "note", "note (items)", busy));
    actions.appendChild(
      ideaActionButton("Link piece", "btn-primary", busy, function () {
        var payload = { ref: form.kind + ":" + form.ref, note: form.note === "" ? null : form.note };
        postDungeon("/api/dungeons/" + dungeon.slug + "/link", payload, dungeon.slug, function () {
          delete state.dungeonForms[formKey];
        });
      })
    );
    return actions;
  }

  function dungeonOpenPieces(dungeon) {
    return dungeon.nodes.filter(function (node) {
      return node.state !== "done";
    }).length;
  }

  function renderDungeonClear(dungeon) {
    var busy = state.dungeonBusy[dungeon.slug] === true;
    return ideaActionButton("Clear dungeon", "btn-danger", busy, function () {
      var open = dungeonOpenPieces(dungeon);
      if (open > 0 && !window.confirm("Clear " + dungeon.slug + " with " + plural(open, "open piece", "open pieces") + "?")) {
        return;
      }
      postDungeon("/api/dungeons/" + dungeon.slug + "/clear", { force: open > 0 }, dungeon.slug, function () {});
    });
  }

  function renderDungeonBar(counts) {
    var bar = el("progress");
    bar.className = "dungeon-bar";
    bar.max = counts.total;
    bar.value = counts.done;
    return bar;
  }

  function renderDungeonChips(dungeon) {
    var chips = el("span");
    chips.className = "dungeon-chips";
    DUNGEON_STATES.forEach(function (name) {
      if (dungeon.counts[name] > 0) {
        chips.appendChild(classedText("span", dungeon.counts[name] + " " + name, "pill dungeon-chip dungeon-" + name));
      }
    });
    var noOwner = dungeon.counts.no_owner;
    if (noOwner > 0) {
      chips.appendChild(classedText("span", noOwner + " no owner", "pill dungeon-no-owner"));
    }
    return chips;
  }

  function renderDungeonHead(dungeon) {
    var expanded = state.dungeonExpanded[dungeon.slug] === true;
    var head = el("div");
    head.className = "dungeon-head";
    var toggle = textEl("button", (expanded ? "▾ " : "▸ ") + dungeon.title);
    toggle.type = "button";
    toggle.className = "dungeon-card-toggle";
    toggle.addEventListener("click", function () {
      state.dungeonExpanded[dungeon.slug] = !expanded;
      fetchBoard();
    });
    head.appendChild(toggle);
    head.appendChild(classedText("span", dungeon.slug + " · " + dungeon.project + " · " + dungeon.state, "muted"));
    head.appendChild(renderDungeonBar(dungeon.counts));
    head.appendChild(
      classedText("span", dungeon.counts.done + "/" + dungeon.counts.total + " done", "muted")
    );
    head.appendChild(renderDungeonChips(dungeon));
    return head;
  }

  function renderDungeonLegend() {
    var legend = el("p");
    legend.className = "dungeon-legend muted";
    DUNGEON_STATES.forEach(function (name) {
      var entry = el("span");
      entry.appendChild(dungeonGlyph(name));
      entry.appendChild(document.createTextNode(" " + name));
      legend.appendChild(entry);
    });
    return legend;
  }

  function renderDungeon(dungeon, owners, knownRefs) {
    var article = el("article");
    article.className = "card dungeon";
    article.appendChild(renderDungeonHead(dungeon));
    if (state.dungeonExpanded[dungeon.slug] === true) {
      article.appendChild(textEl("p", "goal: " + dungeon.goal));
      article.appendChild(textEl("p", "done when: " + dungeon.done_when));
      article.appendChild(renderDungeonFilters(owners));
      article.appendChild(renderDungeonLegend());
      article.appendChild(renderDungeonNodes(dungeon, dungeon.slug, dungeon.nodes, 0));
      if (dungeon.state === "open") {
        article.appendChild(renderDungeonLinkForm(dungeon, knownRefs));
        article.appendChild(renderDungeonClear(dungeon));
      }
    }
    article.appendChild(classedText("span", state.dungeonStatuses[dungeon.slug] || "", "ask-status"));
    return article;
  }

  function dungeonFilterSelect(focusKey, values, current, onChange) {
    var select = el("select");
    select.dataset.focusKey = focusKey;
    values.forEach(function (value) {
      select.appendChild(option(value));
    });
    select.value = current;
    select.addEventListener("change", function () {
      onChange(select.value);
      fetchBoard();
    });
    return select;
  }

  function renderDungeonFilters(owners) {
    var filters = el("div");
    filters.className = "filters";
    filters.appendChild(
      dungeonFilterSelect("dungeon-state", ["open", "all"].concat(DUNGEON_STATES), state.dungeonState, function (value) {
        state.dungeonState = value;
      })
    );
    filters.appendChild(
      dungeonFilterSelect("dungeon-owner", ["all", "no owner"].concat(owners), state.dungeonOwner, function (value) {
        state.dungeonOwner = value;
      })
    );
    return filters;
  }

  function renderDungeonAddForm(projectNames) {
    var busy = state.dungeonBusy.add === true;
    var form = dungeonForm("add", { project: "", slug: "", title: "", goal: "", done_when: "" });
    var actions = el("div");
    actions.className = "notice-actions";
    var select = el("select");
    select.dataset.focusKey = "dungeon-add-project";
    projectNames.forEach(function (name) {
      select.appendChild(option(name));
    });
    select.value = form.project || projectNames[0];
    select.disabled = busy;
    select.addEventListener("change", function () {
      form.project = select.value;
    });
    actions.appendChild(select);
    ["slug", "title", "goal", "done_when"].forEach(function (field) {
      actions.appendChild(questFormInput(form, "add", field, field.replace("_", " "), busy));
    });
    actions.appendChild(
      ideaActionButton("Add dungeon", "btn-primary", busy || projectNames.length === 0, function () {
        var payload = {
          project: form.project || projectNames[0],
          slug: form.slug,
          title: form.title,
          goal: form.goal,
          done_when: form.done_when,
        };
        postDungeon("/api/dungeons/add", payload, "add", function () {
          delete state.dungeonForms.add;
        });
      })
    );
    actions.appendChild(classedText("span", state.dungeonStatuses.add || "", "ask-status"));
    return actions;
  }

  function dungeonDetails(summaryText, isOpen, onToggle) {
    var details = el("details");
    details.open = isOpen;
    details.appendChild(textEl("summary", summaryText));
    details.addEventListener("toggle", function () {
      onToggle(details.open);
    });
    return details;
  }

  function renderDungeonAddSection(projectNames) {
    var details = dungeonDetails("new dungeon", state.dungeonAddOpen, function (open) {
      state.dungeonAddOpen = open;
    });
    details.appendChild(renderDungeonAddForm(projectNames));
    return details;
  }

  function renderDungeonSuggestionLine(project, line) {
    var row = el("div");
    row.className = "dungeon-suggestion";
    row.appendChild(classedText("span", line, "muted"));
    row.appendChild(
      ideaActionButton("New dungeon", "btn-primary", false, function () {
        dungeonForm("add", { project: "", slug: "", title: "", goal: "", done_when: "" }).project = project;
        state.dungeonAddOpen = true;
        fetchBoard();
      })
    );
    return row;
  }

  function renderDungeonSuggestions(suggestions) {
    var count = suggestions.reduce(function (total, suggestion) {
      return total + suggestion.lines.length;
    }, 0);
    var details = dungeonDetails("suggestions (" + count + ")", state.dungeonSuggestionsOpen, function (open) {
      state.dungeonSuggestionsOpen = open;
    });
    suggestions.forEach(function (suggestion) {
      details.appendChild(classedText("p", suggestion.project, "muted"));
      suggestion.lines.forEach(function (line) {
        details.appendChild(renderDungeonSuggestionLine(suggestion.project, line));
      });
    });
    return details;
  }

  function renderDungeons(dungeons, projectNames, suggestions, knownRefs) {
    var section = document.getElementById("dungeons");
    clear(section);
    section.appendChild(textEl("h2", "dungeons"));
    section.appendChild(renderDungeonAddSection(projectNames));
    if (suggestions.length > 0) {
      section.appendChild(renderDungeonSuggestions(suggestions));
    }
    var owners = {};
    dungeons.forEach(function (dungeon) {
      dungeonCollectOwners(dungeon.nodes, owners);
    });
    var ownerNames = Object.keys(owners).sort();
    appendAll(
      section,
      dungeons.map(function (dungeon) {
        return renderDungeon(dungeon, ownerNames, knownRefs);
      })
    );
  }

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

  function renderProjects(projects) {
    var section = document.getElementById("projects");
    clear(section);
    if (projects.length === 0) {
      return;
    }
    section.appendChild(textEl("h2", "projects"));
    appendAll(section, projects.map(renderProject));
  }

  function branchEl(name) {
    var branch = textEl("span", name);
    branch.className = "branch";
    branch.title = name;
    return branch;
  }

  function isReadyToMerge(entry) {
    return entry.human_state === "ready" || entry.human_state === "ready (CI pending)";
  }

  function renderReadyPill(entry) {
    var pill = textEl("span", entry.human_state);
    pill.className = "pill lifecycle-ready";
    return explain(pill, "queueState", entry.human_state);
  }

  var PARTY_COLOR_COUNT = 8;

  function partyColorIndex(name) {
    var hash = 0;
    for (var i = 0; i < name.length; i++) {
      hash = (hash * 31 + name.charCodeAt(i)) % 1000003;
    }
    return hash % PARTY_COLOR_COUNT;
  }

  function renderPartyTag(partyName, highlightParty) {
    if (highlightParty !== "" && highlightParty !== partyName) {
      return classedText("span", partyName, "muted");
    }
    return classedText("span", partyName, "pill party-pill party-color-" + partyColorIndex(partyName));
  }

  function renderQueueEntryHead(entry, highlightParty) {
    var head = el("div");
    head.className = "queue-entry-head";
    head.appendChild(link(entry.url, entry.ref));
    if (entry.branch) {
      head.appendChild(branchEl(entry.branch));
    }
    entry.labels.forEach(function (label) {
      if (label === "blocked-external") {
        head.appendChild(renderBlockedExternalPill(entry.blocked_external));
        if (isManuallyBlocked(entry.blocked_external)) {
          head.appendChild(textEl("span", entry.blocked_external));
        }
        return;
      }
      var pill = textEl("span", label);
      pill.className = "pill lifecycle-" + label;
      head.appendChild(explainLabel(pill, label));
    });
    if (isReadyToMerge(entry)) {
      head.appendChild(renderReadyPill(entry));
    }
    head.appendChild(renderChecks(entry));
    head.appendChild(renderPartyTag(entry.party, highlightParty));
    head.appendChild(textEl("span", entry.task || "-"));
    head.appendChild(renderPrMenu(entry.ref, entry.blocked_external, "queue"));
    return head;
  }

  function reasonKind(reason) {
    if (reason.indexOf("unresolved thread") !== -1) {
      return "threads";
    }
    var base = reason.split(/ \(|: /)[0];
    if (base.indexOf("waits on task") === 0) {
      return "waits on task";
    }
    return base;
  }

  function renderReasonTexts(reasons) {
    return reasons.map(function (reason) {
      return explain(classedText("span", reason, "muted"), "reason", reasonKind(reason));
    });
  }

  function renderQueueDetail(entry) {
    var lines = entry.blockers.concat(entry.human_missing, entry.waits.map(function (wait) {
      return "wait: " + wait;
    }), entry.gates.map(function (gate) {
      return "gate: " + gate;
    }), entry.notes.map(function (note) {
      return "note: " + note;
    }));
    if (lines.length === 0) {
      return null;
    }
    var details = el("details");
    details.className = "queue-detail";
    details.open = state.queueDetailOpen[entry.ref] === true;
    details.addEventListener("toggle", function () {
      state.queueDetailOpen[entry.ref] = details.open;
    });
    details.appendChild(explain(textEl("summary", "ready-check (" + lines.length + ")"), "ui", "queueDetail"));
    var list = el("ul");
    appendAll(list, lines.map(function (line) {
      return textEl("li", line);
    }));
    details.appendChild(list);
    return details;
  }

  function renderAckButton(entry) {
    return prButton("queue", entry.ref, "Mark " + plural(entry.unseen_comments, "comment", "comments") + " read", function () {
      postPrAction("queue", entry.ref, "ack", {});
    });
  }

  function renderQueueSummary(entry) {
    var summary = el("p");
    summary.className = "queue-reason";
    if (entry.next_action) {
      summary.appendChild(document.createTextNode("\u25b6 next action: "));
    }
    summary.appendChild(explain(classedText("span", entry.state, "pill queue-state-" + entry.state), "queueState", entry.state));
    summary.appendChild(document.createTextNode(" \u00b7 unblocks " + entry.unblocks + " \u2014 "));
    summary.appendChild(explain(textEl("span", entry.action), "queueAction", actionKind(entry.action)));
    return summary;
  }

  function renderQueueEntry(entry, highlightParty) {
    var item = el("li");
    item.className = "queue-entry queue-" + entry.state;
    item.value = entry.position;
    item.appendChild(renderQueueEntryHead(entry, highlightParty));
    item.appendChild(renderQueueSummary(entry));
    item.appendChild(renderPrBlockControls(entry.ref, entry.blocked_external, "queue"));
    if (entry.unseen_comments > 0) {
      item.appendChild(renderAckButton(entry));
    }
    if (entry.why) {
      item.appendChild(classedText("p", entry.why, "queue-reason"));
    }
    appendAll(item, renderReasonTexts(entry.reasons));
    var detail = renderQueueDetail(entry);
    if (detail) {
      item.appendChild(detail);
    }
    return item;
  }

  function renderMainRow(row) {
    if (row.external !== null) {
      var blocked = "MAIN BLOCKED (" + row.external + ") " + row.repo + " \u2192 re-run main once " + row.external + " is fixed";
      return explain(classedText("p", blocked, "queue-main-red"), "ui", "mainBlocked");
    }
    var text = "MAIN RED " + row.repo + " \u2014 " + row.reason + " (" + row.source + ") \u2192 fix before anything";
    return explain(classedText("p", text, "queue-main-red"), "ui", "mainRed");
  }

  function renderNextToMerge(head, highlightParty) {
    if (head === null) {
      return explain(classedText("p", "no PR ready to merge", "muted"), "ui", "noMergeReady");
    }
    var line = el("p");
    line.className = "queue-next-to-merge";
    line.appendChild(document.createTextNode("next to merge: "));
    line.appendChild(link(head.url, head.ref));
    line.appendChild(document.createTextNode(" ("));
    line.appendChild(renderPartyTag(head.party, highlightParty));
    line.appendChild(document.createTextNode(")"));
    return explain(line, "ui", "nextToMerge");
  }

  function renderMergeQueue(queue, highlightParty) {
    var article = el("article");
    article.className = "card merge-queue";
    var head = el("div");
    head.className = "card-head";
    head.appendChild(explain(textEl("strong", queue.scope), "scope", scopeKind(queue.scope)));
    head.appendChild(explain(textEl("span", queue.synced_label), "ui", "synced"));
    article.appendChild(head);
    appendAll(article, queue.main.map(renderMainRow));
    article.appendChild(renderNextToMerge(queue.head, highlightParty));
    var list = el("ol");
    list.className = "queue-list";
    appendAll(
      list,
      queue.queue.map(function (entry) {
        return renderQueueEntry(entry, highlightParty);
      })
    );
    article.appendChild(list);
    return article;
  }

  function renderReadyItem(item) {
    var row = el("li");
    row.className = "ready-item";
    row.appendChild(link(item.url, item.ref));
    row.appendChild(textEl("span", item.title));
    row.appendChild(textEl("span", item.party === null ? "from " + item.from : item.party));
    if (item.review_first) {
      var pill = textEl("span", "review first");
      pill.className = "pill lifecycle-ready";
      row.appendChild(explain(pill, "flag", "review first"));
    }
    var notes = el("div");
    notes.className = "ready-notes";
    item.notes.forEach(function (note) {
      notes.appendChild(classedText("p", "note: " + note, "muted"));
    });
    row.appendChild(notes);
    return row;
  }

  function renderReadyForYou(items) {
    var section = document.getElementById("ready-for-you");
    clear(section);
    if (items.length === 0) {
      return;
    }
    section.appendChild(textEl("h2", "ready for you"));
    var list = el("ol");
    appendAll(list, items.map(renderReadyItem));
    section.appendChild(list);
  }

  function renderReviewStatePill(humanState) {
    var pill = classedText("span", humanState, "pill queue-state-" + humanState.split(" ")[0]);
    return explain(pill, "queueState", humanState);
  }

  function renderReviewItem(item) {
    var row = el("li");
    row.className = "ready-item";
    row.appendChild(link(item.url, item.ref));
    row.appendChild(textEl("span", item.title));
    row.appendChild(textEl("span", item.owner));
    row.appendChild(renderReviewStatePill(item.human_state));
    if (item.checks) {
      row.appendChild(classedText("span", item.checks, "muted"));
    }
    var notes = el("div");
    notes.className = "ready-notes";
    item.missing.forEach(function (text) {
      notes.appendChild(classedText("p", "missing: " + text, "muted"));
    });
    row.appendChild(notes);
    return row;
  }

  function renderReadyForReview(items) {
    var section = document.getElementById("ready-for-review");
    clear(section);
    if (items.length === 0) {
      return;
    }
    section.appendChild(textEl("h2", "ready for review (" + items.length + ")"));
    var list = el("ol");
    appendAll(list, items.map(renderReviewItem));
    section.appendChild(list);
  }

  function renderMergeQueues(queues, highlightParty) {
    var section = document.getElementById("merge-queues");
    document.getElementById("pr-filter-slot").appendChild(document.getElementById("pr-filter"));
    clear(section);
    if (queues.length === 0) {
      return;
    }
    var head = el("div");
    head.className = "section-head";
    head.appendChild(textEl("h2", "merge queue"));
    head.appendChild(document.getElementById("pr-filter"));
    section.appendChild(head);
    appendAll(
      section,
      queues.map(function (queue) {
        return renderMergeQueue(queue, highlightParty);
      })
    );
    section.appendChild(classedText("p", "guild never merges: merge in this order by hand", "muted"));
  }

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

  function renderProgress(parties) {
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

  function renderDailyTasks(parties) {
    var section = document.getElementById("daily-tasks");
    clear(section);
    var days = summedDailyTasks(parties);
    if (days.length === 0) {
      return;
    }
    section.appendChild(textEl("h2", "tasks per day"));
    section.appendChild(dailyTasksTable(days));
  }

  function renderGuildTasks(activity) {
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

  function renderActivityChart(activity) {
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

  function prMatchesStateFilter(pr) {
    if (state.stateFilter === "all") {
      return true;
    }
    if (state.stateFilter === "needs-ask-answer") {
      return pr.needs_ask_answer;
    }
    if (state.stateFilter === "fixes-main") {
      return pr.fixes_main;
    }
    if (state.stateFilter === "fixes-flaky") {
      return pr.fixes_flaky;
    }
    if (state.stateFilter === "needs-human-pr-review") {
      return pr.needs_human_pr_review;
    }
    return pr.lifecycle === state.stateFilter;
  }

  function renderChecks(pr) {
    var checks = el("span");
    if (pr.checks_failing === 0 && pr.checks_passing === 0 && pr.checks_pending === 0) {
      var none = textEl("span", "no checks");
      none.className = "checks-none";
      checks.appendChild(explain(none, "checks", "none"));
      return checks;
    }
    var failing = textEl("span", "✗" + pr.checks_failing);
    failing.className = pr.checks_failing > 0 ? "checks-failing" : "checks-clear";
    var passing = textEl("span", "✓" + pr.checks_passing);
    passing.className = "checks-passing";
    checks.appendChild(explain(failing, "checks", "failing"));
    checks.appendChild(document.createTextNode(" "));
    checks.appendChild(explain(passing, "checks", "passing"));
    if (pr.checks_pending > 0) {
      var pending = textEl("span", "⏳" + pr.checks_pending);
      pending.className = "checks-pending";
      checks.appendChild(document.createTextNode(" "));
      checks.appendChild(explain(pending, "checks", "pending"));
    }
    return checks;
  }

  var PR_STATE_CLASSES = {
    "fixes-main": "is-blocked",
    "needs-ask-answer": "is-blocked",
    "blocked-external": "is-blocked",
    converging: "is-waiting",
    "needs-human-pr-review": "is-waiting",
    ready: "is-ready",
  };

  function renderPr(pr) {
    var row = el("li");
    row.className = PR_STATE_CLASSES[pr.lifecycle] ? "pr " + PR_STATE_CLASSES[pr.lifecycle] : "pr";
    var head = el("div");
    head.className = "pr-head";
    head.appendChild(link(pr.url, pr.repo + "#" + pr.number));
    var lifecycle = textEl("span", pr.lifecycle);
    lifecycle.className = "pill lifecycle-" + pr.lifecycle;
    head.appendChild(explain(lifecycle, "lifecycle", pr.lifecycle));
    if (pr.branch) {
      head.appendChild(branchEl(pr.branch));
    }
    if (pr.fixes_main) {
      var fixesMain = textEl("span", "fixes-main");
      fixesMain.className = "pill lifecycle-fixes-main";
      head.appendChild(explain(fixesMain, "flag", "fixes-main"));
    }
    if (pr.fixes_flaky) {
      var fixesFlaky = textEl("span", "fixes-flaky");
      fixesFlaky.className = "pill lifecycle-fixes-flaky";
      head.appendChild(explain(fixesFlaky, "flag", "fixes-flaky"));
    }
    if (pr.needs_ask_answer) {
      var ask = textEl("span", "needs-ask-answer");
      ask.className = "pill lifecycle-needs-ask-answer";
      head.appendChild(explain(ask, "flag", "needs-ask-answer"));
      if (pr.ask_id !== null) {
        ask.textContent = "needs-ask-answer (ask #" + pr.ask_id + ")";
        ask.title = "An open ask refs this PR; answering ask #" + pr.ask_id + " unblocks it.";
      }
    }
    if (pr.needs_human_pr_review) {
      var review = textEl("span", "needs-human-pr-review");
      review.className = "pill lifecycle-needs-human-pr-review";
      head.appendChild(explain(review, "flag", "needs-human-pr-review"));
    }
    if (isManuallyBlocked(pr.blocked_external)) {
      head.appendChild(renderBlockedExternalPill(pr.blocked_external));
      head.appendChild(textEl("span", pr.blocked_external));
    }
    if (pr.base_branch && DEFAULT_BRANCHES.indexOf(pr.base_branch) === -1) {
      var base = textEl("span", "on " + pr.base_branch);
      base.className = "branch";
      head.appendChild(explain(base, "ui", "baseBranch"));
    }
    appendAll(head, renderReasonTexts(pr.review_reasons));
    if (pr.behind) {
      var behind = classedText("span", pr.behind, "muted");
      behind.title = "The PR branch is " + pr.behind.split(" ")[0] + " commits behind its base branch, as of its last local push.";
      head.appendChild(behind);
    }
    head.appendChild(renderChecks(pr));
    head.appendChild(renderPrMenu(pr.repo + "#" + pr.number, pr.blocked_external, "card"));
    row.appendChild(head);
    row.appendChild(renderPrBlockControls(pr.repo + "#" + pr.number, pr.blocked_external, "card"));
    if (pr.card_url) {
      row.appendChild(link(pr.card_url, pr.card));
    } else if (pr.card) {
      row.appendChild(textEl("span", pr.card));
    }
    row.appendChild(textEl("span", pr.what));
    if (pr.dates) {
      row.appendChild(datesEl("span", pr.dates));
    }
    if (pr.waits) {
      row.appendChild(textEl("span", "waits: " + pr.waits));
    }
    return row;
  }

  function renderPrList(prs) {
    var visible = prs.filter(prMatchesStateFilter);
    if (visible.length === 0) {
      return null;
    }
    var list = el("ul");
    list.className = "pr-list";
    appendAll(list, visible.map(renderPr));
    return list;
  }

  function renderTaskMoveSelect(quest, task) {
    var select = el("select");
    var placeholder = textEl("option", "move to...");
    placeholder.value = "";
    select.appendChild(placeholder);
    quest.move_targets.forEach(function (target) {
      var option = textEl("option", target.open ? target.slug + " (open)" : target.slug);
      option.value = target.slug;
      select.appendChild(option);
    });
    select.addEventListener("change", function () {
      if (select.value === "") {
        return;
      }
      postTaskMove(quest.slug, task.tid, select.value);
    });
    return select;
  }

  function taskMenuItems(quest, task) {
    var key = quest.slug + "/" + task.tid;
    var items = [];
    var movable = task.state === "queued" || task.state === "blocked";
    if (movable && quest.move_targets.length > 0) {
      items.push({
        label: "Move to...",
        danger: false,
        disabled: false,
        handler: function () {
          state.taskMoveOpen[key] = true;
          fetchBoard();
        },
      });
    }
    if (task.state !== "done") {
      items.push({
        label: "Discard",
        danger: true,
        disabled: false,
        handler: function () {
          confirmDialog({
            title: "Discard " + task.tid,
            message: "Discard " + task.tid + " (" + task.title + ") from " + quest.slug + ". It can be restored later.",
            askReason: true,
            askForce: true,
            confirmLabel: "Discard",
            onConfirm: function (result) {
              postTaskDiscard(quest.slug, task.tid, "discard", { reason: result.reason, force: result.force });
            },
          });
        },
      });
    }
    return items;
  }

  function renderTaskControls(quest, task) {
    var key = quest.slug + "/" + task.tid;
    var controls = el("span");
    controls.className = "task-controls";
    if (state.taskMoveOpen[key]) {
      controls.appendChild(renderTaskMoveSelect(quest, task));
    }
    controls.appendChild(classedText("span", state.taskMoveStatuses[key] || "", "ask-status"));
    controls.appendChild(classedText("span", state.taskDiscardStatuses[key] || "", "ask-status"));
    return controls;
  }

  function appendTaskMenu(head, quest, task) {
    var items = taskMenuItems(quest, task);
    if (items.length === 0) {
      return;
    }
    head.appendChild(renderRowMenu("task|" + quest.slug + "/" + task.tid, items));
  }

  function renderDiscardedTask(quest, task) {
    var item = el("li");
    item.className = "task task-discarded";
    var head = el("div");
    head.className = "task-head";
    head.appendChild(textEl("span", task.tid));
    head.appendChild(textEl("span", task.title));
    item.appendChild(head);
    item.appendChild(classedText("p", "discarded by " + task.by + " on " + shortLocalDate(task.at) + ": " + task.reason, "muted"));
    item.appendChild(
      ideaActionButton("Restore", "", false, function () {
        postTaskDiscard(quest.slug, task.tid, "restore", {});
      })
    );
    item.appendChild(classedText("span", state.taskDiscardStatuses[quest.slug + "/" + task.tid] || "", "ask-status"));
    return item;
  }

  function renderDiscardedTasks(quest) {
    var details = el("details");
    details.className = "discarded-tasks";
    details.appendChild(textEl("summary", "Discarded (" + quest.discarded.length + ")"));
    var list = el("ul");
    list.className = "task-list";
    appendAll(
      list,
      quest.discarded.map(function (task) {
        return renderDiscardedTask(quest, task);
      })
    );
    details.appendChild(list);
    return details;
  }

  function renderTask(quest, task) {
    var item = el("li");
    item.className = "task task-" + task.state;
    var head = el("div");
    head.className = "task-head";
    head.appendChild(textEl("span", task.tid));
    head.appendChild(textEl("span", task.title));
    if (task.no_sdd) {
      head.appendChild(classedText("span", "no sdd", "muted"));
    }
    var taskState = textEl("span", task.state);
    taskState.className = "state state-" + task.state;
    head.appendChild(explain(taskState, "taskState", task.state));
    if (task.card_url) {
      head.appendChild(link(task.card_url, task.tid + " card"));
    }
    appendTaskMenu(head, quest, task);
    item.appendChild(head);
    if (task.dates) {
      item.appendChild(datesEl("p", task.dates));
    }
    item.appendChild(renderTaskControls(quest, task));
    if (task.summary) {
      item.appendChild(textEl("p", task.summary));
    }
    if (task.blocked_reason) {
      item.appendChild(textEl("p", "blocked: " + task.blocked_reason));
    }
    var prList = renderPrList(task.prs);
    if (prList) {
      item.appendChild(prList);
    }
    return item;
  }

  function renderCloseBlockerList(label, items) {
    if (items.length === 0) {
      return null;
    }
    var block = el("div");
    block.className = "party-drift";
    block.appendChild(textEl("h4", label));
    var list = el("ul");
    items.forEach(function (item) {
      list.appendChild(textEl("li", item));
    });
    block.appendChild(list);
    return block;
  }

  function renderCloseBlockers(blockers) {
    var wrapper = el("div");
    var badge = textEl("span", "can't close: drift");
    badge.className = "status-badge badge-warn";
    wrapper.appendChild(explain(badge, "ui", "closeBlocked"));
    var sections = [
      renderCloseBlockerList("yours", blockers.own),
      renderCloseBlockerList(
        "other parties",
        blockers.foreign.map(function (item) {
          return item.text + " (party " + item.party + ")";
        })
      ),
    ];
    sections.forEach(function (section) {
      if (section) {
        wrapper.appendChild(section);
      }
    });
    return wrapper;
  }

  function renderQuestRelease(quest) {
    var actions = el("div");
    actions.className = "notice-actions";
    actions.appendChild(
      ideaActionButton("Release", "", state.questBusy[quest.slug] === true, function () {
        postQuest("/api/quests/" + quest.slug + "/release", {}, quest.slug, function () {});
      })
    );
    actions.appendChild(classedText("span", state.questStatuses[quest.slug] || "", "ask-status"));
    return actions;
  }

  function renderQuestOrder(quest) {
    var actions = el("div");
    actions.className = "notice-actions";
    actions.appendChild(textEl("span", "runs after: "));
    var select = el("select");
    select.dataset.focusKey = "quest-" + quest.slug + "-order";
    var none = option("");
    none.textContent = "no order";
    select.appendChild(none);
    quest.order_options.forEach(function (slug) {
      select.appendChild(option(slug));
    });
    select.value = quest.after === null ? "" : quest.after;
    select.disabled = state.questBusy[quest.slug] === true;
    select.addEventListener("change", function () {
      postQuest(
        "/api/quests/" + quest.slug + "/order",
        { after: select.value === "" ? null : select.value },
        quest.slug,
        function () {}
      );
    });
    actions.appendChild(select);
    return actions;
  }

  function renderQuest(quest) {
    var article = el("div");
    article.className = "quest";
    article.appendChild(textEl("h4", quest.slug + " — " + quest.title));
    if (quest.dates) {
      article.appendChild(datesEl("p", quest.dates));
    }
    if (quest.close_blockers) {
      article.appendChild(renderCloseBlockers(quest.close_blockers));
    }
    var list = el("ul");
    list.className = "task-list";
    appendAll(
      list,
      quest.tasks.map(function (task) {
        return renderTask(quest, task);
      })
    );
    article.appendChild(list);
    if (quest.discarded.length > 0) {
      article.appendChild(renderDiscardedTasks(quest));
    }
    if (quest.order_options.length > 0 || quest.after !== null) {
      article.appendChild(renderQuestOrder(quest));
    }
    if (quest.releasable) {
      article.appendChild(renderQuestRelease(quest));
    }
    return article;
  }

  function joinInline(items) {
    var line = classedText("span", "", "inline-facts muted");
    items.forEach(function (item, index) {
      if (index > 0) {
        line.appendChild(document.createTextNode(" · "));
      }
      line.appendChild(item);
    });
    return line;
  }

  function renderRoleBadge(raids) {
    var badge = el("span");
    var modifier = raids.length === 0 ? "role-solo" : "role-member";
    explain(badge, "role", modifier.slice("role-".length));
    badge.textContent =
      raids.length === 0
        ? "solo"
        : raids
            .slice()
            .sort(function (a, b) {
              return a.raid < b.raid ? -1 : a.raid > b.raid ? 1 : 0;
            })
            .map(function (raid) {
              return raid.raid;
            })
            .join(", ");
    return badge;
  }

  function renderRemainingBadge(remaining) {
    if (remaining.all_done) {
      return explain(textEl("span", "all done"), "ui", "allDone");
    }
    var left = remaining.pending + remaining.extra_prs;
    var badge = textEl("span", left + " left");
    explain(badge, "ui", "remaining");
    var perQuest = remaining.quests
      .map(function (quest) {
        return quest.slug + " " + quest.done + "/" + quest.total;
      })
      .join(", ");
    badge.title = badge.title + (perQuest === "" ? "" : " " + perQuest);
    return badge;
  }

  function renderPartyHandoffStatus(party) {
    return classedText("span", state.partyHandoffStatuses[party.name] || "", "ask-status");
  }

  function renderPartyReviveControls(party) {
    var controls = el("span");
    controls.className = "pr-block-controls";
    var button = explain(textEl("button", "Revive"), "ui", "reviveParty");
    button.type = "button";
    button.disabled = state.partyReviveBusy[party.name] === true;
    button.addEventListener("click", function () {
      postReviveEntry(partyReviveUrl(party.name), state.partyReviveStatuses, state.partyReviveBusy, party.name);
    });
    controls.appendChild(button);
    controls.appendChild(classedText("span", state.partyReviveStatuses[party.name] || "", "ask-status"));
    return controls;
  }

  function partyParkButton(party, label, handler) {
    var button = textEl("button", label);
    button.type = "button";
    button.disabled = state.partyParkBusy[party.name] === true;
    button.addEventListener("click", handler);
    return button;
  }

  function renderPartyParkInput(party) {
    var input = el("input");
    input.type = "text";
    input.className = "block-reason";
    input.placeholder = "what it waits on";
    input.value = state.partyParkDrafts[party.name] || "";
    input.disabled = state.partyParkBusy[party.name] === true;
    input.dataset.focusKey = "park|" + party.name;
    input.addEventListener("input", function () {
      state.partyParkDrafts[party.name] = input.value;
    });
    return input;
  }

  function renderPartyParkControls(party) {
    var controls = el("span");
    controls.className = "pr-block-controls";
    if (party.parked === null && state.partyParkOpen[party.name]) {
      controls.appendChild(renderPartyParkInput(party));
      controls.appendChild(
        partyParkButton(party, "Confirm park", function () {
          submitPartyPark(party.name);
        })
      );
    }
    var status = textEl("span", state.partyParkStatuses[party.name] || "");
    status.className = "ask-status";
    controls.appendChild(status);
    return controls;
  }

  function partyMenuItems(party) {
    var items = [];
    if (party.state === "active" && !party.has_live_leader) {
      items.push({
        label: "Hand off",
        danger: false,
        disabled: state.partyHandoffBusy[party.name] === true,
        handler: function () {
          postPartyHandoffAction(party.name);
        },
      });
    }
    if (party.state === "closed") {
      return items;
    }
    var parkBusy = state.partyParkBusy[party.name] === true;
    if (party.parked !== null) {
      items.push({
        label: "Unpark",
        danger: false,
        disabled: parkBusy,
        handler: function () {
          postPartyParkAction(party.name, "unpark", {});
        },
      });
    } else if (!state.partyParkOpen[party.name]) {
      items.push({
        label: "Park",
        danger: false,
        disabled: parkBusy,
        handler: function () {
          state.partyParkOpen[party.name] = true;
          fetchBoard();
        },
      });
    }
    items.push({
      label: party.starred ? "Unstar" : "Star",
      danger: false,
      disabled: state.partyStarBusy[party.name] === true,
      handler: function () {
        postPartyStarAction(party.name, party.starred ? "unstar" : "star");
      },
    });
    if (!state.partyGoalOpen[party.name]) {
      items.push({
        label: "Edit goal",
        danger: false,
        disabled: state.partyGoalBusy[party.name] === true,
        handler: function () {
          state.partyGoalOpen[party.name] = true;
          state.partyGoalDrafts[party.name] = { goal: party.goal || "", done_when: party.done_when || "" };
          fetchBoard();
        },
      });
    }
    return items;
  }

  function renderPartyGoalInput(party, field, placeholder) {
    var input = el("input");
    input.type = "text";
    input.className = "block-reason";
    input.placeholder = placeholder;
    input.value = state.partyGoalDrafts[party.name][field];
    input.disabled = state.partyGoalBusy[party.name] === true;
    input.dataset.focusKey = "goal-" + field + "|" + party.name;
    input.addEventListener("input", function () {
      state.partyGoalDrafts[party.name][field] = input.value;
    });
    return input;
  }

  function renderPartyGoalControls(party) {
    var controls = el("span");
    controls.className = "pr-block-controls";
    if (state.partyGoalOpen[party.name]) {
      controls.appendChild(renderPartyGoalInput(party, "goal", "goal"));
      controls.appendChild(renderPartyGoalInput(party, "done_when", "done when"));
      var save = textEl("button", "Save goal");
      save.type = "button";
      save.disabled = state.partyGoalBusy[party.name] === true;
      save.addEventListener("click", function () {
        submitPartyGoal(party.name);
      });
      controls.appendChild(save);
    }
    var status = textEl("span", state.partyGoalStatuses[party.name] || "");
    status.className = "ask-status";
    controls.appendChild(status);
    return controls;
  }

  function renderPartyActions(party) {
    var actions = el("div");
    actions.className = "party-actions";
    if (party.revivable) {
      actions.appendChild(renderPartyReviveControls(party));
    }
    actions.appendChild(renderPartyHandoffStatus(party));
    actions.appendChild(renderPartyParkControls(party));
    actions.appendChild(renderPartyGoalControls(party));
    actions.appendChild(classedText("span", state.partyStarStatuses[party.name] || "", "ask-status"));
    return actions;
  }

  function renderPartyWaits(waits) {
    if (waits.length === 0) {
      return null;
    }
    var line = el("p");
    line.className = "party-waits";
    line.appendChild(textEl("span", "waits on: "));
    waits.forEach(function (wait) {
      var pill = textEl("span", wait.label);
      pill.className = "pill lifecycle-converging";
      pill.dataset.waitKind = wait.kind;
      line.appendChild(explain(pill, "partyWait", wait.kind));
    });
    return line;
  }

  function partyOrigin(party) {
    var parts = [];
    if (party.dates !== null) {
      parts.push(datesAge(party.dates));
    }
    if (party.from_adventurer !== null) {
      parts.push("from adventurer " + party.from_adventurer);
    }
    if (party.reason !== null) {
      parts.push("reason: " + party.reason);
    }
    if (party.goal === null) {
      parts.push("no goal");
    } else {
      parts.push("goal: " + party.goal);
    }
    if (party.done_when !== null) {
      parts.push("done when: " + party.done_when);
    }
    return parts.join(" · ");
  }

  function renderParty(party) {
    var details = el("details");
    details.className = party.stopped_without_report ? "party is-blocked" : "party";
    details.open = partyOpen(party.name);
    details.addEventListener("toggle", function () {
      state.openParties[party.name] = details.open;
    });

    var summary = el("summary");
    summary.appendChild(textEl("strong", party.name));
    summary.appendChild(renderStatusBadge(party.status));
    if (party.stopped_without_report) {
      summary.appendChild(classedText("span", STOPPED_WITHOUT_REPORT_TEXT, "pill stopped-without-report"));
    }
    var facts = [renderRoleBadge(party.raids), renderRemainingBadge(party.remaining)];
    if (party.ctx !== null) {
      var ctxSource = party.ctx.source === "configured" ? "" : " (" + party.ctx.source + ")";
      var ctxText = textEl("span", "context " + party.ctx.pct + "% / " + party.ctx.threshold + "%" + ctxSource);
      ctxText.className = party.ctx.high ? "text-warn" : "";
      facts.push(explain(ctxText, "ui", party.ctx.high ? "ctxHigh" : "ctx"));
    }
    facts.push(explain(textEl("span", party.state), "partyState", party.state));
    facts.push(explain(textEl("span", "gen " + party.generation), "ui", "generation"));
    var leaderKey = "noLeader";
    var leaderText = "no leader";
    if (party.leader_session_name) {
      leaderKey = "leader";
      leaderText = party.leader_session_name;
    } else if (party.leader_session_id) {
      leaderKey = "unnamedLeader";
      leaderText = "unnamed session " + party.leader_session_id.slice(0, 8);
    }
    facts.push(explain(textEl("span", leaderText), "ui", leaderKey));
    summary.appendChild(joinInline(facts));
    var menuItems = partyMenuItems(party);
    if (menuItems.length > 0) {
      summary.appendChild(renderRowMenu("party|" + party.name, menuItems));
    }
    details.appendChild(summary);

    var statusDetail = renderStatusDetail(party.status);
    if (statusDetail !== null) {
      details.appendChild(statusDetail);
    }

    var origin = partyOrigin(party);
    if (origin !== null) {
      var originLine = explain(textEl("p", origin), "ui", "bindingReason");
      if (party.dates !== null) {
        originLine.title = originLine.title + " " + party.dates;
      }
      details.appendChild(originLine);
    }

    if (party.quest_order !== null) {
      var orderText = "quest order: " + party.quest_order.current;
      if (party.quest_order.next !== null) {
        orderText += " → " + party.quest_order.next;
      }
      details.appendChild(classedText("p", orderText, "muted"));
    }

    var partyWaits = renderPartyWaits(party.waits);
    if (partyWaits) {
      details.appendChild(partyWaits);
    }

    if (party.resume_command !== null) {
      var resumeLine = el("p");
      resumeLine.className = "resume-command";
      resumeLine.appendChild(textEl("span", "resume: "));
      resumeLine.appendChild(textEl("code", party.resume_command));
      details.appendChild(explain(resumeLine, "ui", "resumeCommand"));
    }

    details.appendChild(renderPartyActions(party));

    if (party.caps !== null && party.caps.cap !== null) {
      details.appendChild(explain(textEl("p", "open PRs " + party.caps.open + "/" + party.caps.cap), "ui", "openPrs"));
    }
    if (party.caps !== null && party.caps.wait !== null) {
      details.appendChild(explain(classedText("p", party.caps.wait, "queue-reason"), "ui", "capWait"));
    }
    var partyDrift = renderPartyDrift(party.drift);
    if (partyDrift) {
      details.appendChild(partyDrift);
    }

    if (party.ideas.length > 0) {
      details.appendChild(textEl("p", "ideas: " + party.ideas.map(ideaSummary).join(", ")));
    }

    if (party.followups.length > 0) {
      details.appendChild(textEl("p", "left: " + party.followups.map(function (followup) {
        return followup.slug + " — " + followup.title + " (" + followup.state + ")";
      }).join(", ")));
    }

    appendAll(details, party.quests.map(renderQuest));

    var orphanPrs = renderPrList(party.prs);
    if (orphanPrs) {
      details.appendChild(textEl("h4", "PRs outside active tasks"));
      details.appendChild(orphanPrs);
    }

    if (party.claims.length > 0) {
      var claimsText = party.claims
        .map(function (claim) {
          return claim.dates ? claim.area + " (" + datesAge(claim.dates) + ")" : claim.area;
        })
        .join(", ");
      details.appendChild(explain(textEl("p", "claims: " + claimsText), "ui", "claims"));
    }

    var raidsList = renderRaidMembershipList(party.raids);
    if (raidsList) {
      details.appendChild(textEl("h4", "raids"));
      details.appendChild(raidsList);
    }

    return details;
  }

  function renderRaidMembership(raid) {
    var item = el("li");
    item.className = "raid";
    item.appendChild(textEl("span", raid.raid));
    return item;
  }

  function renderRaidMembershipList(raids) {
    if (raids.length === 0) {
      return null;
    }
    var list = el("ul");
    list.className = "raid-list";
    appendAll(list, raids.map(renderRaidMembership));
    return list;
  }

  function renderParties(parties) {
    var section = document.getElementById("parties");
    clear(section);
    section.appendChild(textEl("h2", "parties"));
    appendAll(section, parties.map(renderParty));
  }

  function option(value) {
    var node = el("option");
    node.value = value;
    node.textContent = value;
    return node;
  }

  function applyPartyFilter(data) {
    if (state.partyFilter === "all") {
      return data;
    }
    return {
      generated_at: data.generated_at,
      ideas: data.ideas,
      exported_ideas: data.exported_ideas,
      adventurers: data.adventurers,
      health_jobs: data.health_jobs,
      solo_players: data.solo_players,
      solo_channel: data.solo_channel,
      solo_pending: [],
      asks: data.asks.filter(function (ask) {
        return ask.party === state.partyFilter;
      }),
      notices: data.notices.filter(function (notice) {
        return notice.party === state.partyFilter;
      }),
      memory: data.memory.filter(function (item) {
        return item.party === state.partyFilter;
      }),
      blocked: data.blocked.filter(function (entry) {
        return entry.party === state.partyFilter;
      }),
      parties: data.parties.filter(function (party) {
        return party.name === state.partyFilter;
      }),
      drift: filterDriftByParties(data.drift, [state.partyFilter]),
      projects: data.projects,
      raids: data.raids,
      merge_queues: filterMergeQueuesByParty(data.merge_queues, state.partyFilter),
      ready_for_you: data.ready_for_you.filter(function (item) {
        return item.party === state.partyFilter;
      }),
      ready_for_review: data.ready_for_review.filter(function (item) {
        return item.party === state.partyFilter;
      }),
    };
  }

  function filterMergeQueuesByParty(queues, partyName) {
    var matches = function (entry) {
      return entry.party === partyName;
    };
    return queues
      .map(function (queue) {
        return Object.assign({}, queue, { queue: queue.queue.filter(matches) });
      })
      .filter(function (queue) {
        return queue.queue.length > 0;
      });
  }

  function raidMembers(raids, raidName) {
    var match = raids.filter(function (raid) {
      return raid.name === raidName;
    });
    return match.length > 0 ? match[0].members : [];
  }

  function applyRaidFilter(data) {
    if (state.raidFilter === "all") {
      return data;
    }
    var members = raidMembers(data.raids, state.raidFilter);
    var scope = "raid:" + state.raidFilter;
    return {
      generated_at: data.generated_at,
      ideas: data.ideas,
      exported_ideas: data.exported_ideas,
      adventurers: data.adventurers,
      health_jobs: data.health_jobs,
      solo_players: data.solo_players,
      solo_channel: data.solo_channel,
      solo_pending: [],
      asks: data.asks.filter(function (ask) {
        return members.indexOf(ask.party) !== -1;
      }),
      notices: data.notices.filter(function (notice) {
        return notice.scope === scope;
      }),
      memory: data.memory.filter(function (item) {
        return members.indexOf(item.party) !== -1;
      }),
      blocked: data.blocked.filter(function (entry) {
        return members.indexOf(entry.party) !== -1;
      }),
      parties: data.parties.filter(function (party) {
        return members.indexOf(party.name) !== -1;
      }),
      drift: filterDriftByParties(data.drift, members),
      projects: data.projects,
      raids: data.raids,
      merge_queues: data.merge_queues.filter(function (queue) {
        return queue.scope === "raid:" + state.raidFilter;
      }),
      ready_for_you: data.ready_for_you.filter(function (item) {
        return item.scopes.indexOf(scope) !== -1;
      }),
      ready_for_review: data.ready_for_review.filter(function (item) {
        return members.indexOf(item.party) !== -1;
      }),
    };
  }

  function rememberFocus() {
    var active = document.activeElement;
    state.focusedAskId = null;
    state.focusedKey = null;
    if (active && active.dataset && active.dataset.focusKey) {
      state.focusedKey = active.dataset.focusKey;
      state.focusStart = active.selectionStart;
      state.focusEnd = active.selectionEnd;
    }
    if (active && active.dataset && active.dataset.askId) {
      state.focusedAskId = active.dataset.askId;
      state.focusStart = active.selectionStart;
      state.focusEnd = active.selectionEnd;
    }
  }

  function restoreKeyedFocus() {
    var inputs = document.querySelectorAll("[data-focus-key]");
    Array.prototype.forEach.call(inputs, function (input) {
      if (input.dataset.focusKey === state.focusedKey && !input.disabled) {
        input.focus();
        input.setSelectionRange(state.focusStart, state.focusEnd);
      }
    });
  }

  function restoreFocus() {
    if (state.focusedKey !== null) {
      restoreKeyedFocus();
    }
    if (state.focusedAskId === null) {
      return;
    }
    var areas = document.querySelectorAll("textarea.answer-field");
    Array.prototype.forEach.call(areas, function (area) {
      if (area.dataset.askId === state.focusedAskId && !area.disabled) {
        area.focus();
        area.setSelectionRange(state.focusStart, state.focusEnd);
      }
    });
  }

  var RESOURCE_FLAG_LABELS = {
    merged: "merged, still on disk",
    closed: "closed, still on disk",
    orphaned: "orphaned",
    dangling: "dangling",
    unused: "unused",
  };
  var BYTE_UNITS = [[1e12, "TB", 1], [1e9, "GB", 1], [1e6, "MB", 0], [1e3, "kB", 0]];

  function formatBytes(value) {
    if (value === null) {
      return "?";
    }
    for (var index = 0; index < BYTE_UNITS.length; index += 1) {
      var unit = BYTE_UNITS[index];
      if (value >= unit[0]) {
        return (value / unit[0]).toFixed(unit[2]) + " " + unit[1];
      }
    }
    return value + " B";
  }

  function signedBytes(value) {
    if (value === null) {
      return "?";
    }
    return (value < 0 ? "-" : "+") + formatBytes(Math.abs(value));
  }

  var DISK_WARN_PERCENT = 70;
  var DISK_BAD_PERCENT = 85;
  var RAM_BAD_RATIO = 0.1;
  var RAM_WARN_RATIO = 0.25;
  var CPU_BAD_PER_CORE = 1.5;
  var CPU_WARN_PER_CORE = 0.8;

  function pill(text, tone) {
    if (tone === "ok") {
      return classedText("span", text, "muted");
    }
    return classedText("span", text, "pill res-" + tone);
  }

  function deltaPill(text, value) {
    if (value === null) {
      return pill(text, "dim");
    }
    return pill(text, value > 0 ? "warn" : "ok");
  }

  function diskTone(percent) {
    if (percent >= DISK_BAD_PERCENT) {
      return "bad";
    }
    return percent >= DISK_WARN_PERCENT ? "warn" : "ok";
  }

  function ramTone(machine) {
    if (machine.mem_available < machine.mem_total * RAM_BAD_RATIO) {
      return "bad";
    }
    return machine.mem_available < machine.mem_total * RAM_WARN_RATIO ? "warn" : "ok";
  }

  function cpuTone(loadPerCore) {
    if (loadPerCore >= CPU_BAD_PER_CORE) {
      return "bad";
    }
    return loadPerCore >= CPU_WARN_PER_CORE ? "warn" : "ok";
  }

  function diskText(machine) {
    return "disk " + machine.disk_percent + "% used (" + formatBytes(machine.disk_used) + " of " + formatBytes(machine.disk_total) + ")";
  }

  function resourceDeltaPill(entry, hasBaseline) {
    if (!hasBaseline) {
      return null;
    }
    if (entry.new) {
      return pill("new", "warn");
    }
    return deltaPill(signedBytes(entry.delta_bytes), entry.delta_bytes);
  }

  function renderResourceItem(entry, hasBaseline) {
    var row = el("li");
    row.appendChild(textEl("code", entry.item));
    row.appendChild(textEl("span", " " + formatBytes(entry.bytes) + " "));
    var delta = resourceDeltaPill(entry, hasBaseline);
    if (delta) {
      row.appendChild(delta);
    }
    if (entry.state !== "ok") {
      row.appendChild(pill(entry.state, "dim"));
    }
    if (entry.flag) {
      row.appendChild(explain(pill(RESOURCE_FLAG_LABELS[entry.flag] || entry.flag, "warn"), "resourceFlag", entry.flag));
    }
    return row;
  }

  function renderResourceCategoryHeading(category, hasBaseline) {
    var heading = el("h4");
    if (category.category === "docker") {
      heading.appendChild(textEl("span", "docker "));
      heading.appendChild(pill(category.state, "dim"));
      heading.appendChild(textEl("span", " (" + category.detail + ")"));
      return heading;
    }
    heading.appendChild(textEl("span", category.category + " " + formatBytes(category.bytes) + " "));
    if (hasBaseline && category.delta_bytes !== null) {
      heading.appendChild(deltaPill(signedBytes(category.delta_bytes), category.delta_bytes));
    }
    if (category.state !== "ok") {
      heading.appendChild(pill(category.state, "dim"));
    }
    return heading;
  }

  function renderResourceCategory(project, category, hasBaseline) {
    var wrapper = el("div");
    wrapper.appendChild(explain(renderResourceCategoryHeading(category, hasBaseline), "resourceCategory", category.category));
    var items = project.items.filter(function (entry) {
      return entry.category === category.category;
    });
    items.sort(function (left, right) {
      return (right.bytes === null ? -1 : right.bytes) - (left.bytes === null ? -1 : left.bytes);
    });
    var list = el("ul");
    items.slice(0, RESOURCE_ITEMS_PER_CATEGORY).forEach(function (entry) {
      list.appendChild(renderResourceItem(entry, hasBaseline));
    });
    if (items.length > RESOURCE_ITEMS_PER_CATEGORY) {
      list.appendChild(textEl("li", "(+" + (items.length - RESOURCE_ITEMS_PER_CATEGORY) + " more)"));
    }
    wrapper.appendChild(list);
    return wrapper;
  }

  function renderResourceHeadline(label, project) {
    var hasBaseline = project.baseline_at !== null;
    var summary = el("summary");
    summary.appendChild(textEl("span", label + " total " + formatBytes(project.total_bytes) + " "));
    if (hasBaseline && project.delta_bytes !== null) {
      summary.appendChild(deltaPill(signedBytes(project.delta_bytes), project.delta_bytes));
    }
    if (!hasBaseline) {
      summary.appendChild(textEl("span", "no earlier sample"));
    }
    return summary;
  }

  function renderResourceProject(label, project) {
    var details = el("details");
    details.className = "party";
    details.open = state.openResourceProjects[label] === true;
    details.addEventListener("toggle", function () {
      state.openResourceProjects[label] = details.open;
    });
    details.appendChild(renderResourceHeadline(label, project));
    var hasBaseline = project.baseline_at !== null;
    project.categories.forEach(function (category) {
      details.appendChild(renderResourceCategory(project, category, hasBaseline));
    });
    if (project.growers.length > 0) {
      var growers = project.growers.map(function (grower) {
        return grower.item + " " + signedBytes(grower.delta_bytes);
      });
      details.appendChild(textEl("p", "top growers: " + growers.join(", ")));
    }
    return details;
  }

  function diskPill(machine) {
    if (machine.disk_percent === null) {
      return pill("disk n/a", "dim");
    }
    return pill(diskText(machine), diskTone(machine.disk_percent));
  }

  function ramPill(machine) {
    if (machine.mem_available === null) {
      return pill("ram n/a", "dim");
    }
    return pill("ram " + formatBytes(machine.mem_available) + " available of " + formatBytes(machine.mem_total), ramTone(machine));
  }

  function cpuPill(machine) {
    if (machine.load_per_core === null) {
      return pill("cpu n/a", "dim");
    }
    var text = "cpu " + machine.load_per_core.toFixed(1) + "/core (load " + machine.load1.toFixed(1) + " on " + machine.cpu_count + " cores, 15m " + machine.load15.toFixed(1) + ")";
    return pill(text, cpuTone(machine.load_per_core));
  }

  function dockerPill(machine) {
    if (machine.docker === null) {
      return pill("docker n/a", "dim");
    }
    var text = "docker " + formatBytes(machine.docker.total) + " (reclaimable " + formatBytes(machine.docker.images_reclaimable) + ")";
    return pill(text, machine.docker.images_reclaimable > 0 ? "warn" : "ok");
  }

  function resourceMachinePills(machine, since) {
    var pills = [diskPill(machine)];
    if (machine.disk_delta !== null) {
      pills.push(deltaPill(signedBytes(machine.disk_delta) + " in " + since, machine.disk_delta));
    }
    pills.push(ramPill(machine));
    pills.push(cpuPill(machine));
    pills.push(dockerPill(machine));
    pills.push(pill("guild.db " + formatBytes(machine.guild_db_bytes), "dim"));
    if (machine.untracked_growth !== null) {
      pills.push(deltaPill("untracked growth: " + signedBytes(machine.untracked_growth), machine.untracked_growth));
    }
    return pills;
  }

  function renderSidebarResources(model) {
    var target = document.getElementById("sidebar-resources");
    clear(target);
    if (model.machine === null || model.machine.disk_percent === null) {
      return;
    }
    target.appendChild(pill("disk " + model.machine.disk_percent + "%", diskTone(model.machine.disk_percent)));
  }

  function renderResourceProjects(model) {
    var details = el("details");
    details.open = state.resourcesOpen;
    details.addEventListener("toggle", function () {
      state.resourcesOpen = details.open;
    });
    details.appendChild(textEl("summary", "projects"));
    model.projects.forEach(function (project) {
      details.appendChild(renderResourceProject(project.name, project));
    });
    if (model.unattributed !== null) {
      details.appendChild(renderResourceProject("unattributed", model.unattributed));
    }
    return details;
  }

  function renderCompactControls() {
    var controls = el("p");
    var button = textEl("button", "Compact db");
    button.type = "button";
    button.disabled = state.compactBusy;
    button.addEventListener("click", postCompact);
    controls.appendChild(button);
    controls.appendChild(classedText("span", state.compactStatus, "ask-status"));
    var collect = textEl("button", "Collect now");
    collect.type = "button";
    collect.disabled = state.collectBusy;
    collect.addEventListener("click", postCollect);
    controls.appendChild(collect);
    controls.appendChild(classedText("span", state.collectStatus, "ask-status"));
    return controls;
  }

  function showResources() {
    if (state.resourcesModel !== null) {
      renderResources(state.resourcesModel);
    }
  }

  function resourcesSummary(model) {
    var summary = classedText("summary", "resources", "resources-summary");
    if (model.machine !== null && model.machine.disk_percent !== null) {
      summary.appendChild(pill("disk " + model.machine.disk_percent + "%", diskTone(model.machine.disk_percent)));
    }
    if (model.machine === null) {
      return summary;
    }
    if (model.machine.mem_available !== null && ramTone(model.machine) !== "ok") {
      summary.appendChild(pill("ram " + formatBytes(model.machine.mem_available) + " low", ramTone(model.machine)));
    }
    if (model.machine.load_per_core !== null && cpuTone(model.machine.load_per_core) !== "ok") {
      summary.appendChild(pill("cpu " + model.machine.load_per_core.toFixed(1) + "/core", cpuTone(model.machine.load_per_core)));
    }
    return summary;
  }

  function renderResources(model) {
    state.resourcesModel = model;
    var section = document.getElementById("resources");
    clear(section);
    renderSidebarResources(model);
    var panel = el("details");
    panel.className = "resources-panel";
    panel.open = state.resourcesPanelOpen;
    panel.addEventListener("toggle", function () {
      state.resourcesPanelOpen = panel.open;
    });
    panel.appendChild(resourcesSummary(model));
    section.appendChild(panel);
    section = panel;
    if (model.machine === null) {
      section.appendChild(textEl("p", NO_RESOURCES_MESSAGE));
      return;
    }
    var pills = classedText("div", "", "res-pills");
    resourceMachinePills(model.machine, model.since).forEach(function (machinePill) {
      pills.appendChild(machinePill);
    });
    section.appendChild(pills);
    section.appendChild(timestampLine("sampled", model.machine.sampled_at));
    section.appendChild(renderCompactControls());
    section.appendChild(renderResourceProjects(model));
  }

  function fetchResources() {
    apiGet(RESOURCES_URL)
      .then(function (response) {
        return response.ok ? response.json() : null;
      })
      .then(function (model) {
        if (model !== null) {
          renderResources(model);
        }
      })
      .catch(function (error) {
        console.error(error);
      });
  }

  function ageSince(iso) {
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

  function agoLabel(iso) {
    var age = ageSince(iso);
    return age === iso ? iso : age + " ago";
  }

  var DATES_PATTERN = /^created (\S+ \S+)(?: · updated (\S+ \S+))?$/;

  function datesAge(dates) {
    var match = DATES_PATTERN.exec(dates);
    if (match === null) {
      return dates;
    }
    if (match[2] === undefined) {
      return "created " + agoLabel(match[1].replace(" ", "T"));
    }
    return "updated " + agoLabel(match[2].replace(" ", "T"));
  }

  function datesEl(tag, dates) {
    var element = classedText(tag, datesAge(dates), "muted");
    element.title = dates;
    return element;
  }

  function timestampLine(prefix, iso) {
    var line = classedText("p", prefix + " " + agoLabel(iso), "muted");
    line.title = iso;
    return line;
  }

  function realmProjectLine(project) {
    var line = el("p");
    line.appendChild(
      textEl(
        "span",
        project.name + ": parties " + project.parties + ", quests " + project.open_quests +
          ", PRs " + project.open_prs + " (" + project.ready_prs + " ready), asks " + project.open_asks + " "
      )
    );
    if (project.main_red) {
      line.appendChild(pill("main red", "bad"));
    }
    return line;
  }

  function renderRealmGuild(entry) {
    var article = el("article");
    article.className = "card realm-guild";
    var head = el("div");
    head.className = "card-head";
    head.appendChild(textEl("strong", entry.guild));
    head.appendChild(classedText("span", "last seen " + ageSince(entry.received_at) + " ago", "muted"));
    article.appendChild(head);
    appendAll(article, entry.projects.map(realmProjectLine));
    return article;
  }

  function realmInboxActionUrl(fileId, action) {
    return "/api/realm/inbox/" + fileId + "/" + action;
  }

  function postRealmInboxRefresh() {
    if (sessionToken === null) {
      state.realmStatus = NO_SESSION_MESSAGE;
      showRealm();
      return;
    }
    state.realmBusy = true;
    state.realmStatus = "refreshing inbox...";
    showRealm();
    sendPost(REALM_INBOX_REFRESH_URL, {}).then(function (result) {
      state.realmBusy = false;
      state.realmStatus = result.ok ? "" : errorMessage(result.body);
      if (result.ok) {
        state.realmModel.inbox = result.body.files;
      }
      showRealm();
    });
  }

  function postRealmRefresh() {
    if (sessionToken === null) {
      state.realmStatus = NO_SESSION_MESSAGE;
      showRealm();
      return;
    }
    state.realmBusy = true;
    state.realmStatus = "refreshing...";
    showRealm();
    sendPost(REALM_REFRESH_URL, {}).then(function (result) {
      state.realmBusy = false;
      state.realmStatus = result.ok ? "" : errorMessage(result.body);
      if (result.ok) {
        state.realmModel = Object.assign({}, result.body, { inbox: state.realmModel.inbox });
      }
      showRealm();
      if (result.ok) {
        postRealmInboxRefresh();
      }
    });
  }

  function postRealmDoctor() {
    if (sessionToken === null) {
      state.realmStatus = NO_SESSION_MESSAGE;
      showRealm();
      return;
    }
    state.realmBusy = true;
    state.realmStatus = "checking...";
    showRealm();
    sendPost(REALM_DOCTOR_URL, {}).then(function (result) {
      state.realmBusy = false;
      state.realmStatus = result.ok ? "" : errorMessage(result.body);
      if (result.ok) {
        state.realmDoctorLines = result.body.lines;
      }
      showRealm();
    });
  }

  function renderRealmDoctorLine(entry) {
    var line = el("p");
    if (!entry.passed) {
      line.appendChild(pill(entry.text, "bad"));
      return line;
    }
    line.appendChild(classedText("span", entry.text, entry.text.indexOf("warn") === 0 ? "muted" : ""));
    return line;
  }

  function postRealmInboxFetch(fileId) {
    if (sessionToken === null) {
      state.realmStatus = NO_SESSION_MESSAGE;
      showRealm();
      return;
    }
    state.realmBusy = true;
    state.realmStatus = "fetching...";
    state.realmFetchNote = "";
    showRealm();
    sendPost(realmInboxActionUrl(fileId, "fetch"), {}).then(function (result) {
      state.realmBusy = false;
      state.realmStatus = result.ok ? "" : errorMessage(result.body);
      if (result.ok) {
        state.realmFetchNote =
          "saved " + result.body.path + " from " + result.body.from + (result.body.flagged ? " " + REALM_FLAG_TEXT : "");
      }
      showRealm();
    });
  }

  function postRealmInboxDrop(fileId) {
    if (!window.confirm("Drop realm file " + fileId + " from the hub?")) {
      return;
    }
    if (sessionToken === null) {
      state.realmStatus = NO_SESSION_MESSAGE;
      showRealm();
      return;
    }
    state.realmBusy = true;
    state.realmStatus = "dropping...";
    showRealm();
    sendPost(realmInboxActionUrl(fileId, "drop"), {}).then(function (result) {
      state.realmBusy = false;
      state.realmStatus = result.ok ? "" : errorMessage(result.body);
      showRealm();
      if (result.ok) {
        postRealmInboxRefresh();
      }
    });
  }

  function realmInboxButton(label, handler, fileId) {
    var button = textEl("button", label);
    button.type = "button";
    button.disabled = state.realmBusy;
    button.addEventListener("click", function () {
      handler(fileId);
    });
    return button;
  }

  function renderRealmInboxRow(entry) {
    var row = el("p");
    row.appendChild(
      textEl("span", entry.from + " " + entry.name + " " + entry.size + " bytes " + ageSince(entry.sent_at) + " ago ")
    );
    row.appendChild(realmInboxButton("Fetch", postRealmInboxFetch, entry.id));
    row.appendChild(realmInboxButton("Drop", postRealmInboxDrop, entry.id));
    return row;
  }

  function renderRealmInbox(realm) {
    var box = el("div");
    box.className = "realm-inbox";
    box.appendChild(textEl("h3", "Inbox"));
    var controls = el("p");
    var refresh = textEl("button", "Refresh inbox");
    refresh.type = "button";
    refresh.disabled = state.realmBusy;
    refresh.addEventListener("click", postRealmInboxRefresh);
    controls.appendChild(refresh);
    box.appendChild(controls);
    if (realm.inbox.length === 0) {
      box.appendChild(textEl("p", "inbox empty"));
    }
    appendAll(box, realm.inbox.map(renderRealmInboxRow));
    if (state.realmFetchNote !== "") {
      box.appendChild(classedText("p", state.realmFetchNote, "muted"));
    }
    return box;
  }

  function renderRealmControls(realm) {
    var controls = el("p");
    var fetched = realm.fetched_at === null ? "never fetched" : "fetched " + ageSince(realm.fetched_at) + " ago";
    controls.appendChild(classedText("span", fetched + " ", "muted"));
    var button = textEl("button", "Refresh");
    button.type = "button";
    button.disabled = state.realmBusy;
    button.addEventListener("click", postRealmRefresh);
    controls.appendChild(button);
    var check = textEl("button", "Check");
    check.type = "button";
    check.disabled = state.realmBusy;
    check.addEventListener("click", postRealmDoctor);
    controls.appendChild(check);
    controls.appendChild(classedText("span", state.realmStatus, "ask-status"));
    return controls;
  }

  function showRealm() {
    renderRealm(state.realmModel);
  }

  function renderRealm(realm) {
    state.realmModel = realm;
    var section = document.getElementById("realm");
    clear(section);
    if (realm === null) {
      return;
    }
    section.appendChild(textEl("h2", realm.realm ? "realm " + realm.realm : "realm"));
    section.appendChild(renderRealmControls(realm));
    appendAll(section, state.realmDoctorLines.map(renderRealmDoctorLine));
    if (realm.guilds.length === 0) {
      section.appendChild(textEl("p", "no guilds reported yet"));
    }
    appendAll(section, realm.guilds.map(renderRealmGuild));
    section.appendChild(renderRealmInbox(realm));
  }

  function renderSection(id, args, renderFn, onlyIfChanged) {
    var key = JSON.stringify(args);
    if (onlyIfChanged && state.sectionKeys[id] === key) {
      return;
    }
    state.sectionKeys[id] = key;
    renderFn.apply(null, args);
  }

  function activeAdventurerIds(adventurers) {
    return adventurers
      .filter(function (adventurer) {
        return adventurer.state === "active";
      })
      .map(function (adventurer) {
        return adventurer.id;
      });
  }

  function activePartyNames(parties) {
    return parties
      .filter(function (party) {
        return party.state === "active";
      })
      .map(function (party) {
        return party.name;
      });
  }

  var VIEW_SECTIONS = {
    "needs-you": ["asks", "ready-for-you", "ready-for-review", "answered-asks", "guild-tasks"],
    activity: ["guild-tasks", "activity-chart"],
    party: ["merge-queues", "asks", "parties", "progress", "daily-tasks", "memory"],
    raid: ["merge-queues", "asks", "parties", "progress", "daily-tasks", "memory"],
    adventurers: ["adventurers", "health-jobs"],
    "solo-players": ["solo-players"],
    ideas: ["ideas"],
    quests: ["quest-board"],
    dungeons: ["dungeons"],
    overview: ["notices", "raids", "drift", "projects", "realm"],
  };
  var ALL_SECTION_IDS = [
    "asks", "ready-for-you", "ready-for-review", "answered-asks", "notices", "ideas", "adventurers", "health-jobs", "solo-players",
    "memory", "raids", "drift", "projects", "quest-board", "dungeons", "merge-queues", "progress", "daily-tasks", "parties", "realm",
    "guild-tasks", "activity-chart",
  ];
  var PR_FILTER_VIEWS = ["party", "raid", "adventurers", "quests"];
  var DEFAULT_VIEW = { kind: "needs-you", name: "", hash: "needs-you" };

  function currentView() {
    var hash = window.location.hash.replace(/^#/, "");
    var slash = hash.indexOf("/");
    var kind = slash === -1 ? hash : hash.slice(0, slash);
    var name = slash === -1 ? "" : hash.slice(slash + 1);
    if (!VIEW_SECTIONS.hasOwnProperty(kind)) {
      return DEFAULT_VIEW;
    }
    var named = kind === "party" || kind === "raid";
    if (kind !== "solo-players" && named !== (name !== "")) {
      return DEFAULT_VIEW;
    }
    return { kind: kind, name: name, hash: hash };
  }

  function applyView(view) {
    var shown = VIEW_SECTIONS[view.kind];
    ALL_SECTION_IDS.forEach(function (id) {
      document.getElementById(id).hidden = shown.indexOf(id) === -1;
    });
    document.getElementById("pr-filter").hidden = PR_FILTER_VIEWS.indexOf(view.kind) === -1;
  }

  function partyViewQueues(data, partyName) {
    var party = data.parties.filter(function (candidate) {
      return candidate.name === partyName;
    });
    if (party.length === 0) {
      return [];
    }
    var scopes = party[0].raids.length > 0
      ? party[0].raids.map(function (membership) {
          return "raid:" + membership.raid;
        })
      : ["party:" + partyName];
    return data.merge_queues.filter(function (queue) {
      return scopes.indexOf(queue.scope) !== -1;
    });
  }

  var ATTENTION_ORDER = ["waiting-permission", "waiting-ask", "waiting-human", "ctx-high", "waiting-input", "waiting-limit", "stopped-with-work", "working", "waiting-sub-agents", "waiting-background", "queued", "parked", "blocked"];

  function attentionRank(row) {
    var key = row.ctxHigh && row.status.name !== "waiting-permission" && row.status.name !== "waiting-ask" ? "ctx-high" : row.status.name;
    var index = ATTENTION_ORDER.indexOf(key);
    return index === -1 ? ATTENTION_ORDER.length : index;
  }

  function byAttention(left, right) {
    var diff = attentionRank(left) - attentionRank(right);
    if (diff !== 0) {
      return diff;
    }
    return left.name < right.name ? -1 : left.name > right.name ? 1 : 0;
  }

  function sidebarRow(party, asks) {
    return {
      name: party.name,
      status: party.status,
      remaining: party.remaining,
      asks: asks.filter(function (ask) {
        return ask.party === party.name;
      }).length,
      ctxHigh: Boolean(party.ctx && party.ctx.high),
      stoppedWithoutReport: Boolean(party.stopped_without_report),
      starred: Boolean(party.starred),
    };
  }

  function sidebarModel(data) {
    var rows = {};
    data.parties.forEach(function (party) {
      rows[party.name] = sidebarRow(party, data.asks);
    });
    return {
      asks: data.asks.length,
      ready: data.ready_for_you.length,
      review: data.ready_for_review.length,
      blocked: data.blocked.length,
      waitingHuman: waitingHumanParties(data.parties).length,
      ctxHigh: ctxHighCount(data.parties),
      starred: data.parties
        .map(function (party) {
          return rows[party.name];
        })
        .filter(function (row) {
          return row.starred;
        })
        .sort(byAttention),
      raids: data.raids.map(function (raid) {
        return {
          name: raid.name,
          paused: raid.paused,
          members: raid.members
            .filter(function (name) {
              return Object.prototype.hasOwnProperty.call(rows, name);
            })
            .map(function (name) {
              return rows[name];
            })
            .sort(byAttention),
        };
      }),
      parties: data.parties
        .filter(function (party) {
          return party.raids.length === 0;
        })
        .map(function (party) {
          return rows[party.name];
        })
        .sort(byAttention),
      adventurers: data.adventurers.filter(function (adventurer) {
        return adventurer.state === "active";
      }).length,
      soloPlayers: data.solo_players.length,
      soloProjects: soloProjectNames(data.solo_players).map(function (name) {
        return {
          name: name,
          count: data.solo_players.filter(function (player) {
            return player.project === name;
          }).length,
        };
      }),
      ideas: data.ideas.length,
      openQuests: data.quest_boards.reduce(function (total, project) {
        return total + project.open_quests.length;
      }, 0),
      dungeons: data.dungeons.filter(function (dungeon) {
        return dungeon.state === "open";
      }).length,
      dungeonsNeedingAttention: data.dungeons.filter(dungeonNeedsAttention).length,
      newNotices: data.new_notice_count,
    };
  }

  function sidebarLink(hash, label, currentHash) {
    var anchor = textEl("a", label);
    anchor.href = "#" + hash;
    if (hash === currentHash) {
      anchor.ariaCurrent = "page";
    }
    return anchor;
  }

  function sidebarItem(child) {
    var item = el("li");
    item.appendChild(child);
    return item;
  }

  function sidebarPartyItem(row, currentHash) {
    var item = el("li");
    if (row.starred) {
      item.appendChild(classedText("span", "★ ", "sidebar-star"));
    }
    item.appendChild(sidebarLink("party/" + row.name, row.name, currentHash));
    var badges = el("div");
    badges.className = "sidebar-badges";
    badges.appendChild(renderStatusBadge(row.status));
    if (row.stoppedWithoutReport) {
      badges.appendChild(classedText("span", STOPPED_WITHOUT_REPORT_TEXT, "pill stopped-without-report"));
    }
    var sidebarFacts = [];
    if (row.asks > 0) {
      sidebarFacts.push(textEl("span", plural(row.asks, "ask", "asks")));
    }
    sidebarFacts.push(renderRemainingBadge(row.remaining));
    badges.appendChild(joinInline(sidebarFacts));
    item.appendChild(badges);
    var statusDetail = renderStatusDetail(row.status);
    if (statusDetail !== null) {
      item.appendChild(statusDetail);
    }
    return item;
  }

  function sidebarPartyList(rows, currentHash) {
    var list = el("ul");
    appendAll(
      list,
      rows.map(function (row) {
        return sidebarPartyItem(row, currentHash);
      })
    );
    return list;
  }

  function sidebarRaidGroup(raid, currentHash) {
    var group = el("li");
    group.className = "sidebar-group";
    var head = el("h3");
    head.appendChild(sidebarLink("raid/" + raid.name, "raid " + raid.name, currentHash));
    if (raid.paused) {
      head.appendChild(classedText("span", " paused", "muted"));
    }
    if (raid.members.length > 0) {
      head.appendChild(renderStatusBadge(raid.members[0].status));
    }
    group.appendChild(head);
    group.appendChild(sidebarPartyList(raid.members, currentHash));
    return group;
  }

  function plural(count, singular, pluralForm) {
    return count + " " + (count === 1 ? singular : pluralForm);
  }

  function needsCount(count, singular, pluralForm, type) {
    return classedText("span", plural(count, singular, pluralForm), "pill needs-" + type);
  }

  function sidebarNeedsCounts(model) {
    var counts = el("div");
    counts.className = "sidebar-badges";
    var buckets = [
      [model.asks, "ask", "asks", "asks"],
      [model.ready, "ready", "ready", "ready"],
      [model.review, "review", "review", "review"],
      [model.blocked, "blocked", "blocked", "blocked"],
      [model.waitingHuman, "waiting human", "waiting human", "waiting-human"],
      [model.ctxHigh, "context high", "context high", "ctx-high"],
    ];
    appendAll(
      counts,
      buckets
        .filter(function (bucket) {
          return bucket[0] > 0;
        })
        .map(function (bucket) {
          return needsCount(bucket[0], bucket[1], bucket[2], bucket[3]);
        })
    );
    return counts;
  }

  function sidebarSoloMenu(model, currentHash) {
    var details = el("details");
    details.open = state.soloMenuOpen;
    details.addEventListener("toggle", function () {
      state.soloMenuOpen = details.open;
    });
    var summary = el("summary");
    summary.appendChild(sidebarLink("solo-players", "solo players (" + model.soloPlayers + ")", currentHash));
    details.appendChild(summary);
    var list = el("ul");
    appendAll(
      list,
      model.soloProjects.map(function (project) {
        return sidebarItem(
          sidebarLink("solo-players/" + project.name, project.name + " (" + project.count + ")", currentHash)
        );
      })
    );
    details.appendChild(list);
    return sidebarItem(details);
  }

  function renderSidebar(model, currentHash) {
    var nav = document.getElementById("sidebar");
    clear(nav);
    var top = el("ul");
    var needs = sidebarItem(sidebarLink("needs-you", "needs you", currentHash));
    needs.appendChild(sidebarNeedsCounts(model));
    top.appendChild(needs);
    top.appendChild(sidebarItem(sidebarLink("adventurers", "adventurers (" + model.adventurers + ")", currentHash)));
    top.appendChild(sidebarSoloMenu(model, currentHash));
    top.appendChild(sidebarItem(sidebarLink("ideas", "ideas (" + model.ideas + ")", currentHash)));
    top.appendChild(sidebarItem(sidebarLink("quests", "quest board (" + model.openQuests + ")", currentHash)));
    var dungeons = sidebarItem(sidebarLink("dungeons", "dungeons (" + model.dungeons + ")", currentHash));
    if (model.dungeonsNeedingAttention > 0) {
      var attention = el("div");
      attention.className = "sidebar-badges";
      attention.appendChild(
        classedText("span", plural(model.dungeonsNeedingAttention, "needs attention", "need attention"), "pill needs-blocked")
      );
      dungeons.appendChild(attention);
    }
    top.appendChild(dungeons);
    top.appendChild(sidebarItem(sidebarLink("activity", "activity", currentHash)));
    top.appendChild(sidebarItem(sidebarLink("overview", "overview (" + model.newNotices + " new)", currentHash)));
    if (model.starred.length > 0) {
      var starred = el("li");
      starred.className = "sidebar-group";
      starred.appendChild(textEl("h3", "★ starred"));
      starred.appendChild(sidebarPartyList(model.starred, currentHash));
      top.appendChild(starred);
    }
    appendAll(
      top,
      model.raids.map(function (raid) {
        return sidebarRaidGroup(raid, currentHash);
      })
    );
    if (model.parties.length > 0) {
      var parties = el("li");
      parties.className = "sidebar-group";
      parties.appendChild(textEl("h3", "parties"));
      parties.appendChild(sidebarPartyList(model.parties, currentHash));
      top.appendChild(parties);
    }
    nav.appendChild(top);
  }

  function reviveAllModel(data) {
    var any = data.parties.concat(data.adventurers).some(function (entry) {
      return entry.revivable;
    });
    return {
      revivable: any,
      starredRevivable: data.parties.some(function (party) {
        return party.starred && party.revivable;
      }),
      confirm: state.reviveAll.confirm,
      busy: state.reviveAll.busy,
      status: state.reviveAll.status,
      result: state.reviveAll.result,
    };
  }

  function reviveButton(model, kind, label, confirmLabel, tooltipKey, url) {
    var button = explain(textEl("button", model.confirm === kind ? confirmLabel : label), "ui", tooltipKey);
    button.type = "button";
    button.disabled = model.busy;
    button.addEventListener("click", function () {
      if (state.reviveAll.confirm !== kind) {
        state.reviveAll.confirm = kind;
        fetchBoard();
        return;
      }
      postReviveAll(url);
    });
    return button;
  }

  function renderReviveAll(model) {
    var section = document.getElementById("revive-all");
    clear(section);
    if (model.revivable) {
      section.appendChild(reviveButton(model, "all", "Revive all", "Confirm revive all", "reviveAll", "/api/revive"));
    }
    if (model.starredRevivable) {
      section.appendChild(
        reviveButton(model, "starred", "Revive starred", "Confirm revive starred", "reviveStarred", "/api/revive/starred")
      );
    }
    if (model.status !== "") {
      section.appendChild(classedText("span", model.status, "ask-status"));
    }
    if (model.result !== "") {
      section.appendChild(classedText("pre", model.result, "ask-status"));
    }
  }

  function renderBaseRow(entry) {
    var line = el("p");
    line.className = "base-row";
    var pillClass = "muted";
    if (entry.paused) {
      pillClass = "pill lifecycle-blocked-external";
    } else if (entry.warn) {
      pillClass = "pill res-warn";
    }
    var pill = classedText("span", entry.text, pillClass);
    pill.title = entry.text;
    line.appendChild(pill);
    var action = entry.paused ? "resume" : "pause";
    var button = textEl("button", action);
    button.type = "button";
    button.addEventListener("click", function () {
      postBaseAction(entry.repo, action);
    });
    line.appendChild(button);
    if (state.baseStatuses[entry.repo]) {
      line.appendChild(classedText("span", state.baseStatuses[entry.repo], "ask-status"));
    }
    return line;
  }

  function basesSummary(bases) {
    var behind = bases.filter(function (entry) {
      return entry.warn;
    }).length;
    var paused = bases.filter(function (entry) {
      return entry.paused;
    }).length;
    var text = plural(bases.length, "base", "bases");
    if (behind > 0) {
      text += " · " + behind + " behind";
    }
    if (paused > 0) {
      text += " · " + paused + " paused";
    }
    var tone = behind > 0 || paused > 0 ? "bases-summary bases-warn" : "bases-summary muted";
    return classedText("summary", text, tone);
  }

  function renderBases(bases) {
    var section = document.getElementById("bases");
    clear(section);
    if (bases.length === 0) {
      return;
    }
    var details = el("details");
    details.className = "bases-panel";
    details.open = state.basesOpen;
    details.addEventListener("toggle", function () {
      state.basesOpen = details.open;
    });
    details.appendChild(basesSummary(bases));
    appendAll(details, bases.map(renderBaseRow));
    section.appendChild(details);
  }

  function render(data, onlyIfChanged) {
    rememberFocus();
    var generatedAt = document.getElementById("generated-at");
    generatedAt.textContent = "generated " + agoLabel(data.generated_at);
    generatedAt.title = data.generated_at;
    document.getElementById("board-title").textContent = data.guild_name ? "guild board · " + data.guild_name : "guild board";
    document.getElementById("guild-version").textContent = data.version || "";
    var view = currentView();
    applyView(view);
    if (view.hash !== state.renderedHash && view.kind === "solo-players" && view.name !== "") {
      state.soloMenuOpen = true;
    }
    state.renderedHash = view.hash;
    state.partyFilter = view.kind === "party" ? view.name : "all";
    state.raidFilter = view.kind === "raid" ? view.name : "all";
    var filtered = applyRaidFilter(applyPartyFilter(data));
    if (view.kind === "party") {
      filtered.merge_queues = partyViewQueues(data, view.name);
    }
    renderSection("bases", [data.bases], renderBases, onlyIfChanged);
    renderSection("revive-all", [reviveAllModel(data)], renderReviveAll, onlyIfChanged);
    renderSection("sidebar", [sidebarModel(data), view.hash], renderSidebar, onlyIfChanged);
    renderSection(
      "asks",
      [
        filtered.asks,
        filtered.blocked,
        filtered.parties,
        filtered.solo_pending,
        view.kind === "needs-you" && filtered.ready_for_you.length === 0 && filtered.ready_for_review.length === 0,
      ],
      renderAsks,
      onlyIfChanged
    );
    renderSection("ready", [filtered.ready_for_you], renderReadyForYou, onlyIfChanged);
    renderSection("ready-review", [filtered.ready_for_review], renderReadyForReview, onlyIfChanged);
    renderSection("notices", [filtered.notices, filtered.projects, filtered.raids], renderNotices, onlyIfChanged);
    renderSection(
      "ideas",
      [
        filtered.ideas,
        filtered.exported_ideas,
        data.project_names,
        activePartyNames(data.parties), activeAdventurerIds(data.adventurers),
      ],
      renderIdeas,
      onlyIfChanged
    );
    renderSection("adventurers", [filtered.adventurers], renderAdventurers, onlyIfChanged);
    renderSection("health-jobs", [filtered.health_jobs], renderHealthJobs, onlyIfChanged);
    renderSection(
      "solo-players",
      [filtered.solo_players, filtered.solo_channel, view.kind === "solo-players" ? view.name : ""],
      renderSoloPlayers,
      onlyIfChanged
    );
    renderSection("memory", [filtered.memory, state.memoryShowAll], renderMemory, onlyIfChanged);
    renderSection("raids", [filtered.raids], renderRaids, onlyIfChanged);
    renderSection(
      "merge-queues",
      [filtered.merge_queues, view.kind === "party" ? view.name : ""],
      renderMergeQueues,
      onlyIfChanged
    );
    renderSection("progress", [filtered.parties], renderProgress, onlyIfChanged);
    renderSection("daily-tasks", [filtered.parties], renderDailyTasks, onlyIfChanged);
    renderSection("guild-tasks", [data.guild_activity], renderGuildTasks, onlyIfChanged);
    renderSection("activity-chart", [data.guild_activity], renderActivityChart, onlyIfChanged);
    renderSection("drift", [filtered.drift], renderDrift, onlyIfChanged);
    renderSection("projects", [filtered.projects], renderProjects, onlyIfChanged);
    renderSection("quest-board", [data.quest_boards], renderQuestBoard, onlyIfChanged);
    renderSection(
      "dungeons",
      [data.dungeons, data.project_names, data.dungeon_suggestions, dungeonKnownRefs(data)],
      renderDungeons,
      onlyIfChanged
    );
    renderSection("parties", [filtered.parties], renderParties, onlyIfChanged);
    renderSection("realm", [data.realm], renderRealm, onlyIfChanged);
    restoreFocus();
  }

  function sessionLinkMessage(lead) {
    var message = el("span");
    message.appendChild(document.createTextNode(lead + " Run "));
    message.appendChild(textEl("code", "guild web"));
    message.appendChild(document.createTextNode(" and open the URL it prints (it ends in #t=…)."));
    return message;
  }

  function showStateScreen(content) {
    var screen = document.getElementById("state-screen");
    screen.hidden = content === null;
    clear(screen);
    if (content !== null) {
      screen.appendChild(content);
    }
    document.getElementById("board-main").hidden = content !== null;
    document.getElementById("bases-row").hidden = content !== null;
  }

  function loadBoard(onlyIfChanged) {
    apiGet(BOARD_URL)
      .then(function (response) {
        if (response.status === 403) {
          document.getElementById("generated-at").textContent = "";
          showStateScreen(sessionLinkMessage(sessionToken === null ? MISSING_LINK_LEAD : STALE_LINK_LEAD));
          return null;
        }
        if (!response.ok) {
          var unavailable = "board unavailable (" + response.status + ")";
          document.getElementById("generated-at").textContent = unavailable;
          var screen = document.getElementById("state-screen");
          if (!screen.hidden) {
            screen.textContent = unavailable;
          }
          return null;
        }
        return response.json();
      })
      .then(function (data) {
        if (data === null) {
          return;
        }
        showStateScreen(null);
        render(data, onlyIfChanged);
      })
      .catch(function (error) {
        console.error(error);
      });
  }

  function fetchBoard() {
    loadBoard(false);
  }

  function pollBoard() {
    if (!answered.open) {
      fetchAnsweredAsks();
    }
    loadBoard(true);
  }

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
        sessionToken = readToken();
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
})();
