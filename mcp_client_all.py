
from aci.meta_functions import ACIExecuteFunction
from dotenv import load_dotenv
import asyncio
from typing import Optional
from contextlib import AsyncExitStack
import os
import logging 
import sys 
import datetime 
import json
from mcp import ClientSession, StdioServerParameters
from mcp.client.streamable_http import streamablehttp_client
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI
from prompts.system_prompt import SYSTEM_PROMPT
from prompts.test_prompt import TEST_PROMPT
from tools.HN_ARXIV_SEARCH.HN_ARXIV_SEARCH import execute_hn_arxiv_workflow
from tools.HN_ARXIV_SEARCH.function_schema import hn_arxiv_workflow_schema
from tools.HTML_GENERATOR.HTML_GENERATOR import generate_html_page
from tools.HTML_GENERATOR.function_schema import html_generator_schema
import openai
import time
from pathlib import Path
from openai import OpenAI
from zhipuai import ZhipuAI
"""
本地模型：/home/hanwen/model/qwen2.5-32B-Instruct-AWQ
"""
INPUT_NAME = "openai-query.jsonl"
INPUT_PATH = "/home/hanwen/mcp-agent/data/jsonl/" + INPUT_NAME
MODEL_NAME = "deepseek-reasoner"  # 'gpt-4o', 'glm-4', 'glm-4-air' 'deepseek-reasoner', '本地模型地址', etc.
OUTPUT_PATH = f"/home/hanwen/mcp-agent/result/{INPUT_NAME}-{MODEL_NAME}-response.jsonl"
load_dotenv()

ACI_OVERRIDE_LINKED_ACCOUNT_OWNER_ID = "1"
LOCAL_MODEL_BASE_URL = os.getenv("LOCAL_MODEL_BASE_URL", "http://127.0.0.1:8001/v1")
LOCAL_MODEL_API_KEY  = os.getenv("LOCAL_MODEL_API_KEY", "no-key-required") # 本地模型通常不需要 key
LOCAL_MODEL_NAME     = os.getenv("LOCAL_MODEL_NAME", MODEL_NAME) # 替换为你实际使用的本地模型名称
ACI_API_KEY          = "26c397e0b7873a0c861a34067ba0c7d57df3c9e40a9d9118500ae0352739fa54"
OPENAI_API_KEY       = "sk-JvRLTKMgV4Zpy5ZzQsx5zw8siNxghOQeR6pwTJk0mSJNS9V9"
ZHIPU_API_KEY        = "3a04b319979b4e33be0b5947ea05e1f9.OkDSxw8erMeAGsAi" #"8e66b5484f630311c44377faa6303f66.KuTDWnVSDwBy5NNT" 这两个都已经欠费，要找新的
DEEPSEEK_API_KEY     = "sk-caf0ac1aff3544189f8153d9faf29299y7ex4gha7ohychx7"  # DeepSeek Reasoner API Key

GLM4_BASE_URL        = "https://open.bigmodel.cn/api/paas/v4"          # 官方文档路径 :contentReference[oaicite:0]{index=0}
DEEPSEEK_BASE_URL    = "https://ai-gateway.vei.volces.com/v1"          # DeepSeek 快速上手示例 :contentReference[oaicite:1]{index=1}
OPENAI_BASE_URL      = "https://api.chatanywhere.com.cn/v1"

def get_openai_client(model_name: str) -> OpenAI:
    """
    Return an `OpenAI` client wired to the correct endpoint for `model_name`.
    The function is intentionally simple: check the prefix → decide the base_url.
    """
    lower = model_name.lower()

    # ---- ❷ Local model served via OpenAI-compatible endpoint ----
    if lower.startswith("gpt-4o"):
        # examples:  'local', '/data/hxy/models/Qwen2.5-32B-Instruct', 'llama' …
        return OpenAI(api_key=os.getenv("OPENAI_API_KEY", OPENAI_API_KEY), base_url=OPENAI_BASE_URL)

    # ---- ❸ Zhipu-AI GLM-4 / GLM-4V / GLM-4-AllTools ----
    if lower.startswith("glm-4"):
        return OpenAI(api_key=os.getenv("ZHIPU_API_KEY", ZHIPU_API_KEY),base_url=GLM4_BASE_URL)

    # ---- ❹ DeepSeek family (deepseek-r1, deepseek-reasoner …) ----
    if lower.startswith("deepseek-reasoner"):
        return OpenAI(api_key=os.getenv("DEEPSEEK_API_KEY", DEEPSEEK_API_KEY), base_url=DEEPSEEK_BASE_URL) 

    # ---- ❺ Fallback: OpenAI GPT-4o or anything else hosted by api.openai.com ----
    return OpenAI(api_key=os.getenv("LOCAL_MODEL_API_KEY", "no-key-required"), base_url=LOCAL_MODEL_BASE_URL)
    

# --- Tool Schemas (Import or define them here) ---
# ... (keep existing schema imports/definitions) ...

def setup_logging():
    """统一的日志配置（唯一入口）"""
    # 1. 写到 /data/hxy/Agent/log/<YYYYMMDD>/aci_client_<timestamp>.log
    root_dir   = "/home/hanwen/mcp-agent/log"
    day_folder = datetime.datetime.now().strftime("%Y%m%d")          # 20250615
    dated_dir  = os.path.join(root_dir, day_folder)
    os.makedirs(dated_dir, exist_ok=True)

    now_stamp  = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file_path = os.path.join(dated_dir, f"aci_client_{now_stamp}.log")

    # 2. ↓ 其余保持不变 ↓
    plain_formatter   = logging.Formatter('%(message)s')
    file_handler      = logging.FileHandler(log_file_path, encoding='utf-8')
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(plain_formatter)

    console_handler   = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG)
    console_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s')
    console_handler.setFormatter(console_formatter)

    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG)
    if logger.hasHandlers():
        logger.handlers.clear()

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)


class MCPClient:
    def __init__(self, model_name: str):
        # Initialize session and client objects
        self.model_name     = model_name
        self.openai_client  = get_openai_client(model_name)   # ☚ NEW
        
        # self.session: Optional[ClientSession] = None
        
        self.amap_session = None
        self.tavily_session = None
        self.exit_stack = AsyncExitStack()
        self.local_llm_client = None
        self.available_tools = None
        # 添加开始时间记录
        self._start_time = None
        logging.debug(f"MCPClient initialized for {model_name}.")

    async def connect_to_server(self):
        logging.debug("Connecting to MCP servers...")
        # amap server
        amap_params = StdioServerParameters(
            command="npx",
            args=["-y", "@amap/amap-maps-mcp-server"],
            env={"AMAP_MAPS_API_KEY": "8310f12a63dd1ddc8283b5f7a84037ca"}
        )
        amap_transport = await self.exit_stack.enter_async_context(stdio_client(amap_params))
        self.amap_stdio, self.amap_write = amap_transport
        self.amap_session = await self.exit_stack.enter_async_context(ClientSession(self.amap_stdio, self.amap_write))
        await self.amap_session.initialize()

        # tavily server
        tavily_params = StdioServerParameters(
            command="npx",
            args=["-y", "tavily-mcp"],
            env={"TAVILY_API_KEY": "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"}
        )
        tavily_transport = await self.exit_stack.enter_async_context(stdio_client(tavily_params))
        self.tavily_stdio, self.tavily_write = tavily_transport
        self.tavily_session = await self.exit_stack.enter_async_context(ClientSession(self.tavily_stdio, self.tavily_write))
        await self.tavily_session.initialize()

        # local ppt server
        # ppt_transport = await self.exit_stack.enter_async_context(
        #     streamablehttp_client("http://127.0.0.1:8000/mcp")
        # )
        ppt_params = StdioServerParameters(
            command=sys.executable,  # 启动 Python
            args=["/home/hanwen/mcp-agent/tools/mcp-ppt/server.py"],
        )
        ppt_transport = await self.exit_stack.enter_async_context(stdio_client(ppt_params))
        self.ppt_stdio, self.ppt_write = ppt_transport
        self.ppt_session = await self.exit_stack.enter_async_context(ClientSession(self.ppt_stdio, self.ppt_write))
        await self.ppt_session.initialize()

        # word document server
        word_params = StdioServerParameters(
            command=sys.executable,  # 启动 Python
            args=["/home/hanwen/mcp-agent/tools/Office-Word-MCP-Server/word_mcp_server.py"],  # 替换成你本地 Word server 脚本的路径
            # env={"linked_account_owner_id": ACI_OVERRIDE_LINKED_ACCOUNT_OWNER_ID}
        )
        word_transport = await self.exit_stack.enter_async_context(stdio_client(word_params))
        self.word_stdio, self.word_write = word_transport
        self.word_session = await self.exit_stack.enter_async_context(ClientSession(self.word_stdio, self.word_write))
        await self.word_session.initialize()

        # excel server via stdio
        excel_params = StdioServerParameters(
            command=sys.executable,
            args=["/home/hanwen/mcp-agent/tools/excel-mcp-server/src/excel_mcp/server.py", "stdio"],
            env={
                "PYTHONPATH": "/home/hanwen/mcp-agent/tools/excel-mcp-server/src"
            }
        )
        excel_transport = await self.exit_stack.enter_async_context(stdio_client(excel_params))
        self.excel_stdio, self.excel_write = excel_transport
        self.excel_session = await self.exit_stack.enter_async_context(ClientSession(self.excel_stdio, self.excel_write))
        await self.excel_session.initialize()

        # ===== Zotero (MCP-Zotero) =====================================
        zotero_params = StdioServerParameters(
            command="npx",
            args=["-y", "mcp-zotero"],   # ← 换成实际路径
            env={
                "ZOTERO_API_KEY": os.getenv("ZOTERO_API_KEY", "BqSkqft5mpvcPSVpPHdospuj"),
                "ZOTERO_USER_ID": os.getenv("ZOTERO_USER_ID", "15725532"),
            },
        )
        zotero_transport = await self.exit_stack.enter_async_context(stdio_client(zotero_params))
        self.zotero_stdio, self.zotero_write = zotero_transport
        self.zotero_session = await self.exit_stack.enter_async_context(
            ClientSession(self.zotero_stdio, self.zotero_write)
        )
        await self.zotero_session.initialize()

        # ===== pandoc (MCP-pandoc) =====================================
        # pandoc_params = StdioServerParameters(
        #     command="uvx",               # 用 uvx 拉 PyPI 包最省事
        #     args=["mcp-pandoc"],
        #     # 若 pandoc 不在 $PATH，可在 env 里临时扩充 PATH
        # )
        # pandoc_transport = await self.exit_stack.enter_async_context(stdio_client(pandoc_params))
        # self.pandoc_stdio, self.pandoc_write = pandoc_transport
        # self.pandoc_session = await self.exit_stack.enter_async_context(
        #     ClientSession(self.pandoc_stdio, self.pandoc_write)
        # )
        # await self.pandoc_session.initialize()

        x_mcp_params = StdioServerParameters(
            command = "uv",                         # 也可以 "uvx" 或直接 "x-mcp"（取决于安装方式）
            args    = ["--directory", "/home/hanwen/mcp-agent/tools/mcp-x", "run", "x-mcp"],
            env     = {
                "TWITTER_API_KEY"            : os.getenv("TWITTER_API_KEY", "hWkWmmRVI0warlln0FC92249S"),
                "TWITTER_API_SECRET"         : os.getenv("TWITTER_API_SECRET", "XKCTyiRcexZdcRaio66XfbwOD8QU9KxOpWE7rZtcZ1LLulMNje"),
                "TWITTER_ACCESS_TOKEN"       : os.getenv("TWITTER_ACCESS_TOKEN", "1934445249507872768-2LW5bnVY991WwG2jzBba8iwalf7DDq"),
                "TWITTER_ACCESS_TOKEN_SECRET": os.getenv("TWITTER_ACCESS_TOKEN_SECRET", "Csj3wgYNYzyRj6D2e1kfXKFaPwrulykBvQus0KLQuf4ND"),
                "PYTHONPATH": "/home/hanwen/mcp-agent/tools/mcp-x"
                # 如果你想强制所有调用都落在同一账号，可继续传 linked_account_owner_id
                # "LINKED_ACCOUNT_OWNER_ID" : ACI_OVERRIDE_LINKED_ACCOUNT_OWNER_ID,
            },
            cwd = "/home/hanwen/mcp-agent/tools/mcp-x",
        )
        x_mcp_transport = await self.exit_stack.enter_async_context(stdio_client(x_mcp_params))
        self.x_mcp_stdio, self.x_mcp_write = x_mcp_transport
        self.x_mcp_session = await self.exit_stack.enter_async_context(
            ClientSession(self.x_mcp_stdio, self.x_mcp_write)
        )
        await self.x_mcp_session.initialize()

        chart_params = StdioServerParameters(
            command="npx",
            args=["-y", "@antv/mcp-server-chart"]
        )
        chart_transport = await self.exit_stack.enter_async_context(stdio_client(chart_params))
        self.chart_stdio, self.chart_write = chart_transport
        self.chart_session = await self.exit_stack.enter_async_context(ClientSession(self.chart_stdio, self.chart_write))
        await self.chart_session.initialize()

        time_params = StdioServerParameters(
            command="uvx",
            args=["mcp-server-time"],
        )
        time_transport = await self.exit_stack.enter_async_context(stdio_client(time_params))
        self.time_stdio, self.time_write = time_transport
        self.time_session = await self.exit_stack.enter_async_context(
            ClientSession(self.time_stdio, self.time_write)
        )
        await self.time_session.initialize()



    def _log_tag(self, tag: str, text: str):
        """
        同时：
        ① 按老习惯写入根 logger（全局日志）
        ② 追加到本次 query 的内存缓存，待会儿写单独 .log
        ③ 添加当前耗时信息
        """
        # 计算当前耗时
        elapsed_time = 0.0
        if self._start_time is not None:
            elapsed_time = time.perf_counter() - self._start_time
        
        # 在日志条目中添加耗时信息
        entry = f"<{tag}>\n{text}\n</{tag}>[elapsed: {elapsed_time:.3f}s]"
        logging.info(entry)                  # ①
        if hasattr(self, "_line_log_buffer"):
            self._line_log_buffer.append(entry)   # ②
    async def build_available_tools(self):
        """
        汇总所有 server 返回的工具清单，
        同时建立 {tool_name: session} 的映射，供后续调用。
        调用顺序：必须在第一次 chat.completions.create 之前执行。
        """
        # === 1. 各 server 的 tools ===
        amap_tools   = (await self.amap_session.list_tools()).tools
        tavily_tools = (await self.tavily_session.list_tools()).tools
        ppt_tools    = (await self.ppt_session.list_tools()).tools
        word_tools   = (await self.word_session.list_tools()).tools
        excel_tools  = (await self.excel_session.list_tools()).tools
        zotero_tools  = (await self.zotero_session.list_tools()).tools
        # pandoc_tools  = (await self.pandoc_session.list_tools()).tools
        x_mcp_tools = (await self.x_mcp_session.list_tools()).tools
        chart_tools = (await self.chart_session.list_tools()).tools
        time_tools = (await self.time_session.list_tools()).tools

        # === 2. 合并成一个列表 ===
        all_tools = (
            amap_tools
            + tavily_tools
            + ppt_tools
            + word_tools
            + excel_tools
            + zotero_tools
            # + pandoc_tools
            + x_mcp_tools
            + chart_tools
            + time_tools
        )

        # === 3. 转成 OpenAI“function calling”格式 ===
        self.available_tools = [
            {
                "type": "function",
                "function": {
                    "name":       t.name,
                    "description": t.description,
                    "parameters":  t.inputSchema,
                },
            }
            for t in all_tools
        ]

        # === 4. 建立 tool_name → session 的映射 ===
        self._session_map = {
            **{t.name: self.amap_session   for t in amap_tools},
            **{t.name: self.tavily_session for t in tavily_tools},
            **{t.name: self.ppt_session    for t in ppt_tools},
            **{t.name: self.word_session   for t in word_tools},
            **{t.name: self.excel_session  for t in excel_tools},
            **{t.name: self.zotero_session for t in zotero_tools},
            # **{t.name: self.pandoc_session for t in pandoc_tools},
            **{t.name: self.x_mcp_session  for t in x_mcp_tools},
            **{t.name: self.chart_session  for t in chart_tools},
            **{t.name: self.time_session  for t in time_tools},
        }

        # === 5. 方便排查，打印 / 记录一下工具数量 ===
        # print(self.available_tools)
        # logging.info(f"Total tools registered: {self.available_tools}")
        # logging.info("===== Tools List =====")
        # for tool in self.available_tools:
        #     tool_name = tool["function"]["name"]
        #     tool_description = tool["function"]["description"]
        #     logging.info(f"Tool: {tool_name}\nDescription: {tool_description}\n---")
        # logging.info("===== End of Tools List =====")
    async def _run_one_query(self, query: str):
        start_ts = time.perf_counter()
        self._start_time = start_ts  # 设置开始时间
        self._line_log_buffer = []                      # ← 给这条 query 开个新缓存
        messages = [
            {"role": "system", "content": TEST_PROMPT},
            {"role": "user",   "content": query},
        ]

        # ★ 第一条就用统一方法记日志
        self._log_tag("query", query)

        assistant_result = None
        while True:
            response = self.openai_client.chat.completions.create(
                model=self.model_name,
                messages=messages,
                tools=self.available_tools,
                tool_choice="auto",
                temperature=0.7,
            )
            assistant_message = response.choices[0].message

            # —— 处理工具调用前模型的“思考” ——
            if assistant_message.content:
                if assistant_message.tool_calls:
                    self._log_tag("think", assistant_message.content)
                else:
                    # 最终答案
                    assistant_result = assistant_message.content
                    self._log_tag("result", assistant_result)

            # —— 工具调用本身也用统一方法记 —
            if assistant_message.tool_calls:
                tool_messages = await self._execute_tool_calls(
                    assistant_message.tool_calls
                )
                for tm in tool_messages:
                    if tm["role"] == "tool":
                        # <tool_response>
                        self._log_tag("tool_response", f"{tm['name']} \n{tm['content']}")
                    else:  # tool 调用指令
                        self._log_tag("tool_call",
                                      f" {tm['name']} \n {tm['content']} ")

                messages.append(
                    {"role": "assistant", "tool_calls": assistant_message.tool_calls}
                )
                messages.extend(tool_messages)
                continue   # 继续循环
            duration = time.perf_counter() - start_ts     # ← NEW
            self._log_tag("duration", f"{duration:.3f} s")# ← NEW
            return assistant_result, "\n".join(self._line_log_buffer), duration


    def _write_query_log(self, log_text: str, idx: int, input_path: str):
        base_name   = os.path.splitext(os.path.basename(input_path))[0]  # openai-query
        folder_date = datetime.datetime.now().strftime("%m%d")          # 0615
        model_name = self.model_name.replace("/", "-")  # gpt-4o, glm-4, etc.
        full_dir    = f"/home/hanwen/mcp-agent/log/{base_name}-{folder_date}-{model_name}"
        os.makedirs(full_dir, exist_ok=True)

        file_date   = datetime.datetime.now().strftime("%Y%m%d")        # 20250615
        file_name   = f"{file_date}-{idx}.log"                          # 20250615-1.log
        file_path   = os.path.join(full_dir, file_name)

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(log_text)
    # === 新增：把你原来 chat_loop 里的“执行工具调用”部分拆出来复用 ===
    async def _execute_tool_calls(self, tool_calls):
        tool_results = []
        for tc in tool_calls:
            tool_name = tc.function.name
            tool_args = json.loads(tc.function.arguments or "{}")
            self._log_tag("tool_call", f"{tool_name} \n{json.dumps(tool_args, ensure_ascii=False)}")
            # 下面这几行与原逻辑完全相同，只是封装成函数
            session = (
                self._session_map.get(tool_name)
            )  # 在 connect_to_server 里提前建 {tool_name: session}
            if session is None:
                continue
            if "linked_account_owner_id" not in tool_args:
                tool_args["linked_account_owner_id"] = ACI_OVERRIDE_LINKED_ACCOUNT_OWNER_ID
            result = await session.call_tool(tool_name, tool_args)
            result_text = getattr(result.content, "text", str(result.content))
            tool_results.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": tool_name,
                    "content": result_text,
                }
            )
        return tool_results
    
    async def run_file_batch(self,input_path: str,output_path: str):
        
        """逐行读取 input_path，生成同名 response 写入 output_path"""
        results = []
        with open(input_path, "r", encoding="utf-8") as fin:
            # for _ in range(21):   #如果中途报错，跳过此前运行的内容
            #     next(fin, None)

            for idx, line in enumerate(fin, start=1):          # ← 记住行号
                if not line.strip():
                    continue
                try:
                    obj = json.loads(line)
                    query = obj.get("query", "")
                    if not query:
                        continue

                    assistant_result, line_log, duration = await self._run_one_query(query)
                    
                    # ★ 写单条日志
                    self._write_query_log(line_log, idx, input_path)

                    results.append({"query": query, "response": assistant_result, "duration_seconds": round(duration, 3)})
                except Exception as e:
                    # 记录错误信息
                    error_message = f"处理第 {idx} 条查询时出错: {str(e)}"
                    logging.error(error_message, exc_info=True)
                    
                    # 创建错误日志
                    error_log = f"<error>\n{error_message}\n</error>"
                    if hasattr(self, "_line_log_buffer"):
                        self._line_log_buffer.append(error_log)
                    else:
                        self._line_log_buffer = [error_log]
                    
                    # 写入错误日志
                    self._write_query_log("\n".join(self._line_log_buffer), idx, input_path)
                    
                    # 添加错误结果（可选）
                    if query:
                        results.append({"query": query, "response": f"处理查询时出错: {str(e)}，已跳过此查询"})
                    
                    # 重置日志缓冲区，准备处理下一条查询
                    self._line_log_buffer = []
                    
                    # 继续处理下一条查询
                    continue
        # --- 写出结果 ---
        # 确保输出目录存在
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        # 逐行写入 JSONL
        with open(output_path, "w", encoding="utf-8") as fout:
            for item in results:
                fout.write(json.dumps(item, ensure_ascii=False) + "\n")

        logging.info(f"全部完成，已写入 {len(results)} 条到 {output_path}")

    async def cleanup(self):
        """Clean up resources"""
        # logging.info("Cleaning up resources...") # <-- Remove this line
        await self.exit_stack.aclose()


async def main():
    setup_logging() # <--- 添加对 setup_logging() 的调用
    client = MCPClient(MODEL_NAME)
    try:
        # logging.info("Starting main execution...") # <-- Remove this line
        await client.connect_to_server()
        await client.build_available_tools()
        # exit(0)
        await client.run_file_batch(
            INPUT_PATH,
            OUTPUT_PATH,
        )
    except Exception as e: # <-- 添加顶层异常捕获
        logging.critical(f"Unhandled exception in main: {e}", exc_info=True) # <-- 记录严重错误
    finally:
        # logging.info("Executing cleanup...") # <-- Remove this line
        await client.cleanup()
        # logging.info("Main execution finished.") # <-- Remove this line

if __name__ == "__main__":
    asyncio.run(main())
