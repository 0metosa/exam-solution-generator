"""Text extraction from problem images.

Uses VLM (Vision Language Model) as the primary method since problem 
screenshots don't have embedded text layers that traditional OCR can read.

Also attempts PyMuPDF/MinerU for PDF-based images when available.
"""

import base64

from backend.app.services.reliability import RetryPolicy, is_transient_exception, retry_call


def extract_text(
    image_path: str,
    vlm_api_key: str = "",
    vlm_base_url: str = "",
    correction_note: str = "",
) -> dict:
    """
    Extract text from a problem image.

    Primary: VLM (qwen-vl-max or GPT-4V) — most reliable for screenshots
    Fallback: PyMuPDF — for PDFs with embedded text

    Returns:
        dict with keys: text, markdown, has_formulas, text_length, method
    """
    # Try VLM first
    vlm_result = _extract_with_vlm(
        image_path,
        vlm_api_key,
        vlm_base_url,
        correction_note=correction_note,
    )
    if vlm_result and vlm_result.get("text_length", 0) > 5:
        return vlm_result

    # Fallback: PyMuPDF
    fallback = _extract_pymupdf(image_path)
    if fallback.get("text_length", 0) == 0 and vlm_result and vlm_result.get("error"):
        fallback["error"] = vlm_result["error"]
        fallback["retryable"] = vlm_result.get("retryable", False)
    return fallback


def _extract_with_vlm(
    image_path: str,
    api_key: str = "",
    base_url: str = "",
    *,
    correction_note: str = "",
) -> dict | None:
    """Use VLM to read text from the problem image."""
    if not api_key:
        from backend.app.config import VLM_API_KEY, VLM_BASE_URL
        api_key = VLM_API_KEY
        base_url = VLM_BASE_URL

    if not api_key:
        return {
            "text": "",
            "markdown": "",
            "has_formulas": False,
            "text_length": 0,
            "method": "none",
            "error": "VLM API key is not configured",
            "retryable": False,
        }

    try:
        with open(image_path, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode()

        # Try OpenAI-compatible API
        from openai import OpenAI
        from backend.app.config import VLM_MODEL
        client = OpenAI(api_key=api_key, base_url=base_url or None)

        correction_instruction = ""
        if correction_note.strip():
            correction_instruction = (
                "\n\n【用户修正说明】\n"
                f"{correction_note.strip()}\n"
                "请重点核对说明中提到的文字、公式或图形，但仍须忠实于图片。"
            )

        response = retry_call(
            lambda: client.chat.completions.create(
                model=VLM_MODEL,
                messages=[{
                    "role": "user",
                    "content": [
                        {
                            "type": "text",
                            "text": (
                                "请同时完成两项任务：\n\n"
                                "【任务1：文字提取】\n"
                                "逐字提取图中的题目文字。要求：\n"
                                "- 数学公式用 LaTeX：行内 $...$，行间 $$...$$\n"
                                "- 上标 ^（如 x^2），下标 _（如 a_1）\n"
                                "- 所有数字原样保留\n"
                                "- 分式 \\frac{}{}，根号 \\sqrt{}\n\n"
                                "【任务2：图形检测】\n"
                                "如果图中包含函数图像、几何图形、坐标轴、图表等可视化元素，请在文字后追加：\n"
                                "---图形信息---\n"
                                "精确描述：顶点坐标、交点、对称轴、渐近线、边长、角度、数据点数值、坐标轴标签。\n"
                                "如果图中没有图形，不输出\"---图形信息---\"行。\n\n"
                                "输出格式：先输出题目文字，如有图形再输出\"---图形信息---\"后跟描述。"
                                + correction_instruction
                            ),
                        },
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{image_b64}"},
                        },
                    ],
                }],
                max_tokens=2048,
                temperature=0.1,
            ),
            policy=RetryPolicy(max_retries=2),
            is_retryable=is_transient_exception,
        )

        text = response.choices[0].message.content.strip()
        import re

        # Split combined output: text part and graph part
        graph_desc = ""
        if "---图形信息---" in text:
            parts = text.split("---图形信息---", 1)
            text = parts[0].strip()
            graph_desc = parts[1].strip() if len(parts) > 1 else ""

        has_formulas = "$$" in text or "$" in text
        plain = re.sub(r'\$\$?(.*?)\$\$?', r'\1', text)
        plain = re.sub(r'\s+', ' ', plain).strip()

        return {
            "text": plain,
            "markdown": text,
            "has_formulas": has_formulas,
            "text_length": len(plain),
            "graph_desc": graph_desc,
            "method": "vlm",
        }
    except Exception as e:
        print(f"VLM extraction error: {e}")
        return {
            "text": "",
            "markdown": "",
            "has_formulas": False,
            "text_length": 0,
            "method": "vlm",
            "error": str(e),
            "retryable": is_transient_exception(e),
        }


def _extract_pymupdf(image_path: str) -> dict:
    """Extract text using PyMuPDF (for PDF-based images with text layers)."""
    try:
        import fitz
        doc = fitz.open(image_path)
        text_parts = []
        for page in doc:
            blocks = page.get_text("blocks")
            for block in blocks:
                if block[6].strip():
                    text_parts.append(block[6].strip())
        doc.close()
        text = "\n".join(text_parts)

        return {
            "text": text.strip(),
            "markdown": text.strip(),
            "has_formulas": False,
            "text_length": len(text.strip()),
            "method": "pymupdf",
        }
    except Exception as e:
        return {
            "text": "",
            "markdown": "",
            "has_formulas": False,
            "text_length": 0,
            "method": "none",
            "error": str(e),
        }
