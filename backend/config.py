import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Transitional offline sources retained only for migration and diagnostics.
MIGRATION_SOURCE_SQLITE_PATH = os.getenv(
    'MIGRATION_SOURCE_SQLITE_PATH',
    os.path.join(BASE_DIR, 'rnai.db'),
)
LEGACY_ARTICLE_ANALYSIS_DB_PATH = os.getenv(
    'LEGACY_ARTICLE_ANALYSIS_DB_PATH',
    os.path.join(BASE_DIR, 'articleanalysis.db'),
)
LEGACY_DOWNSTREAM_REFERENCE_DB_PATH = os.getenv(
    'LEGACY_DOWNSTREAM_REFERENCE_DB_PATH',
    os.path.join(BASE_DIR, 'downstream_reference.db'),
)
LEGACY_INSPECT_DB_PATH = os.getenv(
    'LEGACY_INSPECT_DB_PATH',
    os.path.join(BASE_DIR, 'inspect.db'),
)

# Backward-compatible aliases for transitional scripts. Runtime services should
# use PostgreSQL only and must not treat these as online database paths.
DB_PATH = MIGRATION_SOURCE_SQLITE_PATH
ARTICLE_ANALYSIS_DB_PATH = LEGACY_ARTICLE_ANALYSIS_DB_PATH
DOWNSTREAM_REFERENCE_DB_PATH = LEGACY_DOWNSTREAM_REFERENCE_DB_PATH
INSPECT_DB_PATH = LEGACY_INSPECT_DB_PATH

POSTGRES_DSN = os.getenv('POSTGRES_DSN', '').strip()
POSTGRES_HOST = os.getenv('POSTGRES_HOST', 'postgres')
POSTGRES_PORT = int(os.getenv('POSTGRES_PORT', '5432'))
POSTGRES_DB = os.getenv('POSTGRES_DB', 'rnai_prod')
POSTGRES_USER = os.getenv('POSTGRES_USER', 'rnai_app')
POSTGRES_PASSWORD = os.getenv('POSTGRES_PASSWORD', '')
REQUIRE_RUNTIME_SECRETS = os.getenv('REQUIRE_RUNTIME_SECRETS', 'false').strip().lower() == 'true'
APP_ENV = os.getenv('APP_ENV', os.getenv('FLASK_ENV', 'development')).strip().lower()

ARTICLE_ANALYSIS_UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads', 'articleanalysis_pdfs')
DOWNSTREAM_REFERENCE_UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads', 'downstream_reference_pdfs')
INSPECT_UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads', 'inspect_pdfs')
AI_READER_ERROR_REPORT_DIR = os.path.join(BASE_DIR, 'error_reports', 'ai_reader')

# Downstream reference extraction settings
DOWNSTREAM_REFERENCE_MAX_UPLOAD_MB = int(os.getenv('DOWNSTREAM_REFERENCE_MAX_UPLOAD_MB', '100'))
DOWNSTREAM_REFERENCE_MAX_PAGES = int(os.getenv('DOWNSTREAM_REFERENCE_MAX_PAGES', '120'))
DOWNSTREAM_REFERENCE_TASK_TIMEOUT_SECONDS = int(os.getenv('DOWNSTREAM_REFERENCE_TASK_TIMEOUT_SECONDS', '1800'))
AI_REQUIRE_AUTH = os.getenv('AI_REQUIRE_AUTH', 'true' if APP_ENV == 'production' else 'false').strip().lower() == 'true'
AI_ALLOW_ANONYMOUS = os.getenv('AI_ALLOW_ANONYMOUS', 'true' if APP_ENV != 'production' else 'false').strip().lower() == 'true'
AI_CHAT_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv('AI_CHAT_RATE_LIMIT_WINDOW_SECONDS', '60'))
AI_CHAT_MAX_REQUESTS_PER_WINDOW = int(os.getenv('AI_CHAT_MAX_REQUESTS_PER_WINDOW', '8'))
AI_CHAT_MAX_REQUESTS_PER_DAY = int(os.getenv('AI_CHAT_MAX_REQUESTS_PER_DAY', '100'))
AI_CHAT_TIMEOUT_SECONDS = int(os.getenv('AI_CHAT_TIMEOUT_SECONDS', '60'))
AI_SQL_ALLOW_DIRECT_EXECUTION = os.getenv('AI_SQL_ALLOW_DIRECT_EXECUTION', 'false').strip().lower() == 'true'
DOWNSTREAM_REFERENCE_REQUIRE_AUTH = os.getenv('DOWNSTREAM_REFERENCE_REQUIRE_AUTH', 'true' if APP_ENV == 'production' else 'false').strip().lower() == 'true'
DOWNSTREAM_REFERENCE_ALLOW_ANONYMOUS = os.getenv('DOWNSTREAM_REFERENCE_ALLOW_ANONYMOUS', 'true' if APP_ENV != 'production' else 'false').strip().lower() == 'true'
DOWNSTREAM_REFERENCE_MAX_REQUESTS_PER_DAY = int(os.getenv('DOWNSTREAM_REFERENCE_MAX_REQUESTS_PER_DAY', '5'))
DOWNSTREAM_REFERENCE_MAX_CONCURRENT_TASKS = int(os.getenv('DOWNSTREAM_REFERENCE_MAX_CONCURRENT_TASKS', '2'))
DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY', os.getenv('OPENAI_API_KEY', ''))
DEEPSEEK_API_BASE = os.getenv('DEEPSEEK_API_BASE', 'https://api.deepseek.com')
DEEPSEEK_MODEL = os.getenv('DEEPSEEK_MODEL', 'deepseek-v4-flash')

VALID_TABLES = {'sigs', 'higs', 'migs', 'vigs', 'others'}

os.makedirs(ARTICLE_ANALYSIS_UPLOAD_DIR, exist_ok=True)
os.makedirs(DOWNSTREAM_REFERENCE_UPLOAD_DIR, exist_ok=True)
os.makedirs(INSPECT_UPLOAD_DIR, exist_ok=True)
os.makedirs(AI_READER_ERROR_REPORT_DIR, exist_ok=True)
