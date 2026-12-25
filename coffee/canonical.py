"""Canonical IR for COFFEE v0.1.

The AST lowers to a canonical JSON dict (sorted keys, no comments, floats
normalized) whose stable serialization is hashed into the receipt chain.
Same source -> same canonical sha256, always.
"""

import hashlib
import json

from .ast_nodes import ProgramFile


def canonical_form(tree):
    """Lower a parsed ProgramFile to the canonical dict."""
    if not isinstance(tree, ProgramFile):
        raise TypeError("canonical_form expects a parsed ProgramFile")

    def mat_json(m):
        return {
            "density": float(m.density[0]),
            "sound_speed": float(m.sound_speed[0]),
            "loss_factor": float(m.loss_factor[0] if isinstance(m.loss_factor, tuple) else m.loss_factor),
        }

    def stack_json(s):
        return {
            "backing": s.backing,
            "layers": [
                {"material": l.material_name, "thickness_m": float(l.thickness[0])}
                for l in s.layers
            ],
        }

    def band_json(b):
        return {
            "f_min_hz": float(b.f_min[0]),
            "f_max_hz": float(b.f_max[0]),
            "points": int(b.points[0]),
        }

    def target_json(t):
        return {"absorption_min": float(t.absorption_min[0])}

    def program_json(p):
        return {
            "band": p.band_name,
            "medium": p.medium_name,
            "stack": p.stack_name,
            "target": p.target_name,
        }

    return {
        "schema": "coffee/v0.1",
        "materials": {k: mat_json(v) for k, v in tree.materials.items()},
        "stacks": {k: stack_json(v) for k, v in tree.stacks.items()},
        "bands": {k: band_json(v) for k, v in tree.bands.items()},
        "targets": {k: target_json(v) for k, v in tree.targets.items()},
        "programs": {k: program_json(v) for k, v in tree.programs.items()},
    }


def canonical_bytes(tree):
    # Python otherwise emits JavaScript NaN/Infinity tokens, outside JSON/JCS.
    # RFC 8785 section 3.2.2.3 requires non-finite numbers to raise.
    return json.dumps(
        canonical_form(tree), sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def canonical_sha256(tree):
    return hashlib.sha256(canonical_bytes(tree)).hexdigest()
