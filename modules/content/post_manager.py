"""
文案管理器
负责文案的创建、存储、查询、更新
"""
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List

from loguru import logger

from db.database import Database
from modules.content.image_handler import ImageHandler
from modules.content.generator import ContentGenerator


def _gen_post_id() -> str:
    """生成文案ID：YYYYMMDD_HHmmSS"""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


class PostManager:
    def __init__(self, db: Database, posts_dir: str = "data/posts"):
        self.db = db
        self.posts_dir = Path(posts_dir)
        self.image_handler = ImageHandler(posts_dir)
        self.generator = ContentGenerator()

    def create_draft(self, keywords: List[str], source_images: List[str]) -> Optional[str]:
        """
        创建文案草稿（下载图片 + 生成文案 + 存库）
        返回 post_id
        """
        post_id = _gen_post_id()
        logger.info(f"创建文案 [{post_id}]，关键词: {keywords}")

        # 1. 保存图片
        saved_images = self.image_handler.save_images_for_post(post_id, source_images)
        if not saved_images and not source_images:
            logger.warning("未提供图片，将仅基于关键词生成文案")

        # 2. 存入数据库（draft 状态）
        self.db.create_post(post_id, keywords, saved_images)

        # 3. 生成文案
        try:
            result = self.generator.generate(keywords, saved_images)
            title = result.get("title", "")
            body = result.get("body", "")
            hashtags = result.get("hashtags", [])
        except Exception as e:
            logger.error(f"文案生成失败: {e}")
            self.db.update_post_status(post_id, "error", error_msg=str(e))
            return None

        # 4. 更新数据库
        self.db.update_post_content(post_id, title, body, hashtags)

        # 5. 保存 markdown 文件（便于人工查阅）
        self._save_markdown(post_id, keywords, title, body, hashtags)

        logger.info(f"文案草稿创建完成: {post_id}")
        return post_id

    def get_post(self, post_id: str) -> Optional[Dict]:
        return self.db.get_post(post_id)

    def approve_post(self, post_id: str) -> bool:
        """标记文案为待发布"""
        post = self.db.get_post(post_id)
        if not post:
            logger.error(f"文案不存在: {post_id}")
            return False
        if post["status"] not in ("pending_review", "draft"):
            logger.warning(f"文案 {post_id} 状态为 {post['status']}，无需重复确认")
        self.db.update_post_status(post_id, "approved")
        return True

    def mark_published(self, post_id: str, url: str = "", xhs_note_id: str = "") -> bool:
        return self.db.update_post_status(
            post_id, "published",
            post_url=url,
            xhs_note_id=xhs_note_id,
            published_at=datetime.now().isoformat(),
        )

    def mark_failed(self, post_id: str, error: str) -> bool:
        return self.db.update_post_status(post_id, "failed", error_msg=error)

    def list_pending_review(self) -> List[Dict]:
        return self.db.get_posts_by_status("pending_review")

    def list_approved(self) -> List[Dict]:
        return self.db.get_posts_by_status("approved")

    def _save_markdown(self, post_id: str, keywords: List[str], title: str, body: str, hashtags: List[str]):
        """保存文案为 Markdown 文件"""
        post_dir = self.posts_dir / post_id
        post_dir.mkdir(parents=True, exist_ok=True)
        tags_str = " ".join(f"#{t}" for t in hashtags)
        md = f"""# {title}

> 关键词：{', '.join(keywords)}
> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
> 文案ID：{post_id}

---

{body}

---

{tags_str}
"""
        (post_dir / "generated_copy.md").write_text(md, encoding="utf-8")
        logger.debug(f"Markdown 文案已保存: {post_dir}/generated_copy.md")
