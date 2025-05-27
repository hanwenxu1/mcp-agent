"""
Due to the limitation of the MCP protocol, when starting the Unified or Apps MCP server, you need to pass in the --linked-account-owner-id parameter.
This works for the case where there is only one user (e.g. the user who is running the MCP server).
However, for multi-user usecases (which is what our platform is designed for), we need a way to specify the linked_account_owner_id dynamically
depending on  who is the function execution for (e.g., when sending emails, which owner's linked gmail account should be used).

As a temporay solution, in the MCP server (both unified and apps), we allow user (MCP clients) to pass in the "linked_account_owner_id" parameter 
for the ACI_EXECUTE_FUNCTION tool call (apart from the "function_name" and "function_arguments" parameters).

You still need to pass in the --linked-account-owner-id flag when starting the MCP server. (e.g., uvx aci-mcp unified-mcp --linked-account-owner-id <owner_id>)
This value will be used as the default value of the "linked_account_owner_id" parameter, in case no override is provided for the ACI_EXECUTE_FUNCTION tool call.

Below is an MCP client example that showcases how to adapt to this temporary solution.

What's need to be done is basciaclly to intercept the ACI_EXECUTE_FUNCTION tool call and 
add the "linked_account_owner_id" parameter to the tool call arguments.
"""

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
from mcp.client.stdio import stdio_client
from openai import AsyncOpenAI
from prompts.system_prompt import SYSTEM_PROMPT
from prompts.test_prompt import TEST_PROMPT
from tools.HN_ARXIV_SEARCH.HN_ARXIV_SEARCH import execute_hn_arxiv_workflow
from tools.HN_ARXIV_SEARCH.function_schema import hn_arxiv_workflow_schema
from tools.HTML_GENERATOR.HTML_GENERATOR import generate_html_page
from tools.HTML_GENERATOR.function_schema import html_generator_schema

# from anthropic import Anthropic


# --- 日志配置 ---
# 生成带时间戳的日志文件名
now = datetime.datetime.now()
timestamp = now.strftime("%Y%m%d_%H%M%S")
log_file = f"log/aci_client_{timestamp}.log" 

log_dir = os.path.dirname(log_file)
if log_dir and not os.path.exists(log_dir):
    os.makedirs(log_dir) # 确保日志目录存在

# 获取根 logger
logger = logging.getLogger()
logger.setLevel(logging.INFO) # 设置根 logger 的级别

# 移除所有现有的 handlers (防止重复添加)
for handler in logger.handlers[:]:
    logger.removeHandler(handler)

# 文件 Handler 配置
file_handler = logging.FileHandler(log_file, mode='a', encoding='utf-8') # <-- 使用新的 log_file 变量
file_handler.setLevel(logging.INFO)
file_formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
file_handler.setFormatter(file_formatter)
logger.addHandler(file_handler)

# 控制台 Handler 配置
console_handler = logging.StreamHandler(sys.stdout) # 明确指定 stdout
console_handler.setLevel(logging.INFO) # 控制台也输出 INFO 级别及以上
# 控制台格式也包含时间戳
console_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
console_handler.setFormatter(console_formatter)
logger.addHandler(console_handler)
# --- 日志配置结束 ---


load_dotenv()

ACI_OVERRIDE_LINKED_ACCOUNT_OWNER_ID = "1"
LOCAL_MODEL_BASE_URL = os.getenv("LOCAL_MODEL_BASE_URL", "http://127.0.0.1:8001/v1")
LOCAL_MODEL_API_KEY = os.getenv("LOCAL_MODEL_API_KEY", "no-key-required") # 本地模型通常不需要 key
LOCAL_MODEL_NAME = os.getenv("LOCAL_MODEL_NAME", "/home/hanwen/model/qwen2.5-7B-Instruct") # 替换为你实际使用的本地模型名称
ACI_API_KEY = "26c397e0b7873a0c861a34067ba0c7d57df3c9e40a9d9118500ae0352739fa54"

# --- Tool Schemas (Import or define them here) ---
# ... (keep existing schema imports/definitions) ...

def setup_logging():
    """Set up logging for the application."""
    log_dir = "log"
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    current_time = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file_path = os.path.join(log_dir, f"aci_client_{current_time}.log")

    # Create a custom formatter that only outputs the message for the file log
    plain_formatter = logging.Formatter('%(message)s')

    # Configure file handler for the strict conversational log
    file_handler = logging.FileHandler(log_file_path, encoding='utf-8')
    file_handler.setLevel(logging.INFO) # Capture INFO and above in the file
    file_handler.setFormatter(plain_formatter) # Apply the plain formatter

    # Configure console handler for verbose debugging output
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG) # Show DEBUG and above on console
    # More detailed formatter for console
    console_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s')
    console_handler.setFormatter(console_formatter)

    # Get the root logger
    logger = logging.getLogger()
    logger.setLevel(logging.DEBUG) # Set root logger level to lowest of handlers (DEBUG)
    
    # Clear existing handlers (if any, e.g., from basicConfig, to avoid duplicate logs)
    if logger.hasHandlers():
        logger.handlers.clear()
        
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    # Removed: logging.info("Logging setup complete...") as it would go into the plain file log.
    # Console will show if needed, or we can print to stdout directly for one-time setup messages.

class MCPClient:
    def __init__(self):
        # Initialize session and client objects
        self.session: Optional[ClientSession] = None
        self.amap_session = None
        self.tavily_session = None
        self.exit_stack = AsyncExitStack()
        self.local_llm_client = AsyncOpenAI(
            base_url=LOCAL_MODEL_BASE_URL,
            api_key=LOCAL_MODEL_API_KEY,
            timeout=60.0, 
        )
        logging.debug("MCPClient initialized.")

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

    async def chat_loop(self):
        """Run an interactive chat loop"""
        messages = [{"role": "system", "content": TEST_PROMPT}]

        # response = await self.session.list_tools()
        # print(f"response.tools:{response.tools}")
        # --- 构建 available_tools 列表时应用转换 ---
        # 获取两个 server 的工具
        amap_tools = (await self.amap_session.list_tools()).tools
        tavily_tools = (await self.tavily_session.list_tools()).tools

        # 合并工具列表
        all_tools = amap_tools + tavily_tools
        available_tools = []
        for tool in all_tools:
            available_tools.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.inputSchema
                }
            })
        
        # --- Add the HN_ARXIV_WORKFLOW schema ---
        available_tools.append(hn_arxiv_workflow_schema)
        print(f"available_tools:{available_tools}")

        while True:
            try:
                if len(messages) <= 1 or (messages[-1]["role"] == "assistant" and not messages[-1].get("tool_calls")):
                    query = input("\nQuery: ").strip()
                    if query.lower() == 'quit':
                        break
                    
                    messages.append({
                        "role": "user",
                        "content": query
                    })
                    logging.info(f"<query>\n{query}\n<query>")

                try:
                    response = await self.local_llm_client.chat.completions.create(
                            model=LOCAL_MODEL_NAME,
                            messages=messages,
                            tools=available_tools if available_tools else None,
                            tool_choice="auto"
                        )
                    
                except Exception as llm_error:
                    
                    logging.error(f"--- Error during LLM call: {llm_error} ---", exc_info=True) 
                   
                    messages.pop() 
                    continue 

                # --- Process LLM Response ---
                if not response.choices or not response.choices[0].message:
                    
                    logging.warning("--- LLM did not return a valid message ---") 
                    continue

                assistant_message = response.choices[0].message
                message_to_append = {"role": "assistant"}
                if assistant_message.content:
                    message_to_append["content"] = assistant_message.content
                    if assistant_message.tool_calls:
                        # Content before tool calls is considered <think>
                        logging.info(f"<think>\n{assistant_message.content}\n</think>")
                    else:
                        # Content without tool calls is considered <result>
                        content_for_result_log = assistant_message.content
                        if content_for_result_log.startswith("Thinking Process:"):
                            content_for_result_log = content_for_result_log.replace("Thinking Process:", "", 1).lstrip()
                        elif content_for_result_log.startswith("Thinking Process："): # 处理中文冒号的情况
                            content_for_result_log = content_for_result_log.replace("Thinking Process：", "", 1).lstrip()
                        logging.info(f"<result>\n{content_for_result_log}\n</result>")
                if assistant_message.tool_calls:
                    print("=== assistant_message.tool_calls ===")
                    message_to_append["tool_calls"] = assistant_message.tool_calls # 添加 tool_calls

                    for tc in assistant_message.tool_calls:
                        # tc.function.arguments is already a string containing JSON.
                        logging.info(f"<tool_call>\n {tc.function.name} \n {tc.function.arguments} \n </tool_call>")
                    messages.append(message_to_append) # 将包含 content 和 tool_calls 的消息加入历史

                    # --- Modify Tool Call Execution ---
                    if assistant_message.tool_calls:
                        tool_results = []
                       
                        for tool_call in assistant_message.tool_calls:
                            tool_name = tool_call.function.name
                            try:
                                tool_args = json.loads(tool_call.function.arguments)
                            except json.JSONDecodeError:
                                tool_args = {}
                            # 判断属于哪个 session
                            if any(t.name == tool_name for t in amap_tools):
                                result = await self.amap_session.call_tool(tool_name, tool_args)
                            elif any(t.name == tool_name for t in tavily_tools):
                                result = await self.tavily_session.call_tool(tool_name, tool_args)
                            else:
                                # 未知工具
                                continue
                            # --- Generic Tool Call Logic (for other tools via MCP session) ---
                            
                            try:
                                # 直接使用 LLM 生成的 tool_args 调用 MCP session
                                # logging.info(f"--- Attempting to call generic tool '{tool_name}' via MCP session with args: {json.dumps(tool_args)} ---") # <-- Remove this line
                                
                                actual_call_args = tool_args
                                
                                # result = await self.session.call_tool(tool_name, actual_call_args) 
                                tool_content_obj = result.content
                                tool_content_str = getattr(tool_content_obj, 'text', str(tool_content_obj))
                                # ... (特定工具结果处理，如截断) ...
                                # logging.info(f"--- Successfully called generic tool '{tool_name}'. Result type: {type(tool_content_obj)} ---") # <-- Remove this line
                                tool_results.append({
                                    "role": "tool",
                                    "tool_call_id": tool_call.id,
                                    "name": tool_name,
                                    "content": tool_content_str
                                })
                                # logging.info(f"--- Added result for generic tool '{tool_name}' to tool_results ---") # <-- Remove this line
                                logging.info(f"<tool_response>{tool_name} \n{tool_content_str}\n</tool_response>") # <-- Add this line
                            except Exception as tool_error:
                                logging.error(f"--- Error calling generic tool {tool_name}: {tool_error} ---", exc_info=True)
                                tool_results.append({
                                    "role": "tool",
                                    "tool_call_id": tool_call.id,
                                    "name": tool_name,
                                    "content": json.dumps({"error": f"Error executing tool: {str(tool_error)}"})
                                })
                                logging.info(f"Tool Result ({tool_name}): {tool_results[-1]['content']}") # <-- Add this line
                            # --- End Generic Tool Call Logic ---

                        # --- After processing all tool calls for this turn ---
                        # logging.info(f"--- Finished processing all {len(tool_results)} tool calls for this turn. Adding results to messages. ---") # <-- Remove this line
                        messages.extend(tool_results)
                        # logging.info(f"--- Messages length after adding tool results: {len(messages)}. Preparing for next LLM call. ---") # <-- Remove this line
                        # 循环将继续，自动调用 LLM 处理工具结果

                # 处理可能的文本内容 (如果没有工具调用，或者工具调用后模型仍有文本输出)
                elif assistant_message.content:

                    messages.append(message_to_append) # 添加只有 content 的消息

                else:
                     # 如果既没有 tool_calls 也没有 content
                     logging.warning("--- LLM returned empty message (no content or tool calls) ---") # <-- 替换为 logging.warning
                     messages.append(message_to_append) # 添加空消息


            except Exception as e:
                # print(f"\nError in chat loop: {str(e)}") # <-- 注释掉或替换
                logging.error(f"Error in chat loop: {str(e)}", exc_info=True) # <-- 替换 print 为 error 并记录异常信息
                break # 退出循环

    async def cleanup(self):
        """Clean up resources"""
        # logging.info("Cleaning up resources...") # <-- Remove this line
        await self.exit_stack.aclose()


async def main():
    setup_logging() # <--- 添加对 setup_logging() 的调用
    client = MCPClient()
    try:
        # logging.info("Starting main execution...") # <-- Remove this line
        await client.connect_to_server()
        await client.chat_loop()
    except Exception as e: # <-- 添加顶层异常捕获
        logging.critical(f"Unhandled exception in main: {e}", exc_info=True) # <-- 记录严重错误
    finally:
        # logging.info("Executing cleanup...") # <-- Remove this line
        await client.cleanup()
        # logging.info("Main execution finished.") # <-- Remove this line

if __name__ == "__main__":
    asyncio.run(main())
