import os
import tempfile
import hashlib
import json
from flask import Blueprint, request, jsonify
from werkzeug.utils import secure_filename
from scripts.rag_extractor import LlamaIndexRagExtractor

document_bp = Blueprint('document', __name__)
extractor = LlamaIndexRagExtractor()

from scripts.db_sync import map_extracted_to_db
from database import get_db
from inspect_db import get_inspect_db
from config import INSPECT_UPLOAD_DIR

@document_bp.route('/save', methods=['POST'])
def save_audited_records():
    """将提取结果及其来源存入数据审查库 inspect.db 等待管理员审核"""
    try:
        data = request.json
        category = data.get('category').lower() # sigs, higs, etc.
        records = data.get('records', [])
        source_file = data.get('source_file', 'unknown')
        file_path = data.get('file_path', '')
        mime_type = data.get('mime_type', 'application/pdf')
        sha256 = data.get('sha256', '')
        
        if not category or not records:
            return jsonify({"error": "Missing category or records"}), 400
            
        conn = get_inspect_db()
        success_count = 0
        try:
            # 1. 插入 submission 记录
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO inspect_submissions (source_file, category, status)
                VALUES (?, ?, 'pending')
            ''', (source_file, category))
            submission_id = cursor.lastrowid
            
            # 2. 插入 files 记录
            cursor.execute('''
                INSERT INTO inspect_files (submission_id, file_name, file_path, mime_type, sha256)
                VALUES (?, ?, ?, ?, ?)
            ''', (submission_id, source_file, file_path, mime_type, sha256))
            
            # 3. 插入 logs 记录
            cursor.execute('''
                INSERT INTO inspect_logs (submission_id, action, operator, detail)
                VALUES (?, 'submit', 'user', 'User submitted extraction results.')
            ''', (submission_id,))
            
            # 4. 插入 extracted records
            for index, record in enumerate(records):
                # We map the record to db fields so admin has fewer things to fix manually later
                # Not generating ID here since it's not the final db
                db_record = map_extracted_to_db(category, record, "")
                db_record.pop("ID", None) # remove dummy ID
                
                cursor.execute('''
                    INSERT INTO inspect_records (submission_id, record_index, raw_extracted_json, mapped_db_json)
                    VALUES (?, ?, ?, ?)
                ''', (submission_id, index, json.dumps(record, ensure_ascii=False), json.dumps(db_record, ensure_ascii=False)))
                success_count += 1
                
            conn.commit()
            return jsonify({
                "message": f"Successfully buffered {success_count} records pending admin review",
                "count": success_count,
                "submission_id": submission_id
            })
        except Exception as e:
            conn.rollback()
            return jsonify({"error": f"Database error: {str(e)}"}), 500
        finally:
            conn.close()
            
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@document_bp.route('/extract', methods=['POST'])
def extract_data_from_pdf():
    if 'file' not in request.files:
        return jsonify({"error": "No file part in the request"}), 400
        
    file = request.files['file']
    if file.filename == '':
        return jsonify({"error": "No selected file"}), 400
        
    if file and file.filename.endswith('.pdf'):
        filename = secure_filename(file.filename)
        import uuid
        unique_filename = f"{uuid.uuid4().hex}_{filename}"
        saved_path = os.path.join(INSPECT_UPLOAD_DIR, unique_filename)
        
        try:
            file.save(saved_path)
            
            # Compute sha256
            sha256_hash = hashlib.sha256()
            with open(saved_path, "rb") as f:
                for byte_block in iter(lambda: f.read(4096), b""):
                    sha256_hash.update(byte_block)
            file_sha256 = sha256_hash.hexdigest()
                
            # Run the extraction pipeline
            result = extractor.process_pdf(saved_path)
            
            # Inject metadata
            result["source_file"] = filename
            result["file_path"] = saved_path
            result["mime_type"] = "application/pdf"
            result["sha256"] = file_sha256
            
            return jsonify({
                "message": "Extraction successful",
                "data": result
            })
            
        except Exception as e:
            # If extraction fails, we could delete the file, but maybe we want to log it?
            # For now, delete on fail to prevent junk accumulation
            if os.path.exists(saved_path):
                os.remove(saved_path)
            return jsonify({"error": str(e)}), 500
                
    return jsonify({"error": "Invalid file format, only PDF is allowed"}), 400
