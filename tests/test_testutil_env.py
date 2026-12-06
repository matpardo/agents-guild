import os

from tests.testutil import GuildTestCase

_LEAKY = ("TMUX", "TMUX_PANE", "GUILD_RESUME")


class TestEnvIsolationTests(GuildTestCase):
    def setUp(self):
        for name in _LEAKY:
            os.environ[name] = "from-outer-session"
            self.addCleanup(os.environ.pop, name, None)
        super().setUp()

    def test_outer_tmux_and_resume_vars_are_cleared(self):
        self.assertEqual([name for name in _LEAKY if name in os.environ], [])
