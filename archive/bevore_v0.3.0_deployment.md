# Deployments before v0.3.0

> **Historical migration guide for the retired two-PVC layout.** For a new
> installation, follow the [current quick start](../README.md#quick-start).
> Webapp exports, installer persona snapshots and Velero recovery points are
> different formats. Never use one as a substitute for another.

## Why this is a breaking change

The v0.1.x and v0.2.0 installers used separate home and workspace PVCs.
Since v0.3.0, one home PVC is mounted at `/opt/data`. The workspace is an ordinary
`/opt/data/workspace` directory on the same volume. The earlier releases and tags
are withdrawn; their applicable changes remain documented in the changelog.

There was no released installer backup/restore interface to preserve. This release
therefore does not provide an in-place storage conversion or compatibility layer.
Its entry points refuse unsupported earlier deployments rather than rewriting
settings, changing mounts or deleting existing data. Updating the checkout does
not itself stop or remove the old application.

## Required path: a new deployment and Webapp export/import

**Set up a new deployment and transfer supported application data using export/import
from within the Hermes Webapp. Do not try to convert the old deployment with the new
installer.**

1. Keep the existing deployment and its storage intact. Sign in to its Hermes
   Webapp and identify the profiles and application data you need to retain.
2. Use the Webapp's export facilities to save that data. Download the exports to
   a secure location outside the old deployment. Check the export type and its
   documented scope; profile exports, configuration exports and full-agent backups
   are different formats and are not interchangeable.
3. Use the [current stable installer](https://github.com/Tuxbull-Open-Source/kube.hermes_setup_v1/releases/latest) in a new dedicated namespace, using new
   installer configuration and a distinct temporary hostname. Run `configure.sh`,
   `install.sh`, then `doctor.sh`. Do not reuse the old installer state or attach
   the old claims. Configure DNS, TLS and authentication for the new address;
   OIDC also requires the corresponding provider callback registration.
4. Open the new Hermes Webapp and use its matching import facilities to import
   the exported application data. Review the destination profile and any overwrite
   warning. This is an application-level transfer, not an installer or Kubernetes
   restore. Consult the Hermes documentation for the archive type you exported;
   a full-agent backup does not imply a matching Webapp import control.
5. Reconfigure credentials and integrations excluded from the selected export.
   Verify the imported profiles, skills, memories, conversations and other data
   you actually exported. Separately preserve and transfer workspace files or other
   data outside that export's documented scope. Do not assume Webapp export/import
   reproduces an entire PVC, addon environment or outgoing SSH identity.
6. Check login, application behavior, workspace access and selected optional tools.
   Keep messaging integrations and scheduled jobs from running simultaneously on
   both deployments. Enable them on the new instance only during a deliberate cutover.
7. Create and verify a recovery point for the new deployment. Retire the old
   deployment and storage only after confirming the required data is present and
   usable, and after explicit operator approval. This installer does not perform
   that retirement automatically.

Do not remove legacy configuration fields or mounts to bypass the refusal. If an
export or import fails, retain the old deployment and resolve the application-level
transfer before deleting anything. Never upload exports containing private data or
credentials to a public issue or repository.

## Export scope and verification limits

Hermes documents profile export/import separately from whole-agent backup/import.
Whole-agent backup archives can contain keys and logins. Do not assume a
profile export removes every secret. Protect either format and inspect the inclusion/exclusion
rules before treating it as a complete recovery point.

The Webapp transfer described above is the operator-managed replacement workflow;
it is not a claim that an end-to-end transfer of every earlier deployment has been
tested. The installer's verified single-PVC cold restore is a separate capability.

- [Hermes profile export/import](https://hermes-agent.nousresearch.com/docs/user-guide/profile-distributions#export-and-import-a-profile-file)
- [Hermes Backup & Transfer](https://hermes-agent.nousresearch.com/docs/user-guide/backup-and-transfer)
- [Current project scope](../steering/PROJECT_DESCRIPTION.md)
- [Changelog, including removed releases](../CHANGELOG.md)
