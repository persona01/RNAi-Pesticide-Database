import sqlite3
import pandas as pd
import json
import os
import sys

# Get backend dir
current_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.abspath(os.path.join(current_dir, "../.."))
sys.path.append(backend_dir)
from config import INSPECT_DB_PATH

def download_data(output_file="inspect_export.csv"):
    if not os.path.exists(INSPECT_DB_PATH):
        print(f"Inspect db not found at {INSPECT_DB_PATH}. No submissions yet.")
        return

    conn = sqlite3.connect(INSPECT_DB_PATH)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # Query pending submissions
    # Export submission_id, category, record_index, and mapped json fields
    query = """
        SELECT s.id as submission_id, s.category, s.source_file, 
               r.record_index, r.mapped_db_json, r.raw_extracted_json
        FROM inspect_submissions s
        JOIN inspect_records r ON s.id = r.submission_id
        WHERE s.status = 'pending'
    """
    rows = cursor.execute(query).fetchall()
    
    if not rows:
        print("No pending records to download.")
        conn.close()
        return
        
    data = []
    for row in rows:
        mapped = json.loads(row['mapped_db_json'] or "{}")
        # Add metadata for reference and re-upload tracking
        row_dict = {
            "__submission_id": row['submission_id'],
            "__record_index": row['record_index'],
            "__category": row['category'],
            "__source_file": row['source_file']
        }
        # Merge the mapped columns
        for k, v in mapped.items():
            row_dict[k] = v
            
        data.append(row_dict)
        
    df = pd.DataFrame(data)
    df.to_csv(output_file, index=False)
    
    # Update status to downloaded
    for s_id in df['__submission_id'].unique():
        cursor.execute(
            "UPDATE inspect_submissions SET status = 'downloaded', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (int(s_id),)
        )
        cursor.execute('''
            INSERT INTO inspect_logs (submission_id, action, operator, detail)
            VALUES (?, 'download', 'admin', 'Exported data for review')
        ''', (int(s_id),))

    conn.commit()
    conn.close()
    print(f"Exported {len(df)} records to {output_file} and updated status to 'downloaded'.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Download inspect.db data for review")
    parser.add_argument("--output", default="inspect_export.csv", help="Output file path (default: inspect_export.csv)")
    args = parser.parse_args()
    
    download_data(args.output)
