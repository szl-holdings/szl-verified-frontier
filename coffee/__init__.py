"""COFFEE v0.1 — the material-science language of szl-verified-frontier.

COFFEE (Composition Of Fluids, Films, Elements and Environments) is a small
declarative language for specifying material systems: materials, layered
stacks, frequency bands, and certification targets. A COFFEE program parses to
a canonical JSON IR (hashable, deterministic), validates against physical
constraints, and drives the verified solver plane, which emits append-only
receipts following receipts/receipt-schema.v1.json.

PROPOSE-ONLY v0.1: the solver plane is the Python reference implementation.
The Rust kernel and Lean proofs are Phase 1 toolchain work (UNVERIFIED until
compiled and proof-checked); nothing in this package certifies physics.
"""

__version__ = "0.1.0"
