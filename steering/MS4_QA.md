# MS4 starter QA — implementation checkpoint

## RC3 preview scope

RC3 adds the README feature overview and includes the post-RC2 installer release
discovery/switching changes. It remains a lab prerelease; the running RC2 installation
was not altered. RC2 feedback below does not establish RC3 release-switch acceptance.

RC3 source validation ran 366 tests successfully with one explicit skip: the
optional PDF toolchain was unavailable for `test_starter_pdf`. Ruff (Python 3.10),
shell syntax and whitespace checks passed. This run did not alter a deployment
or close the remaining live starter lifecycle gates.

## RC2 operator feedback

The operator confirms a complete v0.4.0-rc.2 installation, currently running and
being used for ongoing testing, with excellent functional feedback. This is
operator-reported end-to-end installation and running-application acceptance, not
just wizard usability. The selected starter was not specified. Do not reopen this
installation check; coverage of all starter choices and preservation across upgrade
and Velero restore remain separate evidence requirements.

Status: v0.4.0-rc.1 prerelease evidence for lab evaluation. This is not stable promotion or production acceptance. The operator tested the wizard and accepted its usability. The candidate code passed 365 automated tests; this is not a substitute for live persistent-storage qualification.

The native launcher now has repeatable tests for Stock, Architect and Administrator, explicit overrides and unattended precedence. Both specialist profiles preserved edited files, an intentionally deleted skill, and operator memory on repeat delivery and in a cold archive restored to a fresh local directory. `tests/test_ms4_native_lifecycle.py` exercises these paths on disk, not through a running gateway or Velero. The [starter-skill worksheets](MS4_SKILL_ACCEPTANCE.md) distinguish local exercises from real host or cloud changes. The backup CLI tests exercise both default and explicit TTL through online and offline creation fixtures. RC2 installation and operation are now operator-confirmed. Remaining live coverage concerns the other starter choices and preservation through actual upgrade and Velero restore; release publication is separate.

- The integrated local tree passed `python3 -m unittest discover -s tests -q` (344 tests), Ruff for Python 3.10, shell syntax for the four entry points and shared shell launcher, and `git diff --check`.
- Both real bundles passed Kubernetes server-side dry-run admission for the temporary copy Pod in an existing QA namespace.
- Two authorized ephemeral Pods used the QA gateway's digest-pinned image with a private emptyDir replacing the normal home mount. The installer-generated copy container ran as init; a non-root verification container recomputed the digest of every text file in the receipt, checked the expected role, and verified no memory or Ansible-option-owned skill was seeded. Architect: 20 files; Administrator: 22 files. Both succeeded. UID-scoped removal and absence were verified. Namespace UID, gateway deployment UID/generation/readiness, home PVC UID/phase and gateway image were unchanged.
- No fresh namespace install, user-data volume write, application login, destructive restore, real cloud provisioning or release publication was performed by this fixture. EmptyDir evidence is not proof of PVC provisioner behavior, orchestrator interruption handling or an end-to-end backup/restore. Exercise those separately in an approved recovery window.
