# Installer regression comparison at `390928f`

Historical comparison for documentation PR #53, not a feature test or a qualification of later releases.

**Full discovery was not green.** On Debian 13, Python 3.14.9 and Hermes 1.1.1, the baseline and documentation checkout produced the same sorted failure and error IDs. No additional failing tests were observed.

| `python3 -B -m unittest discover -s tests -v` | Run | Passed | Failures | Errors | Skipped |
| --- | ---: | ---: | ---: | ---: | ---: |
| Main `390928f` | 802 | 781 | 12 | 6 | 3 |
| Documentation candidate | 802 | 781 | 12 | 6 | 3 |

The matched runs used temporary homes, read-only sources, network restrictions, a short scratch path, `TERM=dumb` and `PDF_CREATE` pointing to the trusted native renderer. The native PDF and localhost Ansible tests passed. Earlier sandbox runs also failed on directory traversal, terminal mode, local Git metadata and Ansible IPC; the initial candidate run reported 20 failures, 39 errors and 2 skips. These were not the matched comparison conditions.

The opt-in `test_large_home` passed with `HERMES_LARGE_BACKUP_TEST=1` in the initial run (100,001 entries, pack and online pack, verified restore). The two optional SSH tests skipped without Paramiko passed separately with Python 3.13, Paramiko and disposable loopback fixtures (`-p 'test_team_shell*.py' -k ssh`). No live cluster or production restore was tested.

The remaining failures affect native Persona capture/writes, skill locks, Stock and transport. This runtime differs from the 1.0.8 version and module fingerprints required by some native checks. Reproduce in the qualified image before attributing individual failures or changing compatibility gates. This comparison is not a release qualification.
