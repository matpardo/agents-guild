import json
import os
import tempfile
import unittest
from pathlib import Path

from guild import session_info


def _own_start_ticks():
    stat = Path("/proc/self/stat").read_text()
    return stat.rsplit(")", 1)[1].split()[19]


def _write_session(sessions_dir, session_id, fields):
    (sessions_dir / f"{session_id}.json").write_text(
        json.dumps({"sessionId": session_id, "pid": os.getpid(), **fields})
    )


@unittest.skipUnless(Path("/proc/self/stat").exists(), "needs /proc")
class LiveSessionIdsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.sessions_dir = Path(self._tmp.name)

    def test_wrong_proc_start_is_not_live(self):
        _write_session(self.sessions_dir, "s1", {"procStart": "1"})
        self.assertEqual(session_info.live_session_ids(self.sessions_dir), set())

    def test_matching_proc_start_is_live(self):
        _write_session(self.sessions_dir, "s1", {"procStart": _own_start_ticks()})
        self.assertEqual(session_info.live_session_ids(self.sessions_dir), {"s1"})

    def test_missing_proc_start_is_live(self):
        _write_session(self.sessions_dir, "s1", {})
        self.assertEqual(session_info.live_session_ids(self.sessions_dir), {"s1"})


class StatStartTicksTests(unittest.TestCase):
    def test_comm_with_spaces_and_parens(self):
        stat = "123 (a b) c) S " + " ".join(["0"] * 18) + " 987654 23 24"
        self.assertEqual(session_info._stat_start_ticks(stat), "987654")

    def test_garbage_returns_none(self):
        self.assertIsNone(session_info._stat_start_ticks("no parens"))
        self.assertIsNone(session_info._stat_start_ticks("1 (x) S 1"))
