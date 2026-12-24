#!/usr/bin/env python3
"""Compare two existing COFFEE receipts under an explicit bounded contract.

Stdlib-only; emits an unsigned observation, not a signed replay or promotion.
Neither receipt is trusted merely because its values agree. This comparator
never substitutes for independently executing and checking both receipts.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

SCHEMA = "szl.quartet.receipt-comparison.v1"


class Rejected(Exception):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def load(path):
    with Path(path).open("r", encoding="utf-8") as stream:
        value = json.load(stream)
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


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def compare(left, right, contract):
    if contract.get("schema") != "szl.quartet.replay-comparison-contract.v1":
        raise Rejected("BAD_CONTRACT_SCHEMA")
    if contract.get("status") != "CANDIDATE_NOT_PRODUCTION_AUTHORIZED":
        raise Rejected("UNAUTHORIZED_COMPARISON_CONTRACT")
    if left.get("contract_id") != contract.get("contractId"):
        raise Rejected("LEFT_CONTRACT_MISMATCH")
    if right.get("contract_id") != contract.get("contractId"):
        raise Rejected("RIGHT_CONTRACT_MISMATCH")
    for field in contract["requiredMetadataEquality"]:
        if field not in left or field not in right:
            raise Rejected("MISSING_METADATA:" + field)
        if left[field] != right[field]:
            raise Rejected("METADATA_MISMATCH:" + field)
    selectors = [contract["canonicalInputSelector"]] + contract["exactSelectors"] + contract["decisionSelectors"] + contract["witnessDigestSelectors"]
    for selector in selectors:
        if pointer(left, selector) != pointer(right, selector):
            raise Rejected("EXACT_MISMATCH:" + selector)
    for selector, tolerance in contract["numericSelectors"].items():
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
        if difference > limit:
            raise Rejected("TOLERANCE_EXCEEDED:" + selector)
    if contract.get("rankings") != []:
        raise Rejected("RANKING_COMPARISON_NOT_DEFINED")
    # created_at is deliberately volatile, not evidence of equal execution time.
    for field in ("created_at",):
        if not isinstance(left.get(field), str) or not isinstance(right.get(field), str):
            raise Rejected("MISSING_VOLATILE_FIELD:" + field)
    return {
        "schema": SCHEMA, "status": "HOLD", "signature": None,
        "claim": "UNSIGNED_RECEIPT_COMPARISON_NOT_REPLAY_OR_PROMOTION",
        "contractId": contract["contractId"], "contractSha256": hashlib.sha256(canonical(contract)).hexdigest(),
        "leftSha256": hashlib.sha256(canonical(left)).hexdigest(),
        "rightSha256": hashlib.sha256(canonical(right)).hexdigest(),
        "exactSelectorsEqual": selectors, "numericSelectors": contract["numericSelectors"],
        "decisionsEqual": True, "rankingsEqual": True, "witnessDigestsEqual": True,
        "volatileFieldsExcluded": contract["volatileSelectorsExcludedFromDigestComparison"],
        "holds": ["OWNER_SIGNER_UNAVAILABLE", "INDEPENDENT_EXECUTION_NOT_ESTABLISHED_BY_COMPARATOR",
                  "TOLERANCE_CANDIDATE_NOT_PRODUCTION_AUTHORIZED"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left")
    parser.add_argument("right")
    parser.add_argument("--contract", required=True)
    parser.add_argument("--out")
    args = parser.parse_args()
    try:
        result = compare(load(args.left), load(args.right), load(args.contract))
    except (OSError, ValueError, TypeError, KeyError, IndexError, ArithmeticError) as error:
        result = {"schema": SCHEMA, "status": "HOLD", "signature": None,
                  "result": "REJECTED", "reason": "MALFORMED_INPUT:" + type(error).__name__}
    except Rejected as error:
        result = {"schema": SCHEMA, "status": "HOLD", "signature": None,
                  "result": "REJECTED", "reason": str(error)}
    else:
        result["result"] = "WITHIN_DECLARED_TOLERANCES"
    data = json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False) + "\n"
    if args.out:
        Path(args.out).write_text(data, encoding="utf-8", newline="\n")
    print(data, end="")
    return 0 if result.get("result") == "WITHIN_DECLARED_TOLERANCES" else 1


if __name__ == "__main__":
    raise SystemExit(main())
