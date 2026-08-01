"""Application configuration loaded from environment variables."""

import os
from dotenv import load_dotenv

load_dotenv()

APP_VERSION = "1.1"

# LLM Provider
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "deepseek")
LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-chat")
LLM_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")

# Reasoner model for hard problems (自动升级)
# DeepSeek V4-Flash now handles both normal and complex reasoning requests.
# Keep the fallback on the active model so a missing env var cannot resurrect
# the retired ``deepseek-reasoner`` alias.
LLM_REASONER_MODEL = os.getenv("LLM_REASONER_MODEL", "deepseek-v4-flash")
if LLM_REASONER_MODEL in {"deepseek-reasoner", "deepseek-chat"}:
    LLM_REASONER_MODEL = "deepseek-v4-flash"

# VLM for diagram-heavy problems
VLM_PROVIDER = os.getenv("VLM_PROVIDER", "alibaba")
VLM_MODEL = os.getenv("VLM_MODEL", "qwen-vl-max")
VLM_API_KEY = os.getenv("VLM_API_KEY", "") or os.getenv("DASHSCOPE_API_KEY", "")
VLM_BASE_URL = os.getenv("VLM_BASE_URL", "") or "https://dashscope.aliyuncs.com/compatible-mode/v1"

# Bing Search API
BING_API_KEY = os.getenv("BING_API_KEY", "")
BING_ENDPOINT = "https://api.bing.microsoft.com/v7.0/search"

# Celery / Redis
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")

# File paths
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "data/uploads")
OUTPUT_DIR = os.getenv("OUTPUT_DIR", "data/outputs")
TEMPLATE_DIR = os.getenv("TEMPLATE_DIR", "backend/app/templates")

# Processing limits
MAX_IMAGES_PER_BATCH = int(os.getenv("MAX_IMAGES_PER_BATCH", "30"))
MAX_CONCURRENT_PROBLEMS = max(1, int(os.getenv("MAX_CONCURRENT_PROBLEMS", "20")))
TASK_TIMEOUT_SECONDS = int(os.getenv("TASK_TIMEOUT_SECONDS", "600"))
