import json
from openai import AsyncOpenAI
from mcp import StdioServerParameters
from typing import Any, List, Dict
import asyncio
import logging
import os
import datetime
import sys

# 确保可以导入 mcp_client
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))
from mcp_client import MCPClient

# --- 配置 Logging ---
timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
log_dir = os.path.join(os.path.dirname(__file__), "log")
os.makedirs(log_dir, exist_ok=True) # 创建 log 目录（如果不存在）
log_filename = f"baidu_client_{timestamp}.log"
log_file_path = os.path.join(log_dir, log_filename)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    filename=log_file_path,
    filemode='a'
)
# 添加控制台 Handler
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
console_handler.setFormatter(formatter)
logging.getLogger().addHandler(console_handler)

logger = logging.getLogger(__name__)

# --- 模型和客户端配置 ---
# 使用 test.py 中的模型 ID
MODEL_ID = "/home/hanwen/model/qwen2.5-7B-Instruct"
# 使用 test.py 中的本地 VLLM 服务地址
BASE_URL = "http://127.0.0.1:8001/v1"
API_KEY = "no-key-required" # 本地服务通常不需要 key

client = AsyncOpenAI(
    base_url=BASE_URL,
    api_key=API_KEY
)
logger.info(f"Initializing OpenAI client with base_url: {BASE_URL} and model: {MODEL_ID}")

# --- 系统提示 ---
# 调整系统提示以适应 Baidu 搜索工具
SYSTEM_PROMPT = """你是一个乐于助人的助手，可以使用外部工具进行网页搜索。请使用工具的输出来回答用户的问题。

# 可用工具

{tools}

# 注意事项

- 当用户的问题需要实时信息或广泛知识时，请使用 `web_search` 工具。
- 回答应自然流畅，整合搜索结果。
"""

async def agent_loop(query: str, tools: dict, messages: List[dict] = None):
    """
    处理用户查询的主交互循环，支持多次工具调用。
    """
    if messages is None:
        # 格式化工具描述
        tool_descriptions = "\n- ".join(
            [
                f"{t['name']}: {t['schema']['function']['description']}"
                for t in tools.values()
            ]
        )
        messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT.format(tools=tool_descriptions),
            },
        ]
    logger.info(f"Initial messages before adding user query: {messages}")

    messages.append({"role": "user", "content": query})
    logger.info(f"Messages after adding user query: {messages}")

    while True: # 开始循环
        try:
            logger.info(f"Calling LLM with messages: {messages}")
            response = await client.chat.completions.create(
                model=MODEL_ID,
                messages=messages,
                tools=([t["schema"] for t in tools.values()] if tools else None),
                tool_choice="auto", # 让模型决定是否调用工具
                max_tokens=4096,
                temperature=0,
            )
            logger.info(f"LLM response: {response}")

            response_message = response.choices[0].message

            # 将模型的回复（可能包含工具调用）添加到消息历史中
            # 检查 response_message 是否为 None 或缺少必要属性
            if response_message:
                 # 使用 model_dump 确保 Pydantic 模型正确序列化
                 messages.append(response_message.model_dump(exclude_unset=True))
            else:
                 logger.error("LLM response message is empty or invalid.")
                 return "模型返回了无效的响应", messages


            # 检查是否有工具调用请求
            if response_message.tool_calls:
                logger.info(f"Tool calls requested: {response_message.tool_calls}")
                tool_calls_data = [] # 存储本次循环的工具调用结果
                for tool_call in response_message.tool_calls:
                    function_name = tool_call.function.name
                    try:
                        arguments = json.loads(tool_call.function.arguments)
                    except json.JSONDecodeError as json_err:
                         logger.error(f"Failed to parse arguments for tool {function_name}: {tool_call.function.arguments}. Error: {json_err}")
                         # 添加错误信息给模型
                         error_content = json.dumps({"error": f"Invalid arguments format: {str(json_err)}"})
                         tool_message = {
                             "role": "tool",
                             "tool_call_id": tool_call.id,
                             "name": function_name,
                             "content": error_content,
                         }
                         messages.append(tool_message)
                         tool_calls_data.append(tool_message)
                         continue # 继续处理下一个 tool_call

                    logger.info(f"Executing tool: {function_name} with args: {arguments}")

                    if function_name in tools:
                        try:
                            # 调用 MCP 工具
                            tool_result = await tools[function_name]["callable"](**arguments)
                            logger.info(f"Tool call result for {function_name}: {tool_result}")
                            # 尝试将结果解析为 JSON，如果失败则作为字符串处理
                            # 确保 tool_result 是字符串类型才能尝试 loads
                            if isinstance(tool_result, str):
                                try:
                                    # 尝试解析 JSON，如果成功则格式化输出，否则直接用字符串
                                    parsed_result = json.loads(tool_result)
                                    tool_result_content = json.dumps(parsed_result, ensure_ascii=False, indent=2)
                                except json.JSONDecodeError:
                                    tool_result_content = tool_result # 不是有效的 JSON，直接使用字符串
                            else:
                                # 如果工具返回的不是字符串（例如直接是 dict 或 list），尝试直接序列化
                                try:
                                    tool_result_content = json.dumps(tool_result, ensure_ascii=False, indent=2)
                                except TypeError:
                                    logger.warning(f"Tool {function_name} returned non-serializable type: {type(tool_result)}. Converting to string.")
                                    tool_result_content = str(tool_result)


                            tool_message = {
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "name": function_name,
                                "content": tool_result_content,
                            }
                            messages.append(tool_message)
                            tool_calls_data.append(tool_message)
                        except Exception as e:
                            logger.error(f"Error calling tool {function_name}: {e}", exc_info=True)
                            # 添加错误信息给模型
                            error_content = json.dumps({"error": f"Error executing tool: {str(e)}"})
                            error_message = {
                                "role": "tool",
                                "tool_call_id": tool_call.id,
                                "name": function_name,
                                "content": error_content,
                            }
                            messages.append(error_message)
                            tool_calls_data.append(error_message)
                    else:
                        logger.warning(f"LLM requested unknown tool: {function_name}")
                        # 添加未知工具的信息给模型
                        unknown_tool_content = json.dumps({"error": f"Tool '{function_name}' not found."})
                        unknown_tool_message = {
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "name": function_name,
                            "content": unknown_tool_content,
                        }
                        messages.append(unknown_tool_message)
                        tool_calls_data.append(unknown_tool_message)

                logger.info(f"Added tool messages for this iteration: {tool_calls_data}")
                # 继续循环，让 LLM 处理工具结果
                continue

            else:
                # 没有工具调用，表示 LLM 认为可以结束了
                logger.info("No tool calls requested by the model in this iteration. Assuming final answer.")
                final_content = response_message.content
                # 确保 final_content 不是 None
                if final_content is None:
                    logger.warning("LLM response content is None, although no tool calls were made.")
                    final_content = "" # 或者返回一个提示信息
                break # 跳出 while 循环

        except Exception as e:
            logger.error(f"An error occurred during the agent loop iteration: {e}", exc_info=True)
            return f"循环中发生错误: {e}", messages

    logger.info(f"Final assistant message content: {final_content}")
    logger.info(f"Final messages history: {messages}")
    return final_content, messages

# --- 主函数 (改编自 test.py) ---
async def main():
    """
    设置 MCP 服务器，初始化工具，并运行交互式循环。
    """
    # 获取 baidu_search_agents.py 的绝对路径
    baidu_agents_script = os.path.abspath(os.path.join(os.path.dirname(__file__), "baidu_search_agents.py"))

    if not os.path.exists(baidu_agents_script):
        logger.error(f"Baidu search agents script not found at: {baidu_agents_script}")
        print(f"错误：未找到 Baidu 搜索代理脚本：{baidu_agents_script}")
        return

    # 配置 MCP 服务器参数以运行 baidu_search_agents.py
    server_params = StdioServerParameters(
        command=sys.executable,  # 使用当前 Python 解释器
        args=[baidu_agents_script], # 运行指定的脚本
        env=os.environ.copy(), # 传递当前环境变量
    )
    logger.info(f"Starting MCP server with command: {sys.executable} {baidu_agents_script}")

    try:
        async with MCPClient(server_params) as mcp_client:
            logger.info("MCP Client connected.")
            # 获取可用的 Baidu 搜索工具
            try:
                # 调用 mcp_client 的 get_available_tools 方法，它返回一个元组
                tools_response_tuple = await mcp_client.get_available_tools()

                # 检查返回的是否为预期的元组格式 ('tools', [list])
                if isinstance(tools_response_tuple, tuple) and len(tools_response_tuple) == 2 and tools_response_tuple[0] == 'tools' and isinstance(tools_response_tuple[1], list):
                    # 从元组中提取实际的工具列表
                    actual_tools_list = tools_response_tuple[1]
                    logger.info(f"Available MCP tools retrieved: {actual_tools_list}")
                else:
                    # 如果格式不符合预期，记录错误
                    logger.error(f"Unexpected format from get_available_tools. Expected ('tools', list), but got: {type(tools_response_tuple)}. Content: {tools_response_tuple}")
                    print(f"错误：未能从 MCP 服务器获取预期格式的工具列表。收到的类型：{type(tools_response_tuple)}")
                    return

            except Exception as e:
                 logger.error(f"Failed to retrieve tools from MCP server: {e}", exc_info=True)
                 print(f"错误：无法从 MCP 服务器获取工具列表: {e}")
                 return


            # 格式化工具供 LLM 使用
            tools = {}
            # 直接迭代提取出的 actual_tools_list
            for tool in actual_tools_list:
                 # 确保 tool 对象有必要的属性 name, description, inputSchema
                 if hasattr(tool, 'name') and tool.name and hasattr(tool, 'description') and hasattr(tool, 'inputSchema'):
                     tools[tool.name] = {
                         "name": tool.name,
                         "callable": mcp_client.call_tool(tool.name),
                         "schema": {
                             "type": "function",
                             "function": {
                                 "name": tool.name,
                                 "description": tool.description,
                                 "parameters": tool.inputSchema,
                             },
                         },
                     }
                 else:
                     logger.warning(f"Skipping invalid tool object found in tools list: {tool}")

            if not tools:
                logger.error("No valid tools found or formatted.")
                print("错误：未能找到或格式化任何有效的工具。")
                return

            logger.info(f"Formatted tools for LLM: {list(tools.keys())}")

            # 开始交互式提示循环
            messages = None
            while True:
                try:
                    user_input = input("\n请输入您的问题 (输入 'quit' 退出): ")
                    if user_input.lower() in ["quit", "exit", "q"]:
                        logger.info("User requested exit.")
                        break

                    if not user_input:
                        continue

                    # 重置消息历史记录，开始新的对话
                    messages = None
                    logger.info(f"--- New Query: {user_input} ---")

                    # 处理提示并运行 agent 循环
                    response, messages = await agent_loop(user_input, tools, messages) # 传递 tools
                    print("\n助手回应:", response)

                except KeyboardInterrupt:
                    logger.info("Keyboard interrupt received. Exiting...")
                    print("\n正在退出...")
                    break
                except Exception as e:
                    logger.exception("An error occurred during the interactive loop.")
                    print(f"\n发生错误: {e}")
                    # 出错后也重置消息历史，避免影响下一次交互
                    messages = None

    except Exception as e:
        logger.error(f"Failed to start or connect to MCP client: {e}", exc_info=True)
        print(f"错误：启动或连接 MCP 客户端失败: {e}")

if __name__ == "__main__":
    # 运行主异步函数
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Application terminated by user.")
        print("\n应用程序已终止。")