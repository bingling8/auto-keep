"""
养号行为引擎
模拟真人使用小红书：刷内容、点赞、评论、搜索
支持全自动和半自动（微信指令触发）两种模式
"""
import time
import random
import threading
from typing import Optional
from loguru import logger

from modules.emulator.device_manager import DeviceManager
from modules.emulator.xiaohongshu import XHSApp
from modules.content.generator import ContentGenerator
from modules.config_manager import config
from db.database import Database


# 行为配置（权重 = 相对执行概率）
BEHAVIOR_WEIGHTS = {
    "scroll_feed":    40,
    "view_post":      25,
    "like_post":      15,
    "comment_post":    8,
    "search_keyword":  7,
    "follow_user":     5,
}


class BehaviorEngine:
    def __init__(self, db: Database):
        self.db = db
        self.device_mgr = DeviceManager()
        self.generator = ContentGenerator()
        self._session_running = False
        self._session_thread: Optional[threading.Thread] = None
        self._account_cfg = config.account_config
        self._nurture_cfg = config.get("scheduler") or {}

    def start_manual_session(self):
        """手动触发：开始一次浏览 session"""
        if self._session_running:
            logger.warning("已有 session 在运行")
            return "已在浏览中，请先发送 [结束浏览]"
        self._session_running = True
        self._session_thread = threading.Thread(target=self._run_session, daemon=True)
        self._session_thread.start()
        return "✅ 开始浏览小红书..."

    def stop_manual_session(self):
        """手动触发：结束当前 session"""
        self._session_running = False
        return "⏹️ 已停止浏览"

    def start_auto_schedule(self):
        """全自动养号：后台随机调度 session（由 APScheduler 调用）"""
        if self._session_running:
            return
        sessions_range = config.get("scheduler", "nurture_sessions_per_day", default=[2, 5])
        duration_range = config.get("scheduler", "nurture_session_duration_min", default=[10, 45])
        # 每次执行一个随机时长的 session
        duration = random.randint(*duration_range) * 60
        self._session_running = True
        self._session_thread = threading.Thread(
            target=self._run_timed_session, args=(duration,), daemon=True
        )
        self._session_thread.start()
        logger.info(f"自动养号 session 开始，计划时长: {duration//60} 分钟")

    def _run_timed_session(self, max_seconds: int):
        """带超时的 session"""
        start = time.time()
        self._connect_and_launch()
        while self._session_running and (time.time() - start) < max_seconds:
            self._do_random_behavior()
        self._end_session()
        self._session_running = False

    def _run_session(self):
        """无时限 session（手动停止）"""
        self._connect_and_launch()
        while self._session_running:
            self._do_random_behavior()
        self._end_session()

    def _connect_and_launch(self):
        self.device_mgr.connect()
        self.device_mgr.wake_screen()
        self.app = XHSApp(self.device_mgr.get_device())
        self.app.launch()
        self.app.go_home()

    def _end_session(self):
        try:
            self.app.close()
        except Exception:
            pass
        logger.info("养号 session 结束")

    def _do_random_behavior(self):
        """执行一次随机行为"""
        behavior = self._weighted_choice(BEHAVIOR_WEIGHTS)
        logger.debug(f"执行养号行为: {behavior}")

        try:
            if behavior == "scroll_feed":
                count = random.randint(3, 10)
                self.app.scroll_feed(scroll_count=count)
                self.db.log_nurture_action("scroll_feed", result=f"滑动{count}次")

            elif behavior == "view_post":
                self.app.view_post_at_current_screen()
                read_time = random.randint(5, 30)
                time.sleep(read_time)
                self.app.back()
                self.db.log_nurture_action("view_post", result=f"阅读{read_time}秒")

            elif behavior == "like_post":
                self.app.view_post_at_current_screen()
                time.sleep(random.randint(3, 8))
                like_prob = self._account_cfg.get("nurture", {}).get("like_probability", 0.6)
                if random.random() < like_prob:
                    self.app.like_current_post()
                    self.db.log_nurture_action("like_post")
                self.app.back()

            elif behavior == "comment_post":
                self.app.view_post_at_current_screen()
                time.sleep(random.randint(5, 15))
                comment_prob = self._account_cfg.get("nurture", {}).get("comment_probability", 0.2)
                if random.random() < comment_prob:
                    comment_templates = self._account_cfg.get("comment_style", {}).get("templates", [])
                    # 优先 GPT 生成，失败则用模板
                    try:
                        comment = self.generator.generate_comment("", comment_templates)
                    except Exception:
                        comment = random.choice(comment_templates) if comment_templates else "好棒！"
                    self.app.comment_current_post(comment)
                    self.db.log_nurture_action("comment_post", result=comment)
                self.app.back()

            elif behavior == "search_keyword":
                keywords = self._account_cfg.get("nurture", {}).get("interest_keywords", [])
                if keywords:
                    kw = random.choice(keywords)
                    self.app.search(kw)
                    time.sleep(random.randint(10, 30))
                    self.app.scroll_feed(scroll_count=random.randint(2, 5))
                    self.app.back()
                    self.db.log_nurture_action("search", result=kw)

            elif behavior == "follow_user":
                # 暂时跳过（关注行为风险较高）
                pass

        except Exception as e:
            logger.error(f"养号行为 [{behavior}] 执行异常: {e}")

        # 行为间随机等待（模拟真人停顿）
        time.sleep(random.uniform(2, 8))

    @staticmethod
    def _weighted_choice(weights: dict) -> str:
        total = sum(weights.values())
        r = random.uniform(0, total)
        cumulative = 0
        for behavior, weight in weights.items():
            cumulative += weight
            if r <= cumulative:
                return behavior
        return list(weights.keys())[0]
