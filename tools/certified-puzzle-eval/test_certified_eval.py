"""Self-contained stdlib unittests for the estate certified-puzzle harness.

Fixture sources, all disclosed:
  * zebra spec/answer shapes mirror src/families/zebra.py ANSWER_FORMAT and the
    verbatim 4B output shape from results-estate-4b-2026-11-06.json (zebra-01427).
  * grid spec/answer shapes mirror src/families/grids.py GRID_ANSWER
    ('{"grid": ["<row digits>", ...]}').
  * Tolerant-extraction fixtures cover the caveat cases the 2026-11-06 extension
    README named: grids inside code fences, spaced/comma digit rows, zebra JSON
    wrapped in markdown, and unparseable text (must score zero, not crash).
"""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import certified_eval as ce  # noqa: E402


def zebra_fixture():
    puzzle = {
        "id": "zebra-test-001", "family": "zebra", "level": 2,
        "answer_format": '{"1": {"<category>": "<value>", ...}, ...}',
        "spec": {"family": "zebra", "n": 3, "cats": {
            "color": ["red", "green", "blue"],
            "drink": ["tea", "milk", "water"]}},
        "solution": {"red": 1, "green": 2, "blue": 3, "tea": 3, "milk": 1, "water": 2},
    }
    return puzzle


def zebra_answer_correct():
    # shape taken verbatim (categories/values adapted) from the 4B zebra-01427 output
    return ('{"3": {"color": "blue", "drink": "tea"}, "1": {"color": "red", "drink": "milk"}, '
            '"2": {"color": "green", "drink": "water"}}')


def grid_fixture(n=4, box=(2, 2)):
    sol = [[1, 2, 3, 4], [3, 4, 1, 2], [2, 1, 4, 3], [4, 3, 2, 1]]
    spec = {"family": "futoshiki", "n": n, "box": box, "solution": sol,
            "clues": [{"type": "given", "cell": [0, 0]}]}
    return {"id": "grid-test-001", "family": "futoshiki", "level": 1,
            "answer_format": ce.parse_grid_answer.__doc__ or "", "spec": spec,
            "solution": sol}


class TestZebra(unittest.TestCase):
    def test_strict_correct(self):
        p = zebra_fixture()
        s = ce.score_puzzle(p, zebra_answer_correct())
        self.assertEqual(s["strict"]["cell_acc"], 1.0)
        self.assertTrue(s["strict"]["exact"])
        self.assertTrue(s["tolerant"]["exact"])

    def test_strict_one_wrong(self):
        p = zebra_fixture()
        ans = json.loads(zebra_answer_correct())
        ans["2"]["drink"] = "tea"  # wrong: tea is house 3; water now missing entirely
        s = ce.score_puzzle(p, json.dumps(ans))
        # wrong: tea (2 vs 3) and water (missing) -> 4 of 6 correct
        self.assertAlmostEqual(s["strict"]["cell_acc"], 4 / 6)
        self.assertFalse(s["strict"]["exact"])

    def test_markdown_wrapped_json_tolerant(self):
        p = zebra_fixture()
        raw = "Here is the solution:\n```json\n" + zebra_answer_correct() + "\n```\nDone."
        s = ce.score_puzzle(p, raw)
        self.assertTrue(s["tolerant"]["exact"])
        self.assertTrue(s["strict"]["exact"])  # JSON still extractable by strict path

    def test_unparseable_scores_zero(self):
        p = zebra_fixture()
        s = ce.score_puzzle(p, "I cannot solve this puzzle. Not enough clues.")
        self.assertEqual(s["strict"]["cell_acc"], 0.0)
        self.assertEqual(s["tolerant"]["cell_acc"], 0.0)
        self.assertFalse(s["strict"]["exact"])

    def test_none_output(self):
        p = zebra_fixture()
        s = ce.score_puzzle(p, None)
        self.assertEqual(s["strict"]["cell_acc"], 0.0)


class TestGrids(unittest.TestCase):
    def test_strict_grid_json(self):
        p = grid_fixture()
        raw = json.dumps({"grid": ["1234", "3412", "2143", "4321"]})
        s = ce.score_puzzle(p, raw)
        self.assertEqual(s["strict"]["cell_acc"], 1.0)
        self.assertTrue(s["strict"]["exact"])

    def test_cell_acc_excludes_givens(self):
        p = grid_fixture()
        raw = json.dumps({"grid": ["1234", "3412", "2143", "4322"]})  # last cell wrong
        s = ce.score_puzzle(p, raw)
        # given (0,0) excluded from denominator: 15 scorable cells, 14 right
        self.assertAlmostEqual(s["strict"]["cell_acc"], 14 / 15)
        self.assertFalse(s["strict"]["exact"])

    def test_tolerant_code_fence_rows(self):
        p = grid_fixture()
        raw = "Solution:\n```\n1 2 3 4\n3 4 1 2\n2 1 4 3\n4 3 2 1\n```\nyep"
        s = ce.score_puzzle(p, raw)
        self.assertEqual(s["tolerant"]["cell_acc"], 1.0)
        self.assertTrue(s["tolerant"]["exact"])

    def test_tolerant_comma_rows(self):
        p = grid_fixture()
        raw = "1,2,3,4\n3,4,1,2\n2,1,4,3\n4,3,2,1"
        s = ce.score_puzzle(p, raw)
        self.assertTrue(s["tolerant"]["exact"])

    def test_tolerant_ignores_wrong_length_rows(self):
        p = grid_fixture()
        # decoy 3-digit rows around the real grid (in solution order);
        # the extractor must ignore the decoys
        raw = "123\n1 2 3 4\n3 4 1 2\n2 1 4 3\n4 3 2 1\n321"
        s = ce.score_puzzle(p, raw)
        self.assertTrue(s["tolerant"]["exact"])

    def test_placeholder_rows_are_not_credit(self):
        p = grid_fixture()
        raw = json.dumps({"grid": ["1234", "3412", "2143", "0000"]})
        s = ce.score_puzzle(p, raw)
        # entire last row wrong (sol row is 4321): 15 scorable, 11 right
        self.assertAlmostEqual(s["strict"]["cell_acc"], 11 / 15)

    def test_no_grid_scores_zero(self):
        p = grid_fixture()
        s = ce.score_puzzle(p, "Converged: True. The search tree was exhausted.")
        self.assertEqual(s["strict"]["cell_acc"], 0.0)
        self.assertEqual(s["tolerant"]["cell_acc"], 0.0)


class TestReceipt(unittest.TestCase):
    def test_receipt_roundtrip_and_aggregates(self):
        p = zebra_fixture()
        rows = [{"id": p["id"], "family": p["family"], "level": p["level"],
                 "answered": True, "output_verbatim": zebra_answer_correct(),
                 **ce.score_puzzle(p, zebra_answer_correct())}]
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "receipt.json")
            r = ce.write_receipt(out, {"mode": "score", "model": "fixture"}, rows)
            with open(out, encoding="utf-8") as fh:
                loaded = json.load(fh)
            self.assertEqual(loaded["schema"], "szl.certified-puzzle-eval/v2")
            self.assertEqual(loaded["status"], "DONE")
            self.assertEqual(loaded["n_puzzles"], 1)
            self.assertEqual(loaded["aggregate"]["strict_exact_by_family_level"]["zebra|L2"], 1.0)
            self.assertEqual(r["truth_label"], "MEASURED_PRODUCTION_REASONING")

    def test_verbatim_output_preserved(self):
        # the 2026-11-06 extension stored only 300-char excerpts; this harness
        # must keep the full text
        p = zebra_fixture()
        long_out = zebra_answer_correct() + " " + "x" * 5000
        rows = [{"id": p["id"], "family": p["family"], "level": p["level"],
                 "answered": True, "output_verbatim": long_out,
                 **ce.score_puzzle(p, long_out)}]
        self.assertEqual(len(rows[0]["output_verbatim"]), len(long_out))


class TestBenchSemantics(unittest.TestCase):
    def test_zebra_parse_matches_paper(self):
        spec = zebra_fixture()["spec"]
        ans = {"house 1": {"color": "red", "drink": "milk"},
               "2": {"color": "green", "drink": "water"},
               "3": {"color": "blue", "drink": "tea"}}
        got = ce.parse_zebra_answer(spec, ans)
        self.assertEqual(got, {"red": 1, "milk": 1, "green": 2, "water": 2, "blue": 3, "tea": 3})

    def test_grid_parse_matches_paper(self):
        got = ce.parse_grid_answer(4, {"grid": ["12", [1, 2, "x"], "bogus"]})
        # paper semantics: short rows zero-padded, non-numeric -> 0, list truncated to n
        self.assertEqual(got[0], [1, 2, 0, 0])
        self.assertEqual(got[1], [1, 2, 0, 0])
        self.assertEqual(got[2], [0, 0, 0, 0])


if __name__ == "__main__":
    unittest.main()
