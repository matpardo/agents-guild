# ADR: Dungeons only aggregate and display

- **Date:** 2026-12-03
- **Status:** accepted

## Context

Large efforts span several quests, epics, PRs and cards over weeks. The human wants one place to follow them, and a party wants to run its quests in a fixed order.

## Decision

Ordering quests is a plain `after` link between quests of one party, not a separate chain concept. A dungeon is a tracker that links pieces and only aggregates and displays them: it never assigns work and never writes SDD files or tracker cards.

## Consequences

`guild next` needs no knowledge of dungeons. A dungeon cannot drive work, so progress still comes from tasks, PRs and cards. Items hold the only state a dungeon owns.
