"""
核心调度器 Orchestrator
接收微信指令，分发到各功能模块，协调整个系统运作
"""
import threading
from loguru import logger

from modules.wechat.command_parser import Command, CommandType
from modules.wechat.sender import WeChatSender
from modules.content.post_manager import PostManager
from modules.emulator.publisher import Publisher
from modules.nurture.behavior_engine import BehaviorEngine
from modules.nurture.auto_reply import AutoReply
from modules.analytics.data_collector import DataCollector
from modules.config_manager import config
from db.database import Database


class Orchestrator:
    def __init__(self):
        self.db = Database(config.get("paths", "db_path", default="db/auto_keep.db"))
        self.post_mgr = PostManager(self.db, config.get("paths", "posts_dir", default="data/posts"))
        self.publisher = Publisher(self.db)
        self.behavior = BehaviorEngine(self.db)
        self.collector = DataCollector(self.db)
        self.auto_reply_module: AutoReply = None  # 在 sender 初始化后设置
        logger.info("Orchestrator 初始化完成")

    def set_sender(self, sender: WeChatSender, admin_wxid: str):
        self.auto_reply_module = AutoReply(self.db, sender, admin_wxid)

    def handle_command(self, cmd: Command, sender: WeChatSender, from_wxid: str):
        """统一指令入口，异步执行耗时操作"""
        logger.info(f"收到指令: {cmd.type.value} | 来自: {from_wxid}")

        # 即时回应（避免用户等待）
        quick_responses = {
            CommandType.START_BROWSE:    "⏳ 正在连接模拟器，开始浏览...",
            CommandType.STOP_BROWSE:     None,  # 立即处理
            CommandType.COLLECT_DATA:    "⏳ 正在采集数据，请稍候...",
            CommandType.COLLECT_POST:    "⏳ 正在采集数据，请稍候...",
            CommandType.PUBLISH_REQUEST: "⏳ 正在生成文案，请稍候...",
            CommandType.PUBLISH_CONFIRM: "⏳ 正在准备发布，请稍候...",
            CommandType.CHECK_MESSAGES:  "⏳ 正在检查消息...",
        }

        if cmd.type in quick_responses and quick_responses[cmd.type]:
            sender.send_text(quick_responses[cmd.type], from_wxid)

        # 分发处理
        if cmd.type == CommandType.PUBLISH_REQUEST:
            threading.Thread(
                target=self._handle_publish_request,
                args=(cmd, sender, from_wxid), daemon=True
            ).start()

        elif cmd.type == CommandType.PUBLISH_CONFIRM:
            threading.Thread(
                target=self._handle_publish_confirm,
                args=(cmd, sender, from_wxid), daemon=True
            ).start()

        elif cmd.type == CommandType.UPDATE_SETTING:
            self._handle_update_setting(cmd, sender, from_wxid)

        elif cmd.type == CommandType.UPDATE_ACCOUNT:
            self._handle_update_account(cmd, sender, from_wxid)

        elif cmd.type == CommandType.START_BROWSE:
            threading.Thread(
                target=lambda: sender.send_text(self.behavior.start_manual_session(), from_wxid),
                daemon=True
            ).start()

        elif cmd.type == CommandType.STOP_BROWSE:
            msg = self.behavior.stop_manual_session()
            sender.send_text(msg, from_wxid)

        elif cmd.type == CommandType.CHECK_MESSAGES:
            threading.Thread(
                target=self._handle_check_messages,
                args=(sender, from_wxid), daemon=True
            ).start()

        elif cmd.type == CommandType.REPLY_MESSAGE:
            self._handle_reply_message(cmd, sender, from_wxid)

        elif cmd.type == CommandType.COLLECT_DATA:
            threading.Thread(
                target=self._handle_collect_data,
                args=(None, sender, from_wxid), daemon=True
            ).start()

        elif cmd.type == CommandType.COLLECT_POST:
            threading.Thread(
                target=self._handle_collect_data,
                args=(cmd.post_id, sender, from_wxid), daemon=True
            ).start()

        elif cmd.type == CommandType.UNKNOWN:
            sender.send_text(
                "❓ 未识别的指令，支持的指令：\n"
                "[发布] 关键词\n"
                "[发布确认] ID:xxx\n"
                "[设定] key:value\n"
                "[开始浏览] [结束浏览]\n"
                "[查看消息]\n"
                "[数据统计]\n"
                "[统计] 笔记ID:xxx",
                from_wxid,
            )

    # ─── 具体处理方法 ─────────────────────────────────────────

    def _handle_publish_request(self, cmd: Command, sender: WeChatSender, wxid: str):
        """处理发布请求：生成文案并发回审核"""
        try:
            post_id = self.post_mgr.create_draft(cmd.keywords, cmd.images)
            if not post_id:
                sender.send_text("❌ 文案生成失败，请检查日志", wxid)
                return

            post = self.post_mgr.get_post(post_id)
            sender.send_post_review(
                post_id,
                post.get("title", ""),
                post.get("body", ""),
                post.get("hashtags", []),
                wxid,
            )
        except Exception as e:
            logger.error(f"发布请求处理失败: {e}")
            sender.send_text(f"❌ 文案生成异常：{str(e)[:100]}", wxid)

    def _handle_publish_confirm(self, cmd: Command, sender: WeChatSender, wxid: str):
        """处理发布确认：执行发布"""
        post_id = cmd.post_id
        if not self.post_mgr.approve_post(post_id):
            sender.send_text(f"❌ 文案 {post_id} 不存在或状态异常", wxid)
            return

        post = self.post_mgr.get_post(post_id)
        success, url, error = self.publisher.publish(post)

        if success:
            self.post_mgr.mark_published(post_id, url)
            sender.send_publish_result(post_id, True, url, wxid=wxid)
        else:
            self.post_mgr.mark_failed(post_id, error)
            sender.send_publish_result(post_id, False, error=error, wxid=wxid)

    def _handle_update_setting(self, cmd: Command, sender: WeChatSender, wxid: str):
        """更新系统设定"""
        try:
            # settings 更新需手动修改文件，此处仅做提示
            config.reload()
            sender.send_text(f"✅ 配置已重载\n更新项：{cmd.params}", wxid)
        except Exception as e:
            sender.send_text(f"❌ 配置更新失败：{e}", wxid)

    def _handle_update_account(self, cmd: Command, sender: WeChatSender, wxid: str):
        """更新账号配置"""
        try:
            config.update_account(cmd.params)
            sender.send_text(f"✅ 账号配置已更新：\n{chr(10).join(f'{k}: {v}' for k,v in cmd.params.items())}", wxid)
        except Exception as e:
            sender.send_text(f"❌ 账号配置更新失败：{e}", wxid)

    def _handle_check_messages(self, sender: WeChatSender, wxid: str):
        """检查消息"""
        if self.auto_reply_module:
            report = self.auto_reply_module.check_messages_summary()
        else:
            report = "消息检查模块未初始化"
        sender.send_text(report, wxid)

    def _handle_reply_message(self, cmd: Command, sender: WeChatSender, wxid: str):
        """手动回复消息"""
        message_id = cmd.params.get("message_id", "")
        content = cmd.params.get("content", "")
        if message_id and content:
            self.db.mark_comment_replied(message_id, content)
            sender.send_text(f"✅ 已标记回复消息 {message_id}", wxid)
        else:
            sender.send_text("❌ 回复指令格式错误", wxid)

    def _handle_collect_data(self, post_id, sender: WeChatSender, wxid: str):
        """采集数据并汇报"""
        try:
            if post_id:
                report = self.collector.collect_single(post_id)
            else:
                report = self.collector.collect_all()
            sender.send_analytics_report(report, wxid)
        except Exception as e:
            logger.error(f"数据采集失败: {e}")
            sender.send_text(f"❌ 数据采集失败：{str(e)[:100]}", wxid)

    # ─── 自动任务（APScheduler 调用） ────────────────────────

    def auto_nurture_task(self):
        """自动养号定时任务"""
        logger.info("执行自动养号任务...")
        self.behavior.start_auto_schedule()

    def auto_reply_task(self):
        """自动回复定时任务"""
        logger.info("执行自动回复任务...")
        if self.auto_reply_module:
            self.auto_reply_module.check_and_reply()

    def daily_analytics_task(self, sender: WeChatSender, admin_wxid: str):
        """每日数据统计任务"""
        logger.info("执行每日数据统计...")
        report = self.collector.collect_all()
        sender.send_analytics_report(report, admin_wxid)
