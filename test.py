import json
from huggingface_hub import get_token
from openai import AsyncOpenAI
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from typing import Any, List
import asyncio
import logging # 新增：导入 logging 模块
import os # 新增：导入 os 模块，虽然 main 函数里已经有了，但明确写在这里更好
import datetime
from mcp_client import MCPClient

# 新增：配置 logging
timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
log_filename = f"log/agent_{timestamp}.log" 
log_file_path = os.path.join(os.path.dirname(__file__), log_filename) # 将日志文件放在脚本同目录下
logging.basicConfig(
    level=logging.INFO, # 设置日志级别为 INFO，可以根据需要调整为 DEBUG 等
    format='%(asctime)s - %(levelname)s - %(message)s', # 定义日志格式
    filename=log_file_path, # 指定日志文件路径
    filemode='a' # 'a' 表示追加模式，'w' 表示覆盖模式
)
# 如果希望同时在控制台输出日志，可以取消下面两行的注释
console_handler = logging.StreamHandler()
logging.getLogger().addHandler(console_handler)


MODEL_ID = "/home/hanwen/model/qwen2.5-7B-Instruct"

# System prompt that guides the LLM's behavior and capabilities
# This helps the model understand its role and available tools
SYSTEM_PROMPT = """You are a helpful assistant capable of accessing external functions and engaging in casual chat. Use the responses from these function calls to provide accurate and informative answers. The answers should be natural and hide the fact that you are using tools to access real-time information. Guide the user about available tools and their capabilities. Always utilize tools to access real-time information when required. Engage in a friendly manner to enhance the chat experience.

# Tools

{tools}

# Notes 

- Ensure responses are based on the latest information available from function calls.
- Maintain an engaging, supportive, and friendly tone throughout the dialogue.
- Always highlight the potential of available tools to assist users comprehensively."""


# Initialize OpenAI client with HuggingFace inference API
# This allows us to use Llama models through HuggingFace's API
client = AsyncOpenAI(
    base_url="http://127.0.0.1:8001/v1",
    api_key="no-key-required"
)


async def agent_loop(query: str, tools: dict, messages: List[dict] = None):
    """
    Main interaction loop that processes user queries using the LLM and available tools.

    This function:
    1. Sends the user query to the LLM with context about available tools
    2. Processes the LLM's response, including any tool calls
    3. Returns the final response to the user

    Args:
        query: User's input question or command
        tools: Dictionary of available database tools and their schemas
        messages: List of messages to pass to the LLM, defaults to None
    """
    messages = (
        [
            {
                "role": "system",
                "content": SYSTEM_PROMPT.format(
                    tools="\n- ".join(
                        [
                            f"{t['name']}: {t['schema']['function']['description']}"
                            for t in tools.values()
                        ]
                    )
                ),  # Creates System prompt based on available MCP server tools
            },
        ]
        if messages is None
        else messages  # reuse existing messages if provided
    )
    logging.info(f"Messages before adding user query: {messages}") # 修改：使用 logging 记录
    # add user query to the messages list
    messages.append({"role": "user", "content": query})
    logging.info(f"Messages after adding user query: {messages}") # 修改：使用 logging 记录
    # Query LLM with the system prompt, user query, and available tools
    first_response = await client.chat.completions.create(
        model=MODEL_ID,
        messages=messages,
        tools=([t["schema"] for t in tools.values()] if len(tools) > 0 else None),
        max_tokens=4096,
        temperature=0,
    )
    logging.info(f"Model first_response: {first_response}") # 修改：使用 logging 记录
    # detect how the LLM call was completed:
    # tool_calls: if the LLM used a tool
    # stop: If the LLM generated a general response, e.g. "Hello, how can I help you today?"
    stop_reason = (
        "tool_calls"
        if first_response.choices[0].message.tool_calls is not None
        else first_response.choices[0].finish_reason
    )
    logging.info(f"Model stop reason: {stop_reason}") # 修改：使用 logging 记录
    if stop_reason == "tool_calls":
        # Extract tool use details from response
        tool_calls_data = [] # 新增：用于收集工具调用信息
        for tool_call in first_response.choices[0].message.tool_calls:
            arguments = (
                json.loads(tool_call.function.arguments)
                if isinstance(tool_call.function.arguments, str)
                else tool_call.function.arguments
            )
            logging.info(f"Tool call arguments: {arguments}") # 修改：使用 logging 记录
            # Call the tool with the arguments using our callable initialized in the tools dict
            tool_result = await tools[tool_call.function.name]["callable"](**arguments)
            logging.info(f"Tool call result: {tool_result}") # 修改：使用 logging 记录
            # Prepare tool message data
            tool_message = {
                "role": "tool",
                "tool_call_id": tool_call.id,
                "name": tool_call.function.name,
                "content": json.dumps(tool_result),
            }
            messages.append(tool_message)
            tool_calls_data.append(tool_message) # 新增：收集工具调用信息

        logging.info(f"Added tool messages: {tool_calls_data}") # 修改：记录所有工具调用信息

        # Query LLM with the user query and the tool results
        new_response = await client.chat.completions.create(
            model=MODEL_ID,
            messages=messages,
        )
        logging.info(f"Response after tool calls: {new_response}") # 修改：使用 logging 记录

    elif stop_reason == "stop":
        # If the LLM stopped on its own, use the first response
        new_response = first_response
        logging.info("Stop reason was 'stop', using first response.") # 新增：记录 stop 情况

    else:
        logging.error(f"Unknown stop reason: {stop_reason}") # 修改：使用 logging 记录错误
        raise ValueError(f"Unknown stop reason: {stop_reason}")

    # Add the LLM response to the messages list
    assistant_message = {"role": "assistant", "content": new_response.choices[0].message.content}
    messages.append(assistant_message)
    logging.info(f"Final assistant message added: {assistant_message}") # 新增：记录最终助手消息

    # Return the LLM response and messages
    return new_response.choices[0].message.content, messages


async def main():
    """
    Main function that sets up the MCP server, initializes tools, and runs the interactive loop.
    The server is run in a Docker container to ensure isolation and consistency.
    """
    # 创建本地数据库目录（如果不存在）
    import os # 确保 os 已导入
    import sys

    # logging 配置已移到文件顶部

    db_dir = os.path.expanduser("./mcp-test")
    os.makedirs(db_dir, exist_ok=True)
    db_path = os.path.join(db_dir, "test.db")
    logging.info(f"Database path found: {db_path}") # 修改：使用 logging 记录
    # 使用 Python 解释器运行 MCP SQLite 模块
    server_params = StdioServerParameters(
        command="mcp-server-sqlite",  #  Python 解释器
        args=[  # 作为模块运行
            "--db-path", db_path,  # 指定数据库文件路径
        ],
        env=None,
    )
    logging.info(f"MCP server started with params: {server_params}") # 修改：使用 logging 记录
    # Start MCP client and create interactive session
    async with MCPClient(server_params) as mcp_client:
        # Get available database tools and prepare them for the LLM
        mcp_tools = await mcp_client.get_available_tools()
        logging.info(f"Available MCP tools retrieved: {mcp_tools}") # 修改：使用 logging 记录
        # Convert MCP tools into a format the LLM can understand and use
        tools = {
            tool.name: {
                "name": tool.name,
                "callable": mcp_client.call_tool(
                    tool.name
                ),  # returns a callable function for the rpc call
                "schema": {
                    "type": "function",
                    "function": {
                        "name": tool.name,
                        "description": tool.description,
                        "parameters": tool.inputSchema,
                    },
                },
            }
            for tool in mcp_tools
            if tool.name
            != "list_tables"  # Excludes list_tables tool as it has an incorrect schema
        }
        logging.info(f"Formatted tools for LLM: {tools}") # 修改：使用 logging 记录
        # Start interactive prompt loop for user queries
        messages = None
        while True:
            try:
                # Get user input and check for exit commands
                user_input = input("\nEnter your prompt (or 'quit' to exit): ")
                if user_input.lower() in ["quit", "exit", "q"]:
                    logging.info("User requested exit.") # 新增：记录用户退出
                    break

                # Process the prompt and run agent loop
                response, messages = await agent_loop(user_input, tools, messages)
                print("\nResponse:", response) # 保留这个 print，用于向用户显示最终结果
                # logging.debug(f"Current messages state: {messages}") # 可以取消注释以记录完整的消息历史
            except KeyboardInterrupt:
                logging.info("Keyboard interrupt received. Exiting...") # 修改：使用 logging 记录
                print("\nExiting...") # 保留这个 print，告知用户
                break
            except Exception as e:
                logging.exception("An error occurred during the agent loop.") # 修改：使用 logging 记录异常信息
                print(f"\nError occurred: {e}") # 保留这个 print，告知用户发生了错误


if __name__ == "__main__":
    asyncio.run(main())