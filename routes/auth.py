# -*- coding: utf-8 -*-
"""用户注册 / 登录 / 资料。"""
from flask import Blueprint, request, jsonify
from db import query_one, execute
from security import hash_password, verify_password, make_token, login_required
from config import SCHOOL_NO_PREFIXES, SCHOOL_NAME

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/register", methods=["POST"])
def register():
    data = request.get_json(force=True) or {}
    student_no = (data.get("student_no") or "").strip()
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    nickname = (data.get("nickname") or username or "校园用户").strip()
    phone = (data.get("phone") or "").strip()

    if not (student_no and username and password):
        return jsonify({"code": 1, "msg": "学号、账号、密码不能为空"})
    if len(password) < 6:
        return jsonify({"code": 1, "msg": "密码长度至少 6 位"})

    # 校园身份限制：学号必须以本校专属前缀开头
    if not any(student_no.startswith(p) for p in SCHOOL_NO_PREFIXES):
        return jsonify({"code": 1, "msg": f"仅允许{SCHOOL_NAME}在校学生注册，学号前缀不符"})

    if query_one("SELECT id FROM users WHERE student_no=%s", (student_no,)):
        return jsonify({"code": 1, "msg": "该学号已被注册"})
    if query_one("SELECT id FROM users WHERE username=%s", (username,)):
        return jsonify({"code": 1, "msg": "该账号已被占用"})

    execute(
        "INSERT INTO users(student_no,username,password_hash,nickname,phone,role,status) "
        "VALUES(%s,%s,%s,%s,%s,'user','normal')",
        (student_no, username, hash_password(password), nickname, phone),
    )
    return jsonify({"code": 0, "msg": "注册成功"})


@auth_bp.route("/login", methods=["POST"])
def login():
    data = request.get_json(force=True) or {}
    account = (data.get("account") or "").strip()
    password = data.get("password") or ""
    if not account or not password:
        return jsonify({"code": 1, "msg": "账号和密码不能为空"})

    user = query_one(
        "SELECT * FROM users WHERE username=%s OR student_no=%s",
        (account, account),
    )
    if not user or not verify_password(password, user["password_hash"]):
        return jsonify({"code": 1, "msg": "账号或密码错误"})
    if user["status"] == "banned":
        return jsonify({"code": 1, "msg": "账号已被封禁，请联系管理员"})

    token = make_token(user["id"])
    return jsonify({"code": 0, "msg": "登录成功", "data": {
        "token": token,
        "user": {
            "id": user["id"],
            "student_no": user["student_no"],
            "username": user["username"],
            "nickname": user["nickname"],
            "avatar": user["avatar"],
            "phone": user["phone"],
            "role": user["role"],
        },
    }})


@auth_bp.route("/me", methods=["GET"])
@login_required
def me():
    u = request.current_user
    return jsonify({"code": 0, "data": {
        "id": u["id"], "student_no": u["student_no"], "username": u["username"],
        "nickname": u["nickname"], "avatar": u["avatar"], "phone": u["phone"],
        "role": u["role"], "status": u["status"],
    }})


@auth_bp.route("/profile", methods=["POST"])
@login_required
def update_profile():
    data = request.get_json(force=True) or {}
    u = request.current_user
    nickname = data.get("nickname", u["nickname"])
    phone = data.get("phone", u["phone"])
    avatar = data.get("avatar", u["avatar"])
    execute("UPDATE users SET nickname=%s, phone=%s, avatar=%s WHERE id=%s",
            (nickname, phone, avatar, u["id"]))
    return jsonify({"code": 0, "msg": "资料已更新"})
