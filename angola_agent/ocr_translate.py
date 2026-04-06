"""
OCR + Translation module.

For each newspaper page:
  1. Send the screenshot (PNG) to the chosen LLM (GPT-4o or Gemini) asking it to:
     a. Extract all visible text from the image (OCR).
     b. Identify any oil & gas tender / procurement notices.
     c. Translate identified content from Portuguese to Chinese.

Returns structured results so the downstream filter can decide what to include
in the daily briefing.
"""
from __future__ import annotations

import base64
import logging
from dataclasses import dataclass, field
from typing import List, Optional

from angola_agent import config

logger = logging.getLogger(__name__)


@dataclass
class PageAnalysis:
    """Analysis result for one newspaper page."""
    page_number: int
    screenshot: bytes           # original PNG
    extracted_text: str = ""    # full OCR text (Portuguese)
    has_relevant_content: bool = False
    relevant_snippets: List[str] = field(default_factory=list)  # Portuguese excerpts
    chinese_translation: str = ""   # full Chinese translation of relevant content


# ── Prompt templates ────────────────────────────────────────────────────────

SYSTEM_PROMPT = """\
你是一位专业的葡萄牙语-中文翻译，同时也是石油天然气行业采购专家。
你需要分析安哥拉日报的报纸页面图片，完成以下任务：
1. 对图片进行OCR，提取所有可见文字（保持葡语原文）。
2. 判断页面中是否包含与石油、天然气、能源行业相关的招标、投标、采购公告。
3. 如果包含相关内容，将相关段落完整翻译成中文。
请按照指定JSON格式输出结果。"""

USER_PROMPT_TEMPLATE = """\
请分析以下报纸页面图片（第 {page_num} 页）。

参考关键词（不限于此列表）：
{keywords}

请以JSON格式返回：
{{
  "extracted_text": "（从图片OCR提取的完整葡语文本，如无文字则为空字符串）",
  "has_relevant_content": true或false,
  "relevant_snippets": ["相关段落1（葡语原文）", "相关段落2（葡语原文）"],
  "chinese_translation": "将所有相关段落翻译成中文的完整译文（如无相关内容则为空字符串）"
}}
"""


def _build_keywords_str() -> str:
    return "、".join(config.OIL_GAS_KEYWORDS[:20])  # first 20 for prompt brevity


def _png_to_base64(png_bytes: bytes) -> str:
    return base64.b64encode(png_bytes).decode("utf-8")


# ── OpenAI backend ──────────────────────────────────────────────────────────

def _analyse_with_openai(page_num: int, png_bytes: bytes) -> PageAnalysis:
    """Use GPT-4o vision to OCR + translate the page."""
    import json
    try:
        from openai import OpenAI
    except ImportError:
        raise RuntimeError("openai package not installed. Run: pip install openai")

    client = OpenAI(api_key=config.OPENAI_API_KEY)
    b64 = _png_to_base64(png_bytes)
    prompt = USER_PROMPT_TEMPLATE.format(
        page_num=page_num,
        keywords=_build_keywords_str(),
    )

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{b64}",
                            "detail": "high",
                        },
                    },
                ],
            },
        ],
        response_format={"type": "json_object"},
        max_tokens=4096,
    )

    raw = response.choices[0].message.content or "{}"
    data = json.loads(raw)
    return PageAnalysis(
        page_number=page_num,
        screenshot=png_bytes,
        extracted_text=data.get("extracted_text", ""),
        has_relevant_content=bool(data.get("has_relevant_content", False)),
        relevant_snippets=data.get("relevant_snippets", []),
        chinese_translation=data.get("chinese_translation", ""),
    )


# ── Gemini backend ──────────────────────────────────────────────────────────

def _analyse_with_gemini(page_num: int, png_bytes: bytes) -> PageAnalysis:
    """Use Gemini 1.5 Pro vision to OCR + translate the page."""
    import json
    try:
        import google.generativeai as genai
    except ImportError:
        raise RuntimeError(
            "google-generativeai package not installed. "
            "Run: pip install google-generativeai"
        )

    genai.configure(api_key=config.GEMINI_API_KEY)
    model = genai.GenerativeModel("gemini-1.5-pro-latest")

    prompt_text = SYSTEM_PROMPT + "\n\n" + USER_PROMPT_TEMPLATE.format(
        page_num=page_num,
        keywords=_build_keywords_str(),
    )

    import PIL.Image
    import io
    img = PIL.Image.open(io.BytesIO(png_bytes))

    response = model.generate_content(
        [prompt_text, img],
        generation_config={"response_mime_type": "application/json"},
    )
    raw = response.text or "{}"
    # Strip markdown fences if present
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    data = json.loads(raw.strip())
    return PageAnalysis(
        page_number=page_num,
        screenshot=png_bytes,
        extracted_text=data.get("extracted_text", ""),
        has_relevant_content=bool(data.get("has_relevant_content", False)),
        relevant_snippets=data.get("relevant_snippets", []),
        chinese_translation=data.get("chinese_translation", ""),
    )


# ── Public API ──────────────────────────────────────────────────────────────

def analyse_page(page_num: int, png_bytes: bytes) -> PageAnalysis:
    """
    Analyse one newspaper page screenshot.
    Dispatches to the configured backend (OpenAI or Gemini).
    """
    backend = config.TRANSLATION_BACKEND.lower()
    logger.info("Analysing page %d with backend='%s'…", page_num, backend)
    if backend == "gemini":
        return _analyse_with_gemini(page_num, png_bytes)
    else:
        return _analyse_with_openai(page_num, png_bytes)


def analyse_pages(pages_data) -> List[PageAnalysis]:
    """
    Analyse a list of PageData objects (from scraper.py).
    Returns only pages with relevant content (has_relevant_content=True),
    but includes the original screenshot for all analysed pages for the email.
    """
    from angola_agent.scraper import PageData  # avoid circular at module level

    results: List[PageAnalysis] = []
    for pd in pages_data:
        try:
            analysis = analyse_page(pd.page_number, pd.screenshot)
            if analysis.has_relevant_content:
                results.append(analysis)
        except Exception as exc:
            logger.error("Failed to analyse page %d: %s", pd.page_number, exc)
    return results
