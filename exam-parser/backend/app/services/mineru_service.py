"""Text extraction from problem images.

Uses VLM (Vision Language Model) as the primary method since problem 
screenshots don't have embedded text layers that traditional OCR can read.

Also attempts PyMuPDF/MinerU for PDF-based images when available.
"""

import base64


def extract_text(image_path: str, vlm_api_key: str = "", vlm_base_url: str = "") -> dict:
    """
    Extract text from a problem image.

    Primary: VLM (qwen-vl-max or GPT-4V) — most reliable for screenshots
    Fallback: PyMuPDF — for PDFs with embedded text

    Returns:
        dict with keys: text, markdown, has_formulas, text_length, method
    """
    # Try VLM first
    vlm_result = _extract_with_vlm(image_path, vlm_api_key, vlm_base_url)
    if vlm_result and vlm_result.get("text_length", 0) > 5:
        return vlm_result

    # Fallback: PyMuPDF
    return _extract_pymupdf(image_path)


def _extract_with_vlm(image_path: str, api_key: str = "", base_url: str = "") -> dict | None:
    """Use VLM to read text from the problem image."""
    if not api_key:
        from backend.app.config import VLM_API_KEY, VLM_BASE_URL
        api_key = VLM_API_KEY
        base_url = VLM_BASE_URL

    if not api_key:
        return None

    try:
        with open(image_path, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode()

        # Try OpenAI-compatible API
        from openai import OpenAI
        client = OpenAI(api_key=api_key, base_url=base_url or None)

        response = client.chat.completions.create(
            model="qwen-vl-max",  # or detect from config
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "请逐字提取这张图片中的题目文字，包括所有上标、下标和特殊符号。"
                            "要求：\n"
                            "1. 数学公式用 LaTeX 格式：行内 $...$，行间 $$...$$\n"
                            "2. 上标用 ^ （如 x^2），下标用 _ （如 a_1）\n"
                            "3. 保留所有运算符和符号（+ - × ÷ = ≠ ≤ ≥ √ ∫ ∑ 等）\n"
                            "4. 化学方程式用 LaTeX \\ce{...} 格式\n"
                            "5. 分式用 \\frac{}{}，根号用 \\sqrt{}\n"
                            "6. 只输出题目原文，不要添加任何解释或标注\n"
                            "7. 每个公式单独用 $...$ 包裹，不要合并"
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
        )

        text = response.choices[0].message.content.strip()
        import re
        has_formulas = "$$" in text or "$" in text
        plain = re.sub(r'\$\$?(.*?)\$\$?', r'\1', text)
        plain = re.sub(r'\s+', ' ', plain).strip()

        return {
            "text": plain,
            "markdown": text,
            "has_formulas": has_formulas,
            "text_length": len(plain),
            "method": "vlm",
        }
    except Exception as e:
        print(f"VLM extraction error: {e}")
        return None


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
