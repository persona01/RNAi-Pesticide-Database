import sqlite3
import pandas as pd
import os

db_path = 'rnai.db'
data_dir = '../public/data'
update_files = {
    'sigs': 'SIGS_update_1.csv',
    'higs': 'HIGS_update_1.csv',
    'migs': 'MIGS_update_1.csv',
    'others': 'OTHERS_update_1.csv'
}

# Mapping common column name variations from CSV to Database
column_mapping = {
    'RNA Pesticide Sequence': 'RNA Sequence',
    'RNA Pesticide Sequence ': 'RNA Sequence',
    'dsRNA Sequence': 'RNA Sequence', # For others if needed, but schema says dsRNA Sequence
    'Accession/Gene symbol': 'Accession',
    'Reference Title': 'Reference',
    'doi': 'DOI',
    'DOI/PMID': 'DOI', # Some files might have this
}

# The database schema for 'others' uses 'dsRNA Sequence' instead of 'RNA Sequence'
# Let's adjust based on table
specific_mappings = {
    'others': {
        'RNA Pesticide Sequence': 'dsRNA Sequence',
        'RNA Pesticide Sequence ': 'dsRNA Sequence',
    }
}

def generate_id(table_name, count):
    # Format: RNAI_SIGS_XXXXX
    return f"RNAI_{table_name.upper()}_{count:05d}"

def update_database():
    if not os.path.exists(db_path):
        print(f"Error: Database {db_path} not found.")
        return

    conn = sqlite3.connect(db_path)
    
    for table, filename in update_files.items():
        csv_path = os.path.join(data_dir, filename)
        if not os.path.exists(csv_path):
            print(f"Warning: Update file {csv_path} not found skipping.")
            continue
        
        print(f"Processing {table} from {filename}...")
        
        try:
            df = pd.read_csv(csv_path, encoding='gb18030')
        except UnicodeDecodeError:
            df = pd.read_csv(csv_path, encoding='utf-8-sig')
        
        # 1. Clean up column names (strip whitespace)
        df.columns = [col.strip() for col in df.columns]
        
        # 2. Handle the "RNAi Efficiency on Phenotype" column with long suffix
        for col in df.columns:
            if "RNAi Efficiency on Phenotype" in col:
                df.rename(columns={col: "RNAi Efficiency on Phenotype"}, inplace=True)
        
        # 3. Apply global mapping
        df.rename(columns=column_mapping, inplace=True)
        
        # 4. Apply specific mappings for this table
        if table in specific_mappings:
            df.rename(columns=specific_mappings[table], inplace=True)
            
        # 5. Get current max row_id and last record's number for ID generation
        cursor = conn.cursor()
        cursor.execute(f"SELECT COUNT(*), MAX(row_id) FROM {table}")
        count, max_row_id = cursor.fetchone()
        if max_row_id is None:
            max_row_id = 0
            
        # 6. Generate IDs and row_ids
        new_records = []
        for i, row in df.iterrows():
            new_row_id = max_row_id + i + 1
            new_id = generate_id(table, count + i + 1)
            
            # Map row data to database columns
            # We need to make sure we only include columns that exist in the database
            cursor.execute(f"PRAGMA table_info({table})")
            db_cols = [info[1] for info in cursor.fetchall()]
            
            record = {}
            for db_col in db_cols:
                if db_col == 'row_id':
                    record[db_col] = new_row_id
                elif db_col == 'ID':
                    record[db_col] = new_id
                elif db_col in df.columns:
                    record[db_col] = row[db_col]
                else:
                    record[db_col] = None
            new_records.append(record)
        
        # 7. Insert into database
        if new_records:
            new_df = pd.DataFrame(new_records)
            new_df.to_sql(table, conn, if_exists='append', index=False)
            print(f"Successfully added {len(new_records)} records to {table}.")
        else:
            print(f"No records found in {filename}.")
            
    conn.commit()
    conn.close()
    print("Database update complete.")

if __name__ == "__main__":
    update_database()
