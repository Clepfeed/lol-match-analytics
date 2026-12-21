"""Regression tests for dashboard dataset/account matching."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest import mock

import dashboard.app as dashboard_app


class AccountFromFilenameTests(unittest.TestCase):
    def test_date_range_filenames_parse_account_for_all_queues(self):
        for queue in ("solo", "ranked", "normal", "both", "all"):
            name = (
                f"stats_tester_1234_{queue}_from_20260826_"
                "20261221_131108.csv"
            )
            with self.subTest(queue=queue):
                self.assertEqual(
                    dashboard_app.account_from_filename(name),
                    "tester#1234",
                )

    def test_count_export_and_legacy_date_range_filenames(self):
        cases = {
            "stats_tester_1234_20261221_131233.csv": "tester#1234",
            (
                "stats_tester_1234_ranked_from_20260827_20261205_"
                "152228_20261205_202409.csv"
            ): "tester#1234",
            "stats_GameName_EUW_20261221_131233.csv": "GameName#EUW",
        }
        for name, expected in cases.items():
            with self.subTest(name=name):
                self.assertEqual(
                    dashboard_app.account_from_filename(name), expected
                )


class MainAccountMergeTests(unittest.TestCase):
    def test_main_account_combines_date_range_and_count_exports(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            exports = tmp_path / "exports"
            exports.mkdir()
            params = tmp_path / "params.txt"
            params.write_text(
                "riot_id=tester#1234\nqueue=solo\nfetch_mode=count\n",
                encoding="utf-8",
            )

            header = (
                "match_id,match_date_utc,game_start_timestamp,"
                "duration_seconds,win,queue_id\n"
            )
            (
                exports
                / "stats_tester_1234_solo_from_20260826_20261221_131108.csv"
            ).write_text(
                header + "EUW1_1,2026-12-20 10:00,1797732000000,1800,True,420\n",
                encoding="utf-8",
            )
            (
                exports / "stats_tester_1234_20261221_131233.csv"
            ).write_text(
                header + "EUW1_2,2026-12-21 10:00,1797818400000,1800,False,420\n",
                encoding="utf-8",
            )

            with mock.patch.object(dashboard_app, "EXPORTS_DIR", exports), \
                    mock.patch.object(dashboard_app, "PARAMS_FILE", params):
                store = dashboard_app.Store()
                main_df = store.main_account()

            self.assertEqual(
                set(main_df["match_id"]), {"EUW1_1", "EUW1_2"}
            )


if __name__ == "__main__":
    unittest.main()
