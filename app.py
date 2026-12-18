# -*- coding: utf-8 -*-
"""校园闲置物品交易平台 后端服务入口。
运行：python app.py  （默认 http://127.0.0.1:5000）
"""
import os
from flask import Flask, send_from_directory
from flask_cors import CORS
from config import UPLOAD_FOLDER, SERVER_HOST, SERVER_PORT
from routes.auth import auth_bp
from routes.product import product_bp
from routes.trade import trade_bp
from routes.social import social_bp
from routes.admin import admin_bp

app = Flask(__name__)
CORS(app)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# 图片静态访问
@app.route("/uploads/<path:filename>")
def uploads(filename):
    return send_from_directory(UPLOAD_FOLDER, filename)


# 管理后台静态页面（同源访问，避免 file:// 跨域/资源问题）
ADMIN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "admin-web")

@app.route("/admin/")
def admin_index():
    return send_from_directory(ADMIN_DIR, "index.html")

@app.route("/admin/<path:filename>")
def admin_static(filename):
    return send_from_directory(ADMIN_DIR, filename)

app.register_blueprint(auth_bp, url_prefix="/api")
app.register_blueprint(product_bp, url_prefix="/api")
app.register_blueprint(trade_bp, url_prefix="/api")
app.register_blueprint(social_bp, url_prefix="/api")
app.register_blueprint(admin_bp, url_prefix="/api")


@app.route("/api/health")
def health():
    return {"code": 0, "msg": "ok"}


if __name__ == "__main__":
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    # 本地调试开 debug；云端由环境变量 DEBUG 控制，默认关闭
    debug = os.environ.get("DEBUG", "1") == "1"
    app.run(host=SERVER_HOST, port=SERVER_PORT, debug=debug)
