"""
CSV → SQLite 导入脚本
读取 public/data/ 下的 5 个 CSV 文件，导入到 SQLite 数据库
"""
import os
import sqlite3
import pandas as pd

# 路径配置
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_DIR = os.path.join(BASE_DIR, '..', 'public', 'data')
DB_PATH = os.path.join(BASE_DIR, 'rnai.db')

# CSV 文件 → 表名 映射
TABLE_MAP = {
    'SIGS.csv': 'sigs',
    'HIGS.csv': 'higs',
    'MIGS.csv': 'migs',
    'VIGS.csv': 'vigs',
    'OTHERS.csv': 'others',
}


def clean_column_names(df):
    """清理列名：去除 BOM、首尾空格"""
    df.columns = [col.lstrip('\ufeff').strip() for col in df.columns]
    return df


def import_csv_to_db():
    """将所有 CSV 文件导入 SQLite 数据库"""
    # 如果旧数据库存在则删除，确保每次全新导入
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
        print(f"已删除旧数据库: {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)

    for csv_file, table_name in TABLE_MAP.items():
        csv_path = os.path.join(CSV_DIR, csv_file)

        if not os.path.exists(csv_path):
            print(f"[SKIP] file not found: {csv_path}")
            continue

        print(f"Importing {csv_file} -> table '{table_name}' ...")

        # 尝试不同编码读取
        df = None
        for encoding in ['gb18030', 'utf-8-sig', 'utf-8']:
            try:
                df = pd.read_csv(csv_path, encoding=encoding)
                break
            except UnicodeDecodeError:
                continue

        if df is None:
            print(f"  [FAIL] cannot decode {csv_file}, skipped")
            continue

        # 清理列名
        df = clean_column_names(df)

        # 删除完全空的行
        df = df.dropna(how='all')

        # 添加 row_id 列（对应前端的 key 字段）
        df.insert(0, 'row_id', range(len(df)))

        # 写入 SQLite
        df.to_sql(table_name, conn, if_exists='replace', index=False)

        print(f"  [OK] imported {len(df)} rows, {len(df.columns)} columns")
        print(f"    columns: {list(df.columns[:5])}{'...' if len(df.columns) > 5 else ''}")

    conn.close()
    print(f"\n[DONE] Database created: {DB_PATH}")
    print(f"   Size: {os.path.getsize(DB_PATH) / 1024:.1f} KB")


if __name__ == '__main__':
    import_csv_to_db()
