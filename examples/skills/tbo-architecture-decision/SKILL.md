---
name: tbo-architecture-decision
description: Compare designs and define a test that can reject one.
version: 0.1.0
author: Hermes Agent
platforms: [linux]
metadata:
  hermes:
    tags: [architecture, decisions]
---

# Architecture decision record

Use when the operator needs a choice, not just a system description. Keep the decision in the project's existing decision log or hand it back as text. A proposed record is not approval to build, buy or deploy.

1. Name the decision, decision owner, status, scope and non-goals. Separate observed constraints (cite their source) from assumptions. Ask which constraint wins if cost, recovery time and complexity conflict.
2. Include the status quo and at least one credible alternative. Compare each against the same criteria, including failure mode, operational burden, reversibility and missing evidence. A disqualifying constraint outweighs a preference.
3. Recommend one option; state the decisive trade-off and the residual risk. Identify who can accept it. Specify a bounded test, measurable rejection threshold, and the decision to revisit if it fails. Record actual results separately from predictions.

## Verification — worked decision record

**Status:** proposed; owner: service maintainer. **Decision:** retain one local report copy or also retain a versioned copy on independent storage? **Requirement:** recover the previous report after loss of the working directory. **Assumption:** recovery within five minutes is sufficient; confirm with owner.

| Option | Folder loss | Cost and reversal |
|---|---|---|
| Keep only the working copy | Cannot recover from this failure | No extra storage |
| Versioned independent copy | Can recover if the copy and reader survive | Additional storage, retention and erase obligations |

**Recommendation:** use the independent copy if the recovery requirement stands. **Disproof test:** on disposable storage, save two different reports, remove only the fixture working copy, restore the previous version and compare its digest with the original. Reject if the digest differs or recovery takes more than five minutes. A passing test does not prove recovery from loss of both stores. **Result:** not run; no storage allocation approved.
