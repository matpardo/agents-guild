import sqlite3
import threading

from guild.commands import migrate_common
from guild.errors import GuildError


class Migrations:
    def __init__(self):
        self._guard = threading.Lock()
        self._jobs = {"export": None, "import": None}

    def snapshot(self):
        with self._guard:
            return dict(self._jobs)

    def start(self, side, kind, folder, renames, work):
        job = {
            "kind": kind,
            "folder": folder,
            "renames": renames,
            "running": True,
            "ok": None,
            "text": "",
            "plan": None,
        }
        with self._guard:
            if any(other is not None and other["running"] for other in self._jobs.values()):
                raise GuildError(migrate_common.BUSY, 1)
            self._jobs[side] = job
        threading.Thread(target=self._finish, args=(side, job, work), daemon=False).start()

    def _finish(self, side, job, work):
        try:
            text, ok, plan = work()
        except GuildError as error:
            text, ok, plan = error.message, False, None
        except sqlite3.Error as error:
            text, ok, plan = str(error), False, None
        except Exception:
            text, ok, plan = "internal error", False, None
        with self._guard:
            self._jobs[side] = {**job, "running": False, "ok": ok, "text": text, "plan": plan}
