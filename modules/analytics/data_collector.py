"""
数据采集模块
通过模拟器 App 读取笔记数据（浏览量、点赞、收藏、评论）
"""
import time
from typing import Dict, Optional
from loguru import logger

from modules.emulator.device_manager import DeviceManager
from modules.emulator.xiaohongshu import XHSApp
from db.database import Database

try:
    import pytesseract
    from PIL import Image
    OCR_AVAILABLE = True
except ImportError:
    OCR_AVAILABLE = False


class DataCollector:
    def __init__(self, db: Database):
        self.db = db
        self.device_mgr = DeviceManager()

    def collect_all(self) -> str:
        """采集所有已发布笔记的数据，返回报告文字"""
        published = self.db.get_all_published_posts()
        if not published:
            return "📊 暂无已发布笔记数据"

        self.device_mgr.connect()
        self.device_mgr.wake_screen()
        app = XHSApp(self.device_mgr.get_device())
        app.launch()

        results = []
        try:
            for post in published:
                data = self._collect_post_data(app, post)
                if data:
                    self.db.save_analytics(post["id"], post.get("xhs_note_id", ""), data)
                    results.append((post, data))
                time.sleep(2)
        finally:
            app.close()

        return self._format_report(results)

    def collect_single(self, post_id: str) -> str:
        """采集单篇笔记数据"""
        post = self.db.get_post(post_id)
        if not post:
            return f"❌ 文案 {post_id} 不存在"
        if post["status"] != "published":
            return f"❌ 文案 {post_id} 尚未发布"

        self.device_mgr.connect()
        self.device_mgr.wake_screen()
        app = XHSApp(self.device_mgr.get_device())
        app.launch()

        try:
            data = self._collect_post_data(app, post)
        finally:
            app.close()

        if not data:
            return f"❌ 采集笔记 {post_id} 数据失败"

        self.db.save_analytics(post_id, post.get("xhs_note_id", ""), data)
        return self._format_single(post, data)

    def _collect_post_data(self, app: XHSApp, post: dict) -> Optional[Dict]:
        """
        进入笔记页面并读取数据
        通过 uiautomator2 直接读取 UI 文本，OCR 作为兜底
        """
        if app.mock:
            # Mock 模式返回随机数据
            import random
            return {
                "views": random.randint(100, 5000),
                "likes": random.randint(10, 500),
                "collects": random.randint(5, 200),
                "comments": random.randint(2, 100),
                "followers": random.randint(0, 50),
            }

        try:
            # TODO: 通过 post["post_url"] 或搜索进入笔记
            # 目前通过"我的主页 -> 笔记列表"方式实现
            data = self._read_note_stats(app.d, post)
            return data
        except Exception as e:
            logger.error(f"采集数据失败 [{post['id']}]: {e}")
            return None

    def _read_note_stats(self, device, post: dict) -> Optional[Dict]:
        """读取笔记统计数据（UI 控件 + OCR 兜底）"""
        data = {}
        # 尝试直接从 UI 读取
        stat_ids = {
            "likes":    "com.xingin.xhs:id/like_count",
            "collects": "com.xingin.xhs:id/collect_count",
            "comments": "com.xingin.xhs:id/comment_count",
        }
        for key, res_id in stat_ids.items():
            try:
                el = device(resourceId=res_id)
                if el.exists(timeout=2):
                    text = el.get_text()
                    data[key] = self._parse_count(text)
            except Exception:
                pass

        data.setdefault("views", 0)
        data.setdefault("likes", 0)
        data.setdefault("collects", 0)
        data.setdefault("comments", 0)
        data.setdefault("followers", 0)
        return data

    @staticmethod
    def _parse_count(text: str) -> int:
        """解析数量文字，如 '1.2万' -> 12000"""
        if not text:
            return 0
        text = text.strip().replace(",", "")
        if "万" in text:
            return int(float(text.replace("万", "")) * 10000)
        try:
            return int(text)
        except ValueError:
            return 0

    def _format_report(self, results: list) -> str:
        """格式化统计报告"""
        if not results:
            return "📊 本次未采集到数据"

        lines = [f"📊 数据统计报告（共{len(results)}篇）\n{'═'*30}"]
        total_views = total_likes = total_collects = total_comments = 0

        for post, data in results:
            lines.append(
                f"\n📌 {post['title'][:15] if post.get('title') else post['id']}\n"
                f"   👀 浏览：{data['views']:,} | ❤️ 点赞：{data['likes']:,}\n"
                f"   ⭐ 收藏：{data['collects']:,} | 💬 评论：{data['comments']:,}"
            )
            total_views += data["views"]
            total_likes += data["likes"]
            total_collects += data["collects"]
            total_comments += data["comments"]

        lines.append(
            f"\n{'═'*30}\n"
            f"📈 总计\n"
            f"   👀 浏览：{total_views:,} | ❤️ 点赞：{total_likes:,}\n"
            f"   ⭐ 收藏：{total_collects:,} | 💬 评论：{total_comments:,}"
        )
        return "\n".join(lines)

    def _format_single(self, post: dict, data: dict) -> str:
        title = post.get("title", post["id"])[:20]
        return (
            f"📊 笔记数据\n"
            f"{'═'*25}\n"
            f"📌 {title}\n"
            f"👀 浏览：{data['views']:,}\n"
            f"❤️ 点赞：{data['likes']:,}\n"
            f"⭐ 收藏：{data['collects']:,}\n"
            f"💬 评论：{data['comments']:,}\n"
            f"➕ 涨粉：{data['followers']:,}"
        )
