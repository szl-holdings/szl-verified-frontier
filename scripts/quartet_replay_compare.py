#!/usr/bin/env python3
"""Compare selected fields of two COFFEE receipts under a bounded contract.

Stdlib-only; emits an unsigned observation, not a signed replay or promotion.
Neither receipt is trusted merely because its values agree. This comparator
never substitutes for independently executing and checking both receipts.
"""
import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

SCHEMA = "szl.quartet.receipt-comparison.v1"


class Rejected(Exception):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Rejected("DUPLICATE_JSON_KEY:" + key)
        result[key] = value
    return result


def load(path):
    with Path(path).open("r", encoding="utf-8") as stream:
        value = json.load(stream, object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise Rejected("JSON_OBJECT_REQUIRED")
    return value


def pointer(document, selector):
    value = document
    if not isinstance(selector, str) or not selector.startswith("/"):
        raise Rejected("BAD_SELECTOR")
    for token in selector[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if not isinstance(value, dict) or token not in value:
            raise Rejected("MISSING_SELECTOR:" + selector)
        value = value[token]
    return value


def json_exact_equal(left, right):
    """Exact JSON equality: bools, numbers and other JSON types never coerce."""
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return (left.keys() == right.keys() and
                all(json_exact_equal(left[key], right[key]) for key in left))
    if isinstance(left, list):
        return (len(left) == len(right) and
                all(json_exact_equal(a, b) for a, b in zip(left, right)))
    return left == right


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def selector_list(contract, field):
    value = contract.get(field)
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise Rejected("BAD_SELECTOR_LIST:" + field)
    if len(set(value)) != len(value):
        raise Rejected("DUPLICATE_SELECTOR:" + field)
    return value


def compare(left, right, contract):
    if contract.get("schema") != "szl.quartet.replay-comparison-contract.v1":
        raise Rejected("BAD_CONTRACT_SCHEMA")
    if contract.get("status") != "CANDIDATE_NOT_PRODUCTION_AUTHORIZED":
        raise Rejected("UNAUTHORIZED_COMPARISON_CONTRACT")
    contract_id = contract.get("contractId")
    if not isinstance(contract_id, str) or not contract_id:
        raise Rejected("BAD_CONTRACT_ID")
    if left.get("contract_id") != contract_id:
        raise Rejected("LEFT_CONTRACT_MISMATCH")
    if right.get("contract_id") != contract_id:
        raise Rejected("RIGHT_CONTRACT_MISMATCH")

    expected = contract.get("expectedReceiptMetadata")
    if not isinstance(expected, dict) or not expected:
        raise Rejected("EXPECTED_RECEIPT_METADATA_REQUIRED")
    for field, value in expected.items():
        if field not in left or field not in right:
            raise Rejected("MISSING_METADATA:" + field)
        if not json_exact_equal(left[field], value) or not json_exact_equal(right[field], value):
            raise Rejected("UNEXPECTED_METADATA:" + field)

    fields = selector_list(contract, "requiredMetadataEquality")
    for field in fields:
        if field not in left or field not in right:
            raise Rejected("MISSING_METADATA:" + field)
        if not json_exact_equal(left[field], right[field]):
            raise Rejected("METADATA_MISMATCH:" + field)
    for receipt in (left, right):
        if not isinstance(receipt.get("toolchain"), dict):
            raise Rejected("TOOLCHAIN_OBJECT_REQUIRED")
        if not isinstance(receipt.get("created_at"), str):
            raise Rejected("MISSING_VOLATILE_FIELD:created_at")

    canonical_input = contract.get("canonicalInputSelector")
    if not isinstance(canonical_input, str):
        raise Rejected("BAD_SELECTOR:canonicalInputSelector")
    exact = selector_list(contract, "exactSelectors")
    decisions = selector_list(contract, "decisionSelectors")
    witnesses = selector_list(contract, "witnessDigestSelectors")
    if not decisions or not witnesses:
        raise Rejected("DECISION_AND_WITNESS_SELECTORS_REQUIRED")
    numeric = contract.get("numericSelectors")
    if not isinstance(numeric, dict) or not numeric:
        raise Rejected("NONEMPTY_NUMERIC_SELECTORS_REQUIRED")
    groups = [canonical_input] + exact + decisions + witnesses
    allowed_overlap = {canonical_input} if canonical_input in witnesses else set()
    seen = set()
    selectors = []
    for selector in groups:
        if selector in seen and selector not in allowed_overlap:
            raise Rejected("DUPLICATE_OR_OVERLAPPING_SELECTOR:" + selector)
        seen.add(selector)
        if selector not in selectors:
            selectors.append(selector)
    if seen.intersection(numeric):
        raise Rejected("EXACT_NUMERIC_SELECTOR_OVERLAP")

    for selector in selectors:
        if not json_exact_equal(pointer(left, selector), pointer(right, selector)):
            raise Rejected("EXACT_MISMATCH:" + selector)
    for selector, tolerance in numeric.items():
        if not isinstance(tolerance, dict) or set(tolerance) != {"absolute", "relative"}:
            raise Rejected("BAD_TOLERANCE:" + selector)
        absolute, relative = tolerance["absolute"], tolerance["relative"]
        if not finite_number(absolute) or not finite_number(relative) or absolute < 0 or relative < 0:
            raise Rejected("BAD_TOLERANCE:" + selector)
        a, b = pointer(left, selector), pointer(right, selector)
        if not finite_number(a) or not finite_number(b):
            raise Rejected("NONFINITE_NUMERIC_OUTPUT:" + selector)
        difference = abs(a - b)
        limit = absolute + relative * max(abs(a), abs(b))
        if not math.isfinite(difference) or not math.isfinite(limit):
            raise Rejected("NONFINITE_TOLERANCE_ARITHMETIC:" + selector)
        if difference > limit:
            raise Rejected("TOLERANCE_EXCEEDED:" + selector)
    # There is no ranking semantics in this bounded COFFEE receipt. Never report
    # vacuous equality: even an empty declaration remains explicitly undefined.
    if contract.get("rankings") != []:
        raise Rejected("RANKING_COMPARISON_NOT_DEFINED")
    rankings_equal = None
    volatile = selector_list(contract, "volatileSelectorsNotCompared")
    if volatile != ["/created_at"]:
        raise Rejected("ONLY_CREATED_AT_MAY_BE_VOLATILE")
    return {
        "schema": SCHEMA, "status": "HOLD", "signature": None,
        "claim": "UNSIGNED_SELECTED_FIELD_COMPARISON_NOT_REPLAY_OR_PROMOTION",
        "comparisonScope": "Declared selectors and metadata only; unselected fields are not compared.",
        "contractId": contract_id, "contractSha256": hashlib.sha256(canonical(contract)).hexdigest(),
        "leftFullDocumentSha256": hashlib.sha256(canonical(left)).hexdigest(),
        "rightFullDocumentSha256": hashlib.sha256(canonical(right)).hexdigest(),
        "fullDocumentHashesIncludeVolatileFields": True,
        "exactSelectorsEqual": selectors, "numericSelectors": numeric,
        "decisionsEqual": True, "rankingsEqual": rankings_equal, "witnessDigestsEqual": True,
        "leftToolchain": left["toolchain"], "rightToolchain": right["toolchain"],
        "toolchainExactEqual": json_exact_equal(left["toolchain"], right["toolchain"]),
        "volatileSelectorsNotCompared": volatile,
        "holds": ["OWNER_SIGNER_UNAVAILABLE", "INDEPENDENT_EXECUTION_NOT_ESTABLISHED_BY_COMPARATOR",
                  "TOLERANCE_CANDIDATE_NOT_PRODUCTION_AUTHORIZED"],
    }


def rejection(reason):
    return {"schema": SCHEMA, "status": "HOLD", "signature": None,
            "result": "REJECTED", "reason": reason}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left")
    parser.add_argument("right")
    parser.add_argument("--contract", required=True)
    parser.add_argument("--out")
    args = parser.parse_args()
    try:
        result = compare(load(args.left), load(args.right), load(args.contract))
        result["result"] = "WITHIN_DECLARED_TOLERANCES"
        data = json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
    except Rejected as error:
        result = rejection(str(error))
    except (OSError, ValueError, TypeError, KeyError, IndexError, ArithmeticError, AttributeError) as error:
        result = rejection("MALFORMED_INPUT_OR_OUTPUT:" + type(error).__name__)
    data = json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
    if args.out:
        Path(args.out).write_text(data, encoding="utf-8", newline="\n")
    print(data, end="")
    return 0 if result["result"] == "WITHIN_DECLARED_TOLERANCES" else 1


if __name__ == "__main__":
    raise SystemExit(main())
