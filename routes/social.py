# -*- coding: utf-8 -*-
"""站内私信（买卖双方沟通）+ 违规举报。"""
from flask import Blueprint, request, jsonify
from db import query_all, query_one, execute
from security import login_required
from config import AUTO_HIDE_REPORT_COUNT

social_bp = Blueprint("social", __name__)


# ---------- 发送私信 ----------
@social_bp.route("/messages", methods=["POST"])
@login_required
def send_message():
    data = request.get_json(force=True) or {}
    to_id = data.get("to_id")
    content = (data.get("content") or "").strip()
    product_id = data.get("product_id")
    if not to_id or not content:
        return jsonify({"code": 1, "msg": "接收人和内容不能为空"})
    try:
        to_id = int(to_id)
    except (TypeError, ValueError):
        return jsonify({"code": 1, "msg": "接收人不合法"})
    if to_id == request.current_user["id"]:
        return jsonify({"code": 1, "msg": "不能给自己发消息"})
    # 空字符串 / 空值统一转成 NULL，避免写入整数列报错
    if product_id in ("", None):
        product_id = None
    else:
        try:
            product_id = int(product_id)
        except (TypeError, ValueError):
            product_id = None
    execute(
        "INSERT INTO messages(from_id,to_id,product_id,content) VALUES(%s,%s,%s,%s)",
        (request.current_user["id"], to_id, product_id, content))
    return jsonify({"code": 0, "msg": "发送成功"})


# ---------- 未读消息总数（用于底部角标）----------
@social_bp.route("/messages/unread", methods=["GET"])
@login_required
def unread_total():
    uid = request.current_user["id"]
    r = query_one("SELECT COUNT(*) AS cnt FROM messages WHERE to_id=%s AND is_read=0", (uid,))
    return jsonify({"code": 0, "data": {"unread": r["cnt"]}})


# ---------- 与某一对象的聊天记录 ----------
@social_bp.route("/messages", methods=["GET"])
@login_required
def message_history():
    peer_id = request.args.get("peer_id")
    uid = request.current_user["id"]
    import json as _json
    rows = query_all(
        "SELECT m.*, su.nickname AS sender_name, su.avatar AS sender_avatar, "
        "p.title AS product_title, p.images AS product_images "
        "FROM messages m "
        "LEFT JOIN users su ON m.from_id=su.id "
        "LEFT JOIN products p ON m.product_id=p.id "
        "WHERE (m.from_id=%s AND m.to_id=%s) OR (m.from_id=%s AND m.to_id=%s) "
        "ORDER BY m.created_at ASC", (uid, peer_id, peer_id, uid))
    for r in rows:
        try:
            imgs = _json.loads(r["product_images"]) if r["product_images"] else []
        except Exception:
            imgs = []
        r["product_cover"] = imgs[0] if imgs else ""
    execute("UPDATE messages SET is_read=1 WHERE from_id=%s AND to_id=%s", (peer_id, uid))
    return jsonify({"code": 0, "data": rows})


# ---------- 会话列表（含未读条数）----------
@social_bp.route("/conversations", methods=["GET"])
@login_required
def conversations():
    uid = request.current_user["id"]
    rows = query_all(
        "SELECT m.from_id, m.to_id, m.content, m.created_at, m.product_id, m.is_read, "
        "u.nickname AS peer_name, u.avatar AS peer_avatar, u.id AS peer_id "
        "FROM messages m LEFT JOIN users u ON (CASE WHEN m.from_id=%s THEN m.to_id ELSE m.from_id END)=u.id "
        "WHERE m.from_id=%s OR m.to_id=%s "
        "ORDER BY m.created_at DESC", (uid, uid, uid))
    seen, result = set(), []
    for r in rows:
        key = r["peer_id"]
        if key in seen:
            continue
        seen.add(key)
        unread = query_one(
            "SELECT COUNT(*) AS cnt FROM messages WHERE to_id=%s AND from_id=%s AND is_read=0",
            (uid, key))["cnt"]
        r["unread"] = unread
        result.append(r)
    return jsonify({"code": 0, "data": result})


# ---------- 提交举报 ----------
@social_bp.route("/reports", methods=["POST"])
@login_required
def add_report():
    data = request.get_json(force=True) or {}
    target_type = data.get("target_type")
    target_id = data.get("target_id")
    reason = (data.get("reason") or "").strip()
    detail = (data.get("detail") or "").strip()
    if target_type not in ("product", "user") or not target_id or not reason:
        return jsonify({"code": 1, "msg": "举报对象和理由不能为空"})

    # 防止重复举报同一对象
    exist = query_one(
        "SELECT id FROM reports WHERE reporter_id=%s AND target_type=%s AND target_id=%s AND status='pending'",
        (request.current_user["id"], target_type, target_id))
    if exist:
        return jsonify({"code": 1, "msg": "你已举报过该对象，等待管理员处理"})

    execute(
        "INSERT INTO reports(reporter_id,target_type,target_id,reason,detail) VALUES(%s,%s,%s,%s,%s)",
        (request.current_user["id"], target_type, target_id, reason, detail))

    if target_type == "product":
        p = query_one("SELECT report_count FROM products WHERE id=%s", (target_id,))
        if p:
            count = p["report_count"] + 1
            # 达到阈值：系统自动下架，等待管理员复核
            new_status = "reported" if count >= AUTO_HIDE_REPORT_COUNT else "on_sale"
            execute("UPDATE products SET report_count=%s, status=%s WHERE id=%s",
                    (count, new_status, target_id))
    else:
        u = query_one("SELECT report_count FROM users WHERE id=%s", (target_id,))
        if u:
            execute("UPDATE users SET report_count=%s WHERE id=%s", (u["report_count"] + 1, target_id))
    return jsonify({"code": 0, "msg": "举报已提交，管理员将尽快处理"})


# ---------- 我的举报记录 ----------
@social_bp.route("/reports/mine", methods=["GET"])
@login_required
def my_reports():
    rows = query_all("SELECT * FROM reports WHERE reporter_id=%s ORDER BY created_at DESC",
                      (request.current_user["id"],))
    return jsonify({"code": 0, "data": rows})


# ---------- 提交客服争议工单（买卖双方有争议时联系官方）----------
@social_bp.route("/disputes", methods=["POST"])
@login_required
def add_dispute():
    data = request.get_json(force=True) or {}
    respondent_id = data.get("respondent_id")
    reason = (data.get("reason") or "").strip()
    detail = (data.get("detail") or "").strip()
    product_id = data.get("product_id")
    order_id = data.get("order_id")

    if not reason:
        return jsonify({"code": 1, "msg": "请选择争议类型"})
    try:
        respondent_id = int(respondent_id)
    except (TypeError, ValueError):
        return jsonify({"code": 1, "msg": "对方不合法"})
    if respondent_id == request.current_user["id"]:
        return jsonify({"code": 1, "msg": "不能对自己提交工单"})
    respondent = query_one("SELECT id FROM users WHERE id=%s", (respondent_id,))
    if not respondent:
        return jsonify({"code": 1, "msg": "对方用户不存在"})

    def _int(v):
        if v in ("", None):
            return None
        try:
            return int(v)
        except (TypeError, ValueError):
            return None

    product_id, order_id = _int(product_id), _int(order_id)
    execute(
        "INSERT INTO disputes(reporter_id,respondent_id,product_id,order_id,reason,detail) "
        "VALUES(%s,%s,%s,%s,%s,%s)",
        (request.current_user["id"], respondent_id, product_id, order_id, reason, detail))
    return jsonify({"code": 0, "msg": "已提交给官方客服，管理员将尽快处理"})


# ---------- 我的工单记录 ----------
@social_bp.route("/disputes/mine", methods=["GET"])
@login_required
def my_disputes():
    rows = query_all(
        "SELECT d.*, u.nickname AS respondent_name FROM disputes d "
        "LEFT JOIN users u ON d.respondent_id=u.id "
        "WHERE d.reporter_id=%s ORDER BY d.created_at DESC",
        (request.current_user["id"],))
    return jsonify({"code": 0, "data": rows})
