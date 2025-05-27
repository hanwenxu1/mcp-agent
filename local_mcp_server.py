import asyncio
import json
from typing import Dict, Any, Literal # 使用 typing 来定义类型提示
from mcp.server.fastmcp import FastMCP
from tools.bocha_search_tools import local_bocha_search, format_search_results

mcp = FastMCP("MyLocalToolsServer")

@mcp.tool()
async def web_search(query: str, result_count: int = 5, pretty_format: bool = False) -> str:
    """
    执行网页搜索并返回格式化的结果。

    Args:
        query: 搜索查询字符串。
        result_count: 需要返回的结果数量，默认为 5。
        pretty_format: 是否以易于阅读的格式返回结果，默认为 False (返回 JSON 字符串)。

    Returns:
        str: JSON 字符串或格式化后的文本结果。
    """
    print(f"--- Received web_search request --- Query: '{query}', Count: {result_count}, Pretty: {pretty_format}")
    # 调用修改后的 local_baidu_search (现在使用 Bocha API)
    search_results = await local_bocha_search(query, result_count)

    if isinstance(search_results, str):
        # 如果 local_baidu_search 返回错误字符串
        print(f"Search failed: {search_results}")
        # 返回错误信息给 LLM
        # 确保返回的是 JSON 字符串
        return json.dumps({"error": search_results}, ensure_ascii=False)

    # 格式化结果
    # 确保传递给 format_search_results 的是包含 "results" 键的字典
    result_data = {"results": search_results}
    formatted_output = format_search_results(result_data, pretty_format)
    print(f"--- Formatted search results (Pretty={pretty_format}) ---")
    # print(formatted_output) # 避免打印过多内容到日志

    return formatted_output


if __name__ == "__main__":
    print("[Tool Server] Starting local MCP server via stdio...")
    # 使用 stdio transport 运行服务器，这样客户端可以通过标准输入/输出与之通信
    mcp.run(transport='stdio')
    print("[Tool Server] MCP server stopped.")
