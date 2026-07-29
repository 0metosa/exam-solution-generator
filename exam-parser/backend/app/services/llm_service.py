"""LLM service for problem solving."""

from openai import OpenAI
from backend.app.config import (
    LLM_API_KEY, LLM_BASE_URL, LLM_MODEL,
    VLM_API_KEY, VLM_BASE_URL, VLM_MODEL,
)

SYSTEM_PROMPT = """你是一位经验丰富的高中教师。请根据提供的题目生成详细的解析。

输出要求：
1. 使用 LaTeX 格式书写数学公式：行内用 $...$，行间用 $$...$$
2. 化学方程式用 \\ce{...} 格式
3. 严格按照以下三段式结构输出：

【答案】
各小问的最终答案，逐条列出。对于证明题，写"证明见详解"即可。
格式示例：
(1) $f(x)$ 是偶函数
(2) 证明见详解
(3) 当 $a\le 2$ 时，值域为 $[2-4a,+\infty)$；当 $a>2$ 时，值域为 $[-a^2-2,+\infty)$
答案必须从【详解】的推导结果中提取，严禁不一致。

【分析】
本题的解题思路概述，点明关键方法和突破口。写 1-3 句话即可。

【详解】
具体推导过程。每一步独占一个自然段，段落之间用空行分隔。
禁止使用数字序号（不要 1. 2. 3.），禁止在一个段落内塞入多步操作。
格式示例：
由已知条件，可以列出方程...

代入 x=3，得到 f(3)=3²+2×3+1...

计算得 9+6+1=16，故 f(3)=16...

注意：
- 不要输出任何 markdown 标题符号（### 等）
- 直接输出内容，不要加"好的"、"以下是解析"等引导语
- 确保 LaTeX 语法正确，可在 XeLaTeX 中编译
- 【详解】中的每一步必须用空行分隔，禁止合并
- 数学计算必须精确：每步写出中间结果，避免跳跃推导
- 涉及分类讨论时，先明确分界点，再逐一讨论每种情况
- 完成推导后，回检答案与详解中的数值是否一致
"""


def get_llm_client() -> OpenAI:
    """Get configured LLM client."""
    return OpenAI(
        api_key=LLM_API_KEY,
        base_url=LLM_BASE_URL or None,
    )


def solve_problem(
    problem_text: str,
    search_results: list[dict] = None,
    subject: str = "",
) -> str:
    """
    Generate a solution for the given problem using LLM.
    
    Args:
        problem_text: The problem text (from MinerU or user input)
        search_results: Optional search results for reference
        subject: Subject name for context (e.g. "数学", "物理")
    
    Returns:
        Formatted solution string in LaTeX format
    """
    client = get_llm_client()

    # Build reference context from search results
    reference = ""
    if search_results:
        reference = "【参考资料】\n"
        for i, r in enumerate(search_results[:3], 1):
            reference += f"{i}. {r.get('name', '')}\n"
            reference += f"   {r.get('snippet', '')}\n"

    user_prompt = f"科目：高中{subject}\n\n【题目】\n{problem_text}\n\n{reference}"

    try:
        response = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.0,
            max_tokens=4096,
        )
        return response.choices[0].message.content
    except Exception as e:
        return f"【答案】\n生成失败：{e}\n\n【分析】\n请稍后重试。\n\n【详解】\n请稍后重试。"


def analyze_diagram(image_path: str) -> str:
    """
    Use VLM to analyze a diagram-heavy problem image.
    
    Returns a text description of the diagram content.
    """
    if not VLM_API_KEY:
        return ""

    # For alibaba/qwen-vl provider
    if VLM_BASE_URL and "dashscope" in VLM_BASE_URL:
        return _analyze_with_qwen_vl(image_path)

    # Generic OpenAI-compatible VLM
    try:
        import base64
        with open(image_path, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode()

        client = OpenAI(
            api_key=VLM_API_KEY,
            base_url=VLM_BASE_URL or None,
        )
        response = client.chat.completions.create(
            model=VLM_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "请详细描述这张题目图片中的图形内容（几何图形、函数图像、电路图、实验装置等），"
                                "标注关键数据（坐标、角度、长度、标注等），以便后续解题使用。"
                                "只输出描述，不要解题。"
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/png;base64,{image_b64}"}
                    }
                ]
            }],
            max_tokens=1024,
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"VLM analysis error: {e}")
        return ""


def _analyze_with_qwen_vl(image_path: str) -> str:
    """Analyze image using Qwen-VL via DashScope."""
    import base64
    import requests
    import json

    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode()

    headers = {
        "Authorization": f"Bearer {VLM_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": VLM_MODEL,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
                {"type": "text", "text": "请详细描述图中的图形/图表内容，标注关键数据。只输出描述，不要解题。"},
            ]
        }]
    }

    try:
        resp = requests.post(
            f"{VLM_BASE_URL}/chat/completions",
            headers=headers, json=payload, timeout=30
        )
        return resp.json()["choices"][0]["message"]["content"]
    except Exception as e:
        print(f"Qwen-VL error: {e}")
        return ""
