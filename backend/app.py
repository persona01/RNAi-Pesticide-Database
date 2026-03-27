"""
Flask 后端 API 服务
提供 RESTful API 供前端调用

注意：大部分业务逻辑和路由已拆分至 api/ 和 services/ 目录中。
"""
import os
from dotenv import load_dotenv

# 加载 .env 环境变量配置
load_dotenv()

from flask import Flask
from flask_cors import CORS
from config import DB_PATH

# 导入所有 Blueprint 路由
from api.data_routes import data_bp
from api.search_routes import search_bp
from api.stats_routes import stats_bp
from api.sequence_routes import sequence_bp
from api.export_routes import export_bp
from api.ai_routes import ai_bp
from api.document_routes import document_bp

app = Flask(__name__)
CORS(app)  # 允许前端跨域访问

# 注册 Blueprint，统一挂载在 /api 下
app.register_blueprint(data_bp, url_prefix='/api')
app.register_blueprint(search_bp, url_prefix='/api')
app.register_blueprint(stats_bp, url_prefix='/api')
app.register_blueprint(sequence_bp, url_prefix='/api')
app.register_blueprint(export_bp, url_prefix='/api')
app.register_blueprint(ai_bp, url_prefix='/api')
app.register_blueprint(document_bp, url_prefix='/api/document')

if __name__ == '__main__':
    if not os.path.exists(DB_PATH):
        print("[WARNING] Database not found, please check DB_PATH in config.py")
    else:
        print(f"[OK] Database: {DB_PATH}")

    app.run(debug=True, port=5000)
