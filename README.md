# Auto-Keep 小红书半自动运营系统

## 环境要求

| 组件 | 版本 | 说明 |
|------|------|------|
| **Python** | ≥ 3.10 | 推荐 3.11 |
| **操作系统** | **Windows 10/11** | 微信监听（WeChatFerry）**必须 Windows** |
| 微信 PC 版 | 3.9.x（锁定版本） | 必须与 WeChatFerry 版本匹配 |
| Android 模拟器 | MuMu模拟器12 / 雷电9 | 开启 ADB 调试 |
| ADB | ≥ 1.0.41 | Android Debug Bridge |

> ⚠️ macOS/Linux 仅支持 **Mock 模式** 开发调试，生产运行需要 Windows

---

## 一、快速开始

### 1. 创建虚拟环境

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS/Linux（调试模式）
source venv/bin/activate
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

**Windows 生产环境额外安装（微信集成）：**
```bash
# 选择一种方案
pip install wcferry          # 方案一：WeChatFerry（推荐，最稳定）
pip install wxauto           # 方案二：wxauto（备用，UI自动化）
```

### 3. 配置文件

**`config/settings.json`** — 系统配置：
```json
{
  "openai": {
    "api_key": "sk-xxxx",        ← 填入你的 OpenAI API Key
    "base_url": "https://api.openai.com/v1"
  },
  "wechat": {
    "admin_wxid": "wxid_xxxx",   ← 你的微信 wxid（WeChatFerry 获取）
    "target_contact": "文件传输助手"
  },
  "emulator": {
    "device_serial": "127.0.0.1:7555"  ← 模拟器 ADB 地址
  }
}
```

**`config/account_config.json`** — 小红书账号人设（已有默认值，按需修改）

### 4. 模拟器配置

```bash
# MuMu模拟器12 默认 ADB 地址
adb connect 127.0.0.1:7555

# 雷电模拟器9 默认 ADB 地址
adb connect 127.0.0.1:5555

# 验证连接
adb devices
```

在模拟器中：
1. 登录小红书账号
2. 进入"开发者选项" → 开启"USB调试"
3. 安装 `uiautomator2` 服务端：
```bash
python -m uiautomator2 init
```

### 5. 启动系统

```bash
python main.py
```

---

## 二、微信指令大全

| 指令格式 | 说明 | 示例 |
|---------|------|------|
| `[发布] 关键词...` | 触发文案生成（同时发送图片） | `[发布] 咖啡 下午茶 打卡` |
| `[发布确认] ID:xxx` | 审核通过，执行发布 | `[发布确认] ID:20240528_143020` |
| `[账号] key:value \| key:value` | 更新账号人设 | `[账号] 账号定位:美食 \| 风格:简约` |
| `[设定] key:value` | 重载系统配置 | `[设定] reload` |
| `[开始浏览]` | 手动触发养号 session | |
| `[结束浏览]` | 停止当前养号 session | |
| `[查看消息]` | 查看待回复评论摘要 | |
| `[回复消息] 消息ID:xxx 内容:yyy` | 手动回复指定评论 | |
| `[数据统计]` | 采集所有已发布笔记数据 | |
| `[统计] 笔记ID:xxx` | 采集单篇笔记数据 | |

---

## 三、项目结构

```
auto-keep/
├── main.py                         # 主入口
├── config/
│   ├── settings.json               # 系统配置（API Key、模拟器等）
│   └── account_config.json         # 账号人设
├── modules/
│   ├── config_manager.py           # 配置管理单例
│   ├── orchestrator.py             # 核心调度器（指令分发）
│   ├── wechat/
│   │   ├── listener.py             # 微信消息监听
│   │   ├── sender.py               # 微信消息发送
│   │   └── command_parser.py       # 指令解析
│   ├── content/
│   │   ├── generator.py            # AI 文案生成
│   │   ├── image_handler.py        # 图片处理
│   │   └── post_manager.py         # 文案管理
│   ├── emulator/
│   │   ├── device_manager.py       # 模拟器 ADB 管理
│   │   ├── xiaohongshu.py          # 小红书 UI 操作封装
│   │   └── publisher.py            # 发布流程
│   ├── nurture/
│   │   ├── behavior_engine.py      # 养号行为引擎
│   │   └── auto_reply.py           # 自动回复
│   └── analytics/
│       └── data_collector.py       # 数据采集与统计
├── db/
│   └── database.py                 # SQLite 数据库封装
├── data/
│   ├── posts/                      # 文案和图片存储
│   │   └── {post_id}/
│   │       ├── meta.json
│   │       ├── generated_copy.md
│   │       └── images/
│   └── analytics/                  # 统计数据
├── logs/                           # 日志文件
├── temp/                           # 临时文件（微信图片下载）
└── requirements.txt
```

---

## 四、WeChatFerry 配置（Windows 生产环境）

1. **锁定微信版本**：前往 [微信历史版本](https://dldir1.qq.com/weixin/Windows/WeChatSetup.exe) 安装与 wcferry 匹配的版本（当前推荐 3.9.10.x）
2. 安装 wcferry：`pip install wcferry`
3. 启动微信，然后运行：`python main.py`
4. wcferry 会自动 Hook 微信进程

**获取自己的 wxid：**
```python
from wcferry import Wcf
wcf = Wcf()
print(wcf.get_self_wxid())
```

---

## 五、常见问题

**Q: 模拟器连接失败**
```bash
adb kill-server && adb start-server
adb connect 127.0.0.1:7555
```

**Q: uiautomator2 初始化失败**
```bash
pip install --upgrade uiautomator2
python -m uiautomator2 init --serial 127.0.0.1:7555
```

**Q: OpenAI API 超时**
- 检查网络或配置代理
- 可在 settings.json 中修改 `base_url` 使用国内镜像

**Q: 小红书 UI 控件找不到**
- 小红书版本更新后选择器可能变化
- 使用 `uiautomator2` 的 `d.dump_hierarchy()` 查看当前 UI 结构
- 更新 `modules/emulator/xiaohongshu.py` 中对应的 `resourceId`
