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
POSTGRES_POOL_MIN_SIZE = int(os.getenv('POSTGRES_POOL_MIN_SIZE', '2'))
POSTGRES_POOL_MAX_SIZE = int(os.getenv('POSTGRES_POOL_MAX_SIZE', '8'))
POSTGRES_POOL_TIMEOUT = float(os.getenv('POSTGRES_POOL_TIMEOUT', '5'))
POSTGRES_CONNECT_TIMEOUT = int(os.getenv('POSTGRES_CONNECT_TIMEOUT', '5'))
POSTGRES_LOCK_TIMEOUT_MS = int(os.getenv('POSTGRES_LOCK_TIMEOUT_MS', '5000'))
POSTGRES_STATEMENT_TIMEOUT_MS = int(os.getenv('POSTGRES_STATEMENT_TIMEOUT_MS', '15000'))
REQUIRE_RUNTIME_SECRETS = os.getenv('REQUIRE_RUNTIME_SECRETS', 'false').strip().lower() == 'true'
APP_ENV = os.getenv('APP_ENV', os.getenv('FLASK_ENV', 'development')).strip().lower()

ARTICLE_ANALYSIS_UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads', 'articleanalysis_pdfs')
AI_ARTICLE_SEARCH_UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads', 'AI_article_search_pdfs')
INSPECT_UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads', 'inspect_pdfs')
AI_READER_ERROR_REPORT_DIR = os.path.join(BASE_DIR, 'error_reports', 'ai_reader')

# AI_article_search settings
AI_ARTICLE_SEARCH_MAX_UPLOAD_MB = int(os.getenv('AI_ARTICLE_SEARCH_MAX_UPLOAD_MB', '100'))
AI_ARTICLE_SEARCH_MAX_PAGES = int(os.getenv('AI_ARTICLE_SEARCH_MAX_PAGES', '120'))
AI_ARTICLE_SEARCH_TASK_TIMEOUT_SECONDS = int(os.getenv('AI_ARTICLE_SEARCH_TASK_TIMEOUT_SECONDS', '1800'))
AI_READER_ELIGIBILITY_MODE = os.getenv('AI_READER_ELIGIBILITY_MODE', 'frozen').strip().lower()
AI_CHAT_RATE_LIMIT_WINDOW_SECONDS = int(os.getenv('AI_CHAT_RATE_LIMIT_WINDOW_SECONDS', '60'))
AI_CHAT_MAX_REQUESTS_PER_WINDOW = int(os.getenv('AI_CHAT_MAX_REQUESTS_PER_WINDOW', '8'))
AI_CHAT_MAX_REQUESTS_PER_DAY = int(os.getenv('AI_CHAT_MAX_REQUESTS_PER_DAY', '100'))
AI_CHAT_TIMEOUT_SECONDS = int(os.getenv('AI_CHAT_TIMEOUT_SECONDS', '300'))
AI_CHAT_TEST_RUNNER_ENABLED = os.getenv('AI_CHAT_TEST_RUNNER_ENABLED', 'false').strip().lower() == 'true'
ASSISTANT_TEST_MAX_INFLIGHT = int(os.getenv('ASSISTANT_TEST_MAX_INFLIGHT', '8'))
ASSISTANT_QUEUE_TIMEOUT_SECONDS = int(os.getenv('ASSISTANT_QUEUE_TIMEOUT_SECONDS', '30'))
LLM_PLANNER_MAX_INFLIGHT = int(os.getenv('LLM_PLANNER_MAX_INFLIGHT', '2'))
LLM_ANSWER_MAX_INFLIGHT = int(os.getenv('LLM_ANSWER_MAX_INFLIGHT', '4'))
LLM_SYNTHESIS_MAX_INFLIGHT = int(os.getenv('LLM_SYNTHESIS_MAX_INFLIGHT', '2'))
LLM_RECOVERY_MAX_INFLIGHT = int(os.getenv('LLM_RECOVERY_MAX_INFLIGHT', '1'))
ASSISTANT_DB_MAX_INFLIGHT = int(os.getenv('ASSISTANT_DB_MAX_INFLIGHT', '4'))
ASSISTANT_TOOL_MAX_INFLIGHT = int(os.getenv('ASSISTANT_TOOL_MAX_INFLIGHT', '4'))
V16_MAX_REQUESTS_INFLIGHT = int(os.getenv('V16_MAX_REQUESTS_INFLIGHT', '4'))
V16_LLM_MAX_INFLIGHT = int(os.getenv('V16_LLM_MAX_INFLIGHT', '3'))
V16_DB_MAX_INFLIGHT = int(os.getenv('V16_DB_MAX_INFLIGHT', '4'))
V16_TOOL_MAX_INFLIGHT = int(os.getenv('V16_TOOL_MAX_INFLIGHT', '4'))
ASSISTANT_MAX_ROUNDS = int(os.getenv('V16_MAX_ROUNDS', '4'))


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name, '').strip().lower()
    if not raw:
        return default
    return raw in {'1', 'true', 'yes', 'on'}


# Delivery behaviour toggles. Defaults keep the "deliver what was found"
# behaviour; set to false to restore the previous fail-closed pipeline.
ASSISTANT_GATES_SOFT = _env_bool('V16_GATES_SOFT', True)
ASSISTANT_DELIVERY_SOFT = _env_bool('V16_DELIVERY_SOFT', True)
ASSISTANT_CLAIM_SOFT = _env_bool('V16_CLAIM_SOFT', True)
ASSISTANT_LANGUAGE_STRICT = _env_bool('V16_ASSISTANT_LANGUAGE_STRICT', False)
AI_ARTICLE_SEARCH_MAX_REQUESTS_PER_DAY = int(os.getenv('AI_ARTICLE_SEARCH_MAX_REQUESTS_PER_DAY', '20'))
AI_ARTICLE_SEARCH_MAX_CONCURRENT_TASKS = int(os.getenv('AI_ARTICLE_SEARCH_MAX_CONCURRENT_TASKS', '2'))

# Facet responses are dropdown options, not data exports: cap both the number of
# requested columns and the distinct values returned per column.
FACET_MAX_COLUMNS = int(os.getenv('FACET_MAX_COLUMNS', '24'))
FACET_VALUE_LIMIT = int(os.getenv('FACET_VALUE_LIMIT', '1000'))
DEEPSEEK_API_KEY = os.getenv('DEEPSEEK_API_KEY', os.getenv('OPENAI_API_KEY', ''))
DEEPSEEK_API_BASE = _normalize_deepseek_base(os.getenv('DEEPSEEK_API_BASE', 'https://api.deepseek.com/v1'))
DEEPSEEK_MODEL = os.getenv('DEEPSEEK_MODEL', 'deepseek-v4-flash')

VALID_TABLES = {'sigs', 'higs', 'migs', 'vigs', 'others'}

os.makedirs(ARTICLE_ANALYSIS_UPLOAD_DIR, exist_ok=True)
os.makedirs(AI_ARTICLE_SEARCH_UPLOAD_DIR, exist_ok=True)
os.makedirs(INSPECT_UPLOAD_DIR, exist_ok=True)
os.makedirs(AI_READER_ERROR_REPORT_DIR, exist_ok=True)
