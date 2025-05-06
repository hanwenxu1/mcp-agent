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
from prompts.arxiv_search import SYSTEM_PROMPT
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
# --- 修改：Tavily Schema 转换函数 ---
def transform_tavily_schema(original_schema: dict) -> dict:
    """
    将 Tavily 工具的原始 schema 转换为 OpenAI 兼容的格式。
    根据提供的 Tavily schema 结构进行转换。
    """
    transformed_parameters = {
        "type": "object",
        "properties": {},
        "required": []
    }
    try:
        # 检查原始 schema 是否符合预期结构
        if (isinstance(original_schema, dict) and
                'properties' in original_schema and
                isinstance(original_schema['properties'], dict) and
                'body' in original_schema['properties'] and
                isinstance(original_schema['properties']['body'], dict)):

            body_schema = original_schema['properties']['body']

            # 提取参数定义
            if 'properties' in body_schema and isinstance(body_schema['properties'], dict):
                transformed_parameters["properties"] = body_schema['properties']
            else:
                logging.warning("Tavily schema 'properties.body.properties' not found or not a dict. Using empty properties.")

            # 提取必需参数列表
            if 'required' in body_schema and isinstance(body_schema['required'], list):
                transformed_parameters["required"] = body_schema['required']
            else:
                logging.warning("Tavily schema 'properties.body.required' not found or not a list. Using empty required list.")

        else:
            logging.warning(f"Tavily schema structure is not as expected: {original_schema}. Using default empty parameters.")

    except Exception as e:
        logging.error(f"Error transforming Tavily schema: {e}. Original schema: {original_schema}", exc_info=True)
        # 保留默认的空 object schema 作为后备
        transformed_parameters = {"type": "object", "properties": {}, "required": []}

    logging.info(f"Transformed Tavily schema parameters: {json.dumps(transformed_parameters)}") # 使用 json.dumps 保证可读性
    return transformed_parameters
# --- 修改结束 ---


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
        logging.info("MCPClient initialized.") # <-- 添加日志

    async def connect_to_server(self):
        """Connect to an MCP server
        """
        logging.info("Connecting to MCP server...") # <-- 替换 print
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
        tools = response.tools
        logging.info(f"Connected to server with tools: {[tool.name for tool in tools]}") 


    async def chat_loop(self):
        """Run an interactive chat loop"""
        logging.info("MCP Client Chat Loop Started!") 
        logging.info("Type your queries or 'quit' to exit.") 

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]

        response = await self.session.list_tools()
        # --- 构建 available_tools 列表时应用转换 (保持不变) ---
        available_tools = []
        TAVILY_TOOL_NAME = "TAVILY__SEARCH" # <-- 确保这是你的 Tavily 工具的实际名称

        for tool in response.tools:
            parameters_schema = tool.inputSchema # 原始 schema

            # 如果是 Tavily 工具，则转换其 schema
            if tool.name == TAVILY_TOOL_NAME:
                logging.info(f"Found Tavily tool '{tool.name}'. Original schema: {json.dumps(parameters_schema)}") # 使用 json.dumps
                parameters_schema = transform_tavily_schema(parameters_schema)
                # 日志已在 transform_tavily_schema 内部记录转换后的 schema

            # 构建 OpenAI 格式的工具定义
            available_tools.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": parameters_schema # <-- 使用原始或转换后的 schema
                }
            })
        
        # --- Add the HN_ARXIV_WORKFLOW schema ---
        available_tools.append(hn_arxiv_workflow_schema)
        logging.info(f"Added HN_ARXIV_WORKFLOW to available tools.")
        
        # --- Add the HTML_GENERATOR schema ---
        # available_tools.append(html_generator_schema) # <-- Add this line
        # logging.info(f"Added HTML_GENERATOR to available tools.")
        # --- End Add ---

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
                # --- LLM Call (仅在非工作流路径下执行) ---
                
                logging.info(f"--- Attempting to call LLM (Messages length: {len(messages)}) ---") 
                try:
                    response = await self.local_llm_client.chat.completions.create(
                            model=LOCAL_MODEL_NAME,
                            messages=messages,
                            tools=available_tools if available_tools else None,
                            tool_choice="auto"
                        )
                    
                    logging.info("--- LLM call successful ---") 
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
                    logging.info(f"Assistant (Content): {assistant_message.content}")
                if assistant_message.tool_calls:
                    message_to_append["tool_calls"] = assistant_message.tool_calls
                    logging.info(f"Assistant (Tool Calls): {assistant_message.tool_calls}")

               
                if assistant_message.content:
                    logging.info(f"Assistant (Thought Process/Content): {assistant_message.content}")
                

                # 处理可能的工具调用
                if assistant_message.tool_calls:
                    message_to_append["tool_calls"] = assistant_message.tool_calls # 添加 tool_calls
                    messages.append(message_to_append) # 将包含 content 和 tool_calls 的消息加入历史

                    # --- Modify Tool Call Execution ---
                    if assistant_message.tool_calls:
                        tool_results = []
                        MAX_IDS_TO_PROCESS = 20 # 确保这个常量已定义

                        logging.info(f"--- Processing {len(assistant_message.tool_calls)} tool call(s) requested by LLM ---") # 添加日志

                        for tool_call in assistant_message.tool_calls:
                            tool_name = tool_call.function.name
                            try:
                                tool_args = json.loads(tool_call.function.arguments)
                            except json.JSONDecodeError:
                                logging.error(f"--- Error decoding tool arguments for {tool_name}: {tool_call.function.arguments} ---")
                                tool_args = {} # 使用空字典作为回退

                            logging.info(f"[Tool Call Start] Processing tool call '{tool_name}' with args: {tool_args}")

                            tool_result_content = "" # Initialize content

                            # --- Handle HN_ARXIV_WORKFLOW specifically ---
                            if tool_name == "HN_ARXIV_WORKFLOW":
                                try:
                                    logging.info(f"--- Attempting to execute HN_ARXIV_WORKFLOW ---") # 添加日志
                                    # 调用导入的函数，并传递需要的参数
                                    workflow_result = await execute_hn_arxiv_workflow(
                                        session=self.session,
                                        local_llm_client=self.local_llm_client,
                                        tool_args=tool_args
                                    )
                                    logging.info(f"--- HN_ARXIV_WORKFLOW function returned: {type(workflow_result)} ---") # 添加日志，记录返回类型
                                    # 确保 content 是 JSON 字符串（如果它是 dict/list），否则 stringify
                                    if isinstance(workflow_result, dict) and "content" in workflow_result:
                                         # 如果函数返回了类似 {"role": "tool", "content": ...} 的结构，提取 content
                                         tool_result_content = workflow_result.get("content", "Workflow returned dict without 'content'.")
                                         logging.info(f"--- Extracted 'content' from workflow result dict ---") # 添加日志
                                    elif isinstance(workflow_result, (dict, list)):
                                         tool_result_content = json.dumps(workflow_result, ensure_ascii=False)
                                         logging.info(f"--- Serialized workflow result (dict/list) to JSON string ---") # 添加日志
                                    else:
                                         tool_result_content = str(workflow_result) # 否则直接转字符串
                                         logging.info(f"--- Converted workflow result (other type) to string ---") # 添加日志


                                    tool_results.append({
                                        "role": "tool",
                                        "tool_call_id": tool_call.id,
                                        "name": tool_name,
                                        "content": tool_result_content # 使用处理后的 content
                                    })
                                    logging.info(f"--- Successfully processed and added HN_ARXIV_WORKFLOW result to tool_results ---") # 添加日志
                                except Exception as workflow_error:
                                    logging.error(f"--- Error executing workflow {tool_name}: {workflow_error} ---", exc_info=True)
                                    tool_results.append({
                                        "role": "tool",
                                        "tool_call_id": tool_call.id,
                                        "name": tool_name,
                                        "content": json.dumps({"error": f"Error executing workflow: {str(workflow_error)}"}) # 返回错误信息
                                    })
                                continue # 处理完 HN_ARXIV_WORKFLOW 后跳过通用逻辑
                            # --- End HN_ARXIV_WORKFLOW handling ---

                            # --- Handle HTML_GENERATOR specifically ---
                            elif tool_name == "HTML_GENERATOR":
                                try:
                                    logging.info(f"--- Executing HTML_GENERATOR ---")
                                    # Directly call the local function
                                    html_result = generate_html_page(tool_args)
                                    # Convert the result dict to a JSON string for the LLM
                                    tool_result_content = json.dumps(html_result, ensure_ascii=False)
                                    logging.info(f"--- HTML_GENERATOR execution finished. Result: {tool_result_content} ---")
                                except Exception as html_error:
                                    logging.error(f"--- Error executing HTML_GENERATOR {tool_name}: {html_error} ---", exc_info=True)
                                    tool_result_content = json.dumps({"success": False, "message": f"Error executing HTML generator: {str(html_error)}"})
                            # --- End HTML_GENERATOR handling ---

                            # --- Generic Tool Call Logic (for other tools via MCP session) ---
                            else:
                                # ... (处理其他工具的代码，例如 HACKERNEWS__ITEM_GET, TAVILY__SEARCH 等) ...
                                # ... (确保这里的日志也足够详细) ...
                                try:
                                    logging.info(f"--- Attempting to call generic tool '{tool_name}' via MCP session ---") # 添加日志
                                    result = await self.session.call_tool(tool_name, tool_args)
                                    tool_content_obj = result.content
                                    # ... (提取和处理 tool_content_str 的代码) ...
                                    tool_content_str = getattr(tool_content_obj, 'text', str(tool_content_obj))
                                    # ... (特定工具结果处理，如截断) ...
                                    logging.info(f"--- Successfully called generic tool '{tool_name}'. Result type: {type(tool_content_obj)} ---") # 添加日志
                                    tool_results.append({
                                        "role": "tool",
                                        "tool_call_id": tool_call.id,
                                        "name": tool_name,
                                        "content": tool_content_str
                                    })
                                    logging.info(f"--- Added result for generic tool '{tool_name}' to tool_results ---") # 添加日志
                                except Exception as tool_error:
                                    logging.error(f"--- Error calling generic tool {tool_name}: {tool_error} ---", exc_info=True)
                                    tool_results.append({
                                        "role": "tool",
                                        "tool_call_id": tool_call.id,
                                        "name": tool_name,
                                        "content": json.dumps({"error": f"Error executing tool: {str(tool_error)}"})
                                    })
                            # --- End Generic Tool Call Logic ---

                        # --- After processing all tool calls for this turn ---
                        logging.info(f"--- Finished processing all {len(tool_results)} tool calls for this turn. Adding results to messages. ---") # 添加日志
                        messages.extend(tool_results)
                        logging.info(f"--- Messages length after adding tool results: {len(messages)}. Preparing for next LLM call. ---") # 添加日志
                        # 循环将继续，自动调用 LLM 处理工具结果

                # 处理可能的文本内容 (如果没有工具调用，或者工具调用后模型仍有文本输出)
                elif assistant_message.content:
                    # 这部分现在只处理没有 tool_calls 但有 content 的情况
                    # logging.info(f"Assistant: {assistant_message.content}") # <-- 这行现在由上面新增的代码处理了，这里不再需要重复打印
                    messages.append(message_to_append) # 添加只有 content 的消息
                    # 此时循环将在下一次迭代时等待用户输入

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
        logging.info("Starting main execution...") # <-- 添加日志
        await client.connect_to_server()
        await client.chat_loop()
    except Exception as e: # <-- 添加顶层异常捕获
        logging.critical(f"Unhandled exception in main: {e}", exc_info=True) # <-- 记录严重错误
    finally:
        logging.info("Executing cleanup...") # <-- 添加日志
        await client.cleanup()
        logging.info("Main execution finished.") # <-- 添加日志

if __name__ == "__main__":
    asyncio.run(main())
