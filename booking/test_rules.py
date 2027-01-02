"""Small tests for the rules. Run: python3 -m unittest discover booking"""
import unittest

from rules import SEATS, decide, new_state, parse


def ask(state, issue, title, user, **more):
    return decide(state, {"issue": issue, "title": title, "user": user, **more})


class Rules(unittest.TestCase):
    def setUp(self):
        self.s = new_state()

    def test_reads_only_real_seats(self):
        self.assertEqual(parse("book B5"), ("book", "B5"))
        self.assertEqual(parse("  Cancel d10 "), ("cancel", "D10"))
        for bad in ("book B0", "book B11", "book E1", "book", "", None, "book B5; rm -rf /", "book B5\nbook B6"):
            self.assertIsNone(parse(bad), bad)

    def test_a_seat_sells_once(self):
        self.assertEqual(ask(self.s, 1, "book B5", "asha"), "booked")
        self.assertEqual(ask(self.s, 2, "book B5", "ravi"), "taken")
        self.assertEqual(self.s["seats"]["B5"]["user"], "asha")

    def test_one_seat_each(self):
        ask(self.s, 1, "book B5", "asha")
        self.assertEqual(ask(self.s, 2, "book B6", "asha"), "one_each")

    def test_same_request_twice_changes_nothing(self):
        ask(self.s, 1, "book B5", "asha")
        ask(self.s, 2, "cancel B5", "asha")
        ask(self.s, 3, "book B5", "ravi")
        self.assertEqual(ask(self.s, 1, "book B5", "asha"), "booked")     # the old answer
        self.assertEqual(ask(self.s, 2, "cancel B5", "asha"), "cancelled")  # must not remove Ravi
        self.assertEqual(self.s["seats"]["B5"]["user"], "ravi")

    def test_only_the_holder_or_the_page_owner_can_cancel(self):
        ask(self.s, 1, "book B5", "asha")
        self.assertEqual(ask(self.s, 2, "cancel B5", "ravi"), "not_yours")
        self.assertEqual(ask(self.s, 3, "cancel B6", "ravi", owner=True), "not_yours")
        self.assertEqual(ask(self.s, 4, "cancel B5", "susmita", owner=True), "cancelled")

    def test_full_house_opens_the_next_show(self):
        answers = [ask(self.s, i, f"book {seat}", f"u{i}") for i, seat in enumerate(SEATS)]
        self.assertEqual(answers[-1], "booked_last")
        self.assertEqual((self.s["show"], self.s["seats"]), (2, {}))


if __name__ == "__main__":
    unittest.main()
