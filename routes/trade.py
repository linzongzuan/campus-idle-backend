# -*- coding: utf-8 -*-
"""购物车 + 订单（模拟支付，不接入真实资金）。"""
import datetime
import random
from flask import Blueprint, request, jsonify
from db import query_all, query_one, execute, get_conn
from security import login_required

trade_bp = Blueprint("trade", __name__)


def _new_order_no():
    return datetime.datetime.now().strftime("%Y%m%d%H%M%S") + f"{random.randint(1000, 9999)}"


# ---------- 购物车 ----------
@trade_bp.route("/cart", methods=["GET"])
@login_required
def cart_list():
    rows = query_all(
        "SELECT c.id AS cart_id, p.*, u.nickname AS seller_name "
        "FROM carts c JOIN products p ON c.product_id=p.id "
        "LEFT JOIN users u ON p.seller_id=u.id "
        "WHERE c.buyer_id=%s ORDER BY c.created_at DESC",
        (request.current_user["id"],))
    for r in rows:
        import json
        r["images"] = json.loads(r["images"]) if r["images"] else []
    return jsonify({"code": 0, "data": rows})


@trade_bp.route("/cart", methods=["POST"])
@login_required
def cart_add():
    data = request.get_json(force=True) or {}
    product_id = data.get("product_id")
    p = query_one("SELECT * FROM products WHERE id=%s", (product_id,))
    if not p:
        return jsonify({"code": 1, "msg": "商品不存在"})
    if p["seller_id"] == request.current_user["id"]:
        return jsonify({"code": 1, "msg": "不能购买自己发布的商品"})
    if p["status"] != "on_sale":
        return jsonify({"code": 1, "msg": "该商品已下架或已售出"})
    try:
        execute("INSERT INTO carts(buyer_id,product_id) VALUES(%s,%s)",
                (request.current_user["id"], product_id))
    except Exception:
        return jsonify({"code": 1, "msg": "已在购物车中"})
    return jsonify({"code": 0, "msg": "已加入购物车"})


@trade_bp.route("/cart/<int:cart_id>", methods=["DELETE"])
@login_required
def cart_remove(cart_id):
    execute("DELETE FROM carts WHERE id=%s AND buyer_id=%s",
            (cart_id, request.current_user["id"]))
    return jsonify({"code": 0, "msg": "已移除"})


# ---------- 下单（生成待支付订单）----------
@trade_bp.route("/orders", methods=["POST"])
@login_required
def create_order():
    data = request.get_json(force=True) or {}
    product_id = data.get("product_id")
    contact = (data.get("contact") or "").strip()
    p = query_one("SELECT * FROM products WHERE id=%s", (product_id,))
    if not p:
        return jsonify({"code": 1, "msg": "商品不存在"})
    if p["seller_id"] == request.current_user["id"]:
        return jsonify({"code": 1, "msg": "不能购买自己发布的商品"})
    if p["status"] != "on_sale":
        return jsonify({"code": 1, "msg": "该商品已下架或已售出，无法下单"})

    order_no = _new_order_no()
    buyer = query_one("SELECT phone FROM users WHERE id=%s", (request.current_user["id"],))
    seller = query_one("SELECT phone FROM users WHERE id=%s", (p["seller_id"],))
    oid = execute(
        "INSERT INTO orders(order_no,buyer_id,seller_id,product_id,amount,status,buyer_phone,seller_phone,contact) "
        "VALUES(%s,%s,%s,%s,%s,'pending',%s,%s,%s)",
        (order_no, request.current_user["id"], p["seller_id"], product_id, p["price"],
         (buyer["phone"] or "") if buyer else "", (seller["phone"] or "") if seller else "", contact),
        last_id=True)
    # 下单后移出购物车
    execute("DELETE FROM carts WHERE buyer_id=%s AND product_id=%s",
            (request.current_user["id"], product_id))
    return jsonify({"code": 0, "msg": "下单成功，请完成付款", "data": {"order_id": oid, "order_no": order_no}})


# ---------- 模拟付款：付款成功即把商品标记为已售，防止一物多卖 ----------
@trade_bp.route("/orders/<int:oid>/pay", methods=["POST"])
@login_required
def pay_order(oid):
    order = query_one("SELECT * FROM orders WHERE id=%s", (oid,))
    if not order:
        return jsonify({"code": 1, "msg": "订单不存在"})
    if order["buyer_id"] != request.current_user["id"]:
        return jsonify({"code": 1, "msg": "无权操作该订单"})
    if order["status"] != "pending":
        return jsonify({"code": 1, "msg": "订单当前状态不可付款"})

    conn = get_conn()
    try:
        with conn.cursor() as cur:
            # 事务内再次校验商品状态，避免并发超卖
            cur.execute("SELECT status FROM products WHERE id=%s FOR UPDATE", (order["product_id"],))
            p = cur.fetchone()
            if p["status"] != "on_sale":
                conn.rollback()
                return jsonify({"code": 1, "msg": "商品已被他人抢先购买"})
            cur.execute("UPDATE orders SET status='paid', paid_at=%s WHERE id=%s",
                        (datetime.datetime.now(), oid))
            cur.execute("UPDATE products SET status='sold' WHERE id=%s", (order["product_id"],))
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return jsonify({"code": 0, "msg": "模拟付款成功，商品已售出"})


# ---------- 取消订单 ----------
@trade_bp.route("/orders/<int:oid>/cancel", methods=["POST"])
@login_required
def cancel_order(oid):
    order = query_one("SELECT * FROM orders WHERE id=%s", (oid,))
    if not order:
        return jsonify({"code": 1, "msg": "订单不存在"})
    if order["buyer_id"] != request.current_user["id"]:
        return jsonify({"code": 1, "msg": "无权操作"})
    if order["status"] not in ("pending",):
        return jsonify({"code": 1, "msg": "当前状态不可取消"})
    execute("UPDATE orders SET status='cancelled' WHERE id=%s", (oid,))
    execute("UPDATE products SET status='on_sale' WHERE id=%s", (order["product_id"],))
    return jsonify({"code": 0, "msg": "订单已取消，商品重新上架"})


# ---------- 确认收货，交易完成 ----------
@trade_bp.route("/orders/<int:oid>/complete", methods=["POST"])
@login_required
def complete_order(oid):
    order = query_one("SELECT * FROM orders WHERE id=%s", (oid,))
    if not order:
        return jsonify({"code": 1, "msg": "订单不存在"})
    if order["buyer_id"] != request.current_user["id"]:
        return jsonify({"code": 1, "msg": "无权操作"})
    if order["status"] != "paid":
        return jsonify({"code": 1, "msg": "当前状态不可确认收货"})
    execute("UPDATE orders SET status='completed' WHERE id=%s", (oid,))
    return jsonify({"code": 0, "msg": "交易已完成"})


# ---------- 订单列表（买家 / 卖家视角）----------
@trade_bp.route("/orders", methods=["GET"])
@login_required
def order_list():
    role = request.args.get("role", "buyer")
    uid = request.current_user["id"]
    if role == "seller":
        rows = query_all(
            "SELECT o.*, p.title, p.images, u.nickname AS counterparty_name, u.phone AS counterparty_phone "
            "FROM orders o JOIN products p ON o.product_id=p.id "
            "LEFT JOIN users u ON o.buyer_id=u.id WHERE o.seller_id=%s ORDER BY o.created_at DESC", (uid,))
    else:
        rows = query_all(
            "SELECT o.*, p.title, p.images, u.nickname AS counterparty_name, u.phone AS counterparty_phone "
            "FROM orders o JOIN products p ON o.product_id=p.id "
            "LEFT JOIN users u ON o.seller_id=u.id WHERE o.buyer_id=%s ORDER BY o.created_at DESC", (uid,))
    import json
    for r in rows:
        r["images"] = json.loads(r["images"]) if r["images"] else []
    return jsonify({"code": 0, "data": rows})
