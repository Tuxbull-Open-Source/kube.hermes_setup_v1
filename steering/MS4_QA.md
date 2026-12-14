# MS4 QA — v0.4.0, MS4 reached

## Release decision and scope

The operator confirmed a complete v0.4.0-rc.2 installation, currently running and
being used successfully, approved the RC3 feature overview, and explicitly authorized
v0.4.0 as **MS4 reached**. This records end-to-end installation and running-application
acceptance, not just wizard usability. The selected starter was not specified.

v0.4.0 promotes the RC3 runtime code, image selections and dependency pins unchanged.
The promotion updates release documentation only. Existing RC tags are retained.
The installer remains a lab-use proof of concept; stable publication is not production
certification and does not turn unperformed scenarios into passed tests.

## Evidence matrix

| Area | Evidence | Boundary |
| --- | --- | --- |
| RC2 installation and operation | Operator confirms complete installation and excellent running behavior | Does not establish coverage of every starter choice |
| Interactive configuration | Native launcher tests cover Stock, Architect, Administrator, explicit overrides and unattended precedence; wizard usability operator-accepted | Isolated launcher tests are distinct from persistent cluster behavior |
| Starter delivery | Both real bundles passed Kubernetes server-side dry-run and executed in authorized ephemeral Pods | Private emptyDir replaced the home mount; not a fresh PVC install |
| Bundle contents | Non-root verifier recomputed every receipt file digest and checked role and excluded memory/Ansible-option-owned content; Architect 20 files, Administrator 22 | No changes to the existing namespace/gateway/PVC identities or image |
| Preservation on rerun/local restore | Both specialist starters preserve edited identity, an intentionally deleted skill and operator memory in real local filesystem/archive tests | Not an actual gateway upgrade or Velero restore of starter customizations |
| Skill procedures | [Acceptance worksheets](MS4_SKILL_ACCEPTANCE.md) distinguish local exercises from real host/cloud actions | No real cloud provisioning or teardown claimed |
| Retention and backup options | CLI fixtures cover default/explicit TTL through online and offline creation | No new live backup acceptance inferred from argument tests |
| Release management | RC-aware discovery and clean-checkout switching are included and tested locally | RC2 operator feedback predates this behavioral addition |

## Final release checks

The final v0.4.0 release check ran 366 tests successfully with one explicit skip:
the optional PDF toolchain was unavailable for `test_starter_pdf`. Ruff for Python
3.10, shell syntax and whitespace checks passed. Runtime code, image selections
and dependency pins are identical to RC3; only release Markdown changed.
Earlier checkpoints of 344 and 365 tests are historical intermediate results, not
additional current release test totals.

```bash
python3 -m unittest discover -s tests -q
uvx ruff check --target-version py310 lib tests
bash -n configure.sh install.sh doctor.sh maintenance.sh lib/entrypoint.sh
git diff --check
```

Earlier PDF acceptance exercised a three-page text-first report and visual layout;
the current optional-toolchain skip does not constitute a new PDF execution.
The promotion does not install or update dependencies merely to remove that skip.

## Remaining qualification follow-ups

- Complete persistent fresh-install evidence for every starter choice, including Stock,
  preserving explicit tool selections and confirming that roles do not grant access or
  install dependencies. Do not reopen the operator-confirmed installation itself.
- Demonstrate edited identity, deleted skills and operator memory through an actual
  gateway upgrade and Velero restore, and verify an existing pre-MS4 installation is
  not reseeded. Local preservation tests already exist but do not replace these paths.
- Browser SSO/MFA and user-specific data acceptance remain operator checks. Previous
  maintenance recovery evidence does not establish every new starter lifecycle case.

These are retained qualification limits, not falsely checked acceptance items.
They do not change the operator's explicit v0.4.0 publication decision.

## Footprint and safety

The ephemeral delivery fixture verified UID-scoped Pod removal. Namespace UID,
gateway Deployment UID/generation/readiness, home PVC UID/phase and gateway image
remained unchanged. That fixture performed no fresh namespace install, user-data
volume write, application login, destructive restore or cloud provisioning.

The RC3/stable publication work does not modify the operator's running installation
or test checkout. Installer source switching is separate from application deployment.
