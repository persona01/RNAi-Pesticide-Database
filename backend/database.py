import sqlite3
import functools
from config import DB_PATH

def get_db():
    """获取数据库连接"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # 使查询结果可按列名访问
    return conn

def rows_to_dicts(rows):
    """将 sqlite3.Row 列表转换为字典列表"""
    return [dict(row) for row in rows]

# --- 全局模糊搜索缓存 ---
# 使用 lru_cache 限制缓存大小，防止内存泄漏 (最多缓存128个列组合)
@functools.lru_cache(maxsize=128)
def _get_fuzzy_cache_data(table, field):
    """内部函数，不绑定 conn 以支持 lru_cache hash"""
    conn = get_db()
    try:
        rows = conn.execute(
            f'SELECT row_id, "{field}" FROM {table} WHERE "{field}" IS NOT NULL AND "{field}" != ""'
        ).fetchall()
        
        unique_vals_map = {}
        for row in rows:
            row_id = row[0]
            val = str(row[1])
            if val not in unique_vals_map:
                unique_vals_map[val] = []
            unique_vals_map[val].append(row_id)
            
        return {
            'unique_vals': list(unique_vals_map.keys()),
            'val_to_ids': unique_vals_map
        }
    finally:
        conn.close()

def get_fuzzy_cache(conn, table, field):
    """获取表字段的唯一值列表和 ID 映射缓存，避免频繁查库"""
    return _get_fuzzy_cache_data(table, field)
