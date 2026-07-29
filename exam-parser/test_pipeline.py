"""Quick test: Extract text from an image and solve with LLM (no Redis/LaTeX needed)."""

import sys
import os

# Add project root to path
sys.path.insert(0, os.path.dirname(__file__))

from backend.app.services.mineru_service import extract_text
from backend.app.services.llm_service import solve_problem
from backend.app.services.search_service import search_web, build_search_queries


def test_single_image(image_path: str, subject: str = "数学"):
    """Test the full pipeline on a single image (synchronous, no Redis/LaTeX)."""
    
    print(f"\n{'='*60}")
    print(f"📷 测试图片: {image_path}")
    print(f"📚 科目: {subject}")
    print(f"{'='*60}\n")

    # Step 1: MinerU extraction
    print("🔍 Step 1: MinerU 文字提取...")
    result = extract_text(image_path)
    print(f"   提取文字长度: {result['text_length']} 字符")
    print(f"   包含公式: {result.get('has_formulas', False)}")
    print(f"   方法: {'fallback (PyMuPDF)' if result.get('fallback') else 'MinerU'}")
    if result.get("error"):
        print(f"   ⚠️ 提取警告: {result['error']}")
    print(f"   文字预览: {result['text'][:200]}...")

    if result['text_length'] < 5:
        print("\n⚠️ 提取文字过少，可能是纯图题目，跳过搜索")
        search_results = []
    else:
        # Step 2: Search
        print("\n🔍 Step 2: Bing 搜索...")
        queries = build_search_queries(result['text'], subject)
        print(f"   搜索词: {queries[0][:80]}...")
        search_results = search_web(queries[0])
        print(f"   搜索结果: {len(search_results)} 条")
        for r in search_results[:2]:
            print(f"   - {r['name'][:60]}...")

    # Step 3: LLM solve
    print("\n🤖 Step 3: LLM 解析生成...")
    solution = solve_problem(
        problem_text=result.get('markdown') or result['text'],
        search_results=search_results,
        subject=subject,
    )
    print(f"\n{'─'*60}")
    print(solution)
    print(f"{'─'*60}")

    return solution


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python test_pipeline.py <图片路径> [科目]")
        print("示例: python test_pipeline.py problem1.png 数学")
        sys.exit(1)

    image_path = sys.argv[1]
    subject = sys.argv[2] if len(sys.argv) > 2 else "数学"

    if not os.path.exists(image_path):
        print(f"❌ 文件不存在: {image_path}")
        sys.exit(1)

    test_single_image(image_path, subject)
