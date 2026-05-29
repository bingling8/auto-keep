"""
微信监听模块
监听来自指定联系人的消息，解析指令后分发给 Orchestrator 处理
支持 WeChatFerry（Windows）和 Mock 模式（开发调试）
"""
import os
import time
import threading
from pathlib import Path
from typing import Callable, List, Optional
from loguru import logger

from modules.wechat.command_parser import CommandParser, Command, CommandType
from modules.wechat.sender import WeChatSender
from modules.config_manager import config

try:
    from wcferry import Wcf, WxMsg
    WCF_AVAILABLE = True
except ImportError:
    WCF_AVAILABLE = False


class WeChatListener:
    def __init__(self, on_command: Callable[[Command, WeChatSender, str], None]):
        """
        on_command: 收到合法指令时的回调 (command, sender, from_wxid)
        """
        self.on_command = on_command
        self.parser = CommandParser()
        self.wcf: Optional[object] = None
        self.sender: Optional[WeChatSender] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._pending_images: List[str] = []

        self.admin_wxid = config.get("wechat", "admin_wxid", default="")
        self.target_contact = config.get("wechat", "target_contact", default="")
        self.temp_dir = Path(config.get("paths", "temp_dir", default="temp"))
        self.temp_dir.mkdir(parents=True, exist_ok=True)

    def start(self):
        if WCF_AVAILABLE:
            self._start_wcf()
        else:
            logger.warning("WeChatFerry 不可用，启动 Mock 监听模式（控制台输入）")
            self._start_mock()

    def _start_wcf(self):
        """WeChatFerry 模式（Windows 生产环境）"""
        logger.info("初始化 WeChatFerry...")
        self.wcf = Wcf()
        self.wcf.enable_receiving_msg()
        self.sender = WeChatSender(wcf=self.wcf, target_wxid=self.admin_wxid)
        self._running = True
        self._thread = threading.Thread(target=self._wcf_loop, daemon=True)
        self._thread.start()
        logger.info("WeChatFerry 监听已启动")

    def _wcf_loop(self):
        while self._running:
            try:
                msg = self.wcf.get_msg()
                if msg:
                    self._handle_wcf_msg(msg)
            except Exception as e:
                logger.error(f"WeChatFerry 消息处理异常: {e}")
                time.sleep(1)

    def _handle_wcf_msg(self, msg):
        """处理 WeChatFerry 消息"""
        from_wxid = msg.sender

        # 仅处理管理员消息
        if self.admin_wxid and from_wxid != self.admin_wxid:
            return

        images = []

        if msg.type == 1:  # 文本消息
            text = msg.content
            cmd = self.parser.parse(text, images)
            if cmd.type != CommandType.UNKNOWN:
                self.on_command(cmd, self.sender, from_wxid)

        elif msg.type == 3:  # 图片消息
            # 下载图片到 temp 目录
            img_path = self.temp_dir / f"img_{msg.id}.jpg"
            self.wcf.download_image(msg.id, str(img_path))
            # 图片消息通常与文字分开发送，这里存入待关联队列
            self._pending_images.append(str(img_path))
            logger.info(f"收到图片，已保存至: {img_path}")

        elif msg.type == 49:  # 混合消息（图文）
            # 解析混合内容
            text = msg.content
            if text:
                cmd = self.parser.parse(text, self._flush_pending_images())
                if cmd.type != CommandType.UNKNOWN:
                    self.on_command(cmd, self.sender, from_wxid)

    def _flush_pending_images(self) -> List[str]:
        imgs = self._pending_images.copy()
        self._pending_images.clear()
        return imgs

    def _start_mock(self):
        """Mock 模式：通过控制台输入模拟微信消息（开发/测试用）"""
        self.sender = WeChatSender(wcf=None, target_wxid=self.admin_wxid)
        self._running = True
        self._thread = threading.Thread(target=self._mock_loop, daemon=True)
        self._thread.start()
        logger.info("Mock 微信监听已启动，在控制台输入指令进行测试")

    def _mock_loop(self):
        print("\n" + "═"*50)
        print("🤖 Mock 微信监听模式")
        print("支持指令示例：")
        print("  [发布] 咖啡 下午茶 网红打卡")
        print("  [发布确认] ID:20240528_001")
        print("  [设定] 账号定位：美食探店 | 风格：活泼可爱")
        print("  [开始浏览]  [结束浏览]  [查看消息]")
        print("  [数据统计]  [统计] 笔记ID:xxx")
        print("═"*50 + "\n")

        while self._running:
            try:
                text = input("📨 输入微信指令 > ").strip()
                if not text:
                    continue
                if text.lower() in ("exit", "quit", "q"):
                    self._running = False
                    break
                cmd = self.parser.parse(text, images=[])
                logger.info(f"解析指令: {cmd.type.value}")
                self.on_command(cmd, self.sender, self.admin_wxid or "mock_user")
            except (EOFError, KeyboardInterrupt):
                self._running = False
                break
            except Exception as e:
                logger.error(f"Mock 指令处理异常: {e}")

    def stop(self):
        self._running = False
        if self.wcf and WCF_AVAILABLE:
            try:
                self.wcf.cleanup()
            except Exception:
                pass
        logger.info("微信监听已停止")
