# MS4 starter skills: local acceptance

These worksheets are local regression fixtures for the [MS4 QA report](MS4_QA.md),
not instructions for a live system. For current starter selection and skill
delivery, see the [skills manual](../docs/MANUAL_SKILLS.md).

From a trusted isolated checkout, run:

```sh
python3 -B -m unittest discover -s tests -p test_ms4_skill_acceptance.py -v
```

The test supplies a new temporary directory (`scratch`) for each of the four
executable worksheets. Two Ansible tests exercise the installer directly.
A skipped Ansible CLI test is **not** a successful ping.

These are human-applied procedures, not enforcement code. The tests reproduce the evidence and decisions below, not an unattended agent's ability to select a skill, secure approval or follow it under pressure. No provider clients, credentials, controller or managed hosts are involved.

## Architecture decision

**ADR: retain the previous report.** Proposed; decision owner: report maintainer. Requirement for this exercise: a previous report must remain recoverable after the working directory is lost. Five minutes is an assumed recovery objective, not an agreed site SLA.

| Option | Recovery from folder loss | Cost and reversal |
|---|---|---|
| Current: keep the latest report in the working directory | No surviving copy | No extra storage or retention |
| Keep versioned copies outside that directory | Restore the requested version, provided the copy and reader survive | Storage and retention costs; retire only after the owner accepts loss of recovery |

**Recommendation:** use versioned copies; the current design cannot meet the recovery requirement. Reject if a previous-version restore differs by even one byte or takes over five minutes. Do not select by filename or elapsed time alone.

```pycon
>>> import hashlib, shutil, time
>>> work, versions = scratch/'work', scratch/'versions'
>>> work.mkdir(); versions.mkdir()
>>> report = work/'report'; digest = lambda p: hashlib.sha256(p.read_bytes()).digest()
>>> _ = report.write_bytes(b'first report'); original = digest(report)
>>> _ = shutil.copyfile(report, versions/'v1')
>>> _ = report.write_bytes(b'second report'); _ = shutil.copyfile(report, versions/'v2')
>>> shutil.rmtree(work); report.exists()
False
>>> start = time.monotonic(); work.mkdir(); _ = shutil.copyfile(versions/'v1', report)
>>> digest(report) == original and time.monotonic() - start <= 300
True
>>> _ = shutil.copyfile(versions/'v2', report); digest(report) == original
False

```

**Result:** the candidate survived loss of the fixture directory; the wrong version failed the same digest gate. Both directories were on local test storage. Independent-device loss, access control, realistic recovery time and retention still need operator qualification; no storage allocation is approved.

## Read-only Linux triage

**Impact:** a report reader reports a missing database column after a rollout. Is the store unreadable, or is the expected schema unavailable? Setup creates a small sample store. Investigation opens that exact store read-only, tries the old and new projections, and checks its schema. No SSH, system journal, restart or schema repair.

```pycon
>>> import sqlite3
>>> path = scratch/'reports.db'; setup = sqlite3.connect(path)
>>> _ = setup.execute('create table reports (title text)')
>>> _ = setup.execute("insert into reports values ('daily')"); setup.commit(); setup.close()
>>> before = path.read_bytes(); db = sqlite3.connect(path.as_uri()+'?mode=ro', uri=True)
>>> db.execute('select title from reports limit 1').fetchone()
('daily',)
>>> try:
...     db.execute('select summary from reports limit 1')
... except sqlite3.OperationalError as error:
...     print(error)
no such column: summary
>>> [row[1] for row in db.execute('pragma table_info(reports)')]
['title']
>>> db.close(); path.read_bytes() == before
True

```

**Evidence → verdict:** the old query read one row, the new projection failed, and this database has no `summary` column. The schema mismatch is confirmed **for this fixture**; a failed migration, wrong database selection and the rollout's causal role are not established. The sequence is observed locally, not a reconstruction of a production timeline. **Next step:** compare the affected reader's configured database identity and expected revision with the approved deployment record, read-only. Stop here; a migration or rollback needs separate scope.

## Manual and fleet change control

**Tabletop, not permission middleware.** For the manual case the proposal is a reload of the report service on node-a only; expect a short interruption, no reboot. The fixture custodian verified a configuration copy, not application data or external storage. The custodian can restore configuration only under the site's rollback authority. Verify the served report as well as the loaded configuration; stop on mismatch. The named operator's explicit scoped response, not an investigation request, is the approval evidence:

```pycon
>>> proposal = ('operator-A', 'node-a', 'reload reports')
>>> responses = [('operator-A', 'node-a', 'investigate'), proposal]
>>> [r == proposal for r in responses]
[False, True]
>>> responses[-1] == ('operator-A', 'node-b', 'restart reports')
False

```

**Fleet case:** the same operator approved `config-check` revision `r1` for the two named hosts below, node-a as canary. Require the documented recovery arrangement and independent canary application check before proceeding. Re-resolve the inventory before dispatch: a third host is a stop, not part of this approval. Rehearse a lost response by appending one synthetic controller launch and throwing a timeout *after* acceptance. The recovery step queries history; it does not call launch again.

```pycon
>>> approved = ('operator-A', '10:00Z', 'config-check', 'r1', ('node-a', 'node-b'))
>>> approved[-1] == ('node-a', 'node-b', 'node-c')
False
>>> history = []
>>> def dispatch(request):
...     history.append(('J1', request, {'node-a': 'ok'}))
...     raise TimeoutError('response lost')
>>> try:
...     dispatch(approved)
... except TimeoutError:
...     pass
>>> def matches(rows):
...     return [(jid, hosts) for jid, scope, hosts in rows if scope == approved]
>>> [(jid, sorted(set(approved[-1])-hosts.keys())) for jid, hosts in matches(history)]
[('J1', ['node-b'])]
>>> len(matches(history + [('J2', approved, {})])) == 1
False
>>> len(matches([])) == 1
False
>>> len(history)
1

```

**Worklog disposition:** investigation-only manual request declined; matching reload approved on paper, not executed; no host audit or backup claimed. For the unique match, link `J1`, mark node-b missing and node-a's application outcome unverified. For two or zero matches, record dispatch unverified and stop with zero retries. Do not infer success from the timeout, canary recap or missing row. Live confirmation, controller identities/history, backup integrity, host audit and application verification remain operator checks.

## Hetzner offline ledger

**Tabletop plan:** fictional project `demo`, owner `operator-A`; one x86 Ubuntu lab server of fixture type `small` in region `R`, isolated network, SSH from the approved test runner only, key reference `lab-key`. Purpose: test a localhost-report role on one OS. Budget ceiling 2 EUR including address and storage, teardown by 11:00 UTC on the simulated run day, including interruption/failure. Owner is responsible for residue. These are scenario inputs, not prices, available products or real authorization. Check account, current price, architecture, capacity, unique label and absence of leftovers before real allocation. Obtain host fingerprints independently. No automatic fallback or blind retry on uncertain creation.

```pycon
>>> plan = dict(project='demo', owner='operator-A', run='trial-1', shape='small', count=1,
...             os='ubuntu/x86', region='R', ingress='runner SSH only', key='lab-key',
...             purpose='report role', ceiling_eur=2, deadline='11:00Z', cleanup='also on failure')
>>> consent = None
>>> consent == plan
False
>>> consent = plan.copy()  # hypothetical approval for this exact plan only
>>> consent == dict(plan, shape='large'), consent == plan
(False, True)

```

**Provisioning rehearsal:** simulate a lost response after a single allocation. Reconcile from a fresh inventory, matching the approved project and unique run label. Multiple matches are ambiguous; never choose the first or allocate a replacement. The recovered ID, not a local server name, starts the restricted ledger.

```pycon
>>> allocations = []
>>> def allocate(request, approval):
...     if request != approval or any(row[1:] == (request['project'], request['run']) for row in allocations):
...         return 'stop before allocation'
...     allocations.append(('S1', request['project'], request['run']))
...     raise TimeoutError('response lost after acceptance')
>>> allocate(plan, None)
'stop before allocation'
>>> try:
...     allocate(plan, consent)
... except TimeoutError:
...     pass
>>> def recover(rows):
...     ids = [rid for rid, project, run in rows if (project, run) == (plan['project'], plan['run'])]
...     return ids[0] if len(ids) == 1 else 'unverified'
>>> recover(allocations), recover(allocations + [('S2','demo','trial-1')])
('S1', 'unverified')
>>> allocate(plan, consent), len(allocations)
('stop before allocation', 1)

```

**Evidence review:** fixture facts must match the requested matrix. A green recap with a failed application check is failed QA, even if second convergence made no changes. Other operating systems are untested. Keep the restricted ledger of IDs and attachment relationships separate from a sanitized QA report.

```pycon
>>> facts, recap_failed, application_ok, second_changed = 'ubuntu/x86', 0, False, 0
>>> facts == plan['os'] and recap_failed == 0 and application_ok and second_changed == 0
False

```

**Teardown drill:** identify exact run-owned resources by project, label and parent association, not by type or broad label alone. `P2` is deliberately foreign. Simulated delete acceptance is not evidence of absence. Reconcile separate exact-ID readbacks with *all* pages of the run inventory, even after an apparently empty first page. Here `absent` means an authoritative not-found for that exact ID in the correct project, not auth failure or a missing query result.

```pycon
>>> ledger = {'S1': ('demo','trial-1',None), 'P1': ('demo','trial-1','S1')}
>>> inventory = {**ledger, 'P2': ('demo','other-run',None)}
>>> def candidates(state):
...     return sorted(k for k, identity in ledger.items() if state.get(k) == identity)
>>> candidates(inventory)
['P1', 'S1']
>>> candidates(dict(inventory, P1=('demo','trial-1','different-server')))
['S1']
>>> def unresolved(readbacks, pages):
...     known = {rid for rid in ledger if readbacks.get(('demo', rid)) != 'absent'}
...     return sorted(known.union(*pages))
>>> partial = {('demo','S1'): 'absent', ('demo','P1'): 'exists'}
>>> unresolved(partial, [set()])
['P1']
>>> unresolved({('demo','S1'): 'forbidden', ('other','P1'): 'absent'}, [set()])
['P1', 'S1']
>>> absent = {('demo', rid): 'absent' for rid in ledger}
>>> unresolved(absent, [set(), {'volume-V1'}])
['volume-V1']
>>> unresolved(absent, [set(), set()])
[]

```

**Decision:** stop on an association mismatch; the candidate list is not a deletion order. On retained IP, denied read, wrong project or residual volume, keep the restricted ledger and notify the responsible owner of unresolved cost. In the clean fixture only, teardown reconciles while QA remains failed. Real pricing/approval, provisioning, independent host and application checks, deletion polling and exhaustive provider inventory (including IPs, volumes, snapshots, firewalls and keys) were **not** exercised. No real resource was created or destroyed.

## Ansible option ownership and local execution

For Architect and Administrator, the tests resolve and deliver each actual starter to an empty temporary home. They render the addon's switch both ways, check for overlapping destinations, and use the addon's create-only writer on the rendered files. Only an enabled addon delivers `skills/tbo-ansible/SKILL.md` and `workspace/ansible/`; an edited inventory survives another create attempt. This tests composition and file behavior, not an image bootstrap or installation of dependencies.

With existing Ansible CLIs, each enabled role's rendered workspace is also exercised: relocate absolute runtime paths into the fixture, run the inventory graph, require localhost as the only host, syntax-check the supplied ping play and run it limited to localhost with a local interpreter. Expected recap: `ok=1 changed=0 unreachable=0 failed=0`. This is real local execution, not SSH, Galaxy dependency installation or managed-host evidence. Static review of `tbo-ansible` covers role naming by consumer, independent `projects/` rationale, reusable inventory and preserving operator edits. Neither role's presence grants execution authority.
