from flask import Blueprint, request, jsonify
from config import VALID_TABLES
from database import get_db, rows_to_dicts

data_bp = Blueprint('data', __name__)

@data_bp.route('/<table>', methods=['GET'])
def get_table_data(table):
    """获取表数据（支持分页和搜索）"""
    if table not in VALID_TABLES:
        return jsonify({'error': f'Invalid table: {table}'}), 400

    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 20, type=int)
    q = request.args.get('q', '').strip()
    column = request.args.get('column', '').strip()

    conn = get_db()
    try:
        cursor = conn.execute(f'PRAGMA table_info({table})')
        all_columns = [row['name'] for row in cursor.fetchall()]

        where_clause = ''
        params = []

        if q:
            if column and column in all_columns:
                where_clause = f'WHERE "{column}" LIKE ?'
                params = [f'%{q}%']
            else:
                conditions = [f'"{col}" LIKE ?' for col in all_columns if col != 'row_id']
                where_clause = 'WHERE ' + ' OR '.join(conditions)
                params = [f'%{q}%'] * len(conditions)

        count_sql = f'SELECT COUNT(*) as cnt FROM {table} {where_clause}'
        total = conn.execute(count_sql, params).fetchone()['cnt']

        if per_page == 0:
            data_sql = f'SELECT * FROM {table} {where_clause} ORDER BY row_id'
            rows = conn.execute(data_sql, params).fetchall()
            result_page = 1
            result_per_page = total
        else:
            offset = (page - 1) * per_page
            data_sql = f'SELECT * FROM {table} {where_clause} ORDER BY row_id LIMIT ? OFFSET ?'
            rows = conn.execute(data_sql, params + [per_page, offset]).fetchall()
            result_page = page
            result_per_page = per_page

        return jsonify({
            'data': rows_to_dicts(rows),
            'total': total,
            'page': result_page,
            'per_page': result_per_page,
        })
    finally:
        conn.close()

@data_bp.route('/<table>/<int:row_id>', methods=['GET'])
def get_record(table, row_id):
    """获取单条记录"""
    if table not in VALID_TABLES:
        return jsonify({'error': f'Invalid table: {table}'}), 400

    conn = get_db()
    try:
        row = conn.execute(
            f'SELECT * FROM {table} WHERE row_id = ?', [row_id]
        ).fetchone()

        if row is None:
            return jsonify({'error': 'Record not found'}), 404

        return jsonify({'data': dict(row)})
    finally:
        conn.close()
