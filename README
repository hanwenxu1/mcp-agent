# ** 🧠 TPS-Bench: Evaluating AI Agents’ Tool Planning & Scheduling Abilities in Compounding Tasks **

[![Paper](https://img.shields.io/badge/Paper-ArXiv-red)](https://arxiv.org/abs/xxxx.xxxxx)
---

## ** Table of Contents **
- [Overview](#overview)
- [Key Contributions](#key-contributions)
- [Repository Structure](#repository-structure)
- [Quick Start](#quick-start)
  - [Environment Setup](#environment-setup)
  - [Running an Example Evaluation](#running-an-example-evaluation)
  - [Viewing Results](#viewing-results)
- [Benchmark Composition](#benchmark-composition)
- [Evaluation Metrics](#evaluation-metrics)
- [Supported Models](#supported-models)
- [Citation](#citation)
- [Acknowledgements](#acknowledgements)
- [Contact](#contact)

---

## ** Overview **

**TPS-Bench** (Tool Planning & Scheduling Benchmark) aims to evaluate **LLM-based agents** on their ability to perform **tool selection**, **task decomposition**, and **execution scheduling** in **compounding tasks**.

Unlike prior benchmarks that focus on single-step or single-tool execution, TPS-Bench emphasizes:
- Multi-step, multi-tool reasoning challenges;
- Separation of **planning** (which tools to use) and **scheduling** (in what order to use them);
- Joint evaluation of **effectiveness** (task completion rate) and **efficiency** (token/time usage).

---

## ** Key Contributions **

- 📘 The benchmark explicitly designed to measure **tool planning** and **execution scheduling** abilities of AI agents.  
- 🧩 Includes a large set of **compounding tasks** requiring sequential and interdependent tool usage.  
- ⚙️ Provides a unified evaluation framework and metrics.  
- 🧠 Enables systematic comparison across multiple state-of-the-art LLMs and decision strategies.  
- 🧰 Fully open-source, extensible, and reproducible.

---

## ** Repository Structure **
TPS-Bench/
│
├── Running/                           # Main execution and model interface
│   ├── run.py                         # Entrypoint script for launching evaluations
│   ├── mcp_client.py                  # Core agent runner handling MCP tool calls
│   ├── model_manager.py               # Model selection and initialization logic
│   ├── tool_manager.py                # Unified tool management and registration
│   ├── config_test.yaml               # Example configuration for local or API runs
│   ├── local_model.sh                 # Script for running local models
│   └── run.sh                         # Example shell script for batch evaluations
│
├── eval/                              # Evaluation modules
│
├── tools/                             # Contains various MCP tool servers
│   ├── filesystem-mcp-server-main/
│   ├── mcp-excel/
│   ├── mcp-fetch/
│   ├── mcp-ppt/
│   ├── mcp-server-chart/
│   ├── mcp-word/
│   ├── mcp-zotero/
│   └── mcp_sqlite_poc-main/
│
├── README.md                          # Project documentation
├── requirements.txt                   # Python dependencies
├── .gitignore                         # Ignored files and directories
└── LICENSE                            # License for open-source release

---

## ** Quick Start **

1. Environment Setup
- git clone https://github.com/hanwenxu1/mcp-agent.git
- cd TPS-Bench
- conda create -n tpsbench python=3.11 (or 3.12)
- conda activate tpsbench
- pip install -r requirements.txt

2. Running an Example Query：
- ./run.sh

---

## ** Benchmark Composition **

1. Distribution of all subtask categories in TPS-Bench

- Category	                                 Tools Dsitribution
Information Organization & Creation             36.0%         
Scientfic Research                              25.9%
Daily Life                                      16.8%
Social Research                                 9.1%
Travel Planning                                 6.7%
Work/Business Affairs                           5.5%       

2. Number of tools in each MCP Server used in TPS-Bench

- Category                           tool numbers
antv mcp chart                          25
mcp excel                               21
mcp word                                18
amap maps mcp                           12
filesystem mcp                          11
mcp ppt                                 9
tripmatch mcp                           8
12306 mcp                               8
mcp sqlite                              6
mcp zotero                              5
howtocook mcp                           5
tavily mcp                              4
mcp fetch                               4
mcp image extractor                     3
mcp server time                         2

3. Task Queries Composition:
- Each task combines multiple subtasks with explicit dependency graphs.
Two levels:
Easy: ≤ 5 subtasks, weakly linked;
Hard: up to 50 subtasks with data dependencies and parallelizable flows.

---

## ** Evaluation Metrics **

1. Task Completion Rate
- Assessed via LLM-as-a-Judge (Gemini 2.5 Flash).
- Tasks are decomposed → each subtask is scored → final completion rate = (# completed subtasks)/(total).

2. Tool Selection Score
- Measures whether chosen tools match task requirements given tool descriptions.

3. Efficiency Metrics
- Tokens: total input + output usage
- Time: end-to-end latency (vLLM for open models, API for closed)
- Turns: number of tool call iterations

4. Cost Metrics
- Average monetary cost (10⁻³ USD)
- Cost-of-Pass = (cost per task)/(completion rate)

--- 

## ** Supported Models **

Model	                             Type	                    Notes
GPT-4o (OpenAI, 2024)	            Closed	        Parallel-oriented scheduling
Kimi-K2 (Bai et al., 2025)	      Closed	        High completion on Easy tasks
DeepSeek-R1 (DeepSeek-AI, 2025)  	Closed	        Strong reasoning but slow
GLM-4.5 (Zeng et al., 2025)	      Closed        	Best completion rate (64.7 %)
QwQ-32B (Qwen, 2025)	            Open          	Low completion due to dependency errors
Qwen3-32B (Yang et al., 2025)	    Open          	Balanced efficiency & accuracy
Qwen3-1.7B (Yang et al., 2025)	  Open + RL	      GRPO-tuned (+6 % completion, −14 % time)

---

## ** Citation **

If you use TPS-Bench, please cite:
@inproceedings{tpsbench2026,
  title     = {TPS-Bench: Evaluating AI Agents’ Tool Planning & Scheduling Abilities in Compounding Tasks},
  author    = {},
  booktitle = {Proceedings of the International Conference on Learning Representations (ICLR)},
  year      = {2026},
  url       = {https://arxiv.org/xxxx.xxxxx}
}

---

## ** Acknowlegdements **

This work builds upon research in LLM-based agents, tool-use benchmarks, and the Model Context Protocol (MCP).
We thank the contributors of OpenAI, Qwen, DeepSeek, and GLM communities for their open models and APIs.
All experiments use publicly available benchmarks under their respective licenses.

---

## ** Contact **





