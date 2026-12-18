-- =============================================================
-- 校园闲置物品交易平台 数据库初始化脚本（MySQL 8.0 / utf8mb4）
-- 数据库：campus_idle
-- =============================================================
DROP DATABASE IF EXISTS campus_idle;
CREATE DATABASE campus_idle DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE campus_idle;

-- ---------- 用户表 ----------
CREATE TABLE users (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    student_no    VARCHAR(20)  NOT NULL UNIQUE COMMENT '学号（校内身份）',
    username      VARCHAR(50)  NOT NULL UNIQUE COMMENT '登录账号',
    password_hash VARCHAR(255) NOT NULL,
    nickname      VARCHAR(50)  DEFAULT '校园用户',
    avatar        VARCHAR(255) DEFAULT '',
    phone         VARCHAR(20)  DEFAULT '',
    role          ENUM('user','admin') DEFAULT 'user',
    status        ENUM('normal','banned') DEFAULT 'normal',
    ban_permanent TINYINT DEFAULT 0 COMMENT '1=永久封禁',
    ban_until     DATETIME NULL COMMENT '限时封禁到期时间，NULL 表示不限/未封',
    report_count  INT DEFAULT 0 COMMENT '被举报累计次数',
    created_at    DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------- 商品分类表 ----------
CREATE TABLE categories (
    id    INT AUTO_INCREMENT PRIMARY KEY,
    name  VARCHAR(30) NOT NULL,
    icon  VARCHAR(50) DEFAULT '',
    sort  INT DEFAULT 0
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------- 商品表 ----------
CREATE TABLE products (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    seller_id    INT NOT NULL,
    category_id  INT NOT NULL,
    title        VARCHAR(80) NOT NULL,
    description  TEXT,
    price        DECIMAL(10,2) NOT NULL DEFAULT 0,
    images       TEXT COMMENT '图片路径，JSON 数组字符串',
    campus       VARCHAR(50) DEFAULT '' COMMENT '所在校区/交易地点',
    `condition`  VARCHAR(20) DEFAULT '九成新' COMMENT '成色',
    status       ENUM('on_sale','off_sale','sold','reported') DEFAULT 'on_sale',
    view_count   INT DEFAULT 0,
    report_count INT DEFAULT 0,
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (seller_id) REFERENCES users(id),
    FOREIGN KEY (category_id) REFERENCES categories(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------- 购物车表 ----------
CREATE TABLE carts (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    buyer_id   INT NOT NULL,
    product_id INT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uk_buyer_product (buyer_id, product_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------- 订单表（模拟交易，不接入真实支付）----------
CREATE TABLE orders (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    order_no   VARCHAR(32) NOT NULL UNIQUE,
    buyer_id   INT NOT NULL,
    seller_id  INT NOT NULL,
    product_id INT NOT NULL,
    amount     DECIMAL(10,2) NOT NULL,
    status     ENUM('pending','paid','completed','cancelled') DEFAULT 'pending',
    buyer_phone VARCHAR(20) DEFAULT '' COMMENT '下单时快照的买家手机号',
    seller_phone VARCHAR(20) DEFAULT '' COMMENT '下单时快照的卖家手机号',
    contact    VARCHAR(100) DEFAULT '' COMMENT '买家留言/联系方式',
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    paid_at    DATETIME NULL,
    FOREIGN KEY (buyer_id) REFERENCES users(id),
    FOREIGN KEY (seller_id) REFERENCES users(id),
    FOREIGN KEY (product_id) REFERENCES products(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------- 站内私信表（买家卖家沟通）----------
CREATE TABLE messages (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    from_id    INT NOT NULL,
    to_id      INT NOT NULL,
    product_id INT NULL,
    content    TEXT NOT NULL,
    is_read    TINYINT DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------- 举报表 ----------
CREATE TABLE reports (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    reporter_id INT NOT NULL,
    target_type ENUM('product','user') NOT NULL,
    target_id   INT NOT NULL,
    reason      VARCHAR(50) NOT NULL,
    detail      VARCHAR(255) DEFAULT '',
    status      ENUM('pending','resolved','ignored') DEFAULT 'pending',
    created_at  DATETIME DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------- 客服争议工单（买卖双方有争议时联系官方）----------
CREATE TABLE disputes (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    reporter_id  INT NOT NULL COMMENT '提交方（买家/卖家）',
    respondent_id INT NOT NULL COMMENT '被申诉方',
    product_id   INT NULL,
    order_id     INT NULL,
    reason       VARCHAR(50) NOT NULL COMMENT '争议类型',
    detail       VARCHAR(255) DEFAULT '',
    status       ENUM('pending','resolved','ignored') DEFAULT 'pending',
    created_at   DATETIME DEFAULT CURRENT_TIMESTAMP,
    resolved_at  DATETIME NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- ---------- 分类初始数据 ----------
INSERT INTO categories (name, icon, sort) VALUES
('教材书籍', 'book', 1),
('电子数码', 'digital', 2),
('生活家居', 'home', 3),
('服饰鞋包', 'clothes', 4),
('运动户外', 'sport', 5),
('美妆配饰', 'beauty', 6),
('乐器文娱', 'hobby', 7),
('其他杂物', 'other', 8);
