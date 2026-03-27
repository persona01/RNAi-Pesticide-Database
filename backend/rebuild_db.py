import sqlite3
import pandas as pd
import os

db_path = 'rnai.db'
data_dir = '../public/data'
tables = ['SIGS', 'HIGS', 'MIGS', 'VIGS', 'OTHERS']

conn = sqlite3.connect(db_path)

for table in tables:
    csv_file = os.path.join(data_dir, f"{table}.csv")
    if os.path.exists(csv_file):
        try:
            # The source CSVs are GB18030-encoded. Reading them as Latin-1
            # produces mojibake such as Î± / Î² in the database.
            df = pd.read_csv(csv_file, encoding='gb18030')
        except UnicodeDecodeError:
            df = pd.read_csv(csv_file, encoding='utf-8-sig')
        # Preserve the app's existing zero-based row_id convention.
        df.insert(0, 'row_id', range(len(df)))
        df.to_sql(table.lower(), conn, if_exists='replace', index=False)
        print(f"Restored {table.lower()} with {len(df)} records.")
    else:
        print(f"Warning: CSV file not found for {table}: {csv_file}")

conn.close()
print("Database restoration complete.")
