---
name: tbo-linux-package-verification
description: "Use when verifying Linux packages before installation."
version: 0.1.0
platforms: [linux]
---
# Verify Linux packages before recommending installation

Use when recommending packages or repositories, preparing an installation, or
investigating package availability. Cover APT and DNF/RPM. This is a verification
procedure, not permission to install software or change package-manager state.
Seeding this skill installs no tools or dependencies.

## Procedure

1. **Resolve the target.** Establish the intended host, distribution/release,
   architecture, enabled repository channels and requested package/version.
   Inspect only necessary identity and package metadata. The agent container's
   OS is not evidence about a remote target. Do not silently substitute another
   architecture, distribution release or similarly named package.
2. **Verify publication.** Use `web_search` for discovery, then `web_extract` or
   an approved metadata retrieval to inspect official release-specific package
   indexes or vendor documentation. Verify the exact package identity, version,
   architecture and repository. A downloadable RPM does not establish a DNF
   repository; verify its documented URL and repodata before recommending one.
   Never invent package names, repository URLs or release asset filenames.
3. **Verify local availability separately.** Use the target's existing package
   manager and metadata, within the authorized read scope. Record stale or absent
   metadata as a limitation. Do not run `apt-get update`, `dnf makecache`, refresh
   repository metadata, import keys or install missing tools automatically.
   A required refresh or diagnostic download needs separately approved scope.
4. **Inspect resolution and impact.** Use a supported non-applying transaction
   preview. Check dependency conflicts, removals, downgrades, recommended packages,
   architecture/libc requirements and occupied installation paths. A package named
   "minimal" is not proof of a small dependency set. Compare proposed packages
   with existing manually installed binaries and service units before suggesting
   a replacement. Do not execute package scriptlets to inspect them.
5. **Verify provenance and trust.** For APT, inspect the repository's configured
   Signed-By/trust arrangement and authenticated metadata chain. Package listing
   alone does not prove that chain was validated. For RPM, distinguish repository
   metadata authentication from package signature enforcement. Verify signing-key
   provenance/fingerprint against an independently trusted publisher source.
   Missing keys, unsigned packages and invalid signatures are different outcomes.
   A checksum establishes integrity against its reference, not trusted authorship.
   Never recommend bypassing signature checks as an unannounced workaround.
6. **Report only established facts.** Separate published upstream, available in
   local metadata, locally resolvable and provenance verified. Without target
   access, state that local availability/installability was not tested. Lead with
   the recommended path and material caveats, not hypothetical alternatives after
   a fact has already been verified. Installation requires a separate instruction
   and the applicable change-safety procedure.

## APT checks

Use `terminal` on the verified target. Replace `PACKAGE` with the exact validated
name; select a specific version when required. Do not use sudo just for inspection.

```sh
dpkg --print-architecture
apt-cache policy PACKAGE
apt-cache show PACKAGE
apt-get -s install PACKAGE
```

Simulation must be read as a proposed transaction, not executed installation.
Check the candidate, source, dependencies/recommends and proposed removals. A
non-root simulation may lack access to some configuration; report such warnings.
Do not infer repository authenticity from `apt-cache policy` alone or dump
credential-bearing repository configuration into chat.

## DNF/RPM checks

For a failed DNF dependency resolution, compare `rpm -q --last` for the exact conflicting packages with bounded transaction and completion records in `dnf.log` and `dnf.rpm.log` before proposing a retry. A later matching installed set does not establish the earlier cause or job success. Verify current dependency resolution independently.

Verify the installed DNF version and supported options first. With classic DNF,
use existing cache only; never retry a cache failure with automatic refresh:

```sh
rpm --eval '%{_arch}'
dnf --cacheonly info PACKAGE
dnf --cacheonly --assumeno install PACKAGE
```

`--assumeno` declines the proposed transaction. Its exit status alone is not proof
that dependency resolution failed: inspect the proposal and diagnostics. Missing
cache is not proof of upstream absence. DNF variants may differ; verify their
native help before adapting the inspection. Even previews can write local logs
or cache bookkeeping; disclose this and honor stricter read-only boundaries.

For an already available, approved RPM file, inspect without installing it:

```sh
rpm -qp --qf '%{NAME} %{VERSION}-%{RELEASE} %{ARCH}\n' ./package.rpm
rpm -qp --requires ./package.rpm
rpm -qp --scripts ./package.rpm
rpm -qpl ./package.rpm
rpmkeys --checksig --verbose ./package.rpm
```

Compare paths, scriptlets, users and services with the existing installation.
A locally accepted signature still needs a trusted-key provenance check; an
unknown key does not establish an invalid signature. Do not import a key or use
`--nogpgcheck` to turn a failed check into success.

## Verification and handoff

Report **verified facts → limitations → recommended installation path**:

- Exact target release, architecture, package/version and official evidence.
- Publication, local availability, resolution and trust: each independently
  verified, failed or not tested. Include metadata freshness limitations.
- Proposed additions/removals, service/path conflicts and relevant dependencies.
- Any refresh, download, key/repository change or installation requiring approval.

Tabletop checks: an official package with no target access is only publication
verified; missing DNF cache is inconclusive; a resolvable unsigned RPM is not
provenance-verified; a preview that removes an existing service requires review,
not execution. No rehearsal or skill delivery proves a real target installation.
