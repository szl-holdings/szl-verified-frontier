---
pass: pass01_provenance_and_doc_truth
status: DEFINED (receipt pending unless noted)
---

Measures: HEAD commit, clean-tree state, tool versions (python/cargo/rustc required; elan/lean/lake probed and recorded even when absent), LICENSE presence, README/PHASES doc-truth greps, and presence of the Phase-1 receipt inventory.
Command: python audit/tools/run_pass.py --pass 01 --repo szl-verified-frontier
Fail-closed: no receipt is written unless the tree is clean and every required check exits 0; probe results are recorded, never gated.
