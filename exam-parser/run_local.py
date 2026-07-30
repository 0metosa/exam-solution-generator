"""Local launcher — runs the full app without Docker (no Redis/LaTeX needed for basic use).

Usage:
    python run_local.py              # Start web server
    python run_local.py test img.png # Test single image pipeline
"""

import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from backend.app.services.latex_service import check_latex_available


def run_test(image_path: str, subject: str = "数学"):
    """Run a single-problem pipeline test."""
    from backend.app.services.pipeline import process_single_problem
    
    result = process_single_problem(image_path, subject)
    
    print("\n" + "="*60)
    print("📋 题目原文:")
    print(result["problem_text"][:500])
    print("\n✅ 答案:")
    print(result["answer"][:500])
    print("\n📝 解析:")
    print(result["solution"][:1000])
    print("\n📚 知识点:")
    print(result["knowledge_points"])
    print(f"\n提取方法: {result.get('extraction_method', 'unknown')}")
    print("="*60)
    return result


def run_server():
    """Start FastAPI server (synchronous mode, no Celery needed)."""
    import uvicorn
    from backend.app.main import app
    
    print("="*60)
    print("🚀 高中题目解析生成器 v0.3")
    print(f"   LaTeX: {'✅ 可用' if check_latex_available() else '⚠️ 未安装（将生成 .tex 文件）'}")
    from backend.app.config import LLM_MODEL, VLM_MODEL
    print(f"   解题: {LLM_MODEL}")
    print(f"   提取: {VLM_MODEL}")
    print(f"   访问: http://localhost:8000")
    print("="*60)
    
    uvicorn.run(app, host="0.0.0.0", port=8000)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "test":
        img_path = sys.argv[2] if len(sys.argv) > 2 else None
        if not img_path:
            print("用法: python run_local.py test <图片路径> [科目]")
            sys.exit(1)
        subject = sys.argv[3] if len(sys.argv) > 3 else "数学"
        run_test(img_path, subject)
    else:
        run_server()
