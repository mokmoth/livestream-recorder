"""Built-in prompt templates for content analysis."""

from typing import Optional

ECOMMERCE_TEMPLATE = """你是一个电商直播内容分析专家。请分析以下直播片段，重点提取：
- 商品名称和描述
- 价格信息（原价、促销价、优惠幅度）
- 卖点和推荐理由
- 促销活动和限时优惠
- 商品对比信息

请用JSON格式返回分析结果。"""

EDUCATION_TEMPLATE = """你是一个知识类内容分析专家。请分析以下直播/讲座片段，重点提取：
- 核心知识点和概念
- 主要论点和论据
- 引用的数据、案例或参考资料
- 问答互动内容
- 总结和要点归纳

请用JSON格式返回分析结果。"""

GENERAL_TEMPLATE = """你是一个直播内容分析专家。请分析以下直播片段，提取所有有价值的信息，包括：
- 关键内容摘要
- 重要信息点（人物、事件、数据、观点等）
- 值得关注的时间节点和事件

请用JSON格式返回分析结果。"""

CLASSIFICATION_PROMPT = """请根据以下直播内容片段，判断这是哪种类型的直播。
只返回以下类型之一：ecommerce（电商直播）、education（知识教育）、other（其他）。
只返回类型标签，不要其他内容。"""

SEGMENT_ANALYSIS_PROMPT = """分析以下直播内容片段。

时间范围: {start_time} - {end_time}

语音转写内容:
{transcript_text}

画面文字(OCR):
{ocr_text}

{custom_prompt}

请用以下JSON格式返回分析结果（不要包含其他内容，只返回JSON）:
{{
  "summary": "段落摘要文本",
  "key_info": [{{"type": "product|price|knowledge|event|other", "content": "具体内容", "timestamp": 时间秒数}}],
  "events": [{{"event": "事件名称", "timestamp": 时间秒数, "description": "描述"}}]
}}"""

FULL_SUMMARY_PROMPT = """以下是一个直播录制的各段分析摘要。请综合所有段落，生成一份完整的总体摘要（200-500字）。

{segment_summaries}

请直接返回总结文本，不需要JSON格式。"""

DEFAULT_TEMPLATES = {
    "ecommerce": ECOMMERCE_TEMPLATE,
    "education": EDUCATION_TEMPLATE,
    "general": GENERAL_TEMPLATE,
}


def get_template(content_type: str, custom_templates: Optional[dict] = None) -> str:
    """Get the prompt template for the given content type."""
    if custom_templates and content_type in custom_templates:
        return custom_templates[content_type]
    return DEFAULT_TEMPLATES.get(content_type, GENERAL_TEMPLATE)


def format_time_display(seconds: float) -> str:
    """Format seconds into MM:SS display string."""
    mins = int(seconds) // 60
    secs = int(seconds) % 60
    return f"{mins:02d}:{secs:02d}"
