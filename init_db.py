# -*- coding: utf-8 -*-
"""一键初始化数据库：建库建表 + 默认管理员 + 演示数据。
运行前先在 config.py 填好 MySQL 密码，然后执行：python init_db.py
"""
import os
import pymysql
from config import DB_CONFIG
from db import execute, query_one
from security import hash_password

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _exec_schema():
    kwargs = dict(
        host=DB_CONFIG["host"], port=DB_CONFIG["port"],
        user=DB_CONFIG["user"], password=DB_CONFIG["password"],
        charset="utf8mb4", autocommit=True)
    if DB_CONFIG.get("ssl_ca"):
        kwargs["ssl"] = {"ca": DB_CONFIG["ssl_ca"]}
    conn = pymysql.connect(**kwargs)
    with conn.cursor() as cur:
        sql_text = open(os.path.join(BASE_DIR, "schema.sql"), encoding="utf-8").read()
        for stmt in [s.strip() for s in sql_text.split(";") if s.strip()]:
            cur.execute(stmt)
    conn.close()
    print("✅ 数据库表结构初始化完成")


def _seed():
    # 默认管理员：账号 admin / 密码 admin123
    execute(
        "INSERT INTO users(student_no,username,password_hash,nickname,role,status) "
        "VALUES('admin0001','admin',%s,'平台管理员','admin','normal')",
        (hash_password("admin123"),))

    # 演示买家 / 卖家
    execute(
        "INSERT INTO users(student_no,username,password_hash,nickname,status) "
        "VALUES('20240101','buyer',%s,'演示买家','normal')", (hash_password("123456"),))
    execute(
        "INSERT INTO users(student_no,username,password_hash,nickname,status) "
        "VALUES('20240202','seller',%s,'演示卖家','normal')", (hash_password("123456"),))

    seller = query_one("SELECT id FROM users WHERE username='seller'")["id"]
    samples = [
        ("二手高数教材（上下册）", "九成新，无划线，适合大一理工类专业", 15.0, 1, "北区图书馆"),
        ("四六级词汇书 乱序版", "有少量笔记，不影响阅读", 8.5, 1, "南区宿舍"),
        ("蓝牙耳机 降噪款", "八成新，配件齐全，换设备转出", 65.0, 2, "教学楼"),
        ("台式机械键盘 87键", "青轴，手感好，自用一年", 120.0, 2, "北区宿舍"),
        ("瑜伽垫 加厚防滑", "几乎全新，健身减脂用不上了", 20.0, 5, "体育馆"),
        ("台灯 可充电折叠", "三档调光，宿舍床头适用", 18.0, 3, "南区宿舍"),
    ]
    for title, desc, price, cat, campus in samples:
        execute(
            "INSERT INTO products(seller_id,category_id,title,description,price,images,campus,`condition`,status) "
            "VALUES(%s,%s,%s,%s,%s,'[]',%s,'九成新','on_sale')",
            (seller, cat, title, desc, price, campus))
    print("✅ 默认账号与演示数据已写入")
    print("   管理员：admin / admin123")
    print("   演示买家：buyer / 123456   演示卖家：seller / 123456")


if __name__ == "__main__":
    _exec_schema()
    _seed()
