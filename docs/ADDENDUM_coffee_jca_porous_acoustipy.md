# Addendum: acoustipy JCA inverse-fit pattern for coffee_jca_porous

Lap: leader-scrape 2026-12-02. Kimi ruling: LEADER-ABSORB-LEAP-CREUSOT-ACOUSTIPY
(nonce KIMI-LEADERSCRAPE-20261202-8c4f21). Propose-only addendum; the parent
study docs/STUDY_coffee_corpus.md lives in PR #30 and is NOT edited here.

## Leader scraped

acoustipy (github.com/jakep72/acoustipy): transfer-matrix-method library for
porous and microperforate materials. Relevant capabilities:
- JCA parameter identification from impedance-tube measurements via inverse,
  indirect, and hybrid optimization schemes.
- Multilayer TMM assembly, narrow-band absorption, third-octave bands, and
  four-frequency-average (FFA) metrics.

Attribution: acoustipy's results and code are theirs; we absorb the method
shape only.

## Oracle contract for coffee_jca_porous (design; no execution now)

The staged corpus order is unchanged: coffee_tmm_oblique -> coffee_multiband
-> coffee_jca_porous. JCA promotion only after the first two oracle stages
are receipted. When reached, the JCA oracle must fix:
- Input fixtures: synthetic impedance-tube traces (public/synthetic only;
  no private data).
- Parameter bounds and optimizer seeds, fixed and committed.
- Convergence tolerances, recorded per fixture.
- Pinned-NumPy reference outputs (NumPy version pinned; hashes committed).
- Reference trace generation independent of the inverse-fit implementation.

## Estate application and routing

- Oracle generation is SALAD-ROUTE work (heavy numeric batch) once placement
  stabilizes and the owner tops up the portal; or POST-BENCH locally for
  small fixtures.
- Red lines: no JCA corpus promotion without pinned oracle fixtures and
  reproducibility hashes; no private statements or private datasets on any
  remote compute; fail-closed on any provenance check.
