"""
Flask API entry point for the backend service.
"""

import os

from runtime_env import load_backend_env, validate_required_env

load_backend_env()
validate_required_env()

from flask import Flask
from flask_cors import CORS
from flask_compress import Compress
from werkzeug.exceptions import HTTPException
from database import get_db, initialize_connection_pool

from api.data_routes import data_bp
from api.search_routes import search_bp
from api.stats_routes import stats_bp
from api.sequence_routes import sequence_bp
from api.export_routes import export_bp
from api.ai_routes import ai_bp
from api.ai_article_search_routes import ai_article_search_bp
from api.ai_workbench_routes import ai_workbench_bp
from workers.ai_article_search_worker import start_background_workers as start_ai_article_search_workers
from services.anti_scraping import normalize_cors_origins, register_anti_scraping, validate_production_cors
from services.data_exposure_policy import safe_error_message

app = Flask(__name__)
allowed_origins = normalize_cors_origins(os.getenv("CORS_ALLOWED_ORIGINS", ""))
validate_production_cors(allowed_origins)
CORS(app, origins=allowed_origins or "*")
Compress(app)
register_anti_scraping(app)


@app.errorhandler(Exception)
def handle_unexpected_error(exc):
    if isinstance(exc, HTTPException):
        return {"error": exc.name}, exc.code
    app.logger.exception("Unhandled backend error")
    return {"error": safe_error_message(exc)}, 500

app.register_blueprint(data_bp, url_prefix='/api')
app.register_blueprint(search_bp, url_prefix='/api')
app.register_blueprint(stats_bp, url_prefix='/api')
app.register_blueprint(sequence_bp, url_prefix='/api')
app.register_blueprint(export_bp, url_prefix='/api')
app.register_blueprint(ai_bp, url_prefix='/api')
app.register_blueprint(ai_article_search_bp, url_prefix='/api/AI_article_search')
app.register_blueprint(ai_workbench_bp, url_prefix='/api/ai')


if __name__ == '__main__':
    try:
        initialize_connection_pool()
        conn = get_db()
        conn.execute("SELECT 1")
        conn.close()
        print("[OK] PostgreSQL connection established")
    except Exception as exc:
        print(f"[ERROR] Failed to connect to PostgreSQL: {exc}")
        raise

    # In local Flask runs there is no supervisor-managed worker, so we start one
    # in-process. With the Werkzeug reloader enabled, only the reloader child
    # should own the worker thread.
    app_env = os.getenv('APP_ENV', os.getenv('FLASK_ENV', 'development')).strip().lower()
    debug_enabled = os.getenv('FLASK_DEBUG', '0').strip().lower() in {'1', 'true', 'yes', 'on'} or app_env in {'development', 'dev'}
    if not debug_enabled or os.environ.get('WERKZEUG_RUN_MAIN') == 'true':
        start_ai_article_search_workers()

    host = os.getenv('BACKEND_HOST', '127.0.0.1')
    port = int(os.getenv('BACKEND_PORT', '5000'))
    print(f"[INFO] backend starting | env={app_env} | debug={debug_enabled} | reload={debug_enabled}")
    app.run(debug=debug_enabled, host=host, port=port, use_reloader=debug_enabled)
