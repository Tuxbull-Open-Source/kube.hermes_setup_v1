# Verify release assets without unnecessary downloads

Start with the claim, not the file extension. **Listed**, **downloadable**, **identical to the approved bytes**, **from the expected publisher** and **safe to run** are different claims. Report only what the evidence supports. None of these checks grants permission to publish, install, execute or deploy.

## 1. Select the least expensive sufficient check

Identify the intended audience, version, operating system, architecture, expected use and release policy. Use the higher requirement if more than one applies. Do not silently downgrade a check when evidence is missing.

| Question or use | Minimum evidence | Stop point |
| --- | --- | --- |
| Is it listed? | Read the exact release and asset metadata as the intended audience. | No payload transfer. Do not claim a working download. |
| **Basic** — Can a reader retrieve an ordinary document? | Complete an authorized, bounded download. Check final response, nonempty content, expected size if known and plausible format. Reject a login page or error body even with HTTP 200. | Report retrieval and plausibility only. Do not open active content. |
| **Standard** — Does a distributed archive, binary or package match the expected bytes? | Compare SHA-256 or an approved equivalent for the exact artifact. State the source and independence of the reference. | A provider digest alone can support a metadata comparison. Verify the complete delivered bytes for an end-to-end claim. |
| **Strict** — Is the artifact eligible for privileged or production use? | Require a trusted reference independent of the unverified download, binding the exact version, platform and bytes. Enforce required signer, provenance and freshness policies. | Block the intended use if evidence is missing, invalid or conflicting. Successful verification still does not authorize execution. |

Use Standard for ordinary release verification unless the question is narrower. A script viewed as text is not approved for execution. A document used as input to a privileged automation pipeline may require Strict. A metadata-only question about a production binary does not require downloading it or qualifying it for use.

## 2. Establish identity before spending bandwidth

- Record only the fields needed for the claim. For a document listing, identify the source, audience, release and item. For a build, also verify the tag, resolved commit, platform and asset ID or immutable version. Use size, update time and available digests to detect changes. If a necessary field is unavailable, state the gap. Freeze the resolved version when following a moving alias such as latest. Recheck identity after transfer. Stop and reassess if it changed.
- To verify public availability, use an authorized unauthenticated consumer path. A maintainer's authenticated view may include private drafts. For private distribution, use the intended approved access level. Do not widen visibility to test it.
- Inspect only the requested assets. A single positive lookup can establish that specific item, not that the release is complete. For completeness compare the entire required manifest against all result pages. A denied or incomplete listing leaves absence or uniqueness unknown.
- Inspect metadata first. Check expected transfer size, local storage, time and potential charges against the approved budget. Bound actual bytes, elapsed time, retries and redirects even when size is absent or inaccurate. If cost or authorization is unclear, stop at metadata and ask for the smallest necessary decision. No universal file-size limit applies.
- Prefer existing evidence tied to the exact immutable asset and trusted reference. Recheck a cached file locally before relying on its bytes. A cache cannot establish fresh availability, latency or current public access. A partial response, range probe or HEAD request is not a full download.

### When a document must be readable

A plausible PDF header is not a reading test. Clarify whether the user needs retrieval, visual rendering, searchable text or accessibility. For retrieval alone, stop at Basic. For an authorized rendering check, reuse the downloaded bytes in an approved, patched, unprivileged viewer or renderer isolated from the network, credentials and writable user files. Disable active content and external resources. Bound processing time, memory, pages and output. If isolation is unavailable, report retrieval separately and leave rendering blocked.

Inspect the requested pages for visible content, missing glyphs and clipping. Report exactly which pages were checked. A sample is not proof for every page, successful rendering does not prove accessibility, and text extraction alone does not establish visual readability. Do not upload documents to third-party converters.

## 3. Follow only trusted download routes

Use an approved client and verify HTTPS certificates at every hop. Disable blind redirect following. Inspect each destination before contacting it, including relative redirects resolved against the current origin. A redirect is a routing hint, not authorization.

| Destination | Decision |
| --- | --- |
| Same HTTPS origin | Check scheme, host, port and authorized path. Apply the same network and credential restrictions. |
| Different CDN or object-store origin | Require a documented provider delivery route or operator-approved endpoint for this service and asset. Validate the actual host, port, path and network destination. A shared cloud suffix or valid certificate alone is insufficient. Use a fresh request without inherited authentication. |
| Unknown origin, downgrade, invalid certificate, loop or unexpected private, local or metadata destination | Stop before following. Never disable TLS verification. A private endpoint is acceptable only when explicitly part of the approved private delivery route. |

Never forward the original API credentials, cookies, client identity or sensitive referrer to a different origin. Do not manually append credentials to a redirect. Treat provider-issued signed URLs like credentials. Keep them inside the authorized client, out of command arguments, logs, traces, reports and chat. Redact response headers and errors before model access. If the client cannot enforce the route and redaction rules, stop. For an expired link, request a fresh one through the original approved service and recheck asset identity.

## 4. Compare the correct bytes with the correct reference

**Own release:** before the first upload, record the approved final artifact's size and digest after packaging and signing. Bind them to the reviewed build, source revision, version and platform outside the upload destination. Compare remote metadata with that record. For end-to-end verification, hash the full consumer download and compare again. A rebuilt archive or a provider-generated source snapshot may differ from the original release asset; do not silently substitute it.

**Third-party release:** prefer an existing trusted package manager, approved manifest, verified signature or attestation. A checksum beside the download detects accidental differences but cannot independently establish publisher identity. A computed digest without a reference is a fingerprint only. A matching filename, size, ETag or Git commit ID is not a substitute for an artifact digest.

**Strict evidence:** use established verification tools and independently provisioned trust roots. Check the expected publisher or signing identity, the covered artifact digest and applicable version, source, build workflow and validity requirements. A valid signature from an unexpected identity is a mismatch. A signed Git tag authenticates the tag under its trust policy, not arbitrary binaries attached later. Never import new keys, install tools or weaken policy just to obtain a pass.

- For packages, use the ecosystem's authenticated metadata and package verification chain. For container images, distinguish the multi-platform index digest from the selected platform manifest and individual layers. A registry manifest check need not pull all layers; it cannot prove the complete image was retrieved.
- Stream into a digest calculation if no retained copy is needed. Otherwise use a private disposable directory and a locally chosen filename. Do not trust remote path suggestions. Check the entire intended byte representation, not a transparently unpacked variant. Do not unpack, execute or submit files to external scanners without separate authorization.

## 5. Decide and report

Report each requested claim separately: **verified** with evidence, **failed** for a confirmed mismatch, **unknown** for insufficient evidence, **blocked** for a dependent action that cannot proceed, or **not requested**. State the verification level, audience, asset identity, reference source, bytes actually transferred or reused, skipped checks and cleanup. Avoid disclosing private identifiers or signed links.

- **Missing evidence:** preserve any narrower verified result. An asset may be listed while download and integrity remain unknown. Do not claim a policy requirement was met.
- **Mismatch or invalid signature:** stop affected publication or use, even if a weaker check passed. Isolate the suspect copy, preserve minimal restricted evidence and notify the owner. Never replace the expected value with the observed one, overwrite the asset or repeatedly download until a match appears.
- **Ambiguous upload:** distinguish release visibility from asset completion. Reconcile the original request, asset ID and digests before any retry using the [reconciliation guide](reconciliation.md). Do not re-upload or change tags on assumption.

### Worked decisions (fictional)

| Situation | Economical decision |
| --- | --- |
| A team asks whether an ISO appears in a public release. | Verify the public listing. Transfer no ISO bytes. Report retrieval untested. |
| A release contains builds for six platforms; only one is required for acceptance. | Verify that platform against the pre-upload record. Do not extrapolate to the other five. |
| A cached archive matches a trusted record but the operator asks whether the public download works today. | Reuse the integrity evidence only for the cached copy. A fresh authorized consumer download is still needed. |
| A production installer matches an adjacent checksum but no trusted reference is available. | Report same-source agreement. Block production use and ask for an approved reference, not a new verification service. |
| A provider returns a signed link to an undocumented storage host. | Stop before the next request. Verify the route through trusted documentation or the service owner without sharing the signed URL. |
| An approved private service issues a signed URL for its documented internal storage. | Verify the route and TLS, then use a clean client without the service credentials if the task requires a download. Keep the signed URL private. |
| Only the Linux arm64 manifest needs verification. | Match OS, architecture and variant in the trusted index. Compare the digest of the fetched manifest bytes with that exact descriptor. Do not pull layers or claim runtime success. |
