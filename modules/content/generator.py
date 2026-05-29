"""
文案生成器
调用 GPT-4o Vision 分析图片 + 关键词，生成小红书风格文案
"""
import base64
import json
from pathlib import Path
from typing import List, Dict
from openai import OpenAI
from loguru import logger

from modules.config_manager import config


def _img_to_b64(path: str) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


class ContentGenerator:
    def __init__(self):
        self.client = OpenAI(
            api_key=config.get("openai", "api_key"),
            base_url=config.get("openai", "base_url", default="https://api.openai.com/v1"),
        )
        self.model = config.get("openai", "vision_model", default="gpt-4o")

    def generate(self, keywords: List[str], image_paths: List[str]) -> Dict:
        """
        生成小红书文案
        返回 {"title": str, "body": str, "hashtags": List[str]}
        """
        account = config.account_config
        persona = account.get("persona", "")
        niche = account.get("niche", "")
        style = account.get("style", "")
        tone = "、".join(account.get("tone_keywords", []))
        fmt = account.get("post_format", {})
        title_max = fmt.get("title_max_length", 20)
        body_min = fmt.get("body_min_length", 300)
        body_max = fmt.get("body_max_length", 1000)
        tag_min, tag_max = fmt.get("hashtag_count", [10, 20])

        system_prompt = f"""你是一位专业的小红书文案写手，擅长为{niche}类账号创作爆款内容。
账号人设：{persona}
内容风格：{style}
常用语气词：{tone}
禁用词：{', '.join(account.get('avoid_keywords', []))}"""

        user_prompt = f"""请根据以下信息生成一篇完整的小红书笔记：

关键词：{', '.join(keywords)}
发布地点：{account.get('location', '中国')}
目标受众：{account.get('target_audience', '')}

要求：
1. 标题：不超过{title_max}字，吸引眼球，含emoji，可以有悬念或感叹
2. 正文：{body_min}-{body_max}字，分段清晰，自然融入emoji，口语化，像朋友分享一样
3. 标签：{tag_min}-{tag_max}个相关话题标签（不含#号）

请严格按照以下 JSON 格式输出，不要有多余文字：
{{
  "title": "标题内容",
  "body": "正文内容（含换行）",
  "hashtags": ["标签1", "标签2", ...]
}}"""

        # 构建消息（含图片）
        content = [{"type": "text", "text": user_prompt}]
        for img_path in image_paths[:9]:  # 小红书最多9张
            try:
                b64 = _img_to_b64(img_path)
                content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{b64}", "detail": "low"},
                })
            except Exception as e:
                logger.warning(f"图片读取失败，跳过: {img_path}, {e}")

        logger.info(f"开始生成文案，关键词: {keywords}，图片数: {len(image_paths)}")
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": content},
            ],
            temperature=0.8,
            max_tokens=2000,
            response_format={"type": "json_object"},
        )

        raw = response.choices[0].message.content
        result = json.loads(raw)
        logger.info(f"文案生成成功: 标题={result.get('title', '')[:20]}")
        return result

    def generate_comment(self, post_content: str, style_templates: List[str]) -> str:
        """为同类笔记生成一条简短评论"""
        templates_str = "\n".join(f"- {t}" for t in style_templates[:5])
        account = config.account_config
        persona = account.get("persona", "")

        prompt = f"""你是{persona}，请为以下小红书笔记生成一条简短互动评论。

笔记内容摘要：{post_content[:200]}

评论风格参考（仅参考风格，不要直接复制）：
{templates_str}

要求：
- 不超过30字
- 自然真实，像真人评论
- 可含1-2个emoji
- 不要出现广告/微商相关词
- 直接输出评论文字，不要引号"""

        response = self.client.chat.completions.create(
            model=config.get("openai", "model", default="gpt-4o"),
            messages=[{"role": "user", "content": prompt}],
            temperature=0.9,
            max_tokens=100,
        )
        return response.choices[0].message.content.strip()

    def generate_reply(self, comment: str, sentiment: str) -> str:
        """生成评论回复"""
        account = config.account_config
        persona = account.get("persona", "")
        auto_reply = account.get("auto_reply", {})

        if sentiment == "positive":
            templates = auto_reply.get("positive_templates", [])
        else:
            templates = auto_reply.get("neutral_templates", [])

        templates_str = "\n".join(f"- {t}" for t in templates)

        prompt = f"""你是{persona}，有粉丝评论了你的小红书笔记，请回复。

粉丝评论：{comment}
情感倾向：{sentiment}

回复风格参考：
{templates_str}

要求：
- 不超过50字
- 亲切自然，有互动感
- 可含emoji
- 直接输出回复内容"""

        response = self.client.chat.completions.create(
            model=config.get("openai", "model", default="gpt-4o"),
            messages=[{"role": "user", "content": prompt}],
            temperature=0.8,
            max_tokens=150,
        )
        return response.choices[0].message.content.strip()
