import pandas as pd
import sqlite3
import re
import os

# 路径配置
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'rnai.db')
CSV_PATH = os.path.join(BASE_DIR, 'zoteroData.csv')

def normalize_ref(text):
    if pd.isna(text) or not isinstance(text, str):
        return ""
    text = re.sub(r'<i>', '', text, flags=re.IGNORECASE)
    return re.sub(r'[^a-z0-9]', '', text.lower())[:25]

def main():
    print(f"Loading CSV: {CSV_PATH}")
    # 尝试读取 CSV
    try:
        df_csv = pd.read_csv(CSV_PATH, encoding='utf-8')
    except Exception:
        df_csv = pd.read_csv(CSV_PATH, encoding='gb18030')
        
    print(f"Loaded {len(df_csv)} rows from articlesearch.csv")
    
    # 构建 字典：标准化 Reference -> (DOI, SourceRef)
    df_csv['source_ref'] = df_csv['Title']
    df_csv['norm_ref'] = df_csv['Title'].apply(normalize_ref)
    doi_map = {}
    for _, row in df_csv.iterrows():
        n_ref = row['norm_ref']
        if n_ref and n_ref not in doi_map:
            # 存储 DOI 和 原始引用文本
            doi_map[n_ref] = (str(row['DOI']).strip(), str(row['source_ref']).strip())
            
    print(f"Built mapping for {len(doi_map)} unique normalized references.")

    # 建立数据库连接
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    tables = ['sigs', 'higs', 'migs', 'vigs', 'others']
    
    unmatched_refs = set()
    total_db_refs = 0
    total_matched = 0
    
    for table in tables:
        print(f"\nProcessing table: {table}")
        
        # 1. 检查是否存在 DOI 列，不存在则添加
        columns = [info[1] for info in cursor.execute(f"PRAGMA table_info({table})").fetchall()]
        if 'DOI' not in columns:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN DOI TEXT")
            print(f"  [+] Added 'DOI' column to table {table}")
            
        # 2. 读取所有 Reference 数据用于匹配
        cursor.execute(f"SELECT row_id, Reference FROM {table}")
        rows = cursor.fetchall()
        
        updates = []
        for row_id, ref in rows:
            if not ref or str(ref).strip() == 'nan':
                continue
                
            total_db_refs += 1
            n_ref = normalize_ref(ref)
            
            # 3. 匹配并准备更新 (同时更新 DOI 和 Reference)
            if n_ref in doi_map:
                doi_val, source_ref = doi_map[n_ref]
                # 参数顺序: DOI, Reference, row_id
                updates.append((doi_val, source_ref, row_id))
                total_matched += 1
            else:
                unmatched_refs.add(ref)
                
        # 4. 批量执行更新
        if updates:
            cursor.executemany(f"UPDATE {table} SET DOI = ?, Reference = ? WHERE row_id = ?", updates)
            print(f"  [v] Updated {len(updates)} rows in {table}")
            
    conn.commit()
    conn.close()
    
    print("\n" + "="*40)
    print(" STATISTICS ")
    print("="*40)
    print(f"Total non-empty References in RNAi.db: {total_db_refs}")
    print(f"Successfully matched and updated DOIs: {total_matched}")
    print(f"Unique References in DB NOT found in CSV: {len(unmatched_refs)}")
    
    # 将缺失的 Reference 保存到日志中
    missing_log = os.path.join(BASE_DIR, 'missing_references.txt')
    with open(missing_log, 'w', encoding='utf-8') as f:
        f.write("此文件列出了 RNAi.db 中未能与 articlesearch.csv 匹配的 Reference：\n\n")
        for r in sorted(list(unmatched_refs)):
            f.write(r + '\n')
    print(f"\nAll missing references have been logged to: {missing_log}")

if __name__ == '__main__':
    main()
