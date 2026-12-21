# Verify the candidate and obtain a scoped decision

## Independent comprehension checks

Use only a sanitized candidate cleared for the review channel. A separate conversation is not a security sandbox. Never provide private originals, internal comparisons, incident details or an answer key. Confirm the reviewer can be used under the data policy. If not, stop at private preparation and identify the missing review.

Before delegation, verify what the channel transmits and what the reader can access. Check inherited messages, workspace instructions, automatic memory, tool permissions, logging and retention. Record the strongest level actually demonstrated, not the level requested. Each level includes the preceding requirements.

| Level | Evidence required |
| --- | --- |
| Content independent | The reader receives no answer key, earlier assessment or author discussion. This suffices for public-safe synthetic material only if the channel and all transmitted context are cleared. |
| Context restricted | Only the approved bundle, public context and test brief are available. Private profile data and previous reviews are excluded from inputs and accessible tools. |
| Technically isolated | An enforced environment limits files, credentials, network and write access to the approved boundary. A separate chat or instructions to ignore data do not establish this. |

Never send private originals. If details might identify a person or organization, stop and sanitize again. If required isolation or permission is uncertain, do not delegate; use a separately authorized reader instead.

1. Prepare private acceptance criteria before requesting feedback. Include a normal case, a negative case, forbidden actions and the evidence expected for success. Design fictional tasks that require a decision rather than asking whether the prose looks good.
2. Give the first independent reader only the candidate bundle, intended audience, task and permitted public context. Ask what they would do, refuse, verify and report. Do not allow execution or publication. Record the candidate revision and compare the reasoning with the criteria, not with preferred wording.
3. Resolve material misunderstandings and repeat the privacy check. Use a fresh second reader without the first review or author discussion. Include new cases involving conflicting evidence, changed scope and plausible misuse. Check that the safer rule does not block legitimate work unnecessarily.
4. Record disagreements, suggested changes and unresolved limitations. Material edits after review require the affected scenarios to be checked again against the revised candidate. A self-review is not an independent review. An agent walkthrough is not a human usability study, operational test or independent proof of safety.

## Technical checks

- Read the project's current contribution instructions. Verify names, metadata, relative links, assets, examples, compatibility, attribution and the short README entry under the actual delivery group. Avoid making an optional skill a hidden dependency of a starter.
- Check the packaging mechanism. Verify positive delivery where intended, exclusion elsewhere, supporting files, collisions, existing operator edits and intentional deletions. If a template affects versioned configuration, test known previous releases and refusal of altered inputs before proposing a change to compatibility policy.
- For a repository with a contribution checker, run it explicitly on the relevant catalog, including an optional catalog outside its default path. Use a trusted copy and isolate tests from private files, credentials and live services. Run focused and applicable regression tests. Never execute an unreviewed candidate or grant new access just to get green tests.
- Record what actually ran, failures, skips, coverage gaps and cleanup. Confirm the tested tree matches the intended diff. A skipped mandatory check, unresolved privacy concern, disputed license or unsafe interpretation blocks publication. If the normal tool is unavailable, state the gap; do not silently substitute a weaker result.

## Decision card for the operator

Present one card per coherent proposal. Keep private details out of the card itself.

- **Decision:** current behavior → proposed action → independent success check. Include one boundary where it must not apply.
- **Destination:** service, repository, visibility, branch, exact base, candidate revision or tree, affected paths and intended audience.
- **Privacy and rights:** categories removed, remaining disclosure risk, license and public attribution. Do not reproduce removed values.
- **Delivery:** README wording, installation scope, existing installation impact and dependencies.
- **Evidence:** full sanitized diff including new files, separate revision delta when relevant, two reader outcomes, tests, skips and remaining limitations.
- **Requested action:** keep local, revise, defer or authorize named publication steps. Explain that public copies may persist and what recovery is possible. Ask interactively when available. A decision about one proposal never applies to another.

## Crossing the publication boundary

Local preparation stops before commit. Publishing requires an explicit grant covering the intended commit, destination, upload and review request. A general preference or successful scan is insufficient. Reconfirm base, tree, scope, visibility, credentials and authorization before writing. If the target moved or the material changed, stop, compare, retest affected behavior and obtain renewed approval for the revised scope. Never force a conflicting update.

After an authorized write, verify the exact remote ref and commit, review destination, changed files, draft state and checks for that revision. Report a pushed branch separately from an opened review. No checks reported is not a pass. Do not merge, release, install or modify the source profile under a contribution approval.

### If publication is interrupted

- Confirm the exact repository and remote ref. If it already points to the approved commit, do not push again. Stop on a conflicting tip.
- After a timeout, check open, closed and merged reviews and relevant events by source repository, branch, head, destination and base. A verified matching open review can be reused. A closed or conflicting match requires clarification. A partial search cannot exclude duplicates.
- A denial such as HTTP 403 does not identify its cause or prove absence. Check authorized identity and policy evidence without switching accounts. If access is incomplete, service state is stale or the original request might still complete, report the outcome as unknown and block retries.
- Retry only the missing step after confirming the original attempt had no effect, no competing operation exists, the cause is resolved and approval still covers the exact inputs and retry. A currently empty list alone is insufficient. Use the project's Git publication guidance where available; no other skill is required.
