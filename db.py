# -*- coding: utf-8 -*-
"""数据库连接与通用查询辅助。"""
import pymysql
from pymysql.cursors import DictCursor
from config import DB_CONFIG


def get_conn():
    kwargs = dict(
        host=DB_CONFIG["host"],
        port=DB_CONFIG["port"],
        user=DB_CONFIG["user"],
        password=DB_CONFIG["password"],
        database=DB_CONFIG["database"],
        charset=DB_CONFIG["charset"],
        cursorclass=DictCursor,
        autocommit=False,
    )
    if DB_CONFIG.get("ssl_ca"):
        kwargs["ssl"] = {"ca": DB_CONFIG["ssl_ca"]}
    conn = pymysql.connect(**kwargs)
    return conn


def query_all(sql, args=None):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args or ())
            return cur.fetchall()
    finally:
        conn.close()


def query_one(sql, args=None):
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, args or ())
            return cur.fetchone()
    finally:
        conn.close()


def execute(sql, args=None, last_id=False):
    """写操作，返回受影响行数（或自增主键）。"""
    conn = get_conn()
    try:
        with conn.cursor() as cur:
            rows = cur.execute(sql, args or ())
        conn.commit()
        return cur.lastrowid if last_id else rows
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
