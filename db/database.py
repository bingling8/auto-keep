"""
数据库层 - SQLite封装
管理文案、账号状态、统计数据
"""
import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict, Any
from loguru import logger


class Database:
    def __init__(self, db_path: str = "db/auto_keep.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_tables()

    def _get_conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_tables(self):
        """初始化所有表"""
        with self._get_conn() as conn:
            conn.executescript("""
                -- 文案表
                CREATE TABLE IF NOT EXISTS posts (
                    id          TEXT PRIMARY KEY,
                    keywords    TEXT NOT NULL,
                    title       TEXT,
                    body        TEXT,
                    hashtags    TEXT,
                    images      TEXT,
                    status      TEXT DEFAULT 'draft',
                    post_url    TEXT,
                    xhs_note_id TEXT,
                    created_at  TEXT NOT NULL,
                    published_at TEXT,
                    error_msg   TEXT
                );

                -- 统计数据表
                CREATE TABLE IF NOT EXISTS analytics (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    post_id     TEXT NOT NULL,
                    xhs_note_id TEXT,
                    views       INTEGER DEFAULT 0,
                    likes       INTEGER DEFAULT 0,
                    collects    INTEGER DEFAULT 0,
                    comments    INTEGER DEFAULT 0,
                    followers   INTEGER DEFAULT 0,
                    collected_at TEXT NOT NULL,
                    FOREIGN KEY (post_id) REFERENCES posts(id)
                );

                -- 评论记录表
                CREATE TABLE IF NOT EXISTS comment_records (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    post_id     TEXT,
                    xhs_note_id TEXT,
                    comment_id  TEXT UNIQUE,
                    author      TEXT,
                    content     TEXT,
                    sentiment   TEXT,
                    replied     INTEGER DEFAULT 0,
                    reply_content TEXT,
                    created_at  TEXT NOT NULL
                );

                -- 系统日志表
                CREATE TABLE IF NOT EXISTS system_logs (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    level       TEXT,
                    module      TEXT,
                    message     TEXT,
                    created_at  TEXT NOT NULL
                );

                -- 账号行为记录表
                CREATE TABLE IF NOT EXISTS nurture_logs (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    action      TEXT NOT NULL,
                    target_url  TEXT,
                    result      TEXT,
                    created_at  TEXT NOT NULL
                );
            """)
        logger.info("数据库初始化完成")

    # ─── 文案相关 ────────────────────────────────────────────

    def create_post(self, post_id: str, keywords: List[str], images: List[str]) -> bool:
        try:
            with self._get_conn() as conn:
                conn.execute(
                    "INSERT INTO posts (id, keywords, images, created_at) VALUES (?,?,?,?)",
                    (
                        post_id,
                        json.dumps(keywords, ensure_ascii=False),
                        json.dumps(images, ensure_ascii=False),
                        datetime.now().isoformat(),
                    ),
                )
            return True
        except Exception as e:
            logger.error(f"创建文案记录失败: {e}")
            return False

    def update_post_content(self, post_id: str, title: str, body: str, hashtags: List[str]) -> bool:
        try:
            with self._get_conn() as conn:
                conn.execute(
                    "UPDATE posts SET title=?, body=?, hashtags=?, status='pending_review' WHERE id=?",
                    (title, body, json.dumps(hashtags, ensure_ascii=False), post_id),
                )
            return True
        except Exception as e:
            logger.error(f"更新文案内容失败: {e}")
            return False

    def update_post_status(self, post_id: str, status: str, **kwargs) -> bool:
        try:
            fields = ["status=?"]
            values = [status]
            for k, v in kwargs.items():
                fields.append(f"{k}=?")
                values.append(v)
            values.append(post_id)
            sql = f"UPDATE posts SET {', '.join(fields)} WHERE id=?"
            with self._get_conn() as conn:
                conn.execute(sql, values)
            return True
        except Exception as e:
            logger.error(f"更新文案状态失败: {e}")
            return False

    def get_post(self, post_id: str) -> Optional[Dict]:
        with self._get_conn() as conn:
            row = conn.execute("SELECT * FROM posts WHERE id=?", (post_id,)).fetchone()
            if row:
                d = dict(row)
                d["keywords"] = json.loads(d["keywords"])
                d["images"] = json.loads(d["images"]) if d["images"] else []
                d["hashtags"] = json.loads(d["hashtags"]) if d["hashtags"] else []
                return d
        return None

    def get_posts_by_status(self, status: str) -> List[Dict]:
        with self._get_conn() as conn:
            rows = conn.execute("SELECT * FROM posts WHERE status=? ORDER BY created_at DESC", (status,)).fetchall()
            result = []
            for row in rows:
                d = dict(row)
                d["keywords"] = json.loads(d["keywords"])
                d["images"] = json.loads(d["images"]) if d["images"] else []
                d["hashtags"] = json.loads(d["hashtags"]) if d["hashtags"] else []
                result.append(d)
            return result

    def get_all_published_posts(self) -> List[Dict]:
        return self.get_posts_by_status("published")

    # ─── 统计相关 ────────────────────────────────────────────

    def save_analytics(self, post_id: str, xhs_note_id: str, data: Dict) -> bool:
        try:
            with self._get_conn() as conn:
                conn.execute(
                    """INSERT INTO analytics
                       (post_id, xhs_note_id, views, likes, collects, comments, followers, collected_at)
                       VALUES (?,?,?,?,?,?,?,?)""",
                    (
                        post_id,
                        xhs_note_id,
                        data.get("views", 0),
                        data.get("likes", 0),
                        data.get("collects", 0),
                        data.get("comments", 0),
                        data.get("followers", 0),
                        datetime.now().isoformat(),
                    ),
                )
            return True
        except Exception as e:
            logger.error(f"保存统计数据失败: {e}")
            return False

    def get_latest_analytics(self, post_id: str) -> Optional[Dict]:
        with self._get_conn() as conn:
            row = conn.execute(
                "SELECT * FROM analytics WHERE post_id=? ORDER BY collected_at DESC LIMIT 1",
                (post_id,),
            ).fetchone()
            return dict(row) if row else None

    # ─── 评论相关 ────────────────────────────────────────────

    def save_comment(self, comment: Dict) -> bool:
        try:
            with self._get_conn() as conn:
                conn.execute(
                    """INSERT OR IGNORE INTO comment_records
                       (post_id, xhs_note_id, comment_id, author, content, sentiment, created_at)
                       VALUES (?,?,?,?,?,?,?)""",
                    (
                        comment.get("post_id"),
                        comment.get("xhs_note_id"),
                        comment.get("comment_id"),
                        comment.get("author"),
                        comment.get("content"),
                        comment.get("sentiment", "neutral"),
                        datetime.now().isoformat(),
                    ),
                )
            return True
        except Exception as e:
            logger.error(f"保存评论失败: {e}")
            return False

    def get_unreplied_comments(self) -> List[Dict]:
        with self._get_conn() as conn:
            rows = conn.execute(
                "SELECT * FROM comment_records WHERE replied=0 AND sentiment != 'negative' ORDER BY created_at ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def mark_comment_replied(self, comment_id: str, reply_content: str) -> bool:
        try:
            with self._get_conn() as conn:
                conn.execute(
                    "UPDATE comment_records SET replied=1, reply_content=? WHERE comment_id=?",
                    (reply_content, comment_id),
                )
            return True
        except Exception as e:
            logger.error(f"标记评论已回复失败: {e}")
            return False

    # ─── 养号日志 ────────────────────────────────────────────

    def log_nurture_action(self, action: str, target_url: str = "", result: str = ""):
        try:
            with self._get_conn() as conn:
                conn.execute(
                    "INSERT INTO nurture_logs (action, target_url, result, created_at) VALUES (?,?,?,?)",
                    (action, target_url, result, datetime.now().isoformat()),
                )
        except Exception as e:
            logger.error(f"记录养号日志失败: {e}")
