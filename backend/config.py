import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _normalize_deepseek_base(base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        return "https://api.deepseek.com/v1"
    if base.endswith("/v1"):
        return base
    return f"{base}/v1"

POSTGRES_DSN = os.getenv('POSTGRES_DSN', '').strip()
POSTGRES_HOST = os.getenv('POSTGRES_HOST', 'postgres')
POSTGRES_PORT = int(os.getenv('POSTGRES_PORT', '5432'))
POSTGRES_DB = os.getenv('POSTGRES_DB', 'rnai_prod')
POSTGRES_USER = os.getenv('POSTGRES_USER', 'rnai_app')
POSTGRES_PASSWORD = os.getenv('POSTGRES_PASSWORD', '')
POSTGRES_POOL_MIN_SIZE = int(os.getenv('POSTGRES_POOL_MIN_SIZE', '1'))
POSTGRES_POOL_MAX_SIZE = int(os.getenv('POSTGRES_POOL_MAX_SIZE', '8'))
POSTGRES_POOL_TIMEOUT = float(os.getenv('POSTGRES_POOL_TIMEOUT', '5'))
REQUIRE_RUNTIME_SECRETS = os.getenv('REQUIRE_RUNTIME_SECRETS', 'false').strip().lower() == 'true'
APP_ENV = os.getenv('APP_ENV', os.getenv('FLASK_ENV', 'development')).strip().lower()

ARTICLE_ANALYSIS_UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads', 'articleanalysis_pdfs')
AI_ARTICLE_SEARCH_UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads', 'AI_article_search_pdfs')
INSPECT_UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads', 'inspect_pdfs')
AI_READER_ERROR_REPORT_DIR = os.path.join(BASE_DIR, 'error_reports', 'ai_reader')

# AI_article_search settings. The DOWNSTREAM_REFERENCE_* environment names are
# kept as fallback aliases so existing deployments continue to boot unchanged.
AI_ARTICLE_SEARCH_MAX_UPLOAD_MB = int(os.getenv('AI_ARTICLE_SEARCH_MAX_UPLOAD_MB', os.getenv('DOWNSTREAM_REFERENCE_MAX_UPLOAD_MB', '100')))
AI_ARTICLE_SEARCH_MAX_PAGES = int(os.getenv('AI_ARTICLE_SEARCH_MAX_PAGES', os.getenv('DOWNSTREAM_REFERENCE_MAX_PAGES', '120')))
AI_ARTICLE_SEARCH_TASK_TIMEOUT_SECONDS = int(os.getenv('AI_ARTICLE_SEARCH_TASK_TIMEOUT_SECONDS', os.getenv('DOWNSTREAM_REFERENCE_TASK_TIMEOUT_SECONDS', '1800')))
AI_CHAT_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv('AI_CHAT_RATE_LIMIT_WINDOW_SECONDS', '60'))
AI_CHAT_MAX_REQUESTS_PER_WINDOW = int(os.getenv('AI_CHAT_MAX_REQUESTS_PER_WINDOW', '8'))
AI_CHAT_MAX_REQUESTS_PER_DAY = int(os.getenv('AI_CHAT_MAX_REQUESTS_PER_DAY', '100'))
AI_CHAT_TIMEOUT_SECONDS = int(os.getenv('AI_CHAT_TIMEOUT_SECONDS', '120'))
AI_SQL_ALLOW_DIRECT_EXECUTION = os.getenv('AI_SQL_ALLOW_DIRECT_EXECUTION', 'false').strip().lower() == 'true'
AI_ARTICLE_SEARCH_MAX_REQUESTS_PER_DAY = int(os.getenv('AI_ARTICLE_SEARCH_MAX_REQUESTS_PER_DAY', os.getenv('DOWNSTREAM_REFERENCE_MAX_REQUESTS_PER_DAY', '5')))
AI_ARTICLE_SEARCH_MAX_CONCURRENT_TASKS = int(os.getenv('AI_ARTICLE_SEARCH_MAX_CONCURRENT_TASKS', os.getenv('DOWNSTREAM_REFERENCE_MAX_CONCURRENT_TASKS', '2')))
DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY', os.getenv('OPENAI_API_KEY', ''))
DEEPSEEK_API_BASE = _normalize_deepseek_base(os.getenv('DEEPSEEK_API_BASE', 'https://api.deepseek.com/v1'))
DEEPSEEK_MODEL = os.getenv('DEEPSEEK_MODEL', 'deepseek-v4-flash')

VALID_TABLES = {'sigs', 'higs', 'migs', 'vigs', 'others'}

os.makedirs(ARTICLE_ANALYSIS_UPLOAD_DIR, exist_ok=True)
os.makedirs(AI_ARTICLE_SEARCH_UPLOAD_DIR, exist_ok=True)
os.makedirs(INSPECT_UPLOAD_DIR, exist_ok=True)
os.makedirs(AI_READER_ERROR_REPORT_DIR, exist_ok=True)

# Backward-compatible aliases for older modules, scripts, or local operator
# commands. New code should use AI_ARTICLE_SEARCH_* names.
DOWNSTREAM_REFERENCE_UPLOAD_DIR = AI_ARTICLE_SEARCH_UPLOAD_DIR
DOWNSTREAM_REFERENCE_MAX_UPLOAD_MB = AI_ARTICLE_SEARCH_MAX_UPLOAD_MB
DOWNSTREAM_REFERENCE_MAX_PAGES = AI_ARTICLE_SEARCH_MAX_PAGES
DOWNSTREAM_REFERENCE_TASK_TIMEOUT_SECONDS = AI_ARTICLE_SEARCH_TASK_TIMEOUT_SECONDS
DOWNSTREAM_REFERENCE_MAX_REQUESTS_PER_DAY = AI_ARTICLE_SEARCH_MAX_REQUESTS_PER_DAY
DOWNSTREAM_REFERENCE_MAX_CONCURRENT_TASKS = AI_ARTICLE_SEARCH_MAX_CONCURRENT_TASKS
