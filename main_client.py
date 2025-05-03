from dotenv import load_dotenv
import asyncio
import json 
import sys 
import logging 
from typing import Optional, List, Dict, Any 
from contextlib import AsyncExitStack
import os
import datetime
from mcp import ClientSession, StdioServerParameters 
from mcp.client.stdio import stdio_client 
from openai import AsyncOpenAI 

load_dotenv()

# 移除 ACI 特定的覆盖 ID
# ACI_OVERRIDE_LINKED_ACCOUNT_OWNER_ID = <YOUR_LINKED_ACCOUNT_OWNER_ID_OVERRIDE>

# --- 配置本地模型 ---
# 假设你的本地模型服务运行在 http://localhost:8000
# 如果你的服务地址或 API Key 不同，请修改这里
LOCAL_MODEL_BASE_URL = os.getenv("LOCAL_MODEL_BASE_URL", "http://127.0.0.1:8001/v1")
LOCAL_MODEL_API_KEY = os.getenv("LOCAL_MODEL_API_KEY", "no-key-required") # 本地模型通常不需要 key
LOCAL_MODEL_NAME = os.getenv("LOCAL_MODEL_NAME", "/home/hanwen/model/qwen2.5-7B-Instruct") # 替换为你实际使用的本地模型名称

# --- 配置本地 MCP 服务器 ---
# 指定你的本地 MCP 服务器脚本路径
LOCAL_MCP_SERVER_SCRIPT = os.path.abspath(os.path.join(os.path.dirname(__file__), "local_mcp_server.py")) # 假设你的服务器脚本叫这个名字

class MCPClient:
    def __init__(self):
        # Initialize session and client objects
        self.session: Optional[ClientSession] = None
        self.exit_stack = AsyncExitStack()
        # 初始化 OpenAI 客户端指向本地模型，并添加超时设置
        self.local_llm_client = AsyncOpenAI(
            base_url=LOCAL_MODEL_BASE_URL,
            api_key=LOCAL_MODEL_API_KEY,
            timeout=60.0, # <-- 增加超时设置，例如 60 秒
        )
        print(f"Initializing OpenAI client for local model at: {LOCAL_MODEL_BASE_URL} with timeout.")

    async def connect_to_server(self):
        """Connect to the local MCP server"""
        print(f"Attempting to start local MCP server: {LOCAL_MCP_SERVER_SCRIPT}")
        if not os.path.exists(LOCAL_MCP_SERVER_SCRIPT):
             raise FileNotFoundError(f"Local MCP server script not found at: {LOCAL_MCP_SERVER_SCRIPT}")

        # 修改 server_params 以启动本地 MCP 服务器脚本
        server_params = StdioServerParameters(
            command=sys.executable, # 使用当前 Python 解释器
            args=[LOCAL_MCP_SERVER_SCRIPT], # 运行你的本地服务器脚本
            env=os.environ.copy() # 可以传递需要的环境变量
        )
        print(f"Starting MCP server with command: {sys.executable} {LOCAL_MCP_SERVER_SCRIPT}")

        stdio_transport = await self.exit_stack.enter_async_context(stdio_client(server_params))
        self.stdio, self.write = stdio_transport
        self.session = await self.exit_stack.enter_async_context(ClientSession(self.stdio, self.write))

        await self.session.initialize()

        # List available tools from the local MCP server
        response = await self.session.list_tools()
        # 注意：mcp-python 的 list_tools 返回的是一个包含 tools 列表的 Protocol Tool 对象
        # 我们需要从中提取信息
        if hasattr(response, 'tools') and isinstance(response.tools, list):
             tools = response.tools
             print("\nConnected to local MCP server with tools:", [tool.name for tool in tools])
        else:
             print(f"\nConnected to local MCP server, but failed to parse tools list. Response: {response}")
             tools = []


    async def chat_loop(self):
        """Run an interactive chat loop using the local model"""
        logger = logging.getLogger() # 获取配置好的 logger
        print("\nMCP Client Started with Local Model!")
        # --- 修改：更新提示信息 ---
        print("Type your queries, 'quit' or 'exit' to exit.")

        # 获取工具列表以供 LLM 使用 (遵循 OpenAI 格式)
        list_tools_response = await self.session.list_tools()
        available_tools_for_llm = []
        if hasattr(list_tools_response, 'tools') and isinstance(list_tools_response.tools, list):
             for tool in list_tools_response.tools:
                  # 确保 inputSchema 是字典类型
                  if isinstance(tool.inputSchema, dict):
                       available_tools_for_llm.append({
                           "type": "function",
                           "function": {
                               "name": tool.name,
                               "description": tool.description,
                               "parameters": tool.inputSchema # 直接使用 MCP 返回的 schema
                           }
                       })
                  else:
                       print(f"Warning: Tool '{tool.name}' has invalid inputSchema format: {type(tool.inputSchema)}. Skipping.")
        print(f"Formatted tools for LLM: {json.dumps(available_tools_for_llm, indent=2)}")

        # 外层循环处理用户输入
        while True:
            try:
                query = input("\nQuery: ").strip()
                logger.info(f"User Query: {query}") # <-- 记录用户查询

                # --- 修改：添加对 'exit' 的检查 ---
                if query.lower() in ['quit', 'exit']:
                    print("Exiting chat loop...")
                    break

                if not query:
                    continue

                # 为每个新查询初始化消息历史
                messages: List[Dict[str, Any]] = [{"role": "user", "content": query}]
                # print(f"\n[Debug] Initial messages for new query: {messages}") # 可以保留或移除 Debug 打印

                # 内层循环处理 LLM 调用和工具执行，直到获得最终答案
                while True:
                    # print(f"\n[Debug] Sending messages to LLM: {json.dumps(messages, indent=2)}") # 可以保留或移除 Debug 打印
                    print(f"--- Sending to Local LLM ({LOCAL_MODEL_NAME}) ---")

                    # --- 修改开始：为 LLM 调用添加更详细的错误捕获 ---
                    try:
                        # 调用本地模型 API
                        response = await self.local_llm_client.chat.completions.create(
                            model=LOCAL_MODEL_NAME,
                            messages=messages,
                            tools=available_tools_for_llm if available_tools_for_llm else None, # 传递工具定义
                            tool_choice="auto" # 让模型决定是否调用工具
                        )
                        response_message = response.choices[0].message
                        print(f"--- Local LLM Response --- \n{response_message}")
                        logger.info(f"LLM Response: {response_message.model_dump_json(indent=2)}") # <-- 记录 LLM 完整响应

                    except Exception as llm_call_err:
                        # 捕获 LLM 调用期间的任何异常
                        print(f"\n[Error] Failed to get response from LLM: {llm_call_err}")
                        print(f"[Debug] Error type: {type(llm_call_err)}")
                        # 打印更详细的错误信息，例如网络错误或 API 错误
                        if hasattr(llm_call_err, 'response') and hasattr(llm_call_err.response, 'text'):
                             print(f"[Debug] LLM Error Response Body: {llm_call_err.response.text}")
                        # 发生错误，跳出内层循环，让用户输入新查询
                        break # 退出内层循环
                    # --- 修改结束 ---


                    # 检查 response_message 是否有效 (如果上面 try 块成功，这里应该有值)
                    if not response_message:
                         print("[Error] LLM response message is empty or invalid after successful call (unexpected).")
                         logger.error("LLM response message is empty or invalid after successful call.") # <-- 记录错误
                         break # 跳出内层循环

                    # 将模型的回复（包括可能的 tool_calls）添加到消息历史
                    messages.append(response_message.model_dump(exclude_unset=True))
                    # print(f"[Debug] Messages after adding LLM response: {json.dumps(messages, indent=2)}") # 可以保留或移除 Debug 打印


                    # 检查是否有工具调用请求 (遵循 OpenAI 格式)
                    if response_message.tool_calls:
                        print(f"\n--- Tool Calls Requested ---")
                        # 简化处理，假设只有一个 tool_call
                        tool_call = response_message.tool_calls[0]
                        function_name = tool_call.function.name
                        tool_call_id = tool_call.id

                        print(f"[Debug] Tool call requested: ID={tool_call_id}, Function={function_name}, Args={tool_call.function.arguments}")

                        try:
                            # 参数已经是 JSON 字符串，需要解析
                            tool_args = json.loads(tool_call.function.arguments)
                            print(f"[Calling tool '{function_name}' with args: {tool_args}]")
                            logger.info(f"Tool Call Requested: Name={function_name}, Args={tool_args}") # <-- 记录工具调用请求
                        except json.JSONDecodeError as json_err:
                             print(f"[Error: Failed to parse arguments for tool '{function_name}': {tool_call.function.arguments}. Error: {json_err}]")
                             # 向模型报告错误
                             tool_error_message = {
                                 "role": "tool",
                                 "tool_call_id": tool_call_id,
                                 "name": function_name,
                                 "content": json.dumps({"error": f"Invalid JSON arguments received: {tool_call.function.arguments}"}),
                             }
                             messages.append(tool_error_message)
                             print(f"[Debug] Added tool error message: {tool_error_message}")
                             # 继续内层循环，让 LLM 处理这个错误
                             continue

                        # 调用本地 MCP 服务器上的工具
                        try:
                            print(f"[Debug] Executing MCP call_tool: Name={function_name}, Args={tool_args}")
                            result = await self.session.call_tool(function_name, tool_args)
                            # --- 修改开始：从 TextContent 对象提取文本 ---
                            # result.content 是一个列表，包含 TextContent 对象
                            if result.content and isinstance(result.content, list) and len(result.content) > 0 and hasattr(result.content[0], 'text'):
                                tool_result_content = result.content[0].text # 提取文本内容
                            else:
                                # 如果格式不符合预期，记录错误并返回空字符串或错误信息
                                print(f"[Warning] Unexpected tool result format for '{function_name}': {result.content}")
                                tool_result_content = json.dumps({"error": "Tool returned unexpected format"})
                            # --- 修改结束 ---
                            print(f"[Tool '{function_name}' result (extracted text): {tool_result_content}]")
                            logger.info(f"Tool Call Result: Name={function_name}, Content={tool_result_content}") # <-- 记录工具调用结果

                            # 将工具结果添加回消息历史
                            tool_result_message = {
                                "role": "tool",
                                "tool_call_id": tool_call_id, # 使用 OpenAI 返回的 tool_call.id
                                "name": function_name,
                                "content": tool_result_content, # 使用提取出的字符串
                            }
                            messages.append(tool_result_message)
                            print(f"[Debug] Added tool result message: {tool_result_message}")
                            # *关键点*：继续内层循环，将工具结果发回给 LLM
                            print("[Debug] Continuing inner loop to send tool result back to LLM...")
                            continue

                        except Exception as tool_exec_err:
                             print(f"[Error executing tool '{function_name}': {tool_exec_err}]")
                             tool_exec_error_message = {
                                 "role": "tool",
                                 "tool_call_id": tool_call_id,
                                 "name": function_name,
                                 "content": json.dumps({"error": f"Failed to execute tool: {str(tool_exec_err)}"}),
                             }
                             messages.append(tool_exec_error_message)
                             print(f"[Debug] Added tool execution error message: {tool_exec_error_message}")
                             # 继续内层循环，让 LLM 处理这个错误
                             continue

                    # 如果没有工具调用，表示这是最终回复
                    else:
                        # print("[Debug] No tool calls in LLM response. Assuming final answer.") # 可以保留或移除 Debug 打印
                        if response_message.content:
                            print("\nAssistant:", response_message.content)
                            logger.info(f"Final Assistant Response: {response_message.content}") # <-- 记录最终回复
                        else:
                            print("\nAssistant: (No text content received in final response)")
                            logger.info("Final Assistant Response: (No text content received)") # <-- 记录无内容回复
                        # 跳出内层循环，等待下一个用户查询
                        break

            except Exception as e:
                # 捕获外层循环的异常
                print(f"\nError in outer chat loop: {str(e)}")
                logger.exception("Error in outer chat loop") # <-- 使用 exception 记录错误和堆栈跟踪
                import traceback
                traceback.print_exc()
                break # 出现严重错误，退出程序

    async def cleanup(self):
        """Clean up resources"""
        print("Cleaning up MCP client resources...")
        await self.exit_stack.aclose()
        print("Cleanup complete.")


async def main():
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    log_filename = f"log/mcp_client_{timestamp}.log" # 动态生成文件名
    log_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    log_handler = logging.FileHandler(log_filename, encoding='utf-8') # 在当前目录生成日志
    log_handler.setFormatter(log_formatter)

    logger = logging.getLogger()
    logger.setLevel(logging.INFO) # 设置日志级别为 INFO
    # 清除可能存在的旧 handler，避免重复添加
    if logger.hasHandlers():
        logger.handlers.clear()
    logger.addHandler(log_handler)
    # --- 日志配置结束 ---

    client = MCPClient()
    try:
        await client.connect_to_server()
        await client.chat_loop()
    except FileNotFoundError as e:
         print(f"Error: {e}")
    except Exception as e:
         print(f"An unexpected error occurred: {e}")
    finally:
        await client.cleanup()

if __name__ == "__main__":
    asyncio.run(main())