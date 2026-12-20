import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import followup_book as fb


class BookCase(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, "book.json")

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = fb.main(["--data", self.path] + list(args))
            except SystemExit as exc:
                code = exc.code if isinstance(exc.code, int) else 2
        return code, out.getvalue(), err.getvalue()

    def add(self, name="Sharma Interiors", source="referral", on="2026-12-01", value="45000"):
        args = ["add", name, "--source", source, "--on", on]
        if value is not None:
            args += ["--value", value]
        return self.run_cli(*args)


class TestAdd(BookCase):
    def test_add_prints_lead_line(self):
        code, out, err = self.add()
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(out, "added l1 Sharma Interiors (source: referral, value: Rs 45000.00)\n")

    def test_add_without_value(self):
        code, out, _ = self.add(value=None)
        self.assertEqual(code, 0)
        self.assertIn("(source: referral)", out)
        self.assertNotIn("value", out)

    def test_add_requires_source(self):
        code, out, err = self.run_cli("add", "Rao Clinic", "--on", "2026-12-01")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("required: --source", err)

    def test_add_rejects_blank_source(self):
        code, out, err = self.run_cli("add", "Rao Clinic", "--source", "   ", "--on", "2026-12-01")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("--source is required", err)

    def test_add_rejects_bad_date(self):
        code, _, err = self.run_cli("add", "Rao Clinic", "--source", "walk-in", "--on", "01-12-2026")
        self.assertEqual(code, 2)
        self.assertIn("YYYY-MM-DD", err)

    def test_add_rejects_impossible_date(self):
        code, _, err = self.run_cli("add", "Rao Clinic", "--source", "walk-in", "--on", "2026-02-30")
        self.assertEqual(code, 2)
        self.assertIn("not a real date", err)

    def test_add_rejects_bad_value(self):
        code, _, err = self.run_cli("add", "Rao Clinic", "--source", "walk-in", "--on", "2026-12-01", "--value", "45,000")
        self.assertEqual(code, 2)
        self.assertIn("rupees like", err)

    def test_value_is_stored_in_paise(self):
        self.add(value="45000.50")
        with open(self.path, encoding="utf-8") as handle:
            book = json.load(handle)
        self.assertEqual(book["leads"]["l1"]["value"], 4500050)

    def test_ids_increase(self):
        self.add()
        code, out, _ = self.add(name="Gupta Cafe", source="instagram")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("added l2 Gupta Cafe"))


class TestTouch(BookCase):
    def setUp(self):
        super().setUp()
        self.add()

    def test_touch_line(self):
        code, out, _ = self.run_cli("touch", "l1", "--kind", "call", "--outcome", "no-reply", "--on", "2026-12-02")
        self.assertEqual(code, 0)
        self.assertEqual(out, "t1 call to l1 on 2026-12-02: no-reply\n")

    def test_touch_rejects_unknown_kind(self):
        code, _, err = self.run_cli("touch", "l1", "--kind", "fax", "--outcome", "replied", "--on", "2026-12-02")
        self.assertEqual(code, 2)
        self.assertIn("--kind must be one of", err)

    def test_touch_rejects_unknown_outcome(self):
        code, _, err = self.run_cli("touch", "l1", "--kind", "call", "--outcome", "maybe", "--on", "2026-12-02")
        self.assertEqual(code, 2)
        self.assertIn("--outcome must be one of", err)

    def test_touch_rejects_unknown_lead(self):
        code, _, err = self.run_cli("touch", "l9", "--kind", "call", "--outcome", "replied", "--on", "2026-12-02")
        self.assertEqual(code, 2)
        self.assertIn("no lead 'l9'", err)

    def test_won_touch_closes_lead(self):
        code, out, _ = self.run_cli("touch", "l1", "--kind", "visit", "--outcome", "won", "--on", "2026-12-05")
        self.assertEqual(code, 0)
        self.assertIn("lead l1 marked won", out)
        with open(self.path, encoding="utf-8") as handle:
            book = json.load(handle)
        self.assertEqual(book["leads"]["l1"]["stage"], "won")

    def test_touch_on_closed_lead_rejected(self):
        self.run_cli("touch", "l1", "--kind", "visit", "--outcome", "lost", "--on", "2026-12-05")
        code, out, err = self.run_cli("touch", "l1", "--kind", "call", "--outcome", "replied", "--on", "2026-12-06")
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("already closed as lost", err)

    def test_touch_note_is_kept(self):
        self.run_cli("touch", "l1", "--kind", "message", "--outcome", "replied", "--on", "2026-12-02", "--note", "wants a site visit")
        with open(self.path, encoding="utf-8") as handle:
            book = json.load(handle)
        self.assertEqual(book["touches"]["t1"]["note"], "wants a site visit")


class TestNextAndDone(BookCase):
    def setUp(self):
        super().setUp()
        self.add()

    def test_next_line(self):
        code, out, _ = self.run_cli("next", "l1", "--due", "2026-12-10", "--what", "send the revised quote")
        self.assertEqual(code, 0)
        self.assertEqual(out, "a1 next action for l1 due 2026-12-10: send the revised quote\n")

    def test_next_requires_what(self):
        code, _, err = self.run_cli("next", "l1", "--due", "2026-12-10", "--what", "  ")
        self.assertEqual(code, 2)
        self.assertIn("--what is required", err)

    def test_done_closes_action(self):
        self.run_cli("next", "l1", "--due", "2026-12-10", "--what", "send the revised quote")
        code, out, _ = self.run_cli("done", "a1", "--on", "2026-12-11")
        self.assertEqual(code, 0)
        self.assertEqual(out, "a1 closed on 2026-12-11\n")

    def test_done_twice_rejected(self):
        self.run_cli("next", "l1", "--due", "2026-12-10", "--what", "send the revised quote")
        self.run_cli("done", "a1", "--on", "2026-12-11")
        code, _, err = self.run_cli("done", "a1", "--on", "2026-12-12")
        self.assertEqual(code, 2)
        self.assertIn("already closed on 2026-12-11", err)

    def test_done_unknown_action(self):
        code, _, err = self.run_cli("done", "a7", "--on", "2026-12-11")
        self.assertEqual(code, 2)
        self.assertIn("no action 'a7'", err)


class TestChase(BookCase):
    def setUp(self):
        super().setUp()
        self.add(on="2026-12-01", value="45000")
        self.add(name="Gupta Cafe", source="instagram", on="2026-12-03", value="18000")
        self.run_cli("next", "l1", "--due", "2026-12-10", "--what", "send the revised quote")
        self.run_cli("next", "l2", "--due", "2026-12-22", "--what", "ask for the menu photos")

    def test_chase_orders_by_due_date(self):
        code, out, _ = self.run_cli("chase", "--as-of", "2026-12-20")
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertEqual(lines[0], "chase list as of 2026-12-20")
        self.assertIn("a1 2026-12-10 OVERDUE 10 days [Rs 45000.00] Sharma Interiors: send the revised quote", lines[1])
        self.assertIn("a2 2026-12-22 in 2 days [Rs 18000.00] Gupta Cafe: ask for the menu photos", lines[2])

    def test_chase_totals(self):
        _, out, _ = self.run_cli("chase", "--as-of", "2026-12-20")
        self.assertIn("2 open actions, 1 overdue, value at risk Rs 45000.00 across 1 lead", out)

    def test_chase_due_today(self):
        _, out, _ = self.run_cli("chase", "--as-of", "2026-12-10")
        self.assertIn("a1 2026-12-10 DUE TODAY", out)

    def test_chase_skips_closed_actions_and_closed_leads(self):
        self.run_cli("done", "a1", "--on", "2026-12-09")
        self.run_cli("touch", "l2", "--kind", "call", "--outcome", "lost", "--on", "2026-12-05")
        code, out, _ = self.run_cli("chase", "--as-of", "2026-12-20")
        self.assertEqual(code, 0)
        self.assertEqual(out, "chase list as of 2026-12-20: no open next actions\n")

    def test_chase_requires_as_of(self):
        code, _, err = self.run_cli("chase")
        self.assertEqual(code, 2)
        self.assertIn("--as-of is required", err)


class TestLeads(BookCase):
    def test_stale_flag(self):
        self.add(on="2026-11-01")
        self.run_cli("touch", "l1", "--kind", "call", "--outcome", "no-reply", "--on", "2026-11-10")
        _, out, _ = self.run_cli("leads", "--as-of", "2026-12-20")
        self.assertIn("last touch 2026-11-10 (40 days ago)  STALE", out)
        self.assertIn("1 lead, 1 open, 1 stale, 0 never touched", out)

    def test_never_touched_flag(self):
        self.add(on="2026-12-01")
        _, out, _ = self.run_cli("leads", "--as-of", "2026-12-20")
        self.assertIn("no touch yet  NEVER TOUCHED", out)
        self.assertIn("0 stale, 1 never touched", out)

    def test_closed_lead_is_not_flagged(self):
        self.add(on="2026-11-01")
        self.run_cli("touch", "l1", "--kind", "call", "--outcome", "won", "--on", "2026-11-02")
        _, out, _ = self.run_cli("leads", "--as-of", "2026-12-20")
        self.assertNotIn("STALE", out)

    def test_empty_book(self):
        _, out, _ = self.run_cli("leads", "--as-of", "2026-12-20")
        self.assertEqual(out, "no leads in this book\n")


class TestReport(BookCase):
    def test_reply_rate_and_median(self):
        self.add(on="2026-11-10")
        self.run_cli("touch", "l1", "--kind", "call", "--outcome", "no-reply", "--on", "2026-11-11")
        self.run_cli("touch", "l1", "--kind", "message", "--outcome", "replied", "--on", "2026-11-13")
        self.add(name="Rao Clinic", source="referral", on="2026-11-05")
        self.run_cli("touch", "l2", "--kind", "visit", "--outcome", "no-reply", "--on", "2026-11-06")
        self.run_cli("touch", "l2", "--kind", "message", "--outcome", "replied", "--on", "2026-11-09")
        self.add(name="Mehta Textiles", source="instagram", on="2026-12-10")
        _, out, _ = self.run_cli("report", "--as-of", "2026-12-20")
        self.assertIn("referral: 2 leads, 2 of 2 touched leads replied (100%), median first reply 2.5 days", out)
        self.assertIn("instagram: 1 lead, no touches yet (n/a)", out)

    def test_won_value_and_counts(self):
        self.add(value="45000")
        self.run_cli("touch", "l1", "--kind", "visit", "--outcome", "won", "--on", "2026-12-05")
        self.add(name="Gupta Cafe", source="instagram", value="18000")
        _, out, _ = self.run_cli("report", "--as-of", "2026-12-20")
        self.assertIn("won value: Rs 45000.00", out)
        self.assertIn("open value: Rs 18000.00", out)
        self.assertIn("leads: 2 leads (1 open, 1 won, 0 lost)", out)

    def test_no_leads(self):
        _, out, _ = self.run_cli("report", "--as-of", "2026-12-20")
        self.assertEqual(out, "report as of 2026-12-20: no leads in this book\n")

    def test_median_of_odd_count(self):
        self.assertIsNone(fb.median([]))
        self.assertEqual(fb.median([4]), 4.0)
        self.assertEqual(fb.median([5, 1, 3]), 3.0)
        self.assertEqual(fb.median([1, 2, 3, 4]), 2.5)


class TestStorage(BookCase):
    def test_corrupt_file_rejected(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        code, _, err = self.run_cli("leads", "--as-of", "2026-12-20")
        self.assertEqual(code, 2)
        self.assertIn("not valid JSON", err)

    def test_wrong_version_rejected(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            json.dump({"version": 2}, handle)
        code, _, err = self.run_cli("leads", "--as-of", "2026-12-20")
        self.assertEqual(code, 2)
        self.assertIn("version 1 expected", err)

    def test_failed_replace_keeps_the_old_file(self):
        self.add()
        with open(self.path, encoding="utf-8") as handle:
            before = handle.read()
        real_replace = os.replace

        def boom(src, dst):
            raise OSError("disk full")

        os.replace = boom
        try:
            code, _, err = self.add(name="Gupta Cafe", source="instagram")
        finally:
            os.replace = real_replace
        self.assertEqual(code, 2)
        self.assertIn("disk full", err)
        with open(self.path, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), before)
        self.assertEqual([name for name in os.listdir(self.dir) if name.startswith(".followup-book-")], [])

    def test_money_format(self):
        self.assertEqual(fb.money(0), "Rs 0.00")
        self.assertEqual(fb.money(4500000), "Rs 45000.00")
        self.assertEqual(fb.money(5), "Rs 0.05")


if __name__ == "__main__":
    unittest.main()
