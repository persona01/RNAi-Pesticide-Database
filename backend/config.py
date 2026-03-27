import os

# 数据库路径
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, 'rnai.db')
INSPECT_DB_PATH = os.path.join(BASE_DIR, 'inspect.db')
INSPECT_UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads', 'inspect_pdfs')

# 合法的表名（防止 SQL 注入）
VALID_TABLES = {'sigs', 'higs', 'migs', 'vigs', 'others'}

# Ensure upload directory exists
os.makedirs(INSPECT_UPLOAD_DIR, exist_ok=True)
