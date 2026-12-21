---
epic: web-board
type: tasks
title: Web view of the guild board
status: done
updated: 2026-12-21
---

# Tasks: Web view of the guild board

## T01 — Board data model

**Depends on:** —
**Status:** [x] done — #14

**What:** `board_model(ctx)` in `guild/commands/board.py` returns the board as plain dicts/lists (asks with blocked counts, notices, parties with quests, tasks, PRs, raids and claims, and default-scope drift findings per project), reusing the existing queries (extracted into small helpers shared with the terminal renderer, which is unchanged). The JSON endpoint serves it.

## T02 — guild web server

**Depends on:** T01
**Status:** [x] done — #14

**What:** `guild web --port <n>` (`guild/webserver.py`, `ThreadingHTTPServer` on 127.0.0.1, `--port 0` lets the OS pick, prints the real URL); routes `/` (page), `/app.js`, `/app.css`, `/api/board`; `Host` check (421), CSP/`nosniff`/`Referrer-Policy` headers on every response, `Cache-Control: no-store` on `/api/*`, 404 and 405; quiet access log, Ctrl-C exits 0.

## T03 — Page

**Depends on:** T02
**Status:** [x] done — #14

**What:** `guild/web/index.html`, `app.js`, `app.css`: asks first (question, party, options, refs, blocks count, collapsible context), then notices, then drift findings, then one collapsible block per party with quests → tasks → PRs; a party filter and a state filter that apply to PRs; refresh every 15 seconds keeping filter and collapse state; every node built with `document.createElement`/`textContent`, never HTML injection; light/dark via `prefers-color-scheme`, responsive to phone width, no external fonts.

## T04 — Links to PRs and cards

**Depends on:** T03
**Status:** [x] done — #14

**What:** PR `url` (`https://github.com/<repo>/pull/<n>`) and a task's `card_url` render as `<a target="_blank" rel="noopener noreferrer">` links; `card_url` is present only when the task has a tracker key and the project configures `tracker.browse_url` (`browse_url + key`). `tracker.browse_url` is validated when the project config is loaded — it must start with `https://`, otherwise a clear error — and documented in the README's "Project config" section.

## T05 — Answer and dismiss asks from the page

**Depends on:** T03
**Status:** [x] done — #27

**What:** `GET /api/session` serves a per-start token; `POST /api/asks/<id>/answer` and `/dismiss` require the loopback `Host` and `Origin`, the token in `X-Guild-Token`, `application/json` and a body of at most 16384 bytes, then call `ask.answer` / `ask.dismiss` as the human actor (`GuildError` becomes 422); `OPTIONS` stays 405 with no CORS headers. Each ask card gets option buttons that fill the answer field, an answer field, `Answer` and `Dismiss` (with confirmation); drafts survive the 15-second refresh.

## T06 — Status colors

**Depends on:** T03
**Status:** [x] done — #28

**What:** the page uses the terminal board's meanings through CSS classes only, with light and dark variants under `prefers-color-scheme`: a PR's lifecycle is a badge (`converging` amber, `ready` green, `draft` gray, `merged` purple, `closed` muted gray) and its human flags are badges too (`needs-ask-answer` red, `needs-human-pr-review` amber), checks show `✗N` red when N > 0 and muted otherwise, `✓N` green and `no checks` muted, and a task's state is colored (`active` blue, `blocked` red, `queued` muted). The text labels stay.

## T07 — Mark notices seen from the view

**Depends on:** T05
**Status:** [x] done — #28

**What:** a seen mark lets the human tell new notices from read ones without changing what is shown or delivered: every active notice stays listed everywhere and delivery, the brief and the notice's state are untouched. `guild notice seen <id>|--all` and `guild notice unseen <id>` (events `notice.seen` / `notice.unseen`, column `notices.seen_at`); `guild notices` and the board prefix unseen notices with `new` and count them, with time left on every notice. The web model adds `seen` per notice, `time_left` and `new_notice_count`; unseen cards get a `new` badge and `Mark seen`, seen cards `Mark unseen`, and the heading has `Mark all seen`; `POST /api/notices/<id>/seen`, `/unseen` and `POST /api/notices/seen-all` reuse the ask routes' checks.

## T08 — Notice issue time, newest first

**Depends on:** T07
**Status:** [x] done — #63

**What:** active notices are ordered newest first everywhere (`guild notices`, board, brief, handoff, web); each shows its issue time in local time (`YYYY-MM-DD HH:MM`), inbox lines read `- notice #N from X at <time>: "..."`, and the web model adds `issued_at` and `issued`.

## T09 — Tooltips on every web label

**Depends on:** T08
**Status:** [x] done — #68

**What:** every status, badge, chip and label on the page carries a `title` tooltip of one plain sentence saying what it means and, where useful, what to do: party statuses and states, PR lifecycles and human flags, check counts, task states, merge-queue states and actions, notice `new`, issue time, time left and scope, ask blocks, raid roles, drift rules, `MAIN RED`, blocked sessions and the filters. The explanations live in one frozen dictionary in `app.js`; a value with no entry gets no tooltip, and a test fails when a status the server can emit has none.

## T10 — Two-column board with collapsible notices

**Depends on:** T09
**Status:** [x] done — #74

**What:** on wide screens the board shows asks, notices, drift and resources on the left and the merge queue followed by the parties on the right; the notices section collapses and keeps its state across refreshes.

## T11 — Block or unblock a PR externally from the web

**Depends on:** T10
**Status:** [x] done — #119

**What:** the board shows a distinct `blocked: external` pill with the reason on PR cards and merge-queue entries, and the PR card has Block (asks for a reason) and Unblock actions that call `POST /api/prs/<owner>/<repo>/<n>/block` and `.../unblock`, recording the same `pr.set` event as `guild pr set --blocked-external`.

## T12 — PR review state, ready-check detail and next to merge on the web

**Depends on:** T11
**Status:** [x] done — #120

**What:** PR cards show review pills (unresolved threads, changes requested, behind base, merge conflict) and `on <base>` for stacked PRs; merge-queue entries show their reasons as pills and a collapsible ready-check detail (blockers, waits, gates); each queue scope shows `next to merge: <ref> (<party>)` or `no PR ready to merge`. The gate computation is shared with `guild pr ready-check`.

## T13 — Open-PR caps, hot files, finding classes and sync freshness on the web

**Depends on:** T12
**Status:** [x] done — #122

**What:** party cards show `open PRs N/cap` and the `guild next` wait text when the cap is reached; a per-project card shows the project cap, hot files (files touched by at least `max_open_prs_per_file` open PRs, with their refs), finding classes with PR count and threshold, and `sdd synced Xm ago, tracker synced Ym ago`. `guild board` prints the same and `guild finding list` lists the finding classes. Queue reason pills carry tooltips.

## T14 — Web drift follows the filters and shows each party its own drift

**Depends on:** T12
**Status:** [x] done — #123

**What:** drift findings carry their owning party (`board_findings` returns `{text, party}`; `guild drift` text is unchanged), the web drift section keeps only the active party or raid filter's findings (findings with no party only without a filter), and each party card shows its own drift with the session brief's cap of 5 and an `N more` line, hidden when empty.

## T15 — Block or unblock a PR from the web merge queue

**Depends on:** T11
**Status:** [x] done — #126

**What:** each merge-queue entry has the same Block (asks for a reason) and Unblock controls as the PR card, from one shared renderer, and shows the `blocked: external` reason; queue entries carry their own `blocked_external`.

## T16 — Show the manual block only when a PR has one

**Depends on:** T15
**Status:** [x] done — #127

**What:** the web treats only a non-empty `blocked_external` as a manual block (a missing field no longer shows Unblock); the pill reads `blocked: manual`, the buttons Block manually and Unblock, queue dependents read `waits on manually blocked <ref>: <reason>` and the blocked PR `manual block: <reason>`; the reason box state is keyed by location and ref.

## T17 — The web serves the static files it loaded at start

**Depends on:** T01
**Status:** [x] done — #128

**What:** `guild web` reads its pages, scripts and styles once when the server is created and serves those bytes, so a running server never pairs new files with its older in-memory model; a restart picks up an update. T16 is added by the open PR #127.

## T18 — No hidden stale hours default and a validated tracker kind

**Depends on:** T10
**Status:** [x] done — #129

**What:** the in-progress page shows no stale marker when the project has no `next.stale_hours` (no 48h default, consistent with `guild next`); the config loader rejects a `next.stale_hours` that is not a positive integer and a `tracker` block whose `kind` is missing or not a supported value.

## T19 — Create notices and pause raids from the web

**Depends on:** T10
**Status:** [x] done — #133

**What:** a form in the notices section creates a notice (text, project or raid target, ttl) through `POST /api/notices/create`, and each raid has a pause/resume button (inline confirm on pause) through `POST /api/raids/<name>/pause` and `/resume`; the human may pause without a session. `--until` stays CLI-only.

## T20 — Green ready tag on merge queue entries

**Depends on:** T10
**Status:** [x] done — #156

**What:** a merge queue entry whose state is `ready` and that is not a draft shows a green `ready` pill in its head, next to the other tags, so the PRs with green checks and nothing pending stand out.

## T21 — Show why an all-done quest cannot close

**Depends on:** T14
**Status:** [x] done — #176

**What:** a quest with every task done whose epic has drift shows `can't close: drift` on the CLI and web board, with findings split into its own and other owners' (`drift.epic_findings_by_owner`); the `quest done` refusal uses the same split.

## T22 — Repaint only changed sections on poll

**Depends on:** T21
**Status:** [x] done — #193

**What:** the 15-second poll repaints a board section only when its data changed, and idea fields keep their focus and caret when the ideas section does repaint.

## T23 — Web token only through the URL fragment

**Depends on:** T22
**Status:** [x] done

**What:** `GET /api/session` is gone (404); `guild web` prints `http://127.0.0.1:<port>/#t=<token>`, each page reads the token from the fragment, keeps it in `sessionStorage` for the tab, strips it from the address bar and sends it in `X-Guild-Token` on every `/api` request, and every `/api` GET without a valid token answers 403, so a local process that only sends the right `Host` can no longer get the write token. Unexpected errors in a read or a write answer a generic JSON 500, and a deeply nested JSON body answers 400.

## T24 — Complete project fixtures in web tests

**Depends on:** —
**Status:** [x] done

**What:** the notice and raid web behavior tests pass a full project model, so the node harness renders without `TypeError` traces on stderr.

**Acceptance:**
- [x] `python3 -m unittest tests.test_web_drift` prints no `TypeError`.

## T25 — Separate party, status and detail in the blocked line

**Depends on:** —
**Status:** [x] done

**What:** a blocked session line on the web reads `party · status age · detail` instead of gluing the three together.

**Acceptance:**
- [x] Party, status and detail are separated by ` · `.
- [x] Without a detail there is no trailing separator.

## T26 — Keep the web session token across restarts

**Depends on:** —
**Status:** [x] done

**What:** the web session token is stored in `<state dir>/web-token` with mode 0600 and reused at each start, so an open browser tab keeps working after a restart.

**Acceptance:**
- [x] Two starts with the same state dir share the token.
- [x] The token file is private, and an invalid file or a symlink is replaced by a fresh token.

## T27 — Color the party of each merge queue PR

**Depends on:** —
**Status:** [x] done

**What:** the web merge queue shows each PR's party as a colored pill, one fixed color per party name, so a raid queue reads by party. A party view keeps the whole raid queue and colors only its own PRs; the other parties' names stay dim.

**Acceptance:**
- [x] In a raid view every party pill is colored and the same party always gets the same color.
- [x] In a party view only the viewed party's pills are colored, and every PR of the raid queue still shows.

## T28 — Show the merge queue state as a pill

**Depends on:** T27
**Status:** [x] done

**What:** each web merge queue entry shows its state (`ready`, `waiting`, `blocked`) as a pill instead of plain text: `ready` filled green, `waiting` outlined amber, `blocked` outlined red, so a ready PR stands out in the queue.

**Acceptance:**
- [x] The state of a queue entry renders as a pill whose class names the state.

## T29 — Dark-first theme and uniform controls

**Depends on:** —
**Status:** [x] done

**What:** the web pages are dark by default with a light variant chosen by a header toggle (stored in `localStorage` as `guild-theme`, applied by `theme.js` before first paint, no `prefers-color-scheme`). One spacing and type scale, one style for buttons, inputs, selects and textareas (`btn-primary`, `btn-danger`), a tidy header grid with one-line bases, and a state accent on party, adventurer and PR cards. A board request refused with 403 shows the reopen-the-URL message instead of failing silently.

**Acceptance:**
- [x] No stored theme renders dark; a stored `light` renders light; the toggle flips the theme and stores it.
- [x] A 403 from the board endpoint shows the session token message and any other failure shows its status.

## T30 — Modern polish for the web board

**Depends on:** T29
**Status:** [x] done

**What:** the web board gets a calmer, more modern look: 10px radius, a raised surface and soft shadow on cards, tabular figures on counts, roomier section spacing, relative `generated`/`sampled` times with the ISO time in the title, a `loading…` placeholder before the first render, zero counts hidden from the sidebar badges and the needs-you heading, resources as a collapsed panel with a one-line disk summary, an icon theme toggle with an `aria-label`, and an inline favicon.

**Acceptance:**
- [x] Zero needs-you counts are not shown; the empty heading keeps `nothing needs you`.
- [x] `generated` and `sampled` show a relative age and keep the ISO time in the element title.
- [x] The theme toggle shows `☀` or `☾` with a matching `aria-label`.

## T31 — Optional guild theme for the web board

**Depends on:** T30
**Status:** [x] done

**What:** the web board gets an optional third theme, `guild`, with a warm brown palette, parchment text, amber accent, serif headings and small CSS-only glyphs on sidebar links. The theme toggle cycles dark, light, guild and an unknown stored value falls back to dark.

**Acceptance:**
- [x] The toggle cycles dark, light, guild, dark and shows the icon of the next theme with a matching `aria-label`.
- [x] The guild theme defines every color property the dark theme defines.
- [x] Glyphs exist only in the guild theme and carry empty alt text.

## T32 — Guild theme as the web default

**Depends on:** T31
**Status:** [x] done

**What:** with no stored choice the web board opens in the `guild` theme, and an unknown stored value falls back to `guild`. A stored `dark` or `light` choice is kept.

**Acceptance:**
- [x] No stored theme renders guild; a stored `dark` renders dark; an unknown value renders guild.
- [x] The toggle keeps cycling dark, light, guild.

## T33 — Count PRs merged after a quest's snapshot

**Depends on:** T32
**Status:** [x] done

**What:** a completed quest card on the achievements page lists the PRs frozen in its snapshot plus the quest's tracked PRs that the event log shows merged later. A PR merged on GitHub but not yet synced when the quest closed is no longer left out.

**Acceptance:**
- [x] A PR of the quest merged after `quest.done` appears in the card's PR list; PRs of other quests do not.

## T34 — Design tokens and a five-step type scale

**Depends on:** T32
**Status:** [x] done

**What:** `app.css` defines five font-size tokens, `--font-sans`, `--font-mono` and `--font-display` (serif only under the guild theme), `--space-1` to `--space-5`, and the semantic tiers `--danger`, `--warn`, `--ok`, `--info` and `--muted`, each with `-fg` and `-bg` pill variants per theme. Lifecycle, role and party pills route through the tiers with today's colors. `code` and `pre` use the mono token instead of the browser default.

**Acceptance:**
- [x] The board renders at most five distinct computed font sizes in every theme.
- [x] No element computes a font family outside the sans, mono and display tokens.

## T35 — One status badge per row and relative times

**Depends on:** T34
**Status:** [x] done

**What:** each party, adventurer, task, PR, base and quest row shows one status badge in its tier color; counts, ages, roles, review reasons and branch names are plain muted text joined by ` · `. Only fixes-main, needs-ask-answer and needs-human-pr-review stay as extra pills. Healthy bases and resources (up to date, disk, ram, cpu, docker) render as muted text. Rows print one relative age (`updated 5h ago`) with the absolute created and updated datetimes in the `title`.

**Acceptance:**
- [x] A party row has exactly one status pill and its counts as muted text.
- [x] A row shows a relative age with the absolute datetimes in its title.
- [x] An up-to-date base has no ok pill; a behind base has a warn pill.

## T36 — Row actions in an overflow menu

**Depends on:** T35
**Status:** [x] done

**What:** secondary per-row actions move into a `⋯` overflow menu (`<details class="row-menu">`) that closes on outside click and Escape: task Move to... and Discard, PR Block manually, Unblock, Relink and Untrack, memory Remove, adventurer Dismiss, ask Dismiss, idea Export and Delete, and party Hand off, Park, Star and Edit goal. Primary actions (Answer, Revive, Edit idea) stay visible. Destructive actions (Discard, Untrack, Remove, Dismiss, Delete) confirm in a native dialog; the force checkbox of Discard and its reason field live in that dialog. Every action calls the same handler as before and per-row status text stays next to the row.

**Acceptance:**
- [x] A task row shows no Discard button outside its menu.
- [x] Confirming Discard in the dialog posts the same reason and force payload as before.
- [x] A PR row menu holds Block manually, Relink and Untrack, and Relink still opens its inputs.

## T37 — Inbox layout with collapsed bases and quiet empty sections

**Depends on:** T36
**Status:** [x] done

**What:** the bases strip collapses to one summary line (`6 bases · 2 behind`, warn text when any base is behind or paused, muted otherwise) that expands to the full list with its pause and resume buttons, and sits on one row with Revive all and resources. The PR state filter moves from the header into the pane, above the merge queue, and shows only in the party, raid, adventurers and quests views. Sections whose empty state was a single sentence (ready for you, ready for review, merge queue, progress, tasks per day, drift, answered asks) render nothing when empty; the needs-you view shows one `all clear — nothing needs you` line when asks, ready for you and ready for review are all empty. The party card comes first in the party view, and memory shows the newest three items clamped to two lines with a `show all N` toggle that survives the poll.

**Acceptance:**
- [x] Bases render as a summary line over a `<details>` holding every base row.
- [x] The needs-you view with no asks, ready PRs or review PRs shows only the all-clear line.
- [x] Party memory shows three items and a toggle that reveals the rest and survives a re-render.

## T38 — Ask card with selectable options and one answer button

**Depends on:** T37
**Status:** [x] done

**What:** an open ask card shows the question as its title over one muted meta line (`#31 · party · refs · created 6h ago · blocks 1 of 1`), drops the raw `options:` text, and lists the options as a radio group of full-width cards plus a last `Other…` choice that reveals the answer field (an ask with no options shows it directly). The recommendation sits above the options and tags the option whose text it contains. One `Answer` button, disabled until an option is chosen or Other text is typed, sends the chosen option text or the typed text as before. The choice and the typed text survive the poll. Context and detail sit side by side as collapsed disclosures.

**Acceptance:**
- [x] Options render as radios plus `Other…` and no `options:` paragraph.
- [x] `Answer` is disabled until a choice and posts the chosen option text.
- [x] `Other…` reveals the field and posts the typed text.
- [x] The recommended tag marks only an option the recommendation contains.
- [x] The choice and the typed text survive a re-render.

## T39 — Clear session-link and loading states

**Depends on:** T38
**Status:** [x] done

**What:** the board, history and progress pages show one blocking message instead of a broken skeleton when the session token is missing (`This board needs its session link. Run `guild web` and open the URL it prints (it ends in #t=…).`) or the API answers 403 (same text saying the link is out of date). The board layout stays hidden until the first load succeeds, showing only a muted `loading…` line. A `#t=<token>` pasted into an already open board tab is read on `hashchange`, stored, and reloads the board and resources.

**Acceptance:**
- [x] No token shows only the blocking message and hides the board layout.
- [x] A 403 from the board shows the out-of-date wording.
- [x] During the first load only the `loading…` line shows.
- [x] A hashchange to `#t=<token>` stores the token and fetches the board with it.

## T40 — Header toolbar and label polish

**Depends on:** T39
**Status:** [x] done

**What:** the bases summary, the muted resources text and `Revive all` share one header row, `Revive all` at the far right. The `state` PR filter sits in the merge queue heading line. Counts use singular and plural nouns (`1 ask`, `2 asks`). Sidebar links carry no emoji. Empty cells of the tasks-per-day tables show a muted `·` (the tooltips keep the two meanings). The session-link message shows `guild web` as a code element on the board, history and progress pages. A long PR branch truncates with an ellipsis, its full name in the title, so the `⋯` menu stays on the first line.

**Acceptance:**
- [x] The header row holds the bases summary, resources and `Revive all` aligned, with `Revive all` at the right.
- [x] The PR filter renders inside the merge queue heading.
- [x] The sidebar prints `1 ask` and `2 asks`.
- [x] No sidebar link has a glyph rule.
- [x] The session-link message holds `guild web` in a code element.
- [x] A PR branch element carries its full name as title and truncates.

## T41 — Party view: merge queue, pending, then party card

**Depends on:** T40
**Status:** [x] done

**What:** the party and raid views list the merge queue (with its `state` filter) first, then pending (the asks section, filtered to the party), then the party card, then progress, tasks per day and memory. The needs-you view is unchanged.

**Acceptance:**
- [x] `index.html` orders merge queue, asks, parties, progress.
- [x] The party and raid views show those sections in that DOM order.
- [x] The needs-you view hides the merge queue and the party cards.

## T42 — One-click dismiss for finished adventurers

**Depends on:** T41
**Status:** [x] done

**What:** a finished adventurer shows a plain `Dismiss` button on its card. One click posts the dismissal, with no row menu and no confirmation dialog. It is disabled while the request runs.

**Acceptance:**
- [x] The adventurer card renders `Dismiss` outside any row menu.
- [x] Clicking it posts `/api/adventurers/<id>/dismiss` with no dialog.

## T43 — Read web sources through one test helper

**Depends on:** T42
**Status:** [x] done

**What:** tests read the board scripts through one Python helper that follows static relative imports, and the node harnesses load the page through one JavaScript loader. Page tests keep their assertions, so the script can later split into modules without touching each test.

**Acceptance:**
- [x] No test reads a web script file directly; all go through the helper.
- [x] The six node harnesses load the page through the shared loader.
- [x] The helper returns the entry and its imports in load order, each file once.

## T44 — Load app.js as an ES module

**Depends on:** T43
**Status:** [x] done

**What:** the board script loads as an ES module and drops its function wrapper, so it can later split into modules. Behavior does not change.

**Acceptance:**
- [x] The page loads `app.js` with `type="module"`.
- [x] `app.js` has no function wrapper.
- [x] The node harnesses load the page as a module through the shared loader.

## T45 — Move the web core into ES modules

**Depends on:** T44
**Status:** [x] done

**What:** the session token, board state, DOM and date helpers, tooltip texts and API helpers move from `app.js` into modules under `guild/web/js/`. The server serves them. Behavior does not change.

**Acceptance:**
- [x] `app.js` imports the moved code from `guild/web/js/`.
- [x] The server serves every `guild/web/js/*.js` file as JavaScript.
- [x] Every relative import in the web sources resolves to a file.

## T46 — Move ask, notice, idea and action code into ES modules

**Depends on:** T45
**Status:** [x] done

**What:** the row action runners, menus, ask, notice, raid, idea, adventurer and solo player code move from `app.js` into modules under `guild/web/js/`. Behavior does not change.

**Acceptance:**
- [x] `app.js` imports the moved code from `guild/web/js/`.
- [x] The core modules import no feature module.
- [x] Every relative import in the web sources resolves to a file.

## T47 — Move PR, quest, dungeon, queue, activity and party code into ES modules

**Depends on:** T46
**Status:** [x] done

**What:** the PR, quest board, dungeon, merge queue, activity, task and party code move from `app.js` into modules under `guild/web/js/`. Behavior does not change.

**Acceptance:**
- [x] `app.js` imports the moved code from `guild/web/js/`.
- [x] The core modules import no feature module.
- [x] Every relative import in the web sources resolves to a file.

## T48 — Move filters, resources, realm, views and board loading into ES modules

**Depends on:** T47
**Status:** [x] done

**What:** the party and raid filters, resources, realm, project, view, sidebar, base and board loading code move from `app.js` into modules under `guild/web/js/`. `app.js` keeps only the boot code. Behavior does not change.

**Acceptance:**
- [x] `app.js` imports the moved code from `guild/web/js/`.
- [x] No module imports `app.js`.
- [x] The core modules import no feature module.
- [x] Every relative import in the web sources resolves to a file.

## T49 — Load history and progress pages as ES modules reusing the core

**Depends on:** T48
**Status:** [x] done

**What:** `history.js` and `progress.js` load as ES modules and import the session token and DOM helpers from `guild/web/js/` instead of keeping their own copies. Behavior does not change.

**Acceptance:**
- [x] `history.html` and `progress.html` load their script with `type="module"`; `theme.js` stays classic.
- [x] Neither page defines its own token or DOM helper copies.
- [x] Every relative import in the web sources resolves to a file.

## T50 — Break web module import cycles with an injected board refresh

**Depends on:** T49
**Status:** [x] done

**What:** Feature modules refresh the board through `guild/web/js/refresh.js`, which `app.js` wires to `fetchBoard` at boot, instead of importing `board.js`. `postCollect` and `postCompact` live in `resources.js`. Behavior does not change.

**Acceptance:**
- [x] No feature module imports `board.js`; `refreshBoard` throws when no refresh function was set.
- [x] `resources.js` and `actions.js` do not import each other.
- [x] The import graph of `app.js`, `history.js` and `progress.js` has no cycle.

## T51 — Today view as the board home

**Depends on:** T50
**Status:** [x] done

**What:** Decisión del dev, 2026-12-06: the board opens on the daily flow. `#today` replaces `#needs-you` as the default view: starred parties to revive, open asks, done adventurers, ready PRs, then the merge queue. The menu puts dungeons right after today.

**Acceptance:**
- [x] An empty, unknown or `#needs-you` hash opens today, which shows revive starred, asks, done adventurers, ready for you, ready for review, merge queue and answered asks.
- [x] `revive starred (N)` lists only starred parties with no live leader, each with a one-click `Revive`.
- [x] `done adventurers (N)` lists only done adventurers, each with a one-click `Dismiss`.
- [x] Done adventurers whose pending starts with `none` fold into a closed `N with nothing pending` group.
- [x] In today the merge queue sits after the pending sections; party and raid views keep it first.
- [x] The menu starts with today, then dungeons.

## T52 — Dungeon pieces in order with a parallel or raid verdict

**Depends on:** T51
**Status:** [x] done

**What:** Decisión del dev, 2026-12-06: the dungeon view answers whether its open pieces can run in parallel or need coordination. Top-level pieces list in dependency order, each shows what it runs after and what it waits on, and a verdict line names the mode and its reason, in the web card and in the CLI show.

**Acceptance:**
- [x] A quest piece that runs after another quest piece is listed after it; every node carries `after`.
- [x] The verdict is `raid` when an open quest of one owner runs after an open quest of another owner, or when open PRs of two owners touch the same file; otherwise `parallel`.
- [x] With at most one owner over the open pieces the verdict is `parallel`.
- [x] The CLI show prints `verdict: <mode> — <reason>` after the progress line and `after <quest>` on the piece.
- [x] The expanded web card shows the verdict line and each row shows `after` and `waits on`.

## T53 — Stopped sessions in the today view

**Depends on:** T51
**Status:** [x] done

**What:** A session that stopped without a report was only flagged on its own card, so an adventurer sat stalled for a month unnoticed. Decisión del dev, 2026-12-08: the daily views list them with their actions.

**Acceptance:**
- [x] Today shows `stopped without report (N)` after revive starred: unstarred stopped parties with `Revive`, stopped adventurers with `Revive` when revivable and `Dismiss`.
- [x] The section is hidden when nothing is stopped and in every other view.
- [x] `guild board` prints `STOPPED WITHOUT REPORT · N` after `NEEDS YOU` with the revive and dismiss commands.

## T54 — Run the web board in the background

**Depends on:** T01
**Status:** [x] done

**What:** `guild web` held a terminal while the board and its background-job ticker had to stay running, and had to be restarted by hand after every update. Decisión del dev, 2026-12-08: the board runs detached and gives its URL back on demand.

**Acceptance:**
- [x] `guild web start` serves detached, prints the URL, and prints the running server's URL instead of starting a second one.
- [x] `guild web url`, `stop` and `restart` act on the running server through a pid, port and URL record that the server writes and removes; a record with a dead pid or a closed port counts as not running.
- [x] The server stops cleanly on `SIGTERM`; `stop` falls back to `SIGKILL` after 5 seconds.
- [x] `./update.sh` restarts a running board.

## T55 — Done adventurers last in today, with a bulk dismiss

**Depends on:** T51
**Status:** [x] done

**What:** Done adventurers pile up by the hundreds, sat above the merge queue and could only be dismissed one by one. Decisión del dev, 2026-12-21: the merge queue matters more, and done adventurers are dismissed together.

**Acceptance:**
- [x] Today shows done adventurers last, after the merge queue and answered asks.
- [x] `Dismiss all` asks for confirmation, says how many left something pending and dismisses only the done adventurers it lists.
- [x] `guild adventurer dismiss --done` dismisses every done adventurer.
- [x] `guild adventurers <id>` still shows the report of a dismissed adventurer.
