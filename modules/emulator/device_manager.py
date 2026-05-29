"""
模拟器设备管理
管理与 Android 模拟器的 ADB 连接
"""
import subprocess
import time
from typing import Optional
from loguru import logger

try:
    import uiautomator2 as u2
    U2_AVAILABLE = True
except ImportError:
    U2_AVAILABLE = False
    logger.warning("uiautomator2 未安装，模拟器控制使用 Mock 模式")

from modules.config_manager import config


class DeviceManager:
    def __init__(self):
        self.serial = config.get("emulator", "device_serial", default="127.0.0.1:7555")
        self.adb_host = config.get("emulator", "adb_host", default="127.0.0.1")
        self.adb_port = config.get("emulator", "adb_port", default=7555)
        self.device = None

    def connect(self) -> bool:
        """连接模拟器"""
        if not U2_AVAILABLE:
            logger.warning("uiautomator2 不可用，Mock 连接成功")
            return True
        try:
            # 先 adb connect
            result = subprocess.run(
                ["adb", "connect", self.serial],
                capture_output=True, text=True, timeout=10,
            )
            logger.info(f"ADB connect: {result.stdout.strip()}")

            self.device = u2.connect(self.serial)
            info = self.device.info
            logger.info(f"设备已连接: {info.get('productName', 'Unknown')} - {self.serial}")
            return True
        except Exception as e:
            logger.error(f"设备连接失败: {e}")
            return False

    def disconnect(self):
        self.device = None

    def get_device(self):
        """获取 u2 设备对象，自动重连"""
        if self.device is None:
            self.connect()
        return self.device

    def push_file(self, local_path: str, remote_path: str) -> bool:
        """推送文件到模拟器"""
        try:
            result = subprocess.run(
                ["adb", "-s", self.serial, "push", local_path, remote_path],
                capture_output=True, text=True, timeout=30,
            )
            if result.returncode == 0:
                logger.info(f"文件推送成功: {local_path} -> {remote_path}")
                return True
            logger.error(f"文件推送失败: {result.stderr}")
            return False
        except Exception as e:
            logger.error(f"adb push 异常: {e}")
            return False

    def screenshot(self, save_path: str) -> bool:
        """截图"""
        try:
            if self.device and U2_AVAILABLE:
                self.device.screenshot(save_path)
            else:
                subprocess.run(
                    ["adb", "-s", self.serial, "exec-out", "screencap", "-p"],
                    stdout=open(save_path, "wb"), timeout=10,
                )
            logger.debug(f"截图已保存: {save_path}")
            return True
        except Exception as e:
            logger.error(f"截图失败: {e}")
            return False

    def wake_screen(self):
        """唤醒屏幕"""
        if self.device and U2_AVAILABLE:
            self.device.screen_on()
        else:
            subprocess.run(["adb", "-s", self.serial, "shell", "input", "keyevent", "KEYCODE_WAKEUP"])
        time.sleep(0.5)

    def is_connected(self) -> bool:
        try:
            result = subprocess.run(
                ["adb", "devices"], capture_output=True, text=True, timeout=5
            )
            return self.serial in result.stdout
        except Exception:
            return False
