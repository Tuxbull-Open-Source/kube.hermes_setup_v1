# Persona Manager: inspect a snapshot

Use the installer’s [Persona Manager](CMD_MAINTENANCE.md#persona-manager) to examine a saved export without starting a migration. You need a trusted installer checkout and an existing snapshot in the Setup or Global store. **Snapshots are unencrypted.** Use a private terminal; names, notes and file contents can be sensitive. No additional skill or shared terminal is required.

From the installer directory, run:

```sh
./maintenance.sh persona manage
```

## Walkthrough

![Select the lab snapshot, open Actions, inspect its summary, then return to the list and quit.](images/persona-inspect.gif)

The illustration uses two synthetic snapshots in a **responsive preview**. This checkout ships the classic interface. Both show the same read-only evidence.

| Step | Classic | Responsive preview |
| --- | --- | --- |
| Select with ↑ or ↓ | Check `>` and the store and filename | Check `>` and `Selected:` below the table |
| Press Space | Look for `> [V] Inspect` | Match `> V Details` on the left with `Inspect:` on the right and `Enter Select` below |
| Press Enter | Read the export summary | Look for `/ INSPECT` and the read-only export caption |
| Return | Esc where the footer says back | Esc where the footer says back |

You can also press Enter directly on a valid list row labeled `Enter Inspect`. Narrow windows may show the classic submenu. If a label is clipped or a confirmation appears, stop and check the selection rather than guessing a shortcut.

Read `Skills`, `Components` and `Missing` together. In this example, `alpha` has **0 skills, 0 components and 3 missing files**. This describes the saved snapshot, not the current installation. A successful integrity check alone does not establish trust.

Press **q** at the main list to quit. Inspection needs no export, copy, import, deletion or live comparison. For those separate operations, see the [maintenance guide](CMD_MAINTENANCE.md#persona-manager).
