"""
test_app.py  -  automatic checks.   Run:  python -m unittest -v

These are real tests: they run the actual code and pass or fail.
Edge values (exactly 80%, exactly 100%, 0, -5) are tested on purpose,
because a program that is wrong at the edge is wrong.
"""

import os
import tempfile
import unittest
from datetime import date

import finance as fin
import secure_store as store


class MoneyMathTests(unittest.TestCase):
    def test_amount_rules(self):
        self.assertEqual(fin.clean_amount("1,500"), 1500.0)
        for bad in ("abc", "0", "-5", "nan", "inf", ""):
            with self.assertRaises(ValueError):
                fin.clean_amount(bad)
        self.assertEqual(fin.clean_amount("0", allow_zero=True), 0)

    def test_indian_grouping(self):
        self.assertEqual(fin.inr(150000), "Rs.1,50,000.00")
        self.assertEqual(fin.inr(999.5), "Rs.999.50")
        self.assertEqual(fin.inr(-1234.5), "-Rs.1,234.50")

    def test_month_end_clamping(self):
        self.assertEqual(fin.add_months(date(2026, 1, 31), 1),
                         date(2026, 2, 28))
        self.assertEqual(fin.add_months(date(2026, 11, 15), 6),
                         date(2027, 5, 15))

    def test_variance_sign_marks_leaks(self):
        rows = fin.variance_rows(
            {"Transport": 1000, "Dining Out": 500},
            {"Transport": 800, "Dining Out": 650, "Shopping": 300})
        by = {r["category"]: r for r in rows}
        self.assertEqual(by["Transport"]["variance"], 200)
        self.assertEqual(by["Dining Out"]["variance"], -150)
        self.assertEqual(by["Dining Out"]["state"], "leak")
        self.assertEqual(by["Shopping"]["state"], "no budget")

    def test_budget_states(self):
        self.assertEqual(fin.budget_state(1000, 500), "ok")
        self.assertEqual(fin.budget_state(1000, 800), "tight")
        self.assertEqual(fin.budget_state(1000, 1001), "leak")


class EdgeValueTests(unittest.TestCase):
    """Test the edges: 79.99%, 80%, 100%, 100.01% of a budget."""

    def test_budget_edges(self):
        self.assertEqual(fin.budget_state(1000, 799.99), "ok")
        self.assertEqual(fin.budget_state(1000, 800), "tight")
        self.assertEqual(fin.budget_state(1000, 1000), "tight")
        self.assertEqual(fin.budget_state(1000, 1000.01), "leak")

    def test_smallest_amount_is_accepted(self):
        self.assertEqual(fin.clean_amount("0.01"), 0.01)
        with self.assertRaises(ValueError):
            fin.clean_amount("0.00")

    def test_exactly_twenty_percent_free_counts_as_saved(self):
        d = fin.new_account()
        fin.add_income(d, date(2026, 11, 1), "Pocket Money", 1000)
        fin.add_expense(d, date(2026, 11, 2), "Transport", 800)
        text = " ".join(t for _, t in fin.advice(d, "2026-11",
                                                  date(2026, 11, 29)))
        self.assertIn("Nice: 20% of your income is free", text)
        self.assertNotIn("You kept", text)

    def test_daily_tip_modulo_never_leaves_the_list(self):
        for day in range(1, 29):
            self.assertIn(fin.daily_tip(date(2026, 11, day)),
                          fin.GENERAL_TIPS)

    def test_bad_inputs_are_refused(self):
        d = fin.new_account()
        with self.assertRaises(ValueError):
            fin.add_expense(d, date(2026, 11, 1), "Not A Category", 10)
        with self.assertRaises(ValueError):
            fin.add_income(d, date(2026, 11, 1), "Lottery", 10)
        with self.assertRaises(ValueError):
            fin.parse_date("31-02-2026")


class MonthSummaryTests(unittest.TestCase):
    def setUp(self):
        self.d = fin.new_account()
        fin.add_income(self.d, date(2026, 11, 1), "Pocket Money", 10000)
        fin.add_income(self.d, date(2026, 11, 5), "Tutoring", 2000)
        fin.add_expense(self.d, date(2026, 11, 3), "Mess/Groceries", 3000)
        fin.add_expense(self.d, date(2026, 11, 9), "Dining Out", 1500)
        # an October expense, which must not leak into November
        fin.add_expense(self.d, date(2026, 10, 9), "Shopping", 999)
        fin.add_recurring(self.d, "Semester fee", 60000, "semester",
                          "need", date(2027, 1, 10))

    def test_net_and_free_cash(self):
        s = fin.summarise_month(self.d, "2026-11")
        self.assertEqual(s["income"], 12000)
        self.assertEqual(s["spend"], 4500)
        # Income - Expenses
        self.assertEqual(s["net_remaining"], 7500)
        self.assertEqual(s["reserve"], 10000)                # 60000 / 6
        self.assertEqual(s["free_cash"], -2500)              # 7500 - 10000

    def test_needs_vs_wants(self):
        s = fin.summarise_month(self.d, "2026-11")
        self.assertEqual(s["needs_spend"], 3000)
        self.assertEqual(s["wants_spend"], 1500)
        self.assertEqual(s["needs_total"], 13000)            # includes reserve

    def test_other_months_are_ignored(self):
        s = fin.summarise_month(self.d, "2026-11")
        self.assertNotIn("Shopping", s["by_category"])

    def test_mark_paid_rolls_due_date(self):
        new_due = fin.mark_paid(self.d, 0, date(2027, 1, 8))
        self.assertEqual(new_due, date(2027, 7, 10))
        self.assertEqual(len(self.d["reserve_paid"]), 1)

    def test_due_soon_and_overdue(self):
        due = fin.due_within(self.d, date(2026, 12, 20), 30)
        self.assertEqual(len(due), 1)
        self.assertEqual(due[0][1], 21)
        self.assertEqual(fin.due_within(self.d, date(2026, 6, 1), 30), [])

    def test_advice_flags_shortfall_and_dues(self):
        fin.set_budget(self.d, "Dining Out", 1000)
        tags = fin.advice(self.d, "2026-11", date(2026, 12, 20))
        text = " ".join(t for _, t in tags)
        self.assertIn("short", text)
        self.assertIn("Dining Out is Rs.500.00 over", text)
        self.assertIn("due within 30 days", text)

    def test_advice_without_income(self):
        tips = fin.advice(fin.new_account(), "2026-11", date(2026, 11, 29))
        self.assertTrue(any("No income" in t for _, t in tips))


class SetAndSearchTests(unittest.TestCase):
    def setUp(self):
        self.d = fin.new_account()
        fin.add_income(self.d, date(2026, 11, 1), "Tutoring", 2000)
        fin.add_expense(self.d, date(2026, 11, 7), "Dining Out", 700,
                        "  Momos with friends ")
        fin.add_expense(self.d, date(2026, 11, 8), "Shopping", 300, "bag")
        fin.add_expense(self.d, date(2026, 12, 2), "Dining Out", 250, "MOMOS")

    def test_budget_gaps_use_set_operators(self):
        spent = {"Dining Out": 700, "Shopping": 300}
        unbudgeted, idle, in_use = fin.budget_gaps(
            {"Dining Out": 800, "Transport": 500}, spent)
        self.assertEqual(unbudgeted, ["Shopping"])      # spent - budgeted
        self.assertEqual(idle, ["Transport"])           # budgeted - spent
        self.assertEqual(in_use, 1)                     # budgeted & spent

    def test_search_ignores_case_and_outer_spaces(self):
        rows = fin.search_transactions(self.d, "  momos ")
        self.assertEqual([r[0] for r in rows], ["2026-11-07", "2026-12-02"])

    def test_search_looks_at_category_and_source_too(self):
        self.assertEqual(len(fin.search_transactions(self.d, "tutor")), 1)
        self.assertEqual(len(fin.search_transactions(self.d, "shopping")), 1)

    def test_search_with_nothing_to_find(self):
        self.assertEqual(fin.search_transactions(self.d, "   "), [])
        self.assertEqual(fin.search_transactions(self.d, "zebra"), [])

    def test_rows_are_sorted_and_filtered_by_month(self):
        nov = fin.transaction_rows(self.d, "2026-11")
        self.assertEqual([r[0] for r in nov],
                         ["2026-11-01", "2026-11-07", "2026-11-08"])
        self.assertEqual(len(fin.transaction_rows(self.d)), 4)

    def test_advice_names_categories_without_a_budget(self):
        fin.set_budget(self.d, "Dining Out", 1000)
        text = " ".join(t for _, t in fin.advice(self.d, "2026-11",
                                                  date(2026, 11, 29)))
        self.assertIn("no budget (Shopping)", text)


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        store.use_folder(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_round_trip_and_ciphertext_is_unreadable(self):
        s = store.create_user("Asha", "Secret123")
        data = fin.new_account()
        fin.add_income(data, date(2026, 11, 1), "Scholarship", 5000)
        store.save_data(s, data)
        with open(os.path.join(self.tmp.name, "asha.dat"), "rb") as f:
            raw = f.read()
        self.assertNotIn(b"Scholarship", raw)
        self.assertNotIn(b"5000", raw)
        s.end()
        again = store.sign_in("asha", "Secret123")
        self.assertEqual(store.load_data(again)["income"][0]["amount"], 5000)

    def test_wrong_password_and_unknown_user_fail_the_same_way(self):
        store.create_user("asha", "Secret123")
        for name, pw in (("asha", "Wrong999"), ("nobody", "Secret123")):
            with self.assertRaises(store.AuthError) as ctx:
                store.sign_in(name, pw)
            self.assertEqual(str(ctx.exception),
                             "Wrong username or password.")

    def test_tampering_is_detected(self):
        s = store.create_user("asha", "Secret123")
        store.save_data(s, fin.new_account())
        path = os.path.join(self.tmp.name, "asha.dat")
        with open(path, "rb") as f:
            blob = bytearray(f.read())
        blob[30] ^= 1
        with open(path, "wb") as f:
            f.write(bytes(blob))
        with self.assertRaises(store.DataError):
            store.load_data(s)

    def test_signed_out_session_cannot_save(self):
        s = store.create_user("asha", "Secret123")
        s.end()
        with self.assertRaises(store.AuthError):
            store.save_data(s, fin.new_account())

    def test_two_users_cannot_open_each_others_data(self):
        a = store.create_user("asha", "Secret123")
        store.save_data(a, fin.new_account())
        store.create_user("ravi", "Another456")
        # Ravi's keys against Asha's file
        b_as_asha = store.Session("asha", b"\x01" * 64)
        with self.assertRaises(store.DataError):
            store.load_data(b_as_asha)

    def test_duplicate_username_and_password_rules(self):
        store.create_user("asha", "Secret123")
        with self.assertRaises(ValueError):
            store.create_user("ASHA", "Secret123")
        self.assertIsNotNone(store.password_problem("short1"))
        self.assertIsNotNone(store.password_problem("onlyletters"))
        self.assertIsNone(store.password_problem("Secret123"))


if __name__ == "__main__":
    unittest.main()
