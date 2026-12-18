# -*- coding: utf-8 -*-
"""管理员后台：统计、商品、订单、用户、私信、举报、分类管理。"""
import json
import datetime
from flask import Blueprint, request, jsonify
from db import query_all, query_one, execute
from security import decode_token, ban_blocked_msg

admin_bp = Blueprint("admin", __name__)


@admin_bp.before_request
def _check_admin():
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


# ---------- 统计大盘 ----------
@admin_bp.route("/admin/stats", methods=["GET"])
def stats():
    today = query_one("SELECT CURDATE() AS d")["d"]
    data = {
        "today_new_products": query_one("SELECT COUNT(*) c FROM products WHERE DATE(created_at)=%s", (today,))["c"],
        "today_new_users": query_one("SELECT COUNT(*) c FROM users WHERE DATE(created_at)=%s", (today,))["c"],
        "today_completed_orders": query_one("SELECT COUNT(*) c FROM orders WHERE status='completed' AND DATE(paid_at)=%s", (today,))["c"],
        "pending_reports": query_one("SELECT COUNT(*) c FROM reports WHERE status='pending'")["c"],
        "total_products": query_one("SELECT COUNT(*) c FROM products")["c"],
        "total_users": query_one("SELECT COUNT(*) c FROM users WHERE role='user'")["c"],
        "total_orders": query_one("SELECT COUNT(*) c FROM orders")["c"],
        "total_sold": query_one("SELECT COUNT(*) c FROM products WHERE status='sold'")["c"],
    }
    # 近 7 天上新趋势
    trend = query_all(
        "SELECT DATE(created_at) AS d, COUNT(*) c FROM products "
        "WHERE created_at >= DATE_SUB(CURDATE(), INTERVAL 6 DAY) GROUP BY DATE(created_at) ORDER BY d")
    data["trend"] = trend
    return jsonify({"code": 0, "data": data})


# ---------- 商品管理 ----------
@admin_bp.route("/admin/products", methods=["GET"])
def admin_products():
    keyword = request.args.get("keyword", "").strip()
    status = request.args.get("status", "")
    where, args = ["1=1"], []
    if keyword:
        where.append("(p.title LIKE %s OR u.nickname LIKE %s)")
        args += [f"%{keyword}%", f"%{keyword}%"]
    if status:
        where.append("p.status=%s")
        args.append(status)
    where_clause = " AND ".join(where)
    rows = query_all(
        "SELECT p.*, u.nickname AS seller_name, u.student_no AS seller_no "
        "FROM products p LEFT JOIN users u ON p.seller_id=u.id WHERE "
        + where_clause + " ORDER BY p.created_at DESC", args)
    for r in rows:
        r["images"] = json.loads(r["images"]) if r["images"] else []
    return jsonify({"code": 0, "data": rows})


@admin_bp.route("/admin/products/<int:pid>", methods=["GET"])
def admin_product_detail(pid):
    p = query_one(
        "SELECT p.*, u.nickname AS seller_name, u.username AS seller_username, u.student_no AS seller_no, "
        "c.name AS category_name "
        "FROM products p LEFT JOIN users u ON p.seller_id=u.id "
        "LEFT JOIN categories c ON p.category_id=c.id WHERE p.id=%s", (pid,))
    if not p:
        return jsonify({"code": 1, "msg": "商品不存在"})
    try:
        p["images"] = json.loads(p["images"]) if p["images"] else []
    except Exception:
        p["images"] = []
    return jsonify({"code": 0, "data": p})


@admin_bp.route("/admin/products/<int:pid>/off", methods=["POST"])
def admin_off_sale(pid):
    execute("UPDATE products SET status='off_sale' WHERE id=%s", (pid,))
    return jsonify({"code": 0, "msg": "商品已下架"})


@admin_bp.route("/admin/products/<int:pid>/restore", methods=["POST"])
def admin_restore(pid):
    execute("UPDATE products SET status='on_sale', report_count=0 WHERE id=%s", (pid,))
    return jsonify({"code": 0, "msg": "商品已恢复上架"})


@admin_bp.route("/admin/products/<int:pid>", methods=["DELETE"])
def admin_delete_product(pid):
    execute("DELETE FROM products WHERE id=%s", (pid,))
    return jsonify({"code": 0, "msg": "商品已删除"})


# ---------- 订单（全平台交易记录）----------
@admin_bp.route("/admin/orders", methods=["GET"])
def admin_orders():
    status = request.args.get("status", "")
    keyword = request.args.get("keyword", "").strip()
    where, args = ["1=1"], []
    if status:
        where.append("o.status=%s")
        args.append(status)
    if keyword:
        where.append("(p.title LIKE %s OR ob.nickname LIKE %s OR os.nickname LIKE %s)")
        args += [f"%{keyword}%", f"%{keyword}%", f"%{keyword}%"]
    rows = query_all(
        "SELECT o.*, p.title, ob.nickname AS buyer_name, os.nickname AS seller_name "
        "FROM orders o LEFT JOIN products p ON o.product_id=p.id "
        "LEFT JOIN users ob ON o.buyer_id=ob.id LEFT JOIN users os ON o.seller_id=os.id "
        "WHERE " + " AND ".join(where) + " ORDER BY o.created_at DESC", args)
    return jsonify({"code": 0, "data": rows})


@admin_bp.route("/admin/orders/<int:oid>", methods=["GET"])
def admin_order_detail(oid):
    o = query_one(
        "SELECT o.*, p.title, p.images, p.`condition`, p.campus, "
        "ob.nickname AS buyer_name, ob.username AS buyer_username, ob.student_no AS buyer_no, ob.phone AS buyer_contact, "
        "os.nickname AS seller_name, os.username AS seller_username, os.student_no AS seller_no, os.phone AS seller_contact "
        "FROM orders o LEFT JOIN products p ON o.product_id=p.id "
        "LEFT JOIN users ob ON o.buyer_id=ob.id LEFT JOIN users os ON o.seller_id=os.id WHERE o.id=%s", (oid,))
    if not o:
        return jsonify({"code": 1, "msg": "订单不存在"})
    try:
        o["images"] = json.loads(o["images"]) if o["images"] else []
    except Exception:
        o["images"] = []
    return jsonify({"code": 0, "data": o})


# ---------- 客服争议工单（买卖双方有争议时提交，后台不直接平铺普通私信）----------
@admin_bp.route("/admin/disputes", methods=["GET"])
def admin_disputes():
    status = request.args.get("status", "")
    where, args = ["1=1"], []
    if status:
        where.append("d.status=%s")
        args.append(status)
    rows = query_all(
        "SELECT d.*, fr.nickname AS reporter_name, fe.nickname AS respondent_name, "
        "p.title AS product_title, o.order_no "
        "FROM disputes d LEFT JOIN users fr ON d.reporter_id=fr.id "
        "LEFT JOIN users fe ON d.respondent_id=fe.id "
        "LEFT JOIN products p ON d.product_id=p.id "
        "LEFT JOIN orders o ON d.order_id=o.id "
        "WHERE " + " AND ".join(where) + " ORDER BY d.created_at DESC", args)
    return jsonify({"code": 0, "data": rows})


@admin_bp.route("/admin/disputes/<int:did>/chat", methods=["GET"])
def admin_dispute_chat(did):
    d = query_one(
        "SELECT d.*, fr.nickname AS reporter_name, fe.nickname AS respondent_name "
        "FROM disputes d LEFT JOIN users fr ON d.reporter_id=fr.id "
        "LEFT JOIN users fe ON d.respondent_id=fe.id WHERE d.id=%s", (did,))
    if not d:
        return jsonify({"code": 1, "msg": "工单不存在"})
    import json as _json
    rows = query_all(
        "SELECT m.*, su.nickname AS sender_name, su.avatar AS sender_avatar, "
        "p.title AS product_title, p.images AS product_images "
        "FROM messages m LEFT JOIN users su ON m.from_id=su.id "
        "LEFT JOIN products p ON m.product_id=p.id "
        "WHERE ((m.from_id=%s AND m.to_id=%s) OR (m.from_id=%s AND m.to_id=%s)) "
        "ORDER BY m.created_at ASC",
        (d["reporter_id"], d["respondent_id"], d["respondent_id"], d["reporter_id"]))
    for r in rows:
        try:
            imgs = _json.loads(r["product_images"]) if r["product_images"] else []
        except Exception:
            imgs = []
        r["product_cover"] = imgs[0] if imgs else ""
    return jsonify({"code": 0, "data": {"dispute": d, "messages": rows}})


@admin_bp.route("/admin/disputes/<int:did>/resolve", methods=["POST"])
def admin_resolve_dispute(did):
    execute("UPDATE disputes SET status='resolved', resolved_at=%s WHERE id=%s",
            (datetime.datetime.now(), did))
    return jsonify({"code": 0, "msg": "工单已标记为已处理"})


@admin_bp.route("/admin/disputes/<int:did>/ignore", methods=["POST"])
def admin_ignore_dispute(did):
    execute("UPDATE disputes SET status='ignored', resolved_at=%s WHERE id=%s",
            (datetime.datetime.now(), did))
    return jsonify({"code": 0, "msg": "工单已驳回"})


# ---------- 用户管理 ----------
@admin_bp.route("/admin/users", methods=["GET"])
def admin_users():
    keyword = request.args.get("keyword", "").strip()
    where, args = ["role='user'"], []
    if keyword:
        where.append("(username LIKE %s OR nickname LIKE %s OR student_no LIKE %s)")
        args += [f"%{keyword}%"] * 3
    rows = query_all(
        "SELECT id, student_no, username, nickname, phone, status, ban_permanent, ban_until, "
        "report_count, created_at FROM users WHERE " + " AND ".join(where) +
        " ORDER BY created_at DESC", args)
    return jsonify({"code": 0, "data": rows})


@admin_bp.route("/admin/users/<int:uid>/ban", methods=["POST"])
def admin_ban(uid):
    u = query_one("SELECT * FROM users WHERE id=%s", (uid,))
    if not u:
        return jsonify({"code": 1, "msg": "用户不存在"})
    data = request.get_json(force=True) or {}
    permanent = bool(data.get("permanent"))
    if permanent:
        execute("UPDATE users SET status='banned', ban_permanent=1, ban_until=NULL WHERE id=%s", (uid,))
        msg = "已永久封禁，其在售商品已下架"
    else:
        try:
            days = int(data.get("days", 7))
        except (TypeError, ValueError):
            days = 7
        days = max(1, days)
        until = datetime.datetime.now() + datetime.timedelta(days=days)
        execute("UPDATE users SET status='banned', ban_permanent=0, ban_until=%s WHERE id=%s", (until, uid))
        msg = f"已限时封禁 {days} 天，其在售商品已下架"
    # 封禁用户其在售商品一并下架
    execute("UPDATE products SET status='off_sale' WHERE seller_id=%s AND status='on_sale'", (uid,))
    return jsonify({"code": 0, "msg": msg})


@admin_bp.route("/admin/users/<int:uid>/unban", methods=["POST"])
def admin_unban(uid):
    execute("UPDATE users SET status='normal', ban_permanent=0, ban_until=NULL WHERE id=%s", (uid,))
    return jsonify({"code": 0, "msg": "账号已解封"})


# ---------- 举报处理 ----------
@admin_bp.route("/admin/reports", methods=["GET"])
def admin_reports():
    status = request.args.get("status", "")
    where, args = ["1=1"], []
    if status:
        where.append("r.status=%s")
        args.append(status)
    where_clause = " AND ".join(where)
    rows = query_all(
        "SELECT r.*, u.nickname AS reporter_name FROM reports r "
        "LEFT JOIN users u ON r.reporter_id=u.id WHERE "
        + where_clause + " ORDER BY r.created_at DESC", args)
    return jsonify({"code": 0, "data": rows})


@admin_bp.route("/admin/reports/<int:rid>", methods=["GET"])
def admin_report_detail(rid):
    r = query_one(
        "SELECT r.*, u.nickname AS reporter_name FROM reports r "
        "LEFT JOIN users u ON r.reporter_id=u.id WHERE r.id=%s", (rid,))
    if not r:
        return jsonify({"code": 1, "msg": "举报不存在"})
    target = None
    if r["target_type"] == "product":
        target = query_one(
            "SELECT p.id, p.title, p.images, p.price, p.`condition`, p.status, p.report_count, "
            "u.nickname AS seller_name, u.student_no AS seller_no "
            "FROM products p LEFT JOIN users u ON p.seller_id=u.id WHERE p.id=%s", (r["target_id"],))
        if target:
            try:
                target["images"] = json.loads(target["images"]) if target["images"] else []
            except Exception:
                target["images"] = []
    else:
        target = query_one(
            "SELECT id, nickname, username, student_no, phone, report_count, status, created_at "
            "FROM users WHERE id=%s", (r["target_id"],))
    return jsonify({"code": 0, "data": {"report": r, "target": target}})


@admin_bp.route("/admin/reports/<int:rid>/resolve", methods=["POST"])
def admin_resolve(rid):
    r = query_one("SELECT * FROM reports WHERE id=%s", (rid,))
    if not r:
        return jsonify({"code": 1, "msg": "举报不存在"})
    execute("UPDATE reports SET status='resolved' WHERE id=%s", (rid,))
    if r["target_type"] == "product":
        execute("UPDATE products SET status='off_sale', report_count=0 WHERE id=%s", (r["target_id"],))
    else:
        execute("UPDATE users SET status='banned', ban_permanent=1, ban_until=NULL WHERE id=%s", (r["target_id"],))
    return jsonify({"code": 0, "msg": "已判定违规并处理"})


@admin_bp.route("/admin/reports/<int:rid>/ignore", methods=["POST"])
def admin_ignore(rid):
    r = query_one("SELECT * FROM reports WHERE id=%s", (rid,))
    if r and r["target_type"] == "product":
        execute("UPDATE products SET report_count=0 WHERE id=%s AND status='reported'", (r["target_id"],))
    execute("UPDATE reports SET status='ignored' WHERE id=%s", (rid,))
    return jsonify({"code": 0, "msg": "已驳回举报，对象恢复正常"})


# ---------- 分类管理 ----------
@admin_bp.route("/admin/categories", methods=["GET"])
def admin_categories():
    rows = query_all("SELECT * FROM categories ORDER BY sort")
    return jsonify({"code": 0, "data": rows})


@admin_bp.route("/admin/categories", methods=["POST"])
def admin_add_category():
    data = request.get_json(force=True) or {}
    name = (data.get("name") or "").strip()
    if not name:
        return jsonify({"code": 1, "msg": "分类名不能为空"})
    execute("INSERT INTO categories(name,icon,sort) VALUES(%s,'other',0)", (name,))
    return jsonify({"code": 0, "msg": "分类已添加"})


@admin_bp.route("/admin/categories/<int:cid>", methods=["DELETE"])
def admin_delete_category(cid):
    execute("DELETE FROM categories WHERE id=%s", (cid,))
    return jsonify({"code": 0, "msg": "分类已删除"})
