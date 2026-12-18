# -*- coding: utf-8 -*-
"""商品：分类、列表检索筛选、详情、发布、上传、管理我的商品。"""
import os
import json
import uuid
from flask import Blueprint, request, jsonify, current_app
from db import query_all, query_one, execute
from security import login_required
from config import UPLOAD_FOLDER, ALLOWED_IMAGE_EXT, AUTO_HIDE_REPORT_COUNT

product_bp = Blueprint("product", __name__)


def _parse_images(raw):
    if not raw:
        return []
    try:
        return json.loads(raw)
    except Exception:
        return []


def _normalize_img(u):
    """去掉可能带在前面的本机主机，统一存 /uploads/... 相对路径。"""
    if not u:
        return u
    for host in ("http://127.0.0.1:5000", "http://localhost:5000", "http://127.0.0.1", "http://localhost"):
        if u.startswith(host):
            u = u[len(host):]
    return u


# ---------- 分类 ----------
@product_bp.route("/categories", methods=["GET"])
def categories():
    rows = query_all("SELECT id, name, icon, sort FROM categories ORDER BY sort")
    return jsonify({"code": 0, "data": rows})


# ---------- 商品列表（搜索 + 分类 + 成色 + 排序 + 分页）----------
@product_bp.route("/products", methods=["GET"])
def product_list():
    keyword = request.args.get("keyword", "").strip()
    category_id = request.args.get("category_id", "")
    condition = request.args.get("condition", "")
    sort = request.args.get("sort", "latest")
    page = max(int(request.args.get("page", 1)), 1)
    size = int(request.args.get("size", 10))

    where = ["p.status = 'on_sale'"]
    args = []
    if keyword:
        where.append("(p.title LIKE %s OR p.description LIKE %s)")
        args += [f"%{keyword}%", f"%{keyword}%"]
    if category_id:
        where.append("p.category_id=%s")
        args.append(category_id)
    if condition:
        where.append("p.`condition`=%s")
        args.append(condition)

    order = {"latest": "p.created_at DESC", "price_asc": "p.price ASC",
             "price_desc": "p.price DESC", "views": "p.view_count DESC"}.get(sort, "p.created_at DESC")

    sql = ("SELECT p.*, u.nickname AS seller_name, u.avatar AS seller_avatar "
           "FROM products p LEFT JOIN users u ON p.seller_id=u.id "
           "WHERE " + " AND ".join(where) + f" ORDER BY {order} LIMIT %s OFFSET %s")
    args += [size, (page - 1) * size]
    rows = query_all(sql, args)
    for r in rows:
        r["images"] = _parse_images(r["images"])
    return jsonify({"code": 0, "data": rows, "total": len(rows)})


# ---------- 商品详情 ----------
@product_bp.route("/products/<int:pid>", methods=["GET"])
def product_detail(pid):
    p = query_one(
        "SELECT p.*, u.nickname AS seller_name, u.avatar AS seller_avatar, u.student_no AS seller_no "
        "FROM products p LEFT JOIN users u ON p.seller_id=u.id WHERE p.id=%s", (pid,))
    if not p:
        return jsonify({"code": 1, "msg": "商品不存在"})
    p["images"] = _parse_images(p["images"])
    execute("UPDATE products SET view_count=view_count+1 WHERE id=%s", (pid,))
    return jsonify({"code": 0, "data": p})


# ---------- 图片上传 ----------
@product_bp.route("/upload", methods=["POST"])
@login_required
def upload_image():
    if "file" not in request.files:
        return jsonify({"code": 1, "msg": "未选择文件"})
    f = request.files["file"]
    if not f.filename:
        return jsonify({"code": 1, "msg": "文件名为空"})
    ext = f.filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED_IMAGE_EXT:
        return jsonify({"code": 1, "msg": "仅支持图片格式"})
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    name = uuid.uuid4().hex + "." + ext
    f.save(os.path.join(UPLOAD_FOLDER, name))
    return jsonify({"code": 0, "data": {"url": f"/uploads/{name}"}})


# ---------- 发布商品 ----------
@product_bp.route("/products", methods=["POST"])
@login_required
def publish():
    data = request.get_json(force=True) or {}
    title = (data.get("title") or "").strip()
    price = data.get("price")
    images = data.get("images") or []
    description = (data.get("description") or "").strip()
    campus = (data.get("campus") or "").strip()
    cond = (data.get("condition") or "九成新").strip()
    category_id = data.get("category_id")

    if not title or price is None or not images:
        return jsonify({"code": 1, "msg": "标题、价格、商品图片为必填项"})
    images = [_normalize_img(i) for i in images if i]
    try:
        price = float(price)
        if price < 0:
            raise ValueError
    except ValueError:
        return jsonify({"code": 1, "msg": "价格格式不正确"})
    if not category_id:
        return jsonify({"code": 1, "msg": "请选择商品分类"})

    pid = execute(
        "INSERT INTO products(seller_id,category_id,title,description,price,images,campus,`condition`,status) "
        "VALUES(%s,%s,%s,%s,%s,%s,%s,%s,'on_sale')",
        (request.current_user["id"], category_id, title, description, price,
         json.dumps(images, ensure_ascii=False), campus, cond),
        last_id=True,
    )
    return jsonify({"code": 0, "msg": "发布成功", "data": {"id": pid}})


# ---------- 我的商品（卖家视角，含上下架）----------
@product_bp.route("/my/products", methods=["GET"])
@login_required
def my_products():
    rows = query_all(
        "SELECT * FROM products WHERE seller_id=%s ORDER BY created_at DESC",
        (request.current_user["id"],))
    for r in rows:
        r["images"] = _parse_images(r["images"])
    return jsonify({"code": 0, "data": rows})


# ---------- 修改商品上下架 / 删除 ----------
@product_bp.route("/products/<int:pid>/status", methods=["POST"])
@login_required
def change_status(pid):
    p = query_one("SELECT * FROM products WHERE id=%s", (pid,))
    if not p:
        return jsonify({"code": 1, "msg": "商品不存在"})
    if p["seller_id"] != request.current_user["id"]:
        return jsonify({"code": 1, "msg": "无权操作该商品"})
    data = request.get_json(force=True) or {}
    status = data.get("status")
    if status not in ("on_sale", "off_sale"):
        return jsonify({"code": 1, "msg": "状态不合法"})
    execute("UPDATE products SET status=%s WHERE id=%s", (status, pid))
    return jsonify({"code": 0, "msg": "操作成功"})


@product_bp.route("/products/<int:pid>", methods=["DELETE"])
@login_required
def delete_product(pid):
    p = query_one("SELECT * FROM products WHERE id=%s", (pid,))
    if not p:
        return jsonify({"code": 1, "msg": "商品不存在"})
    if p["seller_id"] != request.current_user["id"]:
        return jsonify({"code": 1, "msg": "无权删除该商品"})
    execute("DELETE FROM products WHERE id=%s", (pid,))
    return jsonify({"code": 0, "msg": "已删除"})
