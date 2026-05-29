"""
小红书 App 操作封装
基于 uiautomator2 封装各类 XHS UI 操作
所有坐标/控件查找均按小红书当前版本适配，如UI变更需更新选择器
"""
import time
import random
from pathlib import Path
from typing import Optional, List
from loguru import logger

try:
    import uiautomator2 as u2
    U2_AVAILABLE = True
except ImportError:
    U2_AVAILABLE = False


# 小红书 App 包名和主 Activity
XHS_PACKAGE = "com.xingin.xhs"
XHS_ACTIVITY = ".activity.SplashActivity"


def _human_delay(min_s: float = 0.5, max_s: float = 2.0):
    """模拟人类操作延迟"""
    time.sleep(random.uniform(min_s, max_s))


class XHSApp:
    def __init__(self, device):
        """device: uiautomator2 设备对象 或 None（Mock 模式）"""
        self.d = device
        self.mock = device is None or not U2_AVAILABLE

    # ─── App 生命周期 ─────────────────────────────────────────

    def launch(self):
        """启动小红书"""
        if self.mock:
            logger.info("[MOCK] 启动小红书 App")
            return
        self.d.app_start(XHS_PACKAGE, XHS_ACTIVITY)
        time.sleep(3)
        self._dismiss_popups()
        logger.info("小红书已启动")

    def close(self):
        """关闭小红书"""
        if self.mock:
            logger.info("[MOCK] 关闭小红书 App")
            return
        self.d.app_stop(XHS_PACKAGE)
        logger.info("小红书已关闭")

    def _dismiss_popups(self):
        """关闭可能出现的弹窗（更新提示、权限等）"""
        dismiss_texts = ["我知道了", "不允许", "跳过", "稍后", "取消", "关闭"]
        for text in dismiss_texts:
            try:
                el = self.d(text=text)
                if el.exists(timeout=1):
                    el.click()
                    time.sleep(0.5)
            except Exception:
                pass

    # ─── 发布笔记 ─────────────────────────────────────────────

    def publish_note(self, title: str, body: str, hashtags: List[str], image_paths: List[str]) -> bool:
        """
        发布小红书笔记
        image_paths: 模拟器内部路径（已 adb push 后的路径）
        """
        if self.mock:
            logger.info(f"[MOCK] 发布笔记: 标题={title[:20]}, 图片数={len(image_paths)}")
            _human_delay(1, 2)
            return True

        try:
            # 1. 点击底部 "+" 发布按钮
            logger.info("点击发布按钮...")
            publish_btn = self.d(resourceId="com.xingin.xhs:id/dn2")  # 发布Tab
            if not publish_btn.exists(timeout=5):
                # 尝试通过描述查找
                publish_btn = self.d(description="发布")
            publish_btn.click()
            _human_delay(1, 2)

            # 2. 选择图文
            self._click_text_or_desc("图文")
            _human_delay(1, 2)

            # 3. 选择图片（从相册）
            self._select_images_from_gallery(image_paths)
            _human_delay(2, 3)

            # 4. 填写标题
            logger.info("填写标题...")
            title_input = self.d(hint="填写标题会有更多赞哦～") or self.d(resourceId="com.xingin.xhs:id/title_input")
            if title_input.exists(timeout=3):
                title_input.click()
                _human_delay(0.3, 0.8)
                self._human_type(title_input, title)

            # 5. 填写正文
            logger.info("填写正文...")
            body_input = self.d(hint="分享这一刻的想法...") or self.d(resourceId="com.xingin.xhs:id/content_input")
            if body_input.exists(timeout=3):
                body_input.click()
                _human_delay(0.5, 1.0)
                self._human_type(body_input, body)

            # 6. 添加话题标签
            logger.info("添加话题标签...")
            self._add_hashtags(hashtags[:5])  # 通过#号方式添加前5个
            _human_delay(1, 2)

            # 7. 点击发布
            logger.info("点击发布...")
            publish_confirm = self.d(text="发布") or self.d(text="发表")
            if publish_confirm.exists(timeout=3):
                publish_confirm.click()
                _human_delay(3, 5)

            # 8. 等待发布成功
            success = self._wait_publish_success()
            return success

        except Exception as e:
            logger.error(f"发布笔记失败: {e}")
            return False

    def _select_images_from_gallery(self, image_paths: List[str]):
        """从相册选择已推送到模拟器的图片"""
        # 点击相册入口
        album_btn = self.d(text="相册") or self.d(description="相册")
        if album_btn.exists(timeout=3):
            album_btn.click()
            _human_delay(1, 2)

        # 依次选择图片（按文件名匹配，此处假设图片已在 DCIM 目录）
        for i, path in enumerate(image_paths[:9]):
            filename = Path(path).name
            img_el = self.d(text=filename)
            if img_el.exists(timeout=2):
                img_el.click()
                _human_delay(0.3, 0.8)

        # 确认选择
        confirm = self.d(text="确认") or self.d(text="完成")
        if confirm.exists(timeout=3):
            confirm.click()
            _human_delay(2, 3)

    def _add_hashtags(self, hashtags: List[str]):
        """在正文末尾通过输入#添加话题"""
        for tag in hashtags:
            try:
                # 在正文框末尾输入 # + 话题
                self.d.send_action("end")
                self.d.send_keys(f" #{tag}")
                _human_delay(0.5, 1.0)
                # 点击弹出的话题建议第一个
                suggestion = self.d(resourceId="com.xingin.xhs:id/topic_item")
                if suggestion.exists(timeout=2):
                    suggestion[0].click()
                    _human_delay(0.3, 0.8)
            except Exception as e:
                logger.warning(f"添加标签 #{tag} 失败: {e}")

    def _human_type(self, element, text: str):
        """模拟人类逐字输入（带随机延迟）"""
        element.clear_text()
        # 分段输入，更像人类
        chunk_size = random.randint(5, 15)
        for i in range(0, len(text), chunk_size):
            chunk = text[i:i+chunk_size]
            element.send_keys(chunk)
            time.sleep(random.uniform(0.05, 0.2))

    def _click_text_or_desc(self, text: str) -> bool:
        el = self.d(text=text)
        if el.exists(timeout=3):
            el.click()
            return True
        el = self.d(description=text)
        if el.exists(timeout=2):
            el.click()
            return True
        return False

    def _wait_publish_success(self, timeout: int = 30) -> bool:
        """等待发布成功提示"""
        success_texts = ["发布成功", "笔记已发布", "发布中"]
        for _ in range(timeout):
            for text in success_texts:
                if self.d(text=text).exists(timeout=1):
                    logger.info(f"发布成功标志: [{text}]")
                    return True
            time.sleep(1)
        logger.warning("未检测到发布成功提示，可能已发布或失败")
        return False

    # ─── 浏览/养号相关操作 ───────────────────────────────────

    def go_home(self):
        """返回首页"""
        if self.mock:
            logger.info("[MOCK] 返回首页")
            return
        home_btn = self.d(description="首页") or self.d(text="首页")
        if home_btn.exists(timeout=3):
            home_btn.click()
        _human_delay(1, 2)

    def scroll_feed(self, scroll_count: int = 5, direction: str = "up"):
        """滑动信息流"""
        if self.mock:
            logger.info(f"[MOCK] 滑动信息流 {scroll_count} 次")
            return
        for _ in range(scroll_count):
            speed = random.randint(800, 1500)
            if direction == "up":
                self.d.swipe_ext("up", speed=speed)
            else:
                self.d.swipe_ext("down", speed=speed)
            _human_delay(1.5, 5.0)  # 停留阅读时间

    def view_post_at_current_screen(self) -> bool:
        """点击当前屏幕中的随机一篇笔记"""
        if self.mock:
            logger.info("[MOCK] 查看笔记")
            return True
        try:
            # 获取屏幕尺寸，在中间区域随机点击
            size = self.d.window_size()
            x = random.randint(int(size[0] * 0.2), int(size[0] * 0.8))
            y = random.randint(int(size[1] * 0.3), int(size[1] * 0.7))
            self.d.click(x, y)
            _human_delay(3, 10)
            return True
        except Exception as e:
            logger.warning(f"点击笔记失败: {e}")
            return False

    def like_current_post(self) -> bool:
        """给当前笔记点赞"""
        if self.mock:
            logger.info("[MOCK] 点赞")
            return True
        try:
            like_btn = self.d(resourceId="com.xingin.xhs:id/like_btn") or self.d(description="点赞")
            if like_btn.exists(timeout=3):
                like_btn.click()
                _human_delay(0.5, 1.5)
                return True
        except Exception as e:
            logger.warning(f"点赞失败: {e}")
        return False

    def comment_current_post(self, comment_text: str) -> bool:
        """评论当前笔记"""
        if self.mock:
            logger.info(f"[MOCK] 发送评论: {comment_text}")
            return True
        try:
            # 点击评论图标
            comment_icon = self.d(description="评论") or self.d(resourceId="com.xingin.xhs:id/comment_btn")
            if not comment_icon.exists(timeout=3):
                return False
            comment_icon.click()
            _human_delay(1, 2)

            # 点击评论输入框
            input_box = self.d(hint="说点什么...") or self.d(resourceId="com.xingin.xhs:id/comment_input")
            if not input_box.exists(timeout=3):
                return False
            input_box.click()
            _human_delay(0.5, 1.0)

            # 输入评论
            self._human_type(input_box, comment_text)
            _human_delay(0.5, 1.5)

            # 发送
            send_btn = self.d(text="发送") or self.d(description="发送")
            if send_btn.exists(timeout=3):
                send_btn.click()
                _human_delay(1, 2)
                return True
        except Exception as e:
            logger.warning(f"评论失败: {e}")
        return False

    def get_post_comments(self) -> List[dict]:
        """获取当前笔记的评论列表"""
        if self.mock:
            logger.info("[MOCK] 获取评论列表")
            return []
        comments = []
        try:
            comment_items = self.d(resourceId="com.xingin.xhs:id/comment_item")
            for item in comment_items:
                try:
                    author = item.child(resourceId="com.xingin.xhs:id/comment_author").get_text()
                    content = item.child(resourceId="com.xingin.xhs:id/comment_content").get_text()
                    comments.append({"author": author, "content": content})
                except Exception:
                    pass
        except Exception as e:
            logger.warning(f"获取评论失败: {e}")
        return comments

    def back(self):
        """返回上一页"""
        if self.mock:
            return
        self.d.press("back")
        _human_delay(0.5, 1.0)

    def search(self, keyword: str):
        """搜索关键词"""
        if self.mock:
            logger.info(f"[MOCK] 搜索: {keyword}")
            return
        search_icon = self.d(description="搜索") or self.d(text="搜索")
        if search_icon.exists(timeout=3):
            search_icon.click()
            _human_delay(0.5, 1.0)
            input_box = self.d(focused=True) or self.d(hint="搜索")
            if input_box.exists(timeout=3):
                input_box.send_keys(keyword)
                self.d.press("enter")
                _human_delay(2, 3)
