"""dsa-travel's drive-sync.json. The sync logic itself is tested with the
master copy in shared/scripts/tests."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common  # noqa: E402
import drive_sync as ds  # noqa: E402

CONFIG = os.path.join(os.path.dirname(HERE), "drive-sync.json")


class TestConfig(unittest.TestCase):
    def setUp(self):
        self._saved = ds.CFG
        ds.configure(ds.load_config(CONFIG))

    def tearDown(self):
        ds.configure(self._saved)

    def test_both_ways(self):
        cases = {
            "state": ["notes.md", "notes.conflict-2027-01-01.md"],
            "trip": ["skill-data/trips/2027-05-example.json", "skill-data/trips/2027-05-example.md"],
        }
        for kind, rels in cases.items():
            for rel in rels:
                with self.subTest(rel=rel):
                    self.assertEqual(ds.scope_of(rel), kind)
                    self.assertTrue(ds.uploads(rel))

    def test_sources_download_only(self):
        for rel in ("raw/booking.pdf", "raw/itinerary.txt"):
            with self.subTest(rel=rel):
                self.assertEqual(ds.scope_of(rel), "source")
                self.assertFalse(ds.uploads(rel))

    def test_not_synced(self):
        for rel in (".sync-base.json", "dsa-travel-sync.json", "skill-data/trips/x/y.json"):
            with self.subTest(rel=rel):
                self.assertFalse(ds.synced(rel))

    def test_marker_and_root(self):
        self.assertEqual(ds.CFG["marker"], "dsa-travel-sync.json")
        self.assertEqual(ds.CFG["root_env"], common.ROOT_ENV)
        self.assertEqual(ds.CFG["data_dir"], "data")


if __name__ == "__main__":
    unittest.main()
