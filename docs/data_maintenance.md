# RNAi Data Maintenance Guide

This guide documents the supported PostgreSQL-era maintenance workflow for the RNAi backend. Legacy SQLite maintenance scripts have been removed and must not be used.

## Scope

Use this guide for:

- PostgreSQL backups before a maintenance change
- One-time migration from the legacy SQLite source into PostgreSQL
- PostgreSQL-side verification after migration or manual data maintenance
- Reviewed SQL patching for routine data corrections

Do not use this guide to overwrite production with a local `.db` file. The online runtime database is PostgreSQL.

## 1. Prerequisites

- Docker containers are running: `rnai-backend`, `rnai-postgres`
- Backend environment variables are loaded correctly
- The operator has a reviewed SQL change or reviewed source data

## 2. Backup PostgreSQL Before Changes

Create a logical backup before any destructive or bulk operation:

```powershell
docker exec rnai-postgres pg_dump -U postgres rnai_prod > rnai_prod_backup.sql
```

If you need a compressed custom-format backup:

```powershell
docker exec rnai-postgres pg_dump -U postgres -Fc rnai_prod > rnai_prod_backup.dump
```

## 3. One-Time Migration From Legacy SQLite

Use the retained migration script only when you intentionally need to copy from the legacy SQLite source into PostgreSQL:

```powershell
C:\Users\Administrator\.conda\envs\rnai\python.exe backend\scripts\migrate_rnai_sqlite_to_postgres.py --truncate-target
```

Notes:

- The script creates missing PostgreSQL tables but does not drop them.
- `--truncate-target` is destructive for the target tables and should only be used after a backup.

## 4. Verify PostgreSQL After Migration

Run the retained verification script after migration or after a large reviewed patch:

```powershell
C:\Users\Administrator\.conda\envs\rnai\python.exe backend\scripts\verify_rnai_postgres_migration.py
```

This script compares the retained SQLite migration source with PostgreSQL counts, samples, constraints, and indexes.

## 5. Apply Reviewed PostgreSQL Patches

Routine maintenance is now SQL-first. Prepare a reviewed SQL patch and execute it directly against PostgreSQL inside a transaction.

Example:

```powershell
docker exec -i rnai-postgres psql -U postgres -d rnai_prod < reviewed_patch.sql
```

Recommended practice:

- Load new source data into a staging table first
- Review row counts and spot-check affected records
- Apply explicit `INSERT`, `UPDATE`, or `DELETE` statements
- Re-run verification and API smoke checks after the patch

## 6. Apply Retained Schema Migrations

When a retained PostgreSQL schema migration is needed, apply it explicitly:

```powershell
docker exec -i rnai-postgres psql -U postgres -d rnai_prod < backend/migrations/001_entity_normalization.sql
```

## 7. Validate The Running Application

After a migration or reviewed patch, confirm the backend still serves expected routes:

```powershell
docker ps --format "table {{.Names}}\t{{.Status}}"
```

Recommended smoke checks:

- `GET /api/auth/me`
- `GET /api/sigs?per_page=1`
- `GET /api/download/all`
- `POST /api/ai/chat`

## 8. Deprecated Workflows

The following SQLite-era workflows are no longer supported:

- Importing CSV data directly into `rnai.db`
- Running DOI, taxonomy, order, or null-normalization maintenance against SQLite
- Rebuilding the runtime database from local `.db` files
- Verifying production by replacing the online database file

If those workflows are still needed in the future, implement new PostgreSQL-native commands first and document them here before operational use.
