import sqlite3
import pandas as pd
import json
import os
import sys

# Get backend dir
current_dir = os.path.dirname(os.path.abspath(__file__))
backend_dir = os.path.abspath(os.path.join(current_dir, "../.."))
sys.path.append(backend_dir)

from config import DB_PATH, INSPECT_DB_PATH

def upload_data(input_file):
    if not os.path.exists(input_file):
        print(f"File not found: {input_file}")
        return
        
    if not os.path.exists(INSPECT_DB_PATH):
        print(f"Inspect db not found at {INSPECT_DB_PATH}.")
        return

    df = pd.read_csv(input_file)
    df.fillna("", inplace=True) # handle NaNs
    
    rnai_conn = sqlite3.connect(DB_PATH)
    inspect_conn = sqlite3.connect(INSPECT_DB_PATH)
    
    success_count = 0
    submissions_processed = set()
    
    for category, group in df.groupby('__category'):
        cat_str = category.lower()
        
        # Determine prefix and max ID logic
        last_id_row = rnai_conn.execute(
            f'SELECT "ID" FROM {cat_str} WHERE "ID" IS NOT NULL ORDER BY length("ID") DESC, "ID" DESC LIMIT 1'
        ).fetchone()
        
        prefix = f"RNAI_{cat_str.upper()}_"
        start_num = 1
        if last_id_row:
            last_id_str = str(last_id_row[0])
            import re
            nums = re.findall(r'\d+', last_id_str)
            if nums:
                start_num = int(nums[-1]) + 1
                
        max_row_id_res = rnai_conn.execute(f'SELECT MAX(row_id) FROM {cat_str}').fetchone()
        next_row_id = (max_row_id_res[0] or 0) + 1
        
        for index, row in group.iterrows():
            sub_id = row['__submission_id']
            rec_idx = row['__record_index']
            
            submissions_processed.add(int(sub_id))
            
            # Reconstruct the record
            db_record = {}
            for col in df.columns:
                if not col.startswith("__") and col != "row_id":
                    db_record[col] = row[col]
                    
            # Generate ID and row_id
            db_record["ID"] = f"{prefix}{start_num:05d}"
            db_record["row_id"] = next_row_id
            
            start_num += 1
            next_row_id += 1
            
            columns = ", ".join([f'"{k}"' for k in db_record.keys()])
            placeholders = ", ".join(["?" for _ in db_record])
            values = list(db_record.values())
            
            sql = f'INSERT INTO {cat_str} ({columns}) VALUES ({placeholders})'
            try:
                rnai_conn.execute(sql, values)
                success_count += 1
                
                # Log success in inspect_logs
                inspect_conn.execute('''
                    INSERT INTO inspect_logs (submission_id, action, operator, detail)
                    VALUES (?, 'import', 'admin', 'Record imported to RNAi.db')
                ''', (int(sub_id),))
                
            except Exception as e:
                print(f"Error inserting record for submission {sub_id}: {e}")
                
    # Update submission status
    for sub_id in submissions_processed:
        inspect_conn.execute(
            "UPDATE inspect_submissions SET status = 'imported', updated_at = CURRENT_TIMESTAMP, reviewed_at = CURRENT_TIMESTAMP WHERE id = ?",
            (sub_id,)
        )
        
    rnai_conn.commit()
    inspect_conn.commit()
    rnai_conn.close()
    inspect_conn.close()
    
    print(f"Successfully uploaded {success_count} records to RNAi.db and updated inspect.db statuses.")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Upload reviewed inspect.db data to RNAi.db")
    parser.add_argument("input", help="Input CSV file path")
    args = parser.parse_args()
    
    upload_data(args.input)
