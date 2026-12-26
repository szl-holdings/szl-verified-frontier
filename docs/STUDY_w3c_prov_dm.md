# W3C PROV-DM study (issue #71)

Status: READ on 2026-12-26. The 2026-12-22 leader-register entry recorded this source as NOT_READ because w3.org refused automated access. That earlier record is preserved below and in the register; this study adds the later successful read.

## Sources read

| document | version | URL | HTTP | SHA-256 of retrieved bytes |
| --- | --- | --- | --- | --- |
| PROV-DM: The PROV Data Model | W3C Recommendation 30 April 2013 | https://www.w3.org/TR/2013/REC-prov-dm-20130430/ | 200 | 5c925c21bc96c285b25017c3b90d82cf74251d07713b71fcb81ca60f873c9e88 |
| PROV-CONSTRAINTS | W3C Recommendation 30 April 2013 | https://www.w3.org/TR/2013/REC-prov-constraints-20130430/ | 200 | 0e65d02339347af6f6e5744cb69a99cf56430e8fd9dd904ac476541634361287 |
| PROV-Overview | W3C Working Group Note 30 April 2013 | https://www.w3.org/TR/prov-overview/ | 200 | fc45beed479aef763da4dd6e11d1f92e0e7b91e9c19c30a0ed9ba279de36b556 |

Machine-readable record: `research/prov/w3c-prov-dm-study.json`.

## What was read

PROV-DM section 5.1.3 defines generation as the completion of production of a new entity by an activity. The entity did not exist before generation and becomes available for usage after generation.

PROV-DM section 5.1.4 defines usage as the beginning of utilizing an entity by an activity. Before usage, the activity had not begun to utilize this entity and could not have been affected by it.

PROV-DM section 5.2.1 defines derivation as a transformation of an entity into another, an update resulting in a new entity, or construction of a new entity based on a pre-existing entity. An underpinning activity performs the action. A derivation can be described at several levels of precision; the most precise description names the activity, the generation, and the usage.

PROV-DM section 5.3.4 defines delegation as the assignment of authority and responsibility to an agent to carry out a specific activity as a delegate on behalf of another agent. That is a responsibility relation. It is not, by itself, an SZL authorization decision.

PROV-DM section 5.3.5 defines influence as the capacity of an entity, activity, or agent to have an effect on another by means of usage, generation, derivation, attribution, association, or delegation.

PROV-CONSTRAINTS Constraint 37 (generation-precedes-usage): if an entity is generated and later used, the generation precedes the usage. Constraint 41 (derivation-usage-generation-ordering): in a derivation that names the usage and the generation, the usage precedes the generation of the derived entity.

## Architectural decision

Adopt a read-only mapping, implemented in `research/prov/prov_mapping.py`:

- Declared input, actual read, and derivation are separate.
- In a fixture with declared inputs A and B where only A is observed as read, B is listed as declared-but-not-read and is never listed as used or derived.
- Derivation is reported only when distinct influence evidence names an input that was actually read.
- A downstream use timestamp earlier than generation is a named hold (`USE_PRECEDES_GENERATION`).
- Producer and independent verifier accounts must differ.
- A delegation label does not grant permission. If authorization is not ALLOW, the mapping records `DELEGATION_LABEL_IS_NOT_PERMISSION`.

Not adopted: PROV compliance claims, historical receipt schema changes, and treating bundles or collections as required for quartet receipts.

This study does not claim PROV conformance.
