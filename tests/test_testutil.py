import unittest

from guild import paths
from tests.testutil import GuildTestCase


class CleanupOrderTests(unittest.TestCase):
    def test_cleanups_of_a_test_still_see_its_own_install(self):
        seen = []

        class Case(GuildTestCase):
            def runTest(self):
                self.addCleanup(lambda: seen.append(paths.db_path().is_relative_to(self.root)))

        result = Case().run()
        self.assertTrue(result.wasSuccessful())
        self.assertEqual(seen, [True])
