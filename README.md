# 🧠 TPS-Bench: Evaluating AI Agents’ Tool Planning & Scheduling Abilities in Compounding Tasks

[![Paper](https://img.shields.io/badge/Paper-ArXiv-red)](https://arxiv.org/abs/xxxx.xxxxx)
---

## Table of Contents
- [Overview](#overview)
- [Key Contributions](#key-contributions)
- [Repository Structure](#repository-structure)
- [Quick Start](#quick-start)
- [Benchmark Composition](#benchmark-composition)
- [Citation](#citation)
- [Acknowledgements](#acknowledgements)

---

## Overview

**TPS-Bench** (Tool Planning & Scheduling Benchmark) aims to evaluate **LLM-based agents** on their ability to perform **tool selection**, **task decomposition**, and **execution scheduling** in **compounding tasks**.

Unlike prior benchmarks that focus on single-step or single-tool execution, TPS-Bench emphasizes:
- Multi-step, multi-tool reasoning challenges;
- Separation of **planning** (which tools to use) and **scheduling** (in what order to use them);
- Joint evaluation of **effectiveness** (task completion rate) and **efficiency** (token/time usage).

---

## Key Contributions 

- 📘 The benchmark explicitly designed to measure **tool planning** and **execution scheduling** abilities of AI agents.  
- 🧩 Includes a large set of **compounding tasks** requiring sequential and interdependent tool usage.  
- ⚙️ Provides a unified evaluation framework and metrics.  
- 🧠 Enables systematic comparison across multiple state-of-the-art LLMs and decision strategies.  
- 🧰 Fully open-source, extensible, and reproducible.

---

## Repository Structure 
~~~
TPS-Bench/
├── eval/                              # Evaluation modules
│   ├── gemini-tool-selection.py       # eval the accuracy of model tool selection
│   ├── gemini-task-completion.py      # eval the completion rate of answers         
├── tools/                             # Contains various MCP tool servers
│   ├── filesystem-mcp-server-main/
│   ├── mcp-excel/
│   ├── mcp-fetch/
│   ├── mcp-ppt/
│   ├── mcp-server-chart/
│   ├── mcp-word/
│   ├── mcp-zotero/
│   ├── mcp_sqlite_poc-main/
│   └── your-mcp-tools
│
├── config.yaml                        # configuration parameters
├── local_model.sh                     # deploying a LLM using vLLM
├── mcp_client.py                      # start MCP port
├── model_manager.py                   # LLM model api
├── tool_manager.py                    # set mcp tools
├── README.md                          
├── requirements.txt                   
├── .gitignore                   
└── LICENSE                            
~~~
---

## Quick Start 

1. Environment Setup
~~~
git clone https://github.com/hanwenxu1/mcp-agent.git
cd TPS-Bench
conda create -n tpsbench python=3.11
conda activate tpsbench
pip install -r requirements.txt
~~~

2. Model Set
Configure the required LLM API in <a href="javascript:void(0)" onclick="toggleCode('model-code')">model_manager.py</a>, or use `local_model.sh` to mount the corresponding local model.

<div id="model-code" style="display:none;">
    
```python
# model_manager.py
import os  
from dotenv import load_dotenv
from openai import OpenAI
import logging

# Load environment variables from .env file
load_dotenv()

# Define base URLs for different model providers with fallback defaults
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.chatanywhere.com.cn/v1")
GLM4_BASE_URL = os.getenv("GLM4_BASE_URL", "https://open.bigmodel.cn/api/paas/v4")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://ai-gateway.vei.volces.com/v1")
KIMI_BASE_URL = os.getenv("KIMI_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3")
DOUBAO_BASE_URL = os.getenv("DOUBAO_BASE_URL", "https://ark.cn-beijing.volces.com/api/v3")

def get_model_client(model_name: str) -> OpenAI:
    """
    Factory function to create OpenAI-compatible client for different model providers.
    This function demonstrates how to adapt the code based on available API models.
    You can extend this pattern to support additional model providers as needed.

    Args:
        model_name (str): Name of the model to use (e.g., 'gpt-4o', 'glm-4', 'deepseek')
        
    Returns:
        OpenAI: Configured client instance for the specified model
    """
    lower = model_name.lower()
    # Route to appropriate API based on model name pattern
    if lower.startswith("gpt-4o"):
        return OpenAI(api_key=os.getenv("OPENAI_API_KEY", "your-api-key"), base_url=OPENAI_BASE_URL)
    elif lower.startswith("glm-4"):
        return OpenAI(api_key=os.getenv("ZHIPU_API_KEY", "your-api-key"), base_url=GLM4_BASE_URL)
    elif lower.startswith("deepseek"):
        return OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY", "your-api-key"), base_url=DEEPSEEK_BASE_URL) 
    elif lower.startswith("kimi"):
        return OpenAI(api_key=os.getenv("KIMI_API_KEY", "your-api-key"), base_url=KIMI_BASE_URL) 
    elif lower.startswith("doubao"):
        return OpenAI(api_key=os.getenv("DOUBAO_API_KEY", "your-api-key"), base_url=DOUBAO_BASE_URL)
```
</div>

3. Tools Set
Configure the required MCP tools in `tool_manager.py`

4. Running

~~~
bash run.sh
~~~

<script>
function toggleCode(elementId) {
    var element = document.getElementById(elementId);
    if (element.style.display === "none") {
        element.style.display = "block";
    } else {
        element.style.display = "none";
    }
}
</script>

---

## Benchmark Composition

<p align="center">
  <strong>1. Distribution of all subtask categories in TPS-Bench</strong> &emsp; &emsp; &emsp; 
  <strong>2. Number of tools in each MCP Server used in TPS-Bench</strong>
</p>

<div align="center">
  <img src="asset/subtask_category.png" alt="Subtask Categories" width="45%">
  <img src="asset/mcp_tools_distribution.png" alt="MCP Tools" width="45%">
</div>

## Citation 

If you use TPS-Bench, please cite:
```
@inproceedings{tpsbench2026,
  title     = {TPS-Bench: Evaluating AI Agents’ Tool Planning & Scheduling Abilities in Compounding Tasks},
  author    = {},
  booktitle = {Proceedings of the International Conference on Learning Representations (ICLR)},
  year      = {2026},
  url       = {https://arxiv.org/xxxx.xxxxx}
}
```

---

## Acknowledgements

This work builds upon research in LLM-based agents, tool-use benchmarks, and the Model Context Protocol (MCP).
We thank the contributors of OpenAI, Qwen, DeepSeek, and GLM communities for their open models and APIs.
All experiments use publicly available benchmarks under their respective licenses.























