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
Configure the required LLM API in `model_manager.py`, or use `local_model.sh` to mount the corresponding local model.

3. Tools Set
Configure the required MCP tools in `tool_manager.py`

4. Running

~~~
bash run.sh
~~~
---

## Benchmark Composition

<div align="center">
  <div style="display: inline-block; width: 45%; vertical-align: top;">
    <strong>1. Distribution of all subtask categories in TPS-Bench</strong><br>
    <img src="asset/subtask_category.png" alt="Subtask Category Distribution" width="100%">
  </div>
  <div style="display: inline-block; width: 45%; vertical-align: top;">
    <strong>2. Number of tools in each MCP Server used in TPS-Bench</strong><br>
    <img src="asset/mcp_tools_distribution.png" alt="MCP Tools Distribution" width="100%">
  </div>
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















