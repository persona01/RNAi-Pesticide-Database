from __future__ import annotations

from sql_utils import quote_identifier


def get_table_data_version(conn, table: str) -> str:
    row = conn.execute(
        f"""
        SELECT COUNT(*) AS row_count,
               COALESCE(MIN({quote_identifier("row_id")}), '0') AS min_row_id,
               COALESCE(MAX({quote_identifier("row_id")}), '0') AS max_row_id
        FROM {quote_identifier(table)}
        """
    ).fetchone()
    return f"{row['row_count']}:{row['min_row_id']}:{row['max_row_id']}"
