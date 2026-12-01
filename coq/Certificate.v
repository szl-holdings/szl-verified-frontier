(* Phase 0 stub (UNVERIFIED: not yet compiled; no proof claim is made for *)
(* this commit). Companion plane: certificate and receipt-chain checking.   *)

Require Import ZArith.

(* Certificate shape for a kernel run (mirrors receipts/receipt-schema.v1.json).
   Phase 1 fills the checker and proves state-transition invariants. *)
Record Certificate :=
  mkCertificate
    { contract_id : string;
      result : Z;
      tolerance : Z;
      prior_receipt : option Certificate }.

(* Placeholder checker signature: a certificate is admissible only when its
   recorded result satisfies the recorded tolerance and its chain is valid.
   Phase 1 replaces this with a real boolean checker + proofs. *)
Parameter check_admissible : Certificate -> bool.

(* NOTE: this file is deliberately minimal. Per the architecture doc, Coq owns
   only what benefits from an independent foundation; do not duplicate Lean. *)