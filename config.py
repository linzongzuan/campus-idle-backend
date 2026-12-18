# -*- coding: utf-8 -*-
"""全局配置：数据库、JWT、学校学号前缀、上传目录等。
首次运行前，请把 DB_PASSWORD 改成你本机 MySQL 的真实密码。
"""
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# ---------- MySQL 数据库配置 ----------
# 本地默认走本机 MySQL；云端/部署时通过环境变量覆盖（DB_HOST/DB_PORT/DB_USER/DB_PASSWORD/DB_NAME）
DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "127.0.0.1"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "root"),
    "password": os.environ.get("DB_PASSWORD", "Lzz619162177."),
    "database": os.environ.get("DB_NAME", "campus_idle"),
    "charset": "utf8mb4",
    # TiDB Cloud 等云端数据库需要 CA 证书做加密校验；本地 MySQL 留空即可
    "ssl_ca": os.environ.get("DB_SSL_CA", ""),
}

# ---------- JWT ----------
JWT_SECRET = "campus_idle_secret_2026"   # TODO: 生产环境请更换为随机字符串
JWT_EXPIRE_HOURS = 24 * 7

# ---------- 学校身份限制 ----------
# 仅允许学号以前缀之一开头的用户注册，实现“只在校园内流通”。
# 例如本校学号为 2025467546xxx，则前缀填 ["2025467546"]。
SCHOOL_NO_PREFIXES = ["2025467546"]
SCHOOL_NAME = "嘉兴大学"

# ---------- 违规阈值 ----------
# 商品被举报达到该次数后自动下架，等待管理员复核（系统自动判定机制）。
AUTO_HIDE_REPORT_COUNT = 3

# ---------- 文件上传 ----------
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
MAX_CONTENT_LENGTH = 8 * 1024 * 1024   # 单张图片最大 8MB
ALLOWED_IMAGE_EXT = {"jpg", "jpeg", "png", "gif", "webp"}

# ---------- 后端服务地址（小程序 / 管理后台据此拼接图片地址）----------
# 云端平台会通过环境变量 PORT 注入端口；本地默认 5000
SERVER_HOST = os.environ.get("SERVER_HOST", "0.0.0.0")
SERVER_PORT = int(os.environ.get("PORT", "5000"))
