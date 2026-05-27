# SQL Generation Rules

1. Output exactly one SQLite `SELECT` statement inside a single ```sql code block.
2. Do not include explanations, assumptions, comments, or any prose outside the SQL code block.
3. If the user asks multiple sub-questions in one request, combine them into one result set with `UNION ALL`, or one `SELECT` that returns one row per sub-question.
4. If the user asks about the whole database, all tables, or a cross-table comparison, query across the relevant tables rather than only one table.
5. Never output multiple separate SQL statements.

## Multi-question example

**Q**: How many SIGS records are there, and how many HIGS records are there?

**SQL**:
```sql
SELECT 'SIGS' AS category, COUNT(*) AS total_count FROM sigs
UNION ALL
SELECT 'HIGS' AS category, COUNT(*) AS total_count FROM higs;
```

## Dataset plus species example

**Q**: How many SIGS records are there for Myzus?

**SQL**:
```sql
SELECT COUNT(*) AS total_count
FROM sigs
WHERE "Target Pest" LIKE '%Myzus%';
```

## Whole-database example

**Q**: How many records are there in the whole database?

**SQL**:
```sql
SELECT 'sigs' AS "Table", COUNT(*) AS cnt FROM sigs
UNION ALL SELECT 'higs', COUNT(*) FROM higs
UNION ALL SELECT 'migs', COUNT(*) FROM migs
UNION ALL SELECT 'vigs', COUNT(*) FROM vigs
UNION ALL SELECT 'others', COUNT(*) FROM others;
```
