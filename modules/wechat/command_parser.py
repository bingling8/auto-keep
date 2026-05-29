"""
指令解析模块
将微信消息解析为结构化指令对象
"""
import re
from dataclasses import dataclass, field
from typing import List, Optional
from enum import Enum


class CommandType(Enum):
    # 文案相关
    PUBLISH_REQUEST = "publish_request"       # [发布] 关键词...（含图片）
    PUBLISH_CONFIRM = "publish_confirm"       # [发布确认] ID:xxx
    # 配置相关
    UPDATE_SETTING = "update_setting"         # [设定] key:value | key:value
    UPDATE_ACCOUNT = "update_account"         # [账号] key:value
    # 养号相关
    START_BROWSE = "start_browse"             # [开始浏览]
    STOP_BROWSE = "stop_browse"               # [结束浏览]
    CHECK_MESSAGES = "check_messages"         # [查看消息]
    REPLY_MESSAGE = "reply_message"           # [回复消息] 消息ID:xxx 内容:xxx
    # 数据统计
    COLLECT_DATA = "collect_data"             # [数据统计]
    COLLECT_POST = "collect_post"             # [统计] 笔记ID:xxx
    # 未知
    UNKNOWN = "unknown"


@dataclass
class Command:
    type: CommandType
    raw: str
    post_id: Optional[str] = None
    keywords: List[str] = field(default_factory=list)
    images: List[str] = field(default_factory=list)   # 本地图片路径列表
    params: dict = field(default_factory=dict)


class CommandParser:
    """解析微信消息文本为Command对象"""

    # 指令正则映射
    _PATTERNS = [
        (CommandType.PUBLISH_CONFIRM,  r"^\[发布确认\]\s*ID[:：]\s*(\S+)"),
        (CommandType.PUBLISH_REQUEST,  r"^\[发布\]\s*(.+)"),
        (CommandType.UPDATE_SETTING,   r"^\[设定\]\s*(.+)"),
        (CommandType.UPDATE_ACCOUNT,   r"^\[账号\]\s*(.+)"),
        (CommandType.START_BROWSE,     r"^\[开始浏览\]"),
        (CommandType.STOP_BROWSE,      r"^\[结束浏览\]"),
        (CommandType.CHECK_MESSAGES,   r"^\[查看消息\]"),
        (CommandType.REPLY_MESSAGE,    r"^\[回复消息\]\s*消息ID[:：]\s*(\S+)\s*内容[:：]\s*(.+)"),
        (CommandType.COLLECT_POST,     r"^\[统计\]\s*笔记ID[:：]\s*(\S+)"),
        (CommandType.COLLECT_DATA,     r"^\[数据统计\]"),
    ]

    def parse(self, text: str, images: List[str] = None) -> Command:
        text = text.strip()
        images = images or []

        for cmd_type, pattern in self._PATTERNS:
            m = re.match(pattern, text, re.DOTALL)
            if m:
                return self._build_command(cmd_type, text, m, images)

        return Command(type=CommandType.UNKNOWN, raw=text, images=images)

    def _build_command(self, cmd_type: CommandType, raw: str, match: re.Match, images: List[str]) -> Command:
        cmd = Command(type=cmd_type, raw=raw, images=images)

        if cmd_type == CommandType.PUBLISH_REQUEST:
            # 关键词用空格、逗号、顿号分隔
            kw_str = match.group(1).strip()
            cmd.keywords = [k.strip() for k in re.split(r"[,，、\s]+", kw_str) if k.strip()]

        elif cmd_type == CommandType.PUBLISH_CONFIRM:
            cmd.post_id = match.group(1).strip()

        elif cmd_type in (CommandType.UPDATE_SETTING, CommandType.UPDATE_ACCOUNT):
            # 格式：key:value | key:value
            pairs = match.group(1).split("|")
            for pair in pairs:
                if ":" in pair or "：" in pair:
                    parts = re.split(r"[:：]", pair, maxsplit=1)
                    if len(parts) == 2:
                        cmd.params[parts[0].strip()] = parts[1].strip()

        elif cmd_type == CommandType.REPLY_MESSAGE:
            cmd.params["message_id"] = match.group(1).strip()
            cmd.params["content"] = match.group(2).strip()

        elif cmd_type == CommandType.COLLECT_POST:
            cmd.post_id = match.group(1).strip()

        return cmd
