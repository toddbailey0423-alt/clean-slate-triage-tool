"""
Unit tests for the digital-filter / time-bar / safety-override logic.

These tests do NOT require Ollama or network access. They exercise the
deterministic Phase-1 code paths and the safety net that sits in front of
the LLM. Run with:

    python -m unittest tests/test_filter.py -v

or from the repo root:

    python -m unittest discover -s tests -v
"""
import os
import sys
import unittest
from datetime import datetime

# Make the repo root importable when running `python -m unittest discover -s tests`.
_repo_root = os.path.abspath(os.path.dirname(__file__) + "/..")
sys.path.insert(0, _repo_root)

# Plain import — the script only does heavy work behind `if __name__ == "__main__":`,
# so importing it does not start asyncio, hit Ollama, or touch the filesystem.
import clean_slate_triage as cst


class TestDigitalFilter(unittest.TestCase):
    """Phase-1 regex precedence chain."""

    def test_empty_narrative_is_skipped(self):
        for empty in ("", "   ", "unk", "UNKNOWN", "N/A", "n.a.", "...", "---", "none"):
            nr, reason = cst.digital_filter(empty, "", False)
            self.assertEqual(reason, "Skip: Incomplete/Unreadable", f"failed on {empty!r}")

    def test_admin_offense_is_skipped(self):
        # Admin matching looks at the OFFENSE field only
        nr, reason = cst.digital_filter(
            "loud party at 2am, dispatched officer",
            "noise complaint",
            False,
        )
        self.assertEqual(reason, "Skip: Admin/Non-Criminal")

    def test_dismissal_beats_bar(self):
        nr, reason = cst.digital_filter(
            "burglary charge dismissed by court",
            "burglary",
            False,
        )
        # Dismiss runs before Bar in the precedence chain
        self.assertEqual(reason, "Tier 1: High Priority (Non-Conviction)")

    def test_statutory_bar_blocks_auto_seal(self):
        nr, reason = cst.digital_filter(
            "dui arrest after traffic stop, petit larceny also charged",
            "dui",
            False,
        )
        self.assertEqual(reason, "Tier 3: Low Priority (Statutory Bar)")

    def test_auto_seal_when_not_time_barred(self):
        nr, reason = cst.digital_filter("petit larceny shoplifting", "petit larceny", False)
        self.assertEqual(reason, "Tier 1: High Priority (Auto-Sealable)")

    def test_auto_seal_becomes_time_barred_when_too_recent(self):
        nr, reason = cst.digital_filter("petit larceny shoplifting", "petit larceny", True)
        self.assertEqual(reason, "Tier 2: Medium Priority (Time-Barred)")

    def test_unmatched_record_falls_through_to_llm(self):
        nr, reason = cst.digital_filter("subject was uncooperative", "obstruction", False)
        # Empty strings signal "send to AI"
        self.assertEqual((nr, reason), ("", ""))

    def test_ocr_corrupted_dismiss_still_caught(self):
        # The dismiss regex tolerates common OCR substitutions
        nr, reason = cst.digital_filter(
            "case d1smissed by judge today", "petit larceny", False,
        )
        self.assertEqual(reason, "Tier 1: High Priority (Non-Conviction)")


class TestSafetyOverride(unittest.TestCase):
    """The safety net that sits in front of every other classification."""

    def test_firearm_keyword_overrides_auto_seal(self):
        nr, reason = cst.apply_safety_override(
            "Yes", "Tier 1: High Priority (Auto-Sealable)",
            "subject had a firearm on his person at the time",
        )
        self.assertEqual(reason, "Tier 3: Low Priority (Safety Override)")
        self.assertEqual(nr, "No")

    def test_domestic_keyword_overrides_non_conviction(self):
        nr, reason = cst.apply_safety_override(
            "Yes", "Tier 1: High Priority (Non-Conviction)",
            "domestic disturbance between spouses; charges later dismissed",
        )
        self.assertEqual(reason, "Tier 3: Low Priority (Safety Override)")

    def test_no_safety_keyword_passes_through(self):
        nr, reason = cst.apply_safety_override(
            "Yes", "Tier 1: High Priority (Auto-Sealable)",
            "petit larceny shoplifting at convenience store",
        )
        self.assertEqual(reason, "Tier 1: High Priority (Auto-Sealable)")
        self.assertEqual(nr, "Yes")


class TestTimeBar(unittest.TestCase):
    """Time-bar threshold math."""

    FIXED_TODAY = datetime(2026, 4, 29)

    def test_misdemeanor_seven_year_threshold(self):
        # 16 years old: not time-barred (eligible)
        self.assertFalse(cst.check_time_bar("01/01/2010", "Petit Larceny", today=self.FIXED_TODAY))
        # 4 years old: still time-barred (not eligible yet)
        self.assertTrue(cst.check_time_bar("01/01/2022", "Petit Larceny", today=self.FIXED_TODAY))

    def test_felony_ten_year_threshold(self):
        # 36 years old: not time-barred
        self.assertFalse(cst.check_time_bar("01/01/1990", "Grand Larceny", today=self.FIXED_TODAY))
        # 6 years old: still time-barred (felony threshold = 10 yrs)
        self.assertTrue(cst.check_time_bar("01/01/2020", "Grand Larceny", today=self.FIXED_TODAY))

    def test_unparseable_dates_default_to_time_barred(self):
        # Conservative behavior: unknown date routes to the more cautious path
        self.assertTrue(cst.check_time_bar("garbage", "Petit Larceny"))
        self.assertTrue(cst.check_time_bar("",        "Petit Larceny"))


class TestQuarantine(unittest.TestCase):
    """Phase-0 row validation."""

    COLUMNS = {
        "filename": "file_name",
        "case_num": "case_number",
        "off1":     "offense",
        "off2":     "offense_2",
        "date":     "date",
        "remarks":  "description",
    }

    def test_completely_empty_row_is_quarantined(self):
        row = {col: "" for col in self.COLUMNS.values()}
        valid, reason = cst.validate_row(row, self.COLUMNS)
        self.assertFalse(valid)
        self.assertIn("empty", reason.lower())

    def test_missing_filename_is_quarantined(self):
        row = {col: "" for col in self.COLUMNS.values()}
        row["offense"] = "Petit Larceny"  # any non-empty data
        valid, reason = cst.validate_row(row, self.COLUMNS)
        self.assertFalse(valid)
        self.assertIn("Filename", reason)

    def test_header_row_dup_is_quarantined(self):
        # When the filename field literally contains the word "file_name"
        # (i.e., the header row got concatenated as a data row), reject it.
        row = {col: col for col in self.COLUMNS.values()}
        valid, reason = cst.validate_row(row, self.COLUMNS)
        self.assertFalse(valid)
        self.assertIn("header", reason.lower())

    def test_well_formed_row_passes(self):
        row = {
            "file_name": "RPT001",
            "case_number": "12345",
            "offense": "Petit Larceny",
            "offense_2": "",
            "date": "01/01/2010",
            "description": "shoplifting at convenience store",
        }
        valid, reason = cst.validate_row(row, self.COLUMNS)
        self.assertTrue(valid)
        self.assertEqual(reason, "")


class TestEndToEndOnSampleData(unittest.TestCase):
    """Sanity-check the included synthetic sample produces the expected mix."""

    def test_sample_csv_classifies_as_expected(self):
        import pandas as pd
        path = os.path.join(_repo_root, "sample_data", "synthetic_test_data.csv")
        if not os.path.exists(path):
            self.skipTest("sample CSV not bundled")
        df = pd.read_csv(path)
        cols = cst.DEFAULT_COLUMNS

        labels: dict = {}
        ai_queue = 0
        for row in df.to_dict(orient="records"):
            rec = cst.prepare_record(row, cols, 15000)
            nr, reason = cst.digital_filter(rec["clean_text"], rec["offense_text"], rec["is_time_barred"])
            if nr:
                nr, reason = cst.apply_safety_override(nr, reason, rec["clean_text"])
                labels[reason] = labels.get(reason, 0) + 1
            else:
                ai_queue += 1

        # The Phase-1 filter should resolve the bulk of the test set; only a
        # small fraction should fall through to the LLM. Exact numbers can
        # drift slightly with regex tweaks; assert ranges, not equality.
        total_resolved = sum(labels.values())
        self.assertEqual(total_resolved + ai_queue, len(df))
        self.assertGreater(total_resolved / len(df), 0.85,
                           "Digital filter should resolve >85% of the sample set")
        self.assertLess(ai_queue / len(df), 0.15,
                        "LLM queue should be <15% of the sample set")
        # Check that all four expected category buckets show up
        self.assertGreater(labels.get("Tier 1: High Priority (Auto-Sealable)", 0), 50)
        self.assertGreater(labels.get("Tier 1: High Priority (Non-Conviction)", 0), 20)
        self.assertGreater(labels.get("Tier 3: Low Priority (Safety Override)", 0), 30)


if __name__ == "__main__":
    unittest.main(verbosity=2)
