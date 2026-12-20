# Worked examples

These are fictional editorial decisions. They are not evidence of live deployments or publication.

## 1. Format only

The author asks for heading and list cleanup. An example uses a semicolon between two shell commands. Replacing it with `&&` would make the second command depend on the first succeeding. Preserve the separator. If the second action appears dangerous after failure, flag the exact location privately and withhold a recommendation to publish. Do not silently repair the procedure under a formatting request.

## 2. One topic, two versions

A handbook describes a menu in release A. A new transcript refers to a different menu, but its recording date and product version are unknown. Search the maintained page and release-specific help first. Keep A's steps labelled. Add a second path only when its applicability is established. An upload date alone cannot identify the demonstrated build. If the requested output is an outline, stop before drafting the article.

## 3. A complete, harmless miniature procedure

**Task:** A maintainer needs to check whether a JSON setting is a Boolean rather than the string `"false"`. Work in a local terminal with Python 3, using only the two supplied samples. The command does not read a configuration file or apply a setting.

```sh
python3 -I -B -c 'import json
for sample in ("false", "\"false\""):
    value = json.loads(sample)
    print(type(value).__name__, repr(value))'
```

Expected output:

```text
bool False
str 'false'
```

The first value is a Boolean; the second is text. If the output differs, stop and check the interpreter and copied quotation marks. This exercise cannot establish how a particular application interprets either value. No rollback is required because the example changes no application state.

## 4. Protect a remote session

A draft tells operators to replace an access policy, disconnect and then test. The test comes too late. Require a verified independent recovery path, a protected copy of the previous policy and an approved maintenance window before the change. Keep the existing session open. Validate the candidate, then confirm the intended access in a separate session before closing the original. If the test fails, stop and follow the approved recovery path. Document the expected result and verify restored access. Writing this advice does not authorize changing a live policy.

## 5. Public page, private screenshot

A screenshot renders for an editor but points to a restricted media store. The page may be public; its attachment is not cleared for redistribution. Do not upload it elsewhere or make the storage public. Provide a text alternative, keep the draft private if the image is essential and ask for an approved derivative or destination. Check the final export for recoverable data, not just what appears in the preview.

## 6. Merged but not visible

The source branch contains the new article, but a reader sees the previous version. Record the source revision, public route, audience and observed page separately. Check permitted deployment or synchronization evidence, redirects and caches. A merge alone does not establish synchronization. Do not force a refresh, repeat the push or change access rules to prove visibility.

## Handoff template

- Task, audience, destination and approved stop point: …
- Candidate revision, applicable versions and evidence gaps: …
- Changed sections, preserved behavior and source references: …
- Commands, links, rendering and media: checked / observed / not checked / reason: …
- First-reader findings, corrections and remaining blockers: …
- Local draft, remote review, integration and reader visibility: …
