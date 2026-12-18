# -*- coding: utf-8 -*-
"""JWT 签发/校验、密码哈希与登录装饰器。"""
import datetime
import hashlib
import hmac
import os
import jwt
from functools import wraps
from flask import request, jsonify
from config import JWT_SECRET, JWT_EXPIRE_HOURS
from db import query_one, execute

ITERATIONS = 100_000


def hash_password(raw):
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac('sha256', raw.encode(), salt.encode(), ITERATIONS).hex()
    return f"pbkdf2${salt}${dk}"


def verify_password(raw, stored):
    try:
        _, salt, dk = stored.split('$')
        expect = hashlib.pbkdf2_hmac('sha256', raw.encode(), salt.encode(), ITERATIONS).hex()
        return hmac.compare_digest(expect, dk)
    except Exception:
        return False


def make_token(user_id):
    payload = {
        "uid": user_id,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(hours=JWT_EXPIRE_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def decode_token(token):
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def ban_blocked_msg(user):
    """返回封禁提示；未被封禁或限时封禁已过期则返回 None（过期自动解封）。"""
    if not user or user["status"] != "banned":
        return None
    if user.get("ban_permanent") == 1:
        return "账号已被永久封禁，请联系管理员"
    until = user.get("ban_until")
    if until is not None:
        if isinstance(until, str):
            until = datetime.datetime.strptime(until, "%Y-%m-%d %H:%M:%S")
        if until > datetime.datetime.now():
            return f"账号已被封禁至 {until.strftime('%Y-%m-%d %H:%M')}"
        # 限时已过，自动恢复正常
        execute("UPDATE users SET status='normal', ban_permanent=0, ban_until=NULL WHERE id=%s",
                (user["id"],))
        return None
    return "账号已被封禁，请联系管理员"


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        if not token:
            return jsonify({"code": 401, "msg": "未登录"}), 401
        payload = decode_token(token)
        if not payload:
            return jsonify({"code": 401, "msg": "登录已过期，请重新登录"}), 401
        user = query_one("SELECT * FROM users WHERE id=%s", (payload["uid"],))
        if not user:
            return jsonify({"code": 401, "msg": "账号不存在"}), 401
        blocked = ban_blocked_msg(user)
        if blocked:
            return jsonify({"code": 403, "msg": blocked}), 403
        request.current_user = user
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        payload = decode_token(token)
        if not payload:
            return jsonify({"code": 401, "msg": "未登录"}), 401
        user = query_one("SELECT * FROM users WHERE id=%s", (payload["uid"],))
        if not user or user["role"] != "admin":
            return jsonify({"code": 403, "msg": "无管理员权限"}), 403
        blocked = ban_blocked_msg(user)
        if blocked:
            return jsonify({"code": 403, "msg": blocked}), 403
        request.current_user = user
        return fn(*args, **kwargs)
    return wrapper
