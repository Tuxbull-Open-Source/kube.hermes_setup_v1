# Publisher identity and import exceptions

Use this check when a standalone role has different source and publication owners, or when an import succeeds but installation fails. It grants no permission to publish, download or change metadata.

## Before import

Record the expected mapping privately. Compare identities within each service, not by matching display names across services.

| Question | Evidence to check |
| --- | --- |
| Who owns the source? | Canonical repository owner and repository, stable repository ID where available, approved tag and resolved commit. |
| Who may publish? | Authenticated Galaxy account and current permission to publish to the exact namespace. Check the service's ownership or delegation records, not just a matching username. |
| What will users request? | Galaxy service, namespace, role name and version. Check any existing role's identity and source before importing. |
| What should users receive? | Expected repository and revision, or the documented distribution artifact and its link to that source. The transport host need not be the repository owner. |

Different names are not a failure. Missing authority or a conflicting mapping is a stop condition. If the supported client cannot express the approved mapping, report the limitation and request a supported route from the service owner. Do not substitute an account, guess an API or experiment on a live namespace.

## After import

Read back the exact role and version. Compare the published source and any available download metadata with the approved mapping. Do not expose signed links. If a repository owner is present in the download path, verify it rather than assuming it is the publisher. A documented mirror can be valid; an unexplained change of source requires investigation before download.

With separate download approval, follow the isolated installation checks in the main guide. Distinguish an unavailable version, a failed download, a content mismatch and missing provenance. Matching files alone do not prove who published them. Report the last verified step. Do not retry an import to fix a download problem, edit metadata, delete a role or recreate a namespace. A correction requires a supported method, a separate decision and a repeat of the affected checks.

## Example: an organization publishes through a maintainer

The approved source is `sample-team/role-cache`. The account `release-editor` has verified publishing rights for `sample.cache`. A different account name is expected. If the import succeeds but the published source points to `release-editor/role-cache`, stop and report the discrepancy. If the source is correct and a documented distribution service delivers the approved version, do not reject it solely because the download host differs.
