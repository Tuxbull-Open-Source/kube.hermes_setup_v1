---
name: tbo-security-standards-verification
description: "Use when verifying security requirements and evidence."
version: 0.1.0
platforms: [linux, macos, windows]
---
# Verify security requirements and evidence

Use when evaluating claims about security standards, hardening benchmarks or
control catalogs, including compliance mappings attached to scanner or SIEM
findings. Useful for architecture decisions and operational assessments alike.
For ordinary log investigation or technical vulnerability validation, use the
appropriate diagnostic procedure first; this skill supplies normative assessment,
not a replacement for technical evidence collection.

This is a review procedure. It grants no access to protected documents or systems,
installs no tools, starts no scans and authorizes no remediation. It does not
provide certification or a legal determination. Keep depth proportional to the
question and explicitly bound the assessment.

## Procedure

### 1. Establish the assessment scope and authority

Identify the system/component, environment, period and claims to assess. Establish
why the reference applies: an identified contractual or organizational obligation,
a voluntarily adopted baseline, or an advisory best practice. Do not silently
promote a recommendation to a binding requirement. If legal or contractual scope
is unclear, record it as unresolved and identify who must decide.

Record the standard, edition/version, profile/level, requirement IDs and permitted
evidence sources. Enumerate grouped IDs individually so one verified statement
does not stand in for several unchecked requirements. Ask only for missing details
that materially affect the conclusion; never broaden inspection authority merely
to complete the table.

### 2. Verify the authoritative reference

Use `web_search` for discovery, then `web_extract` or authorized `read_file` access
for the actual versioned publication. Prefer immutable release text and official
errata. Record exact sections and concise quotations with their sources. Do not
mix a moving web page or newer edition with the agreed reference version.

Read definitions, exceptions, cross-references and conditions within the text,
not just the title, level column or scanner summary. Distinguish mandatory wording
from guidance and examples. Label third-party mirrors and unavailable originals;
failed retrievals are not evidence. If access requires authorization or a licensed
document, request an authorized source or mark the statement unverified. Never
invent requirement text or bypass access restrictions.

### 3. Determine applicability and allowed implementations

Explain how each requirement applies to the scoped asset or process. Separate:

- What the reference actually requires.
- Which technical or organizational mechanisms could satisfy it.
- Additional recommendations, local policies or risk decisions.

A communication/isolation requirement does not automatically prescribe a specific
cluster topology or product. Conversely, an architectural intention is not proof
of an operating control. Mark not applicable only with a documented rationale;
unknown applicability is not an exemption. Track compensating controls and
exceptions separately, including required approval, scope and expiry when relevant;
a risk acceptance alone does not prove conformity.

### 4. Evaluate evidence independently of the claim

Use only authorized, minimally necessary evidence. Distinguish configuration,
loaded runtime state, observed behavior, manual inspection and organizational
process records. Record source, target, time/freshness, method and material limits.
Never expose credentials or unrelated private logs in the assessment.

Evaluate two separate questions:

1. Is the statement about the requirement correct, incorrect or unverified?
2. Is fulfillment demonstrated, partially demonstrated, contradicted by evidence,
   or not assessed within the stated scope?

Missing evidence is not by itself proof that a technical control failed. If the
requirement itself demands maintained evidence, evaluate that documentation duty
separately. A valid configuration example, successful command, signed artifact or
single passing check does not establish the entire control's effectiveness.

### 5. Treat scanner and SIEM mappings as claims

For every scanner or monitoring tool, distinguish the reported event/finding, its technical
validation and its normative mapping. Record the relevant rule/check identifier,
tool/ruleset or benchmark version, target and observation time when available.
An alert's compliance labels are candidate mappings, not verified violations.

Request or link the technical validation result before asserting a technical
failure as fact. For a CVE finding, exact package/distribution revision, inventory
freshness, vendor advisory, backported fixes and affected conditions may matter.
Technical applicability, exposure, exploitability and evidence of exploitation
are separate conclusions. This skill does not perform exploit testing or replace
a vulnerability-validation workflow; mark an unvalidated finding as such.

Check the tool's actual coverage, configuration and manual controls before making
an assurance claim. A passing subset does not establish full compliance; an empty
alert list does not prove that controls ran or that the system is secure. Preserve
unconfirmed mappings and untested requirements explicitly rather than converting
them into passes or violations.

### 6. Deliver a bounded judgment

Return a compact assessment:

| Requirement/version | Applicability and meaning | Evidence | Claim accuracy | Fulfillment status | Gap / next step |
| --- | --- | --- | --- | --- | --- |

Cite every consequential normative interpretation and link supporting evidence
without publishing sensitive material. Summarize the assessed scope, exclusions,
unresolved applicability and unperformed checks. Recommend the smallest useful
next verification or remediation proposal with its owner; do not execute it under
review authority. Do not describe a limited assessment as certification or blanket
conformity. Separate observed results from planned tests and operator reports.

## Verification

Before handoff, reconcile the requested IDs with the table so every claim is
accounted for. Verify edition/profile consistency, quotation accuracy, applicability
rationale and the evidence boundary of every conclusion.

Tabletop cases: a scanner mapping without authoritative requirement text remains
unverified; a vulnerable-version alert without vendor/backport validation is not
a confirmed CVE finding; a passing technical check leaves unrelated manual controls
unassessed; unavailable runtime evidence does not justify a definitive failure or
pass. These examples test reasoning boundaries, not a live system or certification.
