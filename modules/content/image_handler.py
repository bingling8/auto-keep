"""
图片处理模块
下载、压缩、整理图片到对应文案目录
"""
import shutil
import requests
from pathlib import Path
from typing import List
from PIL import Image
from loguru import logger


class ImageHandler:
    def __init__(self, posts_dir: str = "data/posts"):
        self.posts_dir = Path(posts_dir)

    def save_images_for_post(self, post_id: str, source_paths: List[str]) -> List[str]:
        """
        将图片（本地路径或URL）保存到文案目录
        返回目标路径列表
        """
        post_dir = self.posts_dir / post_id / "images"
        post_dir.mkdir(parents=True, exist_ok=True)

        saved = []
        for i, src in enumerate(source_paths):
            try:
                dest = post_dir / f"image_{i+1:02d}.jpg"
                if src.startswith("http://") or src.startswith("https://"):
                    self._download(src, dest)
                else:
                    self._copy_and_convert(src, dest)
                saved.append(str(dest))
                logger.info(f"图片已保存: {dest}")
            except Exception as e:
                logger.error(f"图片处理失败 [{src}]: {e}")
        return saved

    def _download(self, url: str, dest: Path):
        resp = requests.get(url, timeout=30, stream=True)
        resp.raise_for_status()
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(8192):
                f.write(chunk)
        self._optimize(dest)

    def _copy_and_convert(self, src: str, dest: Path):
        src_path = Path(src)
        if not src_path.exists():
            raise FileNotFoundError(f"源图片不存在: {src}")
        if src_path.suffix.lower() in (".jpg", ".jpeg"):
            shutil.copy2(src_path, dest)
        else:
            # 转换为 JPEG
            img = Image.open(src_path).convert("RGB")
            img.save(dest, "JPEG", quality=92)
        self._optimize(dest)

    def _optimize(self, path: Path, max_size_mb: float = 5.0):
        """压缩图片到小红书要求（≤5MB，长边≤4000px）"""
        img = Image.open(path)
        # 调整尺寸
        max_px = 4000
        if max(img.size) > max_px:
            ratio = max_px / max(img.size)
            new_size = (int(img.width * ratio), int(img.height * ratio))
            img = img.resize(new_size, Image.LANCZOS)
        # 调整文件大小
        quality = 92
        img.save(path, "JPEG", quality=quality)
        while path.stat().st_size > max_size_mb * 1024 * 1024 and quality > 60:
            quality -= 5
            img.save(path, "JPEG", quality=quality)

    def get_image_paths(self, post_id: str) -> List[str]:
        """获取文案对应的所有图片路径"""
        post_dir = self.posts_dir / post_id / "images"
        if not post_dir.exists():
            return []
        return sorted(str(p) for p in post_dir.glob("*.jpg"))
