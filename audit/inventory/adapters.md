# Phase 4 adapter seams - RECON_ONLY

Captured 2026-12-01 by read-only org-API root listing. No adapter code exists or is planned here without lane-owner approval. pass09 will formalize this recon into a receipt.

## szl-acoustic-research
Root: .github/, CITATION.cff, LICENSE, NOTICE, PROVENANCE.md, README.md, SECURITY.md, docs/. A research/documentation repo; no package or solver code observed at root. Adapter seam: citation/provenance-facing; certificates would arrive as artifacts, not code.

## szl-muhu-frontier
Root: app.py, muhu/, tests/, dataset/, research/, release/, docs/, cloudflare/, Dockerfile, pyproject.toml, MANIFEST.in, CITATION.cff, LICENSE. A Python package with a Docker/Cloudflare deployment surface. Adapter seam: versioned API/fixture contract; consumer-contract tests must live in the owning repo per the Phase 4 gate.

Both seams are RECON_ONLY until the lane owners approve. The Phase 4 gate applies: consumer-contract tests in owning repos, no unreviewed cross-repo rewrites, end-to-end receipts.
