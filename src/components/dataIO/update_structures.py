import sqlite3
import csv
import os

def update_database_structures():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.abspath(os.path.join(base_dir, "..", "..", ".."))
    
    csv_path = os.path.join(project_root, "public", "data", "mRNA_sequence.csv")
    db_path = os.path.join(project_root, "backend", "rnai.db")
    
    if not os.path.exists(csv_path):
        print(f"Error: CSV file not found at {csv_path}")
        return
        
    if not os.path.exists(db_path):
        print(f"Error: Database file not found at {db_path}")
        return

    # 1. 读入 CSV 并创建映射字典
    print(f"Loading mapping data from {csv_path}...")
    structure_map = {}
    try:
        with open(csv_path, 'r', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                rna_id = row.get('ID')
                mfe_structure = row.get('MFE Structure')
                centroid_structure = row.get('Centroid Structure')
                
                if rna_id:
                    structure_map[rna_id] = {
                        'mfe': mfe_structure,
                        'centroid': centroid_structure
                    }
        print(f"Successfully loaded {len(structure_map)} structures from CSV.")
    except Exception as e:
        print(f"Error reading CSV: {e}")
        return

    # 2. 连接数据库并执行更新
    print(f"Connecting to database at {db_path}...")
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        tables = ['sigs', 'higs', 'migs', 'vigs', 'others']
        total_updated = 0
        
        for table in tables:
            print(f"Checking table: {table}")
            
            # 首先确认表里有没有 ID, MFE Secondary Structure, 和 Centroid Secondary Structure 列
            cursor.execute(f"PRAGMA table_info({table})")
            columns = [row[1] for row in cursor.fetchall()]
            
            if 'ID' in columns and 'MFE Secondary Structure' in columns and 'Centroid Secondary Structure' in columns:
                # 获取该表中的所需要的行 ID（加快处理）
                cursor.execute(f'SELECT "ID" FROM {table}')
                db_ids = [row[0] for row in cursor.fetchall() if row[0]]
                
                table_updated = 0
                for rna_id in db_ids:
                    if rna_id in structure_map:
                        data = structure_map[rna_id]
                        mfe = data['mfe']
                        centroid = data['centroid']
                        
                        # 执行更新
                        cursor.execute(
                            f'UPDATE {table} SET "MFE Secondary Structure" = ?, "Centroid Secondary Structure" = ? WHERE "ID" = ?',
                            (mfe, centroid, rna_id)
                        )
                        table_updated += cursor.rowcount
                
                print(f"  Updated {table_updated} rows in '{table}'.")
                total_updated += table_updated
                
                # 每张表处理完提交一次
                conn.commit()
            else:
                print(f"  Warning: Table '{table}' does not have the required columns for updating.")
                
        print(f"\nDone! Successfully updated a total of {total_updated} rows across all tables.")
        
    except Exception as e:
        print(f"Error updating database: {e}")
        conn.rollback()
    finally:
        if 'conn' in locals():
            conn.close()

if __name__ == "__main__":
    update_database_structures()
