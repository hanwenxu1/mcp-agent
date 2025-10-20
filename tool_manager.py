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