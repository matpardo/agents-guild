import shutil
import subprocess
import unittest

from tests import web_sources


def _run_node(body):
    url = (web_sources.WEB_DIR / "js" / "refresh.js").as_uri()
    source = 'import { refreshBoard, setBoardRefresh } from "' + url + '";\n' + body
    return subprocess.run(
        ["node", "--input-type=module", "-e", source], capture_output=True, text=True, timeout=30, check=False
    )


@unittest.skipIf(shutil.which("node") is None, "node not installed")
class RefreshBoardTests(unittest.TestCase):
    def test_refresh_without_a_setter_throws(self):
        result = _run_node("refreshBoard();")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("board refresh is not set", result.stderr)

    def test_refresh_calls_the_function_that_was_set(self):
        result = _run_node('setBoardRefresh(function () { console.log("called"); }); refreshBoard();')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "called")
