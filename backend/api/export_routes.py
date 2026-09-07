import io
import zipfile
import csv
import json
import pandas as pd
from flask import Blueprint, request, jsonify, send_file, Response, stream_with_context
from config import VALID_TABLES
from database import get_db
from services.data_exposure_policy import data_exposure_lock_enabled, safe_error_message

export_bp = Blueprint('export', __name__)


def _build_search_clause(all_columns, q, column):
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

    return where_clause, params


def _build_filter_clause(all_columns, filters):
    if not isinstance(filters, dict):
        return '', []

    clauses = []
    params = []

    for column, values in filters.items():
        if column not in all_columns or column == 'row_id':
            continue

        if not isinstance(values, list):
            values = [values]

        cleaned_values = [
            str(value).strip()
            for value in values
            if value is not None and str(value).strip() != ''
        ]

        if not cleaned_values:
            continue

        placeholders = ', '.join(['?'] * len(cleaned_values))
        clauses.append(f'"{column}" IN ({placeholders})')
        params.extend(cleaned_values)

    if not clauses:
        return '', []

    return ' AND '.join(f'({clause})' for clause in clauses), params


def _apply_download_headers(response):
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Accel-Buffering'] = 'no'
    return response

@export_bp.route('/download/all', methods=['GET'])
def download_all_csv():
    """将整个数据库导出?CSV 并打包为 ZIP 下载"""
    if data_exposure_lock_enabled():
        return jsonify({'error': 'Downloads are disabled in production.'}), 403

    conn = get_db()
    try:
        memory_file = io.BytesIO()
        
        with zipfile.ZipFile(memory_file, 'w', zipfile.ZIP_DEFLATED) as zf:
            for table in VALID_TABLES:
                cursor = conn.execute(f'SELECT * FROM {table}')
                
                first_row = cursor.fetchone()
                if not first_row:
                    continue
                
                columns = [description[0] for description in cursor.description]
                
                with zf.open(f"{table}.csv", "w") as f:
                    f.write('\uFEFF'.encode('utf-8'))
                    text_f = io.TextIOWrapper(f, encoding='utf-8', newline='')
                    writer = csv.writer(text_f)
                    
                    writer.writerow(columns)
                    writer.writerow(list(first_row))
                    
                    while True:
                        rows = cursor.fetchmany(5000)
                        if not rows:
                            break
                        for row in rows:
                            writer.writerow(list(row))
                    text_f.flush()
        
        memory_file.seek(0)
        
        response = send_file(
            memory_file,
            mimetype='application/zip',
            as_attachment=True,
            download_name='RNAi_Database_Full_Export.zip'
        )
        return _apply_download_headers(response)
    except Exception as e:
        return jsonify({'error': safe_error_message(e)}), 500
    finally:
        conn.close()

@export_bp.route('/download/<table_name>/<fmt>', methods=['GET'])
def download_table(table_name, fmt):
    """
    下载指定表的数据
    """
    if data_exposure_lock_enabled():
        return jsonify({'error': 'Downloads are disabled in production.'}), 403

    if table_name not in VALID_TABLES:
        return jsonify({'error': f'Invalid table: {table_name}'}), 400
    
    if fmt not in ['csv', 'xlsx', 'zip']:
        return jsonify({'error': f'Invalid format: {fmt}'}), 400

    q = request.args.get('q', '').strip()
    column = request.args.get('column', '').strip()
    sort_by = request.args.get('sort_by', '').strip()
    sort_order = request.args.get('sort_order', 'asc').strip().upper()
    filters_raw = request.args.get('filters', '').strip()

    if sort_order not in ['ASC', 'DESC']:
        sort_order = 'ASC'

    try:
        filters = json.loads(filters_raw) if filters_raw else {}
    except json.JSONDecodeError:
        filters = {}

    if fmt == 'csv':
        def generate_csv():
            conn = get_db()
            try:
                cursor = conn.execute(f'PRAGMA table_info({table_name})')
                all_columns = [row['name'] for row in cursor.fetchall()]

                where_parts = []
                params = []

                search_clause, search_params = _build_search_clause(all_columns, q, column)
                if search_clause:
                    where_parts.append(search_clause.replace('WHERE ', '', 1))
                    params.extend(search_params)

                filter_clause, filter_params = _build_filter_clause(all_columns, filters)
                if filter_clause:
                    where_parts.append(filter_clause)
                    params.extend(filter_params)

                where_clause = f'WHERE {" AND ".join(where_parts)}' if where_parts else ''

                order_clause = 'ORDER BY row_id ASC'
                if sort_by and sort_by in all_columns:
                    order_clause = f'ORDER BY "{sort_by}" COLLATE NOCASE {sort_order}, row_id ASC'

                query = f'SELECT * FROM {table_name} {where_clause} {order_clause}'
                cursor = conn.execute(query, params)
                columns = [col[0] for col in cursor.description if col[0] != 'row_id']
                id_idx = [i for i, col in enumerate(cursor.description) if col[0] == 'row_id']
                ignore_idx = id_idx[0] if id_idx else -1

                yield '\ufeff'.encode('utf-8')

                buffer = io.StringIO()
                writer = csv.writer(buffer)

                writer.writerow(columns)
                chunk = buffer.getvalue()
                if chunk:
                    yield chunk.encode('utf-8')
                buffer.seek(0)
                buffer.truncate(0)

                while True:
                    rows = cursor.fetchmany(5000)
                    if not rows:
                        break
                    for row in rows:
                        if ignore_idx >= 0:
                            writer.writerow([x for i, x in enumerate(row) if i != ignore_idx])
                        else:
                            writer.writerow(list(row))
                    chunk = buffer.getvalue()
                    if chunk:
                        yield chunk.encode('utf-8')
                    buffer.seek(0)
                    buffer.truncate(0)
            finally:
                conn.close()

        response = Response(
            stream_with_context(generate_csv()),
            mimetype='text/csv',
        )
        response.headers['Content-Disposition'] = f'attachment; filename={table_name}_data.csv'
        return _apply_download_headers(response)

    conn = get_db()
    try:
        cursor = conn.execute(f'PRAGMA table_info({table_name})')
        all_columns = [row['name'] for row in cursor.fetchall()]

        where_parts = []
        params = []

        search_clause, search_params = _build_search_clause(all_columns, q, column)
        if search_clause:
            where_parts.append(search_clause.replace('WHERE ', '', 1))
            params.extend(search_params)

        filter_clause, filter_params = _build_filter_clause(all_columns, filters)
        if filter_clause:
            where_parts.append(filter_clause)
            params.extend(filter_params)

        where_clause = f'WHERE {" AND ".join(where_parts)}' if where_parts else ''

        order_clause = 'ORDER BY row_id ASC'
        if sort_by and sort_by in all_columns:
            order_clause = f'ORDER BY "{sort_by}" COLLATE NOCASE {sort_order}, row_id ASC'

        query = f'SELECT * FROM {table_name} {where_clause} {order_clause}'
        output = io.BytesIO()
        mimetype = ''
        filename = f"{table_name}_data.{fmt}"

        if fmt == 'xlsx':
            df = pd.read_sql_query(query, conn, params=params)
            if 'row_id' in df.columns:
                df = df.drop(columns=['row_id'])
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df.to_excel(writer, index=False, sheet_name=table_name.upper())
            mimetype = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            
        elif fmt == 'zip':
            with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as zf:
                cursor = conn.execute(query, params)
                columns = [col[0] for col in cursor.description if col[0] != 'row_id']
                id_idx = [i for i, col in enumerate(cursor.description) if col[0] == 'row_id']
                ignore_idx = id_idx[0] if id_idx else -1

                with zf.open(f"{table_name}.csv", "w") as f:
                    f.write('\uFEFF'.encode('utf-8'))
                    text_f = io.TextIOWrapper(f, encoding='utf-8', newline='')
                    writer = csv.writer(text_f)
                    writer.writerow(columns)
                    
                    while True:
                        rows = cursor.fetchmany(5000)
                        if not rows:
                            break
                        for row in rows:
                            if ignore_idx >= 0:
                                writer.writerow([x for i, x in enumerate(row) if i != ignore_idx])
                            else:
                                writer.writerow(list(row))
                    text_f.flush()
                    
            mimetype = 'application/zip'
            filename = f"{table_name}_data.zip"

        output.seek(0)
        response = send_file(
            output,
            mimetype=mimetype,
            as_attachment=True,
            download_name=filename
        )
        return _apply_download_headers(response)
    except Exception as e:
        return jsonify({'error': safe_error_message(e)}), 500
    finally:
        conn.close()
