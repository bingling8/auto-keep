"""
配置管理模块
统一加载 settings.json 和 account_config.json
"""
import json
from pathlib import Path
from typing import Any, Dict
from loguru import logger


class Config:
    _instance = None
    _settings: Dict = {}
    _account: Dict = {}

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load()
        return cls._instance

    def _load(self):
        base = Path(__file__).parent.parent
        settings_path = base / "config" / "settings.json"
        account_path = base / "config" / "account_config.json"

        with open(settings_path, encoding="utf-8") as f:
            self._settings = json.load(f)
        with open(account_path, encoding="utf-8") as f:
            self._account = json.load(f)
        logger.info("配置文件加载完成")

    def reload(self):
        """重新加载配置（通过微信指令触发）"""
        self._load()

    def update_account(self, updates: Dict):
        """动态更新账号配置并保存"""
        self._account.update(updates)
        account_path = Path(__file__).parent.parent / "config" / "account_config.json"
        with open(account_path, "w", encoding="utf-8") as f:
            json.dump(self._account, f, ensure_ascii=False, indent=2)
        logger.info(f"账号配置已更新: {updates}")

    def get(self, *keys, default=None) -> Any:
        """链式获取settings配置，如 config.get('openai', 'api_key')"""
        d = self._settings
        for k in keys:
            if isinstance(d, dict):
                d = d.get(k, default)
            else:
                return default
        return d

    def account(self, *keys, default=None) -> Any:
        """链式获取account配置，如 config.account('persona')"""
        d = self._account
        for k in keys:
            if isinstance(d, dict):
                d = d.get(k, default)
            else:
                return default
        return d

    @property
    def settings(self) -> Dict:
        return self._settings

    @property
    def account_config(self) -> Dict:
        return self._account


# 全局单例
config = Config()
