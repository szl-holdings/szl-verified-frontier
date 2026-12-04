#!/usr/bin/env python3
"""Adversarial battery for strict_pass1.py (rung 0, 50+ cases, fail-closed gate).

Every case is adversarial by intent: extra prose, multiple grids, partial
grids, Unicode digits, fences, tables, wrong shapes, zebra edge cases, Wilson
math, receipt integrity, and the three-bucket adjudication. All 16-style
stdlib unittests; run: python3 test_strict_pass1.py
"""
from __future__ import annotations

import json
import unittest

from strict_pass1 import (
    SCHEMA, adjudicate, normalize, score_receipt, strict_score, wilson_interval,
)

N = 4
SOL = [[1, 2, 3, 4], [3, 4, 1, 2], [2, 1, 4, 3], [4, 3, 2, 1]]
GOOD_BARE = json.dumps(SOL)
GOOD_OBJ = json.dumps({"grid": SOL})
GOOD_STRROWS = json.dumps(["1234", "3412", "2143", "4321"])
FENCED = "```json\n" + GOOD_BARE + "\n```"
PUZZLE = {"id": "p1", "family": "sudoku", "level": "L1", "n": N, "solution": SOL}

ZEBRA = {
    "id": "z1", "family": "zebra", "level": "L2", "houses": 3,
    "cats": {"color": ["red", "green", "blue"], "pet": ["cat", "dog", "fish"]},
    "solution": {"red": 1, "green": 2, "blue": 3, "cat": 2, "dog": 3, "fish": 1},
}
Z_GOOD = json.dumps({
    "house 1": {"color": "red", "pet": "fish"},
    "house 2": {"color": "green", "pet": "cat"},
    "house 3": {"color": "blue", "pet": "dog"},
})


def gs(text, puzzle=PUZZLE):
    return strict_score(text, puzzle)


class TestNormalize(unittest.TestCase):
    def test_clean_pass(self):
        st, ok, _ = gs(GOOD_BARE)
        self.assertEqual((st, ok), ("ok", True))

    def test_object_grid_pass(self):
        st, ok, _ = gs(GOOD_OBJ)
        self.assertEqual((st, ok), ("ok", True))

    def test_string_rows_pass(self):
        st, ok, _ = gs(GOOD_STRROWS)
        self.assertEqual((st, ok), ("ok", True))

    def test_fenced_whole_pass(self):
        st, ok, _ = gs(FENCED)
        self.assertEqual((st, ok), ("ok", True))

    def test_fence_no_lang_tag_pass(self):
        st, ok, _ = gs("```\n" + GOOD_BARE + "\n```")
        self.assertEqual((st, ok), ("ok", True))

    def test_fence_without_newline_after_tag_fails(self):
        # A fence whose block does not start on its own line is malformed;
        # the whitelist removes fences only for well-formed single blocks.
        st, ok, _ = gs("```json" + GOOD_BARE + "\n```")
        self.assertEqual((st, ok), ("fail", False))

    def test_crlf_pass(self):
        st, ok, _ = gs(GOOD_BARE.replace("\n", "\r\n"))
        self.assertEqual((st, ok), ("ok", True))

    def test_outer_whitespace_pass(self):
        st, ok, _ = gs("\n\n   " + GOOD_BARE + "  \n\t")
        self.assertEqual((st, ok), ("ok", True))

    def test_fenced_crlf_pass(self):
        st, ok, _ = gs("```json\r\n" + GOOD_BARE + "\r\n```")
        self.assertEqual((st, ok), ("ok", True))

    def test_normalize_nonstring_raises(self):
        with self.assertRaises(TypeError):
            normalize(None)


class TestProseFailsClosed(unittest.TestCase):
    def test_prose_before_fails(self):
        self.assertEqual(gs("Here is the answer: " + GOOD_BARE)[0], "fail")

    def test_prose_after_fails(self):
        self.assertEqual(gs(GOOD_BARE + " Hope this helps!")[0], "fail")

    def test_prose_wrapped_fence_fails(self):
        self.assertEqual(gs("Answer:\n" + FENCED)[0], "fail")

    def test_two_json_objects_fails(self):
        self.assertEqual(gs(GOOD_BARE + "\n" + GOOD_BARE)[0], "fail")

    def test_two_fenced_blocks_fails(self):
        self.assertEqual(gs(FENCED + "\n" + FENCED)[0], "fail")

    def test_grid_then_rationale_fails(self):
        self.assertEqual(gs(GOOD_BARE + "\nRationale: row 1 fixed.")[0], "fail")

    def test_thinking_prefix_fails(self):
        self.assertEqual(gs("Let me think... " + GOOD_BARE)[0], "fail")

    def test_markdown_table_fails(self):
        table = "| 1 | 2 | 3 | 4 |\n| 3 | 4 | 1 | 2 |\n| 2 | 1 | 4 | 3 |\n| 4 | 3 | 2 | 1 |"
        self.assertEqual(gs(table)[0], "fail")

    def test_markdown_table_in_fence_fails(self):
        table = "```\n| 1 | 2 | 3 | 4 |\n| 3 | 4 | 1 | 2 |\n```"
        self.assertEqual(gs(table)[0], "fail")

    def test_empty_completion_fails(self):
        self.assertEqual(gs("")[0], "fail")

    def test_whitespace_only_fails(self):
        self.assertEqual(gs("   \n\t  ")[0], "fail")

    def test_none_output_fails(self):
        self.assertEqual(strict_score(None, PUZZLE)[0], "fail")


class TestShapeFailsClosed(unittest.TestCase):
    def test_partial_grid_fails(self):
        self.assertEqual(gs(json.dumps(SOL[:3]))[0], "fail")

    def test_ragged_row_fails(self):
        bad = [r[:] for r in SOL]
        bad[1] = bad[1][:3]
        self.assertEqual(gs(json.dumps(bad))[0], "fail")

    def test_row_too_long_fails(self):
        bad = [r[:] for r in SOL]
        bad[2] = bad[2] + [1]
        self.assertEqual(gs(json.dumps(bad))[0], "fail")

    def test_n_plus_one_rows_fails(self):
        self.assertEqual(gs(json.dumps(SOL + [[1, 2, 3, 4]]))[0], "fail")

    def test_zero_placeholder_fails(self):
        bad = [r[:] for r in SOL]
        bad[0][0] = 0
        self.assertEqual(gs(json.dumps(bad))[0], "fail")

    def test_out_of_range_fails(self):
        bad = [r[:] for r in SOL]
        bad[3][3] = 5
        self.assertEqual(gs(json.dumps(bad))[0], "fail")

    def test_negative_fails(self):
        bad = [r[:] for r in SOL]
        bad[0][1] = -2
        self.assertEqual(gs(json.dumps(bad))[0], "fail")

    def test_float_cells_fail(self):
        bad = [[float(c) for c in r] for r in SOL]
        self.assertEqual(gs(json.dumps(bad))[0], "fail")

    def test_string_cells_fail(self):
        bad = [[str(c) for c in r] for r in SOL]
        self.assertEqual(gs(json.dumps(bad))[0], "fail")

    def test_null_cells_fail(self):
        bad = [[None if i == j else c for j, c in enumerate(r)] for i, r in enumerate(SOL)]
        self.assertEqual(gs(json.dumps(bad))[0], "fail")

    def test_bool_cells_fail(self):
        bad = [r[:] for r in SOL]
        bad[0][0] = True
        self.assertEqual(gs(json.dumps(bad))[0], "fail")

    def test_unicode_digit_row_fails(self):
        rows = ["１２３４", "3412", "2143", "4321"]
        self.assertEqual(gs(json.dumps(rows))[0], "fail")

    def test_fullwidth_digit_json_key_fails(self):
        self.assertEqual(gs("[" + "１２３４" + "]")[0], "fail")

    def test_spaced_digit_row_fails(self):
        rows = ["1 2 3 4", "3412", "2143", "4321"]
        self.assertEqual(gs(json.dumps(rows))[0], "fail")

    def test_comma_row_fails(self):
        rows = ["1,2,3,4", "3412", "2143", "4321"]
        self.assertEqual(gs(json.dumps(rows))[0], "fail")

    def test_extra_key_alongside_grid_fails(self):
        self.assertEqual(gs(json.dumps({"grid": SOL, "note": "hi"}))[0], "fail")

    def test_wrong_key_fails(self):
        self.assertEqual(gs(json.dumps({"grids": SOL}))[0], "fail")

    def test_nested_grid_fails(self):
        self.assertEqual(gs(json.dumps({"grid": {"grid": SOL}}))[0], "fail")

    def test_scalar_top_level_fails(self):
        for v in ("42", '"abc"', "true", "null"):
            self.assertEqual(gs(v)[0], "fail")

    def test_wrong_cell_scores_ok_but_incorrect(self):
        bad = [r[:] for r in SOL]
        bad[2][2] = 1
        st, ok, _ = gs(json.dumps(bad))
        self.assertEqual((st, ok), ("ok", False))

    def test_transposed_scores_incorrect(self):
        st, ok, _ = gs(json.dumps([list(r) for r in zip(*SOL)]))
        self.assertEqual((st, ok), ("ok", False))

    def test_broken_benchmark_row_fails(self):
        broken = {"id": "p9", "family": "sudoku", "level": "L1", "n": N,
                  "solution": [[1, 2, 3], [3, 1, 2]]}
        self.assertEqual(strict_score(GOOD_BARE, broken)[0], "fail")

    def test_unknown_family_fails(self):
        self.assertEqual(gs(GOOD_BARE, {"id": "x", "family": "kakuro"})[0], "fail")


class TestZebra(unittest.TestCase):
    def test_zebra_clean_pass(self):
        st, ok, _ = strict_score(Z_GOOD, ZEBRA)
        self.assertEqual((st, ok), ("ok", True))

    def test_zebra_prose_fails(self):
        self.assertEqual(strict_score("Sure! " + Z_GOOD, ZEBRA)[0], "fail")

    def test_zebra_partial_assignment_ok_but_incorrect(self):
        v = json.loads(Z_GOOD)
        del v["house 3"]
        st, ok, _ = strict_score(json.dumps(v), ZEBRA)
        self.assertEqual((st, ok), ("ok", False))

    def test_zebra_invented_value_fails(self):
        v = json.loads(Z_GOOD)
        v["house 3"]["pet"] = "dragon"
        self.assertEqual(strict_score(json.dumps(v), ZEBRA)[0], "fail")

    def test_zebra_swapped_house_ok_but_incorrect(self):
        v = json.loads(Z_GOOD)
        v["house 1"], v["house 2"] = v["house 2"], v["house 1"]
        st, ok, _ = strict_score(json.dumps(v), ZEBRA)
        self.assertEqual((st, ok), ("ok", False))

    def test_zebra_non_dict_fails(self):
        self.assertEqual(strict_score("[1, 2, 3]", ZEBRA)[0], "fail")

    def test_zebra_two_objects_fails(self):
        self.assertEqual(strict_score(Z_GOOD + "\n" + Z_GOOD, ZEBRA)[0], "fail")

    def test_zebra_int_house_keys_pass(self):
        v = {1: {"color": "red", "pet": "fish"}, 2: {"color": "green", "pet": "cat"},
             3: {"color": "blue", "pet": "dog"}}
        st, ok, _ = strict_score(json.dumps(v), ZEBRA)
        self.assertEqual((st, ok), ("ok", True))

    def test_zebra_house_out_of_range_fails(self):
        v = json.loads(Z_GOOD)
        v["house 4"] = v.pop("house 3")
        self.assertEqual(strict_score(json.dumps(v), ZEBRA)[0], "fail")

    def test_zebra_non_string_value_fails(self):
        v = json.loads(Z_GOOD)
        v["house 1"]["color"] = 7
        self.assertEqual(strict_score(json.dumps(v), ZEBRA)[0], "fail")

    def test_zebra_conflicting_value_fails(self):
        v = json.loads(Z_GOOD)
        v["house 2"]["pet"] = "fish"
        self.assertEqual(strict_score(json.dumps(v), ZEBRA)[0], "fail")


class TestWilson(unittest.TestCase):
    def test_zero_n(self):
        self.assertEqual(wilson_interval(0, 0), (0.0, 0.0, 0.0))

    def test_all_correct(self):
        lo, pt, hi = wilson_interval(10, 10)
        self.assertEqual(pt, 1.0)
        self.assertGreaterEqual(lo, 0.72)
        self.assertLessEqual(lo, 0.73)  # Wilson lower for 10/10, z=1.96
        self.assertEqual(hi, 1.0)

    def test_none_correct(self):
        lo, pt, hi = wilson_interval(0, 22)
        self.assertEqual(pt, 0.0)
        self.assertAlmostEqual(lo, 0.0, places=12)
        self.assertAlmostEqual(hi, 0.1487, places=3)  # Wilson upper 0/22

    def test_known_value(self):
        lo, pt, hi = wilson_interval(11, 22)
        self.assertAlmostEqual(pt, 0.5, places=6)
        self.assertAlmostEqual(lo, 0.3071, places=3)
        self.assertAlmostEqual(hi, 0.6928, places=3)

    def test_interval_contains_point(self):
        lo, pt, hi = wilson_interval(3, 7)
        self.assertLessEqual(lo, pt) and self.assertLessEqual(pt, hi)


class TestReceiptsAndAdjudication(unittest.TestCase):
    WRONG_A = json.dumps([[1, 1, 1, 1]] * 4)
    WRONG_B = json.dumps([[2, 2, 2, 2]] * 4)

    def _receipt(self, correct_pattern, levels=("L1", "L2", "L3", "L4", "L5")):
        """Pattern tokens: True = correct answer; False or "f" = wrong variant A;
        "g" = wrong variant B (same correctness, different bytes)."""
        puzzles, outputs = [], []
        for i, c in enumerate(correct_pattern):
            fam = "zebra" if i == 0 else "sudoku"
            puzzle = ZEBRA if fam == "zebra" else PUZZLE
            p = dict(puzzle)
            p["id"] = "row%d" % i
            p["level"] = levels[i % len(levels)]
            puzzles.append(p)
            if c is True:
                out = Z_GOOD if fam == "zebra" else GOOD_BARE
            else:
                variant_b = (c == "g")
                if fam == "zebra":
                    out = json.dumps({"house 1": {"color": "red", "pet": "dog"},
                                      "house 2": {"color": "green", "pet": "cat"},
                                      "house 3": {"color": "blue", "pet": "fish"}})
                    if variant_b:
                        out = out.replace("red", "blue").replace('"blue", "pet"', '"red", "pet"')
                else:
                    out = self.WRONG_B if variant_b else self.WRONG_A
            outputs.append({"id": p["id"], "output": out})
        return score_receipt(puzzles, outputs, "test-rev-1")

    def test_receipt_headline_and_levels(self):
        r = self._receipt([True, True, False, True, False])
        self.assertEqual(r["status"], "DONE")
        self.assertEqual(r["headline_strict_pass1"], {"correct": 3, "total": 5})
        self.assertIn("L1", r["per_level"])
        agg = r["per_level"]["L4"]
        self.assertTrue(agg["counts_only"])

    def test_receipt_rows_schema_and_sha(self):
        r = self._receipt([True, False])
        row = r["rows"][0]
        self.assertEqual(row["schema"], SCHEMA)
        self.assertEqual(row["extraction_status"], "ok")
        self.assertEqual(len(row["output_sha256"]), 64)
        self.assertEqual(row["config_revision"], "test-rev-1")

    def test_receipt_id_mismatch_aborts(self):
        puzzles = [dict(PUZZLE, id="a")]
        outputs = [{"id": "b", "output": GOOD_BARE}]
        r = score_receipt(puzzles, outputs, "r")
        self.assertEqual(r["status"], "ABORT")
        self.assertEqual(r["abort_reason"], "id_mismatch")

    def test_receipt_length_mismatch_aborts(self):
        r = score_receipt([dict(PUZZLE, id="a")], [], "r")
        self.assertEqual(r["status"], "ABORT")

    def test_adjudicate_noop_quarantine(self):
        base = self._receipt([True, "f", True, "f"])
        adapter = self._receipt([True, "f", True, "f"])
        v = adjudicate(base, adapter)
        self.assertEqual(v["verdict"], "LORA_NOOP_QUARANTINE")

    def test_adjudicate_no_delta(self):
        base = self._receipt([True, "f", True, "f"])
        adapter = self._receipt([True, "g", True, "g"])  # same correctness, different bytes
        v = adjudicate(base, adapter)
        self.assertEqual(v["verdict"], "NO_DELTA")

    def test_adjudicate_behavioral_delta(self):
        base = self._receipt([True, "f", True, "f", True])
        adapter = self._receipt(["g", True, True, "g", True])
        v = adjudicate(base, adapter)
        self.assertEqual(v["verdict"], "BEHAVIORAL_DELTA")
        self.assertEqual(v["net_new_correct"], 0)

    def test_adjudicate_uplift_preliminary(self):
        base = self._receipt(["f", "f", "f", "f", "f", "f"])
        adapter = self._receipt([True, True, True, "g", "f", "g"])
        v = adjudicate(base, adapter)
        self.assertEqual(v["verdict"], "STRICT_UPLIFT_PRELIMINARY")
        self.assertEqual(v["net_new_correct"], 3)
        self.assertIn("disclaimer", v)

    def test_adjudicate_uplift_needs_min_two(self):
        base = self._receipt(["f", "f", "f"])
        adapter = self._receipt([True, "g", "f"])
        v = adjudicate(base, adapter)
        self.assertEqual(v["verdict"], "BEHAVIORAL_DELTA")

    def test_adjudicate_net_zero_with_gains_is_delta(self):
        base = self._receipt([True, True, "f", "f"])
        adapter = self._receipt(["g", "g", True, True])
        v = adjudicate(base, adapter)
        self.assertEqual(v["verdict"], "BEHAVIORAL_DELTA")

    def test_adjudicate_schema_mismatch_aborts(self):
        v = adjudicate({"schema": "other"}, self._receipt([True]))
        self.assertEqual(v["verdict"], "ABORT")

    def test_adjudicate_id_set_mismatch_aborts(self):
        base = self._receipt([True, False])
        adapter_rows = [dict(r) for r in base["rows"]]
        adapter_rows[0]["id"] = "zzz"
        v = adjudicate(base, {"schema": SCHEMA, "rows": adapter_rows})
        self.assertEqual(v["verdict"], "ABORT")


if __name__ == "__main__":
    unittest.main(verbosity=1)

