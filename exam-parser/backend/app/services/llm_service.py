"""LLM service — optimized prompts based on analysis of 194 reference answers."""

from openai import OpenAI
from backend.app.config import (
    LLM_API_KEY, LLM_BASE_URL, LLM_MODEL, LLM_REASONER_MODEL,
    VLM_API_KEY, VLM_BASE_URL, VLM_MODEL,
)
from backend.app.services.reliability import (
    RetryPolicy,
    StageError,
    StageFailure,
    is_transient_exception,
    retry_call,
)

# ── Based on analysis of 194 user reference answers ──
#
# Key patterns learned:
# - 87% of answers are concise (A/B/C/D or single values)
# - Reasoning chain: 由...得...则...故... (366 occurrences)
# - Solutions: median 108 chars, very dense and direct
# - No preamble — dive straight into method
# - Multi-part: labeled as (1)(2)(3), each answer on separate line

SYSTEM_PROMPT = """你是一位经验丰富的高中教师。请模仿以下风格生成解析。

格式要求（三段式）：
【答案】
极其简洁。要求：
- 选择题：只写选项字母（如 A、C），不写选项内容
- 填空题：只写最终数值或表达式
- 证明题：写"证明见详解"
- 多小问逐条列出：(1) A (2) 证明见详解 (3) $\frac{1}{2}$

【分析】
一句话概括解题方法和突破口，不展开。模式：
"（1）利用XX定义判断；（2）通过XX方法求解；（3）转化为XX问题。"

【详解】
直接开始推导，不加任何引导语。要求：
- 推理链：由...得...则...故...
- 每步一个自然段，段间空行
- 公式用 $...$ 包裹
- 禁止数字序号（1. 2. 3.）
- 禁止"综上所述""答："等冗余收尾
- 最后一行即最终结论
- 注意：题目文字可能由OCR识别，如有明显笔误请按合理理解作答

示例风格：
由已知条件，函数定义域为 $\\mathbb{R}$。

计算 $f(-x)=e^{-x}+e^{x}=f(x)$。

故 $f(x)$ 是偶函数。

求导得 $f'(x)=e^{x}-e^{-x}$，当 $x\\ge 0$ 时 $f'(x)\\ge 0$。

则 $f(x)$ 在 $[0,+\\infty)$ 上单调递增。
"""

PHYSICS_SYSTEM_PROMPT = """你是一位经验丰富的高中物理教师。请模仿以下风格生成解析。

格式要求（三段式）：
【答案】
极其简洁。要求：
- 数值必须带单位（$5\\,\\text{m/s}$、$10\\,\\text{N}$）
- 矢量答案标明方向
- 选择题只写选项字母
- 证明/推导题写"证明见详解"

【分析】
一句话点明研究对象、物理过程、所用定律。模式：
"以XX为研究对象，分析XX过程，由XX定律列方程求解。"

【详解】
直接开始推导。要求：
- 每步：公式 → 代入数值 → 结果
- 先规定正方向
- 推理链：由...得...则...故...
- 每步一个自然段，段间空行
- 禁止数字序号
- 数值计算保留合理有效数字
- 检查量纲和单位一致性

示例风格：
以物体为研究对象，由牛顿第二定律 $F=ma$。

代入 $F=10\\,\\text{N}$，$m=2\\,\\text{kg}$，得 $a=5\\,\\text{m/s}^2$。

方向与力方向相同，向右。

由运动学公式 $v=v_0+at$，代入 $v_0=0$，$t=3\\,\\text{s}$。

得 $v=15\\,\\text{m/s}$。
"""


def get_llm_client() -> OpenAI:
    return OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL or None)


def _thinking_parameters(enabled: bool) -> dict:
    """Build explicit DeepSeek V4 Flash thinking-mode parameters.

    V4 Flash enables thinking by default.  Passing the mode explicitly keeps
    normal questions and formatting-only repairs fast, while preserving high
    reasoning effort for complex questions and re-solving.
    """
    parameters = {
        "extra_body": {"thinking": {"type": "enabled" if enabled else "disabled"}},
    }
    if enabled:
        parameters["reasoning_effort"] = "high"
    return parameters


def _reasoning_content(message) -> str:
    """Read provider-specific reasoning text without exposing it as output."""
    value = getattr(message, "reasoning_content", "") or ""
    if not value:
        extra = getattr(message, "model_extra", None) or {}
        value = extra.get("reasoning_content", "") or ""
    return value.strip()


def solve_problem(
    problem_text: str,
    search_results: list[dict] = None,
    kb_reference: str = "",
    subject: str = "",
    use_reasoner: bool = False,
    correction_mode: str = "initial",
    fixed_answer: str = "",
    rejected_answer: str = "",
    correction_note: str = "",
) -> str:
    client = get_llm_client()

    # Select prompt based on subject
    prompt = PHYSICS_SYSTEM_PROMPT if subject == "物理" else SYSTEM_PROMPT

    reference = ""
    if kb_reference:
        reference += kb_reference + "\n\n"
    if search_results:
        reference += "【网络搜索参考】\n"
        for i, r in enumerate(search_results[:3], 1):
            reference += f"{i}. {r.get('name', '')}\n"
            reference += f"   {r.get('snippet', '')}\n"

    correction = ""
    if correction_mode == "resolve":
        correction = (
            "【本次任务：重新解题】\n"
            f"上一次答案“{rejected_answer}”已被用户判定错误。"
            "请放弃旧结论，独立推理和验算，并重新输出答案、分析和详解。\n\n"
        )
    elif correction_mode in ("rewrite", "specified_answer"):
        correction = (
            "【本次任务：按固定答案重写解析】\n"
            f"固定答案为：{fixed_answer}\n"
            "不得修改或质疑固定答案。请重新生成能够支持该答案的分析和详解，"
            "并在【答案】中原样输出固定答案。不要复述或改写旧解析。\n\n"
        )
    elif correction_mode == "reidentify":
        correction = "【本次任务：重新识题并完整解题】\n请依据重新识别的题目独立生成完整结果。\n\n"

    note = ""
    if correction_note.strip():
        note = f"【用户修正说明】\n{correction_note.strip()}\n\n"

    user_prompt = (
        f"科目：高中{subject}\n\n"
        f"{correction}{note}"
        f"【题目】\n{problem_text}\n\n{reference}"
    )

    model = LLM_REASONER_MODEL if use_reasoner else LLM_MODEL
    # High thinking effort consumes tokens from the same completion budget.
    # Leave enough room for both reasoning and the final three-section answer.
    max_tokens = 16384 if use_reasoner else 4096

    try:
        response = retry_call(
            lambda: client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=0.0,
                max_tokens=max_tokens,
                **_thinking_parameters(use_reasoner),
            ),
            policy=RetryPolicy(max_retries=2),
            is_retryable=is_transient_exception,
        )
        message = response.choices[0].message
        content = message.content
        if (not content or not content.strip()) and use_reasoner:
            reasoning_draft = _reasoning_content(message)
            if reasoning_draft:
                finalization_prompt = f"""下面是一次高中{subject}题目的高强度推理草稿。请依据原题和草稿完成解答，必要时修正草稿中未完成的推导。

严格按照系统要求，只输出【答案】【分析】【详解】三个部分。不要提及推理草稿，不要输出知识点。

【原题】
{problem_text}

【推理草稿】
{reasoning_draft}
"""
                finalized = retry_call(
                    lambda: client.chat.completions.create(
                        model=model,
                        messages=[
                            {"role": "system", "content": prompt},
                            {"role": "user", "content": finalization_prompt},
                        ],
                        temperature=0.0,
                        max_tokens=4096,
                        **_thinking_parameters(False),
                    ),
                    policy=RetryPolicy(max_retries=2),
                    is_retryable=is_transient_exception,
                )
                content = finalized.choices[0].message.content
        if not content or not content.strip():
            raise ValueError("LLM returned an empty response")
        return content.strip()
    except Exception as e:
        if isinstance(e, StageFailure):
            raise
        raise StageFailure(
            StageError(
                stage="solving",
                code="llm_request_failed",
                user_message="答案生成失败，请重新生成此题。",
                retryable=is_transient_exception(e),
                detail=str(e),
            )
        ) from e


def repair_solution_format(
    *,
    problem_text: str,
    invalid_output: str,
    subject: str = "",
    use_reasoner: bool = False,
    fixed_answer: str = "",
) -> str:
    """Ask the LLM once to repair an otherwise usable response into the contract."""
    client = get_llm_client()
    model = LLM_REASONER_MODEL if use_reasoner else LLM_MODEL
    fixed_answer_instruction = (
        f"【答案】必须原样写为：{fixed_answer}\n" if fixed_answer else ""
    )
    prompt = f"""请仅修复下面解析的输出格式，不要改变题意或重新扩展内容。

必须严格输出且只输出三个非空部分：
【答案】
最终答案

【分析】
一句话方法概括

【详解】
完整推导

不得输出【知识点】，不得输出道歉、失败提示或 Markdown 标题。
{fixed_answer_instruction}

科目：高中{subject}
题目：
{problem_text}

待修复输出：
{invalid_output}
"""
    try:
        response = retry_call(
            lambda: client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.0,
                max_tokens=4096,
                **_thinking_parameters(False),
            ),
            policy=RetryPolicy(max_retries=2),
            is_retryable=is_transient_exception,
        )
        content = response.choices[0].message.content
        if not content or not content.strip():
            raise ValueError("LLM returned an empty repair response")
        return content.strip()
    except Exception as e:
        if isinstance(e, StageFailure):
            raise
        raise StageFailure(
            StageError(
                stage="validation",
                code="format_repair_failed",
                user_message="解析格式修复失败，请重新生成此题。",
                retryable=is_transient_exception(e),
                detail=str(e),
            )
        ) from e


def is_hard_problem(problem_text: str, subject: str = "") -> bool:
    import re
    sub_count = len(re.findall(r'\([1-9]\)|（[一二三1-9]）', problem_text))
    if sub_count >= 3:
        return True
    for kw in ['值域', '取值范围', '求参数', '分类讨论', '证明不等式', '恒成立',
               '压轴', '综合', '是否存在', '截面多边形', '空间几何']:
        if re.search(kw, problem_text):
            return True
    if problem_text.count('。') + problem_text.count('；') >= 3:
        return True
    if subject == '物理' and '求' in problem_text and len(problem_text) > 100:
        return True
    return False


def analyze_diagram(image_path: str) -> str:
    if not VLM_API_KEY:
        return ""
    if VLM_BASE_URL and "dashscope" in VLM_BASE_URL:
        return _analyze_with_qwen_vl(image_path)
    try:
        import base64
        with open(image_path, "rb") as f:
            image_b64 = base64.b64encode(f.read()).decode()
        client = OpenAI(api_key=VLM_API_KEY, base_url=VLM_BASE_URL or None)
        response = client.chat.completions.create(
            model=VLM_MODEL,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": "描述图中的图形/图表内容，标注关键数据。只输出描述。"},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
                ]
            }],
            max_tokens=1024,
        )
        return response.choices[0].message.content
    except Exception as e:
        return ""


def _analyze_with_qwen_vl(image_path: str) -> str:
    import base64, requests, json
    with open(image_path, "rb") as f:
        image_b64 = base64.b64encode(f.read()).decode()
    headers = {"Authorization": f"Bearer {VLM_API_KEY}", "Content-Type": "application/json"}
    payload = {
        "model": VLM_MODEL,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
                {"type": "text", "text": "描述图中的图形/图表内容，标注关键数据。只输出描述，不要解题。"},
            ]
        }]
    }
    try:
        resp = requests.post(f"{VLM_BASE_URL}/chat/completions", headers=headers, json=payload, timeout=30)
        return resp.json()["choices"][0]["message"]["content"]
    except Exception:
        return ""
