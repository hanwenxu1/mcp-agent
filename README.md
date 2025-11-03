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

<br>

2. Model Set
Configure the required LLM API in [`model_manager.py`](./model_manager.py), or use `local_model.sh` to mount the corresponding local model.    

   Configuration Example:
<details>
<summary>📋 model_manager.py - Click to expand configuration code</summary>
    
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
</details>
Configuration Example:
<details>
<summary>📋 model_manager.py - Click to expand configuration code</summary>
    
```python
#local_model.sh
CUDA_VISIBLE_DEVICES=2,3 python3 -m vllm.entrypoints.openai.api_server \
  --model  \
  --port  \
  --enable-auto-tool-choice \
  --tool-call-parser hermes \
  --tensor-parallel-size 2 \
```
</details>

<br>

3. Tools Set
Configure the required MCP tools in [`tool_manager.py`](./tool_manager.py)

   Configuration Example:
<details>
<summary>📋 tool_manager.py - Click to expand configuration code</summary>

```python
#tool_manager.py
import os
import sys
import json
import time
import logging
from contextlib import AsyncExitStack
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# Default linked_account_owner_id required for ACI tool calls
ACI_OVERRIDE_LINKED_ACCOUNT_OWNER_ID = os.getenv("ACI_OVERRIDE_LINKED_ACCOUNT_OWNER_ID", "1")


class ToolManager:
    def __init__(self):
        self.exit_stack = AsyncExitStack()
        self.available_tools = []          # Function-calling schema list
        self.session_map = {}              # tool name -> session

    async def connect_all(self):
        """
        Connect and initialize all MCP tool servers, collecting the available tools list.
        Add or remove server configurations here as needed.
        """
        server_configs = [
            # Example: Amap MCP
            {
                "amap_params": StdioServerParameters(
                    command="npx", args=["-y", "@amap/amap-maps-mcp-server"],
                    env={"AMAP_MAPS_API_KEY": os.getenv("AMAP_MAPS_API_KEY", "")}
                )
            },
            # Example: Tavily MCP
            {
                "tavily_params": StdioServerParameters(
                    command="npx", args=["-y", "tavily-mcp"],
                    env={"TAVILY_API_KEY": os.getenv("TAVILY_API_KEY", "")}
                )
            },
            # Local MCP
            {
                "ppt_params": StdioServerParameters(
                    command=sys.executable, args=["./tools/mcp-ppt/server.py"],
                )
            },
            {
                "word_params": StdioServerParameters(
                    command=sys.executable, args=["./tools/mcp-word/word_mcp_server.py"],
                )
            },
            {
                "excel_params": StdioServerParameters(
                    command=sys.executable, args=["./tools/mcp-excel/src/excel_mcp/server.py", "stdio"],
                    env={"PYTHONPATH": "./tools/mcp-excel/src"}
                )
            },
            # {
            #     "zotero_params": StdioServerParameters(
            #         command="npx", args=["-y", "mcp-zotero"],
            #         env={
            #             "ZOTERO_API_KEY": os.getenv("ZOTERO_API_KEY", ""),
            #             "ZOTERO_USER_ID": os.getenv("ZOTERO_USER_ID", ""),
            #         },
            #     )
            # },
            {
                "chart_params": StdioServerParameters(
                    command="npx", args=["-y", "@antv/mcp-server-chart"],
                )
            },
            {
                "time_params": StdioServerParameters(
                    command="uvx", args=["mcp-server-time"],
                )
            },
            # {
            #     "variflight_params": StdioServerParameters(
            #         command="npx", args=["-y", "@variflight-ai/variflight-mcp"],
            #         env={"VARIFLIGHT_API_KEY": os.getenv("VARIFLIGHT_API_KEY", "")}
            #     )
            # },
            {
                "tripmatch_params": StdioServerParameters(
                    command="npx", args=["-y", "@variflight-ai/tripmatch-mcp"],
                    env={"VARIFLIGHT_API_KEY": os.getenv("VARIFLIGHT_API_KEY", "")}
                )
            },
            {
                "fetch_params": StdioServerParameters(
                    command="node", args=["./tools/mcp-fetch/dist/index.js"],
                )
            },
            # {
            #     "filesystem_params": StdioServerParameters(
            #         command="node", args=[
            #             "./tools/filesystem-mcp-server-main/dist/index.js",
            #             ""  # Root directory allowed to access
            #         ],
            #     )
            # },
            {
                "cook_params": StdioServerParameters(
                    command="npx", args=["-y", "howtocook-mcp"],
                )
            },
            {
                "t12306_params": StdioServerParameters(
                    command="npx", args=["-y", "12306-mcp"],
                )
            },
            # {
            #     "sqlite_params": StdioServerParameters(
            #         command="uv", args=[
            #             "--directory",
            #             "./tools/mcp_sqlite_poc-main",
            #             "run",
            #             "server.py"
            #         ],
            #     )
            # },
            # {
            #     "image_params": StdioServerParameters(
            #         command="npx", args=["-y", "mcp-image-extractor"],
            #     )
            # },
            # More tool server configurations...
        ]

        for cfg in server_configs:
            for param in cfg.values():
                transport = await self.exit_stack.enter_async_context(stdio_client(param))
                stdio, write = transport
                session = await self.exit_stack.enter_async_context(ClientSession(stdio, write))
                await session.initialize()
                tools = (await session.list_tools()).tools
                for t in tools:
                    self.available_tools.append({
                        "type": "function",
                        "function": {
                            "name": t.name,
                            "description": t.description,
                            "parameters": t.inputSchema
                        }
                    })
                    self.session_map[t.name] = session
        
        logging.info(f"Registered {len(self.available_tools)} tools.")

    async def execute_tool_calls(self, tool_calls):
        """
        Receive the tool call list from the LLM, execute them sequentially, and return the results.
        """
        results = []
        for call in tool_calls:
            name = call.function.name
            args = json.loads(call.function.arguments or "{}")
            # if "linked_account_owner_id" not in args:
            #     args["linked_account_owner_id"] = ACI_OVERRIDE_LINKED_ACCOUNT_OWNER_ID
            session = self.session_map.get(name)
            if not session:
                continue
            start = time.perf_counter()
            response = await session.call_tool(name, args)
            duration = time.perf_counter() - start
            content = getattr(response.content, "text", str(response.content))
            logging.debug(f"Tool {name} took {duration:.3f}s.")
            results.append({
                "role": "tool",
                "tool_call_id": call.id,
                "name": name,
                "content": content
            })
        return results

    async def cleanup(self):
        """Close all MCP sessions"""
        await self.exit_stack.aclose()
```
</details>

<br>
 
4. Running

~~~
bash run.sh
~~~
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































