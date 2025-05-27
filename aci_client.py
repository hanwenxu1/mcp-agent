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
LOCAL_MODEL_NAME = os.getenv("LOCAL_MODEL_NAME", "/home/hanwen/model/qwen2.5-32B-Instruct-AWQ") # 替换为你实际使用的本地模型名称
ACI_API_KEY = "26c397e0b7873a0c861a34067ba0c7d57df3c9e40a9d9118500ae0352739fa54"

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
        self.exit_stack = AsyncExitStack()
        self.local_llm_client = AsyncOpenAI(
            base_url=LOCAL_MODEL_BASE_URL,
            api_key=LOCAL_MODEL_API_KEY,
            timeout=60.0, # <-- 增加超时设置，例如 60 秒
        )

    async def connect_to_server(self):
        """Connect to an MCP server
        """
        server_params = StdioServerParameters(
            command="uvx",
            args=["aci-mcp", "unified-server", "--linked-account-owner-id", ACI_OVERRIDE_LINKED_ACCOUNT_OWNER_ID],
            env={"ACI_API_KEY": ACI_API_KEY}
        )

        stdio_transport = await self.exit_stack.enter_async_context(stdio_client(server_params))
        self.stdio, self.write = stdio_transport
        self.session = await self.exit_stack.enter_async_context(ClientSession(self.stdio, self.write))

        await self.session.initialize()

        # List available tools
        response = await self.session.list_tools()


    async def chat_loop(self):
        """Run an interactive chat loop"""

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]

        response = await self.session.list_tools()
        # --- 构建 available_tools 列表时应用转换 (保持不变) ---
        available_tools = []

        for tool in response.tools:

            # 构建 OpenAI 格式的工具定义
            available_tools.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.inputSchema # <-- 使用原始或转换后的 schema
                }
            })
        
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
                    messages.append(message_to_append) 
                

                # 处理可能的工具调用
                    if assistant_message.tool_calls:
                        message_to_append["tool_calls"] = assistant_message.tool_calls # 添加 tool_calls
                        messages.append(message_to_append) # 将包含 content 和 tool_calls 的消息加入历史

                        # --- Modify Tool Call Execution ---
                        if assistant_message.tool_calls:
                            tool_results = []

                            for tool_call in assistant_message.tool_calls:
                                tool_name = tool_call.function.name
                                try:
                                    tool_args = json.loads(tool_call.function.arguments)
                                except json.JSONDecodeError:
                                    tool_args = {} # 使用空字典作为回退

                                tool_result_content = "" # Initialize content

                                try:
                                    result = await self.session.call_tool(tool_name, tool_args)
                                    tool_content_obj = result.content
                                    tool_content_str = getattr(tool_content_obj, 'text', str(tool_content_obj))
                        
                                    tool_results.append({
                                        "role": "tool",
                                        "tool_call_id": tool_call.id,
                                        "name": tool_name,
                                        "content": tool_content_str
                                    })
                                    logging.info(f"<tool_response>{tool_name} \n{tool_content_str}\n</tool_response>") # <-- Add this line
                                except Exception as tool_error:
                                    logging.error(f"--- Error calling generic tool {tool_name}: {tool_error} ---", exc_info=True)
                                    tool_results.append({
                                        "role": "tool",
                                        "tool_call_id": tool_call.id,
                                        "name": tool_name,
                                        "content": json.dumps({"error": f"Error executing tool: {str(tool_error)}"})
                                    })
                                    logging.info(f"Tool Result ({tool_name}): {tool_results[-1]['content']}")
                            # --- End Generic Tool Call Logic ---
                        messages.extend(tool_results)
        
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
        logging.info("Cleaning up resources...") # <-- 添加日志
        await self.exit_stack.aclose()


async def main():
    client = MCPClient()
    try:
        await client.connect_to_server()
        await client.chat_loop()
    except Exception as e: # <-- 添加顶层异常捕获
        logging.critical(f"Unhandled exception in main: {e}", exc_info=True) # <-- 记录严重错误
    finally:
        await client.cleanup()

if __name__ == "__main__":
    asyncio.run(main())