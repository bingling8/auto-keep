"""
主入口
启动所有模块，配置 APScheduler 定时任务
"""
import sys
import signal
import random
from pathlib import Path
from loguru import logger
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

# ── 日志配置 ─────────────────────────────────────────────────
Path("logs").mkdir(exist_ok=True)
logger.remove()
logger.add(sys.stdout, level="INFO", format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | {message}")
logger.add("logs/auto_keep_{time:YYYY-MM-DD}.log", rotation="00:00", retention="30 days", level="DEBUG", encoding="utf-8")

from modules.config_manager import config
from modules.orchestrator import Orchestrator
from modules.wechat.listener import WeChatListener


def main():
    logger.info("=" * 50)
    logger.info("🚀 Auto-Keep 小红书自动运营系统启动")
    logger.info("=" * 50)

    # ── 初始化调度器 ─────────────────────────────────────────
    orchestrator = Orchestrator()

    # ── 初始化微信监听 ───────────────────────────────────────
    listener = WeChatListener(on_command=orchestrator.handle_command)

    # 监听器启动后将 sender 注入 orchestrator
    admin_wxid = config.get("wechat", "admin_wxid", default="")

    # ── 启动 APScheduler ─────────────────────────────────────
    scheduler = BackgroundScheduler(timezone="Asia/Shanghai")

    # 1. 自动养号（每天随机2-5次，每次在工作时间段内执行）
    nurture_enabled = config.get("scheduler", "nurture_enabled", default=True)
    if nurture_enabled:
        # 模拟真人使用时间段（9:00-22:00 内随机）
        for hour in [9, 12, 15, 18, 20, 22]:
            minute = random.randint(0, 59)
            scheduler.add_job(
                orchestrator.auto_nurture_task,
                CronTrigger(hour=hour, minute=minute),
                id=f"nurture_{hour}",
                max_instances=1,
                coalesce=True,
            )
        logger.info("✅ 自动养号定时任务已配置")

    # 2. 自动回复（每30分钟检查一次）
    auto_reply_interval = config.get("scheduler", "auto_reply_interval_min", default=30)
    scheduler.add_job(
        orchestrator.auto_reply_task,
        IntervalTrigger(minutes=auto_reply_interval),
        id="auto_reply",
        max_instances=1,
        coalesce=True,
    )
    logger.info(f"✅ 自动回复任务已配置 (每{auto_reply_interval}分钟)")

    # 3. 每日数据统计（默认每天上午9点）
    data_cron = config.get("scheduler", "data_collection_cron", default="0 9 * * *")
    # 解析 cron 字符串
    cron_parts = data_cron.split()
    if len(cron_parts) == 5:
        minute, hour = cron_parts[0], cron_parts[1]
        scheduler.add_job(
            lambda: orchestrator.daily_analytics_task(listener.sender, admin_wxid),
            CronTrigger(hour=hour, minute=minute),
            id="daily_analytics",
            max_instances=1,
        )
        logger.info(f"✅ 每日数据统计任务已配置 ({hour}:{minute})")

    scheduler.start()
    logger.info("✅ APScheduler 已启动")

    # ── 优雅停止 ─────────────────────────────────────────────
    def _shutdown(sig, frame):
        logger.info("收到退出信号，正在停止...")
        listener.stop()
        scheduler.shutdown(wait=False)
        logger.info("系统已停止")
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    # ── 启动微信监听（阻塞主线程）───────────────────────────
    logger.info("✅ 微信监听启动...")
    listener.start()

    # 监听启动后注入 sender
    if listener.sender:
        orchestrator.set_sender(listener.sender, admin_wxid)

    # 保持主线程存活（listener 为 daemon 线程时需要）
    import time
    while True:
        time.sleep(1)


if __name__ == "__main__":
    main()
