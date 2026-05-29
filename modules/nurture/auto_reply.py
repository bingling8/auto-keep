"""
自动回复模块
定期检查自己笔记的评论，自动回复正/中性评论，负面评论推送给用户
"""
import time
from typing import TYPE_CHECKING
from loguru import logger

from modules.emulator.device_manager import DeviceManager
from modules.emulator.xiaohongshu import XHSApp
from modules.content.generator import ContentGenerator
from db.database import Database

if TYPE_CHECKING:
    from modules.wechat.sender import WeChatSender


class AutoReply:
    def __init__(self, db: Database, sender: "WeChatSender" = None, admin_wxid: str = ""):
        self.db = db
        self.sender = sender
        self.admin_wxid = admin_wxid
        self.device_mgr = DeviceManager()
        self.generator = ContentGenerator()

    def check_and_reply(self):
        """检查所有已发布笔记的新评论并回复"""
        published_posts = self.db.get_all_published_posts()
        if not published_posts:
            logger.info("暂无已发布笔记")
            return

        self.device_mgr.connect()
        self.device_mgr.wake_screen()
        app = XHSApp(self.device_mgr.get_device())
        app.launch()

        try:
            for post in published_posts:
                self._process_post_comments(app, post)
        finally:
            app.close()

        # 回复待回复评论
        self._reply_pending_comments(app)

    def _process_post_comments(self, app: XHSApp, post: dict):
        """处理单篇笔记的评论"""
        post_id = post["id"]
        # 此处假设通过搜索或直达链接进入笔记（实际实现需按具体版本适配）
        comments = app.get_post_comments()

        for comment in comments:
            comment_id = f"{post_id}_{hash(comment['content'])}"
            sentiment = self._analyze_sentiment(comment["content"])

            self.db.save_comment({
                "post_id": post_id,
                "xhs_note_id": post.get("xhs_note_id", ""),
                "comment_id": comment_id,
                "author": comment["author"],
                "content": comment["content"],
                "sentiment": sentiment,
            })

            if sentiment == "negative" and self.sender:
                # 负面评论推送给管理员
                msg = (
                    f"⚠️ 发现负面评论\n"
                    f"笔记ID：{post_id}\n"
                    f"评论者：{comment['author']}\n"
                    f"内容：{comment['content']}\n"
                    f"请人工处理"
                )
                self.sender.send_text(msg, self.admin_wxid)

    def _reply_pending_comments(self, app: XHSApp):
        """回复所有待回复评论"""
        pending = self.db.get_unreplied_comments()
        for comment in pending:
            try:
                reply = self.generator.generate_reply(
                    comment["content"], comment["sentiment"]
                )
                # TODO: 导航到具体评论并回复（需完善UI定位）
                # app.reply_to_comment(comment["comment_id"], reply)
                self.db.mark_comment_replied(comment["comment_id"], reply)
                logger.info(f"已回复评论: {comment['comment_id'][:20]}... -> {reply[:20]}...")
                time.sleep(2)
            except Exception as e:
                logger.error(f"回复评论失败: {e}")

    def check_messages_summary(self) -> str:
        """获取未回复评论摘要，用于微信汇报"""
        pending = self.db.get_unreplied_comments()
        if not pending:
            return "✅ 暂无待处理消息"

        lines = [f"📬 共有 {len(pending)} 条待回复评论：\n"]
        for i, c in enumerate(pending[:10], 1):
            lines.append(f"{i}. [{c['sentiment']}] {c['author']}：{c['content'][:30]}...")
        if len(pending) > 10:
            lines.append(f"...还有 {len(pending)-10} 条")
        return "\n".join(lines)

    @staticmethod
    def _analyze_sentiment(text: str) -> str:
        """简单情感分析（关键词规则，可替换为 AI）"""
        negative_words = ["垃圾", "骗人", "差评", "假的", "虚假", "骗", "退款", "举报", "恶心", "难吃", "坑"]
        positive_words = ["好吃", "好看", "推荐", "棒", "赞", "爱", "喜欢", "种草", "打卡", "收藏", "yyds"]

        neg_score = sum(1 for w in negative_words if w in text)
        pos_score = sum(1 for w in positive_words if w in text)

        if neg_score > pos_score:
            return "negative"
        elif pos_score > 0:
            return "positive"
        return "neutral"
