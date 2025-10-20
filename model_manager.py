import os
from dotenv import load_dotenv
from openai import OpenAI, AzureOpenAI
from zai import ZhipuAiClient

load_dotenv()

OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "")
AZURE_OPENAI_BASE_URL = os.getenv("AZURE_OPENAI_BASE_URL", "")
GLM4_BASE_URL = os.getenv("GLM4_BASE_URL", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "")
DOUBAO_BASE_URL = os.getenv("DOUBAO_BASE_URL", "")
KIMI_BASE_URL = os.getenv("KIMI_BASE_URL", "")
QWEN_BASE_URL = os.getenv("QWEN_BASE_URL", "")
LOCAL_MODEL_BASE_URL = os.getenv("LOCAL_MODEL_BASE_URL", "")


def get_model_client(model_name: str) -> OpenAI:
    lower = model_name.lower()
    if lower.startswith("gpt-4o"):
        return OpenAI(api_key=os.getenv("OPENAI_API_KEY", ""), base_url=OPENAI_BASE_URL)
    elif lower.startswith("glm-4.5"):
        return  ZhipuAiClient(api_key=os.getenv("ZHIPU_API_KEY", ""), base_url=GLM4_BASE_URL)
    elif lower.startswith("deepseek"):
        return OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY", ""), base_url=DEEPSEEK_BASE_URL)
    elif lower.startswith("doubao"):
        return OpenAI(api_key=os.getenv("DOUBAO_API_KEY", ""), base_url=DOUBAO_BASE_URL)
    elif lower.startswith("kimi"):
        return OpenAI(api_key=os.getenv("KIMI_API_KEY", ""), base_url=KIMI_BASE_URL)
    elif lower.startswith("qwen/qwen3-32b"):
        return OpenAI(api_key=os.getenv("QWEN_API_KEY", ""), base_url=QWEN_BASE_URL)
    elif lower.startswith("qwen/qwq-32b"):
        return OpenAI(api_key=os.getenv("QWEN_API_KEY", ""), base_url=QWEN_BASE_URL)
    else:
        return OpenAI(api_key=os.getenv("LOCAL_MODEL_API_KEY", "no-key-required"), base_url=LOCAL_MODEL_BASE_URL)