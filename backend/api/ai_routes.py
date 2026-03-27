from flask import Blueprint, request, jsonify
from services.ai_service import get_ai_response
from database import get_db, rows_to_dicts

ai_bp = Blueprint('ai', __name__)


def run_select_query(query):
    normalized = (query or '').strip().rstrip(';')
    if not normalized:
        raise ValueError('No SQL query provided')

    if not normalized.upper().startswith('SELECT'):
        raise ValueError('Only SELECT queries are allowed for security reasons.')

    conn = get_db()
    try:
        cursor = conn.execute(normalized)
        rows = cursor.fetchall()
        columns = [description[0] for description in cursor.description] if cursor.description else []
        return {
            'columns': columns,
            'rows': rows_to_dicts(rows)
        }
    finally:
        conn.close()


@ai_bp.route('/ai/chat', methods=['POST'])
def ai_chat():
    data = request.json or {}
    messages = data.get('messages', [])

    if not messages:
        return jsonify({'error': 'No messages provided'}), 400

    try:
        result = get_ai_response(messages)
        sql_query = result.get('sql_query')

        if result.get('intent') == 'sql_generation' and sql_query:
            try:
                result['mode'] = 'sql_result'
                result['sql_result'] = run_select_query(sql_query)
            except Exception as sql_error:
                result['mode'] = 'sql_error'
                result['sql_error'] = str(sql_error)

        return jsonify(result)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@ai_bp.route('/sql/execute', methods=['POST'])
def execute_sql():
    data = request.json or {}
    query = data.get('query', '')

    try:
        return jsonify(run_select_query(query)), 200
    except ValueError as e:
        status = 403 if 'Only SELECT' in str(e) else 400
        return jsonify({'error': str(e)}), status
    except Exception as e:
        return jsonify({'error': str(e)}), 400
