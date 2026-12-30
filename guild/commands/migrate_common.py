import contextlib
import os
import sqlite3

from guild import compact, locking, migrate_repos, paths
from guild.errors import GuildError
from guild.migrate_fields import one_line

BUSY = "another migration export or import is running on this computer: nothing was started"


@contextlib.contextmanager
def exclusive(ctx):
    with locking.try_lock(ctx.state_dir / "migrate", "migrate.lock") as acquired:
        if not acquired:
            raise GuildError(BUSY, 1)
        yield


def backup(ctx):
    target = paths.data_dir() / f"guild.db.pre-import-{ctx.now.strftime('%Y%m%dT%H%M%S%fZ')}"
    try:
        os.close(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    except OSError as error:
        raise GuildError(f"import aborted, the database copy {target} could not be made: {error}", 1) from error
    try:
        compact.copy_database(ctx.conn, target)
    except (sqlite3.Error, OSError) as error:
        target.unlink()
        raise GuildError(f"import aborted, the database copy {target} could not be made: {error}", 1) from error
    return target


def fetch(fetches):
    failures = []
    for item in fetches:
        try:
            migrate_repos.fetch_bundle(item.clone, item.bundle, item.namespace)
        except (GuildError, OSError) as error:
            reason = getattr(error, "message", error)
            failures.append("- " + one_line(f"{item.repo} into {item.clone}: {reason}"))
    if failures:
        listed = "\n".join(failures)
        raise GuildError(f"the database was not changed, these fetches failed:\n{listed}", 1)
