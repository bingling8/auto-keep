"""
微信消息发送模块
封装向指定联系人/群发送文本和图片
"""
import time
from pathlib import Path
from typing import Optional
from loguru import logger

# WeChatFerry 仅 Windows 可用；此处做平台适配，macOS 开发时 mock
try:
    from wcferry import Wcf
    WCF_AVAILABLE = True
except ImportError:
    WCF_AVAILABLE = False
    logger.warning("wcferry 未安装或非 Windows 环境，消息发送使用 Mock 模式")


class WeChatSender:
    def __init__(self, wcf=None, target_wxid: str = ""):
        """
        wcf       : Wcf 实例（由 listener 传入）
        target_wxid: 默认发送目标的 wxid
        """
        self.wcf = wcf
        self.target_wxid = target_wxid

    def send_text(self, text: str, wxid: Optional[str] = None) -> bool:
        """发送文本消息"""
        target = wxid or self.target_wxid
        if not target:
            logger.error("发送目标 wxid 未设置")
            return False

        if self.wcf and WCF_AVAILABLE:
            try:
                self.wcf.send_text(text, target)
                logger.info(f"[微信发送] -> {target}: {text[:50]}...")
                return True
            except Exception as e:
                logger.error(f"微信发送失败: {e}")
                return False
        else:
            # Mock 模式：打印到控制台
            print(f"\n📤 [MOCK 微信发送] -> {target}\n{text}\n{'─'*40}")
            return True

    def send_image(self, image_path: str, wxid: Optional[str] = None) -> bool:
        """发送图片消息"""
        target = wxid or self.target_wxid
        path = Path(image_path)
        if not path.exists():
            logger.error(f"图片不存在: {image_path}")
            return False

        if self.wcf and WCF_AVAILABLE:
            try:
                self.wcf.send_image(str(path.absolute()), target)
                return True
            except Exception as e:
                logger.error(f"微信发图失败: {e}")
                return False
        else:
            print(f"\n📤 [MOCK 微信发图] -> {target}: {image_path}\n{'─'*40}")
            return True

    def send_post_review(self, post_id: str, title: str, body: str, hashtags: list, wxid: Optional[str] = None) -> bool:
        """发送文案审核内容"""
        tags_str = " ".join(f"#{t}" for t in hashtags[:10])
        msg = (
            f"📝 文案已生成，请审核\n"
            f"{'═'*30}\n"
            f"📌 文案ID：{post_id}\n\n"
            f"📰 标题：\n{title}\n\n"
            f"📄 正文：\n{body}\n\n"
            f"🏷️ 标签：\n{tags_str}\n"
            f"{'═'*30}\n"
            f"✅ 审核通过请发送：\n[发布确认] ID:{post_id}"
        )
        return self.send_text(msg, wxid)

    def send_publish_result(self, post_id: str, success: bool, url: str = "", error: str = "", wxid: Optional[str] = None) -> bool:
        """发送发布结果通知"""
        if success:
            msg = f"✅ 发布成功！\n文案ID：{post_id}\n链接：{url}"
        else:
            msg = f"❌ 发布失败\n文案ID：{post_id}\n原因：{error}"
        return self.send_text(msg, wxid)

    def send_analytics_report(self, report: str, wxid: Optional[str] = None) -> bool:
        """发送数据统计报告"""
        return self.send_text(report, wxid)
