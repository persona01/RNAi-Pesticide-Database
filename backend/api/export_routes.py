import io
import zipfile
import csv
import pandas as pd
from flask import Blueprint, request, jsonify, send_file
from config import VALID_TABLES
from database import get_db

export_bp = Blueprint('export', __name__)

@export_bp.route('/download/all', methods=['GET'])
def download_all_csv():
    """将整个数据库导出为 CSV 并打包为 ZIP 下载"""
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
        
        return send_file(
            memory_file,
            mimetype='application/zip',
            as_attachment=True,
            download_name='RNAi_Database_Full_Export.zip'
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()

@export_bp.route('/download/<table_name>/<fmt>', methods=['GET'])
def download_table(table_name, fmt):
    """
    下载指定表的数据
    """
    if table_name not in VALID_TABLES:
        return jsonify({'error': f'Invalid table: {table_name}'}), 400
    
    if fmt not in ['csv', 'xlsx', 'zip']:
        return jsonify({'error': f'Invalid format: {fmt}'}), 400

    conn = get_db()
    try:
        query = f'SELECT * FROM {table_name}'
        output = io.BytesIO()
        mimetype = ''
        filename = f"{table_name}_data.{fmt}"

        if fmt == 'csv':
            output.write('\uFEFF'.encode('utf-8-sig'))
            text_f = io.TextIOWrapper(output, encoding='utf-8', newline='', write_through=True)
            writer = csv.writer(text_f)
            
            cursor = conn.execute(query)
            columns = [col[0] for col in cursor.description if col[0] != 'row_id']
            id_idx = [i for i, col in enumerate(cursor.description) if col[0] == 'row_id']
            ignore_idx = id_idx[0] if id_idx else -1
            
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
                        
            mimetype = 'text/csv'
        
        elif fmt == 'xlsx':
            df = pd.read_sql_query(query, conn)
            if 'row_id' in df.columns:
                df = df.drop(columns=['row_id'])
            with pd.ExcelWriter(output, engine='openpyxl') as writer:
                df.to_excel(writer, index=False, sheet_name=table_name.upper())
            mimetype = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
            
        elif fmt == 'zip':
            with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as zf:
                cursor = conn.execute(query)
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
        return send_file(
            output,
            mimetype=mimetype,
            as_attachment=True,
            download_name=filename
        )
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()
