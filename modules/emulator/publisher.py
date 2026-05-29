"""
发布器
负责将审核通过的文案发布到小红书
"""
import time
from pathlib import Path
from typing import Optional, Tuple
from loguru import logger

from modules.emulator.device_manager import DeviceManager
from modules.emulator.xiaohongshu import XHSApp
from modules.config_manager import config


class Publisher:
    def __init__(self, db):
        self.db = db
        self.device_mgr = DeviceManager()
        self.remote_img_dir = "/sdcard/DCIM/AutoKeep/"  # 模拟器内部目录

    def publish(self, post: dict) -> Tuple[bool, str, str]:
        """
        执行发布流程
        返回 (success, url, error_msg)
        """
        post_id = post["id"]
        title = post.get("title", "")
        body = post.get("body", "")
        hashtags = post.get("hashtags", [])
        image_paths = post.get("images", [])

        logger.info(f"开始发布文案: {post_id}")

        # 1. 连接设备
        if not self.device_mgr.connect():
            return False, "", "模拟器连接失败"

        device = self.device_mgr.get_device()
        app = XHSApp(device)

        try:
            # 2. 推送图片到模拟器
            remote_paths = self._push_images(image_paths)

            # 3. 唤醒屏幕
            self.device_mgr.wake_screen()

            # 4. 启动小红书
            app.launch()
            time.sleep(2)

            # 5. 发布笔记
            success = app.publish_note(title, body, hashtags, remote_paths)

            if success:
                # 截图留证
                screenshot_path = f"data/posts/{post_id}/published_screenshot.png"
                self.device_mgr.screenshot(screenshot_path)

                # 获取笔记 URL（暂时无法直接获取，后续可通过数据统计模块补全）
                url = ""
                logger.info(f"文案发布成功: {post_id}")
                return True, url, ""
            else:
                return False, "", "发布流程未检测到成功标志"

        except Exception as e:
            logger.error(f"发布异常: {e}")
            return False, "", str(e)
        finally:
            try:
                app.close()
            except Exception:
                pass

    def _push_images(self, local_paths: list) -> list:
        """推送图片到模拟器，返回模拟器内路径列表"""
        remote_paths = []
        for local in local_paths:
            p = Path(local)
            if not p.exists():
                logger.warning(f"图片不存在: {local}")
                continue
            remote = f"{self.remote_img_dir}{p.name}"
            if self.device_mgr.push_file(local, remote):
                remote_paths.append(remote)
        # 刷新媒体库
        if remote_paths:
            import subprocess
            try:
                subprocess.run(
                    ["adb", "-s", self.device_mgr.serial, "shell",
                     "am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                     "-d", f"file://{self.remote_img_dir}"],
                    capture_output=True, timeout=10,
                )
            except Exception:
                pass
            time.sleep(2)  # 等待媒体库刷新
        return remote_paths
