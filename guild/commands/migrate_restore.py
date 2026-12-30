import os
import sqlite3
import tempfile
import time
from pathlib import Path

from guild import (
    events,
    migrate_restore,
    migrate_restore_database,
    migrate_restore_fix,
    migrate_restore_report,
    paths,
)
from guild.commands import migrate_common
from guild.errors import GuildError

_CONFIRMATION = "import"
_CHANGED = "the plan changed while you were reading it: nothing was written; run the import again"
_IN_USE = "this guild is no longer empty: run the import again"
_TITLE = "migration restore"
_LOCK_DEADLINE_SECONDS = 30
_BUSY = (5, 6)


class _Used(Exception):
    pass


class _Locked(Exception):
    pass


class _Loaded(GuildError):
    pass


def _require_still_empty(live):
    if migrate_restore.has_work_events(live):
        raise _Used


def _load_into(source, target):
    live = sqlite3.connect(str(paths.db_path()))
    unchecked = [True]
    moved = [time.monotonic()]

    def guard(status, remaining, total):
        if status in _BUSY:
            if time.monotonic() - moved[0] > _LOCK_DEADLINE_SECONDS:
                raise _Locked
            return
        moved[0] = time.monotonic()
        if remaining and unchecked:
            _require_still_empty(live)
            unchecked.clear()

    try:
        source.backup(target, pages=1, progress=guard)
    finally:
        live.close()


def _committed(target, marker):
    if marker is None:
        return False
    try:
        return target.execute("SELECT 1 FROM events WHERE id = ?", (marker[0],)).fetchone() is not None
    except sqlite3.Error:
        return True


def _verify(source, target):
    integrity = target.execute("PRAGMA integrity_check").fetchone()[0]
    last = events.max_seq(source)
    if integrity != "ok" or events.max_seq(target) < last:
        raise GuildError(f"integrity {integrity}, last event {events.max_seq(target)} of {last}", 1)


def _reason(error):
    if isinstance(error, KeyboardInterrupt):
        return "interrupted"
    return getattr(error, "message", error)


def _unverified(error, copy):
    return _Loaded(
        f"the database was restored but could not be verified: {_reason(error)}\nnothing was overwritten or removed"
        f"\nthe database copy from before is {copy}",
        1,
    )


def _load(source, target, copy):
    marker = source.execute("SELECT id FROM events ORDER BY seq DESC LIMIT 1").fetchone()
    count = source.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    last = events.max_seq(source)
    try:
        _load_into(source, target)
        _verify(source, target)
    except _Used:
        raise GuildError(_IN_USE, 1) from None
    except _Locked:
        raise GuildError(f"the guild database stayed locked for {_LOCK_DEADLINE_SECONDS} seconds", 1) from None
    except BaseException as error:
        if _committed(target, marker):
            raise _unverified(error, copy) from error
        raise
    return f"restored: the database passes its integrity check, {count} events, last seq {last}"


def _write_file(target, content):
    part = target.with_name(f"{migrate_restore.PART_PREFIX}{target.name}.part")
    part.unlink(missing_ok=True)
    try:
        descriptor = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as writer:
            writer.write(content)
        os.link(part, target)
    finally:
        part.unlink(missing_ok=True)


def _create_files(files, created):
    for target, content in files:
        if target.is_file() and not target.is_symlink() and target.read_bytes() == content:
            continue
        for folder in reversed([parent for parent in target.parents if not parent.exists()]):
            folder.mkdir(mode=0o700)
            created.append((folder, None))
        _write_file(target, content)
        created.append((target, content))


def _remove(created):
    left = []
    for path, content in reversed(created):
        try:
            if content is None:
                path.rmdir()
            elif path.read_bytes() == content:
                path.unlink()
            else:
                left.append(str(path))
        except FileNotFoundError:
            continue
        except OSError:
            left.append(str(path))
    return left


def _failure(error, left, copy):
    lines = [f"restore failed: {_reason(error)}", "the database was not changed"]
    if left:
        lines.append(f"these were left, they changed or could not be removed: {', '.join(reversed(left))}")
    else:
        lines.append("the files this run created were removed")
    lines.append(f"the database copy from before is {copy}")
    return GuildError("\n".join(lines), 1)


def _write(ctx, plan):
    if not migrate_restore.is_empty(ctx.conn, plan.package.root):
        raise GuildError(_IN_USE, 1)
    copy = migrate_common.backup(ctx)
    created = []
    try:
        migrate_common.fetch(plan.fetches)
        _create_files(plan.files(), created)
        confirmation = _load(plan.conn, ctx.conn, copy)
    except _Loaded:
        raise
    except BaseException as error:
        left = _remove(created)
        if not isinstance(error, (GuildError, sqlite3.Error, OSError, KeyboardInterrupt)):
            raise
        raise _failure(error, left, copy) from error
    return copy, confirmation


def _restore(ctx, source, fresh, package, dry_run, confirm):
    database_problems = migrate_restore_database.build(source, fresh, package.state)
    try:
        plan = migrate_restore.build(fresh, database_problems, package, ctx.projects_dir)
    except GuildError as error:
        raise GuildError(f"{migrate_restore.EMPTY}\n{error.message}", error.exit_code) from None
    if dry_run:
        return migrate_restore_report.render(plan, "migration restore (dry run, nothing changed)")
    shown = migrate_restore_report.render(plan, _TITLE)
    if confirm(shown).strip() != _CONFIRMATION:
        raise GuildError("not confirmed, nothing was written", 1)
    plan = migrate_restore.build(fresh, database_problems, package, ctx.projects_dir)
    if migrate_restore_report.render(plan, _TITLE) != shown:
        raise GuildError(_CHANGED, 1)
    migrate_restore_fix.apply(plan, ctx.now, ctx.origin)
    integrity = fresh.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise GuildError(f"nothing was written, the database to load fails the integrity check: {integrity}", 1)
    copy, confirmation = _write(ctx, plan)
    return "\n".join([shown, f"database copy from before the restore: {copy}", confirmation])


def run(ctx, package, dry_run, confirm):
    with tempfile.TemporaryDirectory(prefix="guild-restore-") as folder:
        source = migrate_restore_database.private_copy(package.root, Path(folder))
        try:
            page_size = ctx.conn.execute("PRAGMA page_size").fetchone()[0]
            fresh = migrate_restore_database.fresh_database(Path(folder) / "fresh.db", page_size)
            try:
                return _restore(ctx, source, fresh, package, dry_run, confirm), 0
            finally:
                fresh.close()
        finally:
            source.close()
