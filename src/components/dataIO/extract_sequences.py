import sqlite3
import csv
import os

def extract_data():
    # 数据库路径
    base_dir = os.path.dirname(os.path.abspath(__file__))
    # 向上寻找项目根目录，假设该脚本在 src/components/dataIO/
    # 根目录在 ../../../ 
    project_root = os.path.abspath(os.path.join(base_dir, "..", "..", ".."))
    db_path = os.path.join(project_root, "backend", "rnai.db")
    
    # 输出路径
    output_path = "D:\\i_sequence_extraction.csv"
    
    print(f"Connecting to database at: {db_path}")
    
    if not os.path.exists(db_path):
        print(f"Error: Database file not found at {db_path}")
        return

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        tables = ['sigs', 'higs', 'migs', 'vigs', 'others']
        all_data = []
        
        for table in tables:
            print(f"Processing table: {table}")
            try:
                # 检查是否存在所需列
                cursor.execute(f"PRAGMA table_info({table})")
                columns = [row[1] for row in cursor.fetchall()]
                
                if 'ID' in columns and 'mRNA Sequence' in columns:
                    query = f'SELECT "ID", "mRNA Sequence" FROM {table} WHERE "mRNA Sequence" IS NOT NULL AND "mRNA Sequence" != ""'
                    cursor.execute(query)
                    rows = cursor.fetchall()
                    all_data.extend(rows)
                    print(f"  Extracted {len(rows)} rows from {table}")
                else:
                    print(f"  Warning: Table {table} is missing 'ID' or 'mRNA Sequence' columns.")
            except Exception as e:
                print(f"  Error processing table {table}: {e}")
        
        # 写入 CSV
        print(f"Writing {len(all_data)} rows to {output_path}...")
        with open(output_path, mode='w', newline='', encoding='utf-8-sig') as f:
            writer = csv.writer(f)
            writer.writerow(['ID', 'mRNA Sequence'])
            writer.writerows(all_data)
            
        print("Done! Data extracted successfully.")
        
    except Exception as e:
        print(f"Database error: {e}")
    finally:
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    extract_data()
