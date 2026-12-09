function deepFreeze(value) {
  Object.keys(value).forEach(function (key) {
    if (typeof value[key] === "object") {
      deepFreeze(value[key]);
    }
  });
  return Object.freeze(value);
}

export var TOOLTIPS = deepFreeze({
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
    tmuxWindow: "The tmux window where the leader session of this party runs.",
    tmuxGoto: "Switch the most recently used tmux client to this window. Needs a tmux client attached: tmux attach -t guild.",
    tmuxDuplicate: "Sessions of this party run in more than one tmux window; stop the older one.",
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

export function explain(node, group, key) {
  if (Object.prototype.hasOwnProperty.call(TOOLTIPS[group], key)) {
    node.title = TOOLTIPS[group][key];
  }
  return node;
}

export function explainLabel(node, label) {
  explain(node, "lifecycle", label);
  return explain(node, "flag", label);
}
