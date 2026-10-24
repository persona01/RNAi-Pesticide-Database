# Project Instructions

## Test execution

- Unless the user explicitly requests a full suite, stage acceptance, or release gate, run only the test group directly related to the current change.
- Run backend tests through `python scripts/testing/test_router.py --group-id <ID>` and use the registered IDs in `tests/test_groups.json`.
- Combine groups only when a change crosses module boundaries. Add a `*_postgres` group only for database-semantic changes.
- Do not run `backend_all`, an unrestricted backend pytest command, or another full-suite command by default.
- If no registered group covers the changed module, register a stable group ID before running the tests.
- Report the selected group IDs, database groups, result, and exit code. State the scoped coverage when a full suite was not run.

`CONTEXT.md` contains the project's domain and architecture context. Read it when a task depends on those concepts; treat this file as the project-level execution policy.
