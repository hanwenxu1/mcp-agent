import logging
import json
import asyncio
from socket import timeout
from typing import Dict, Any # 引入类型提示
from mcp import ClientSession # 假设 ClientSession 在 mcp 包中
from openai import AsyncOpenAI # 假设 AsyncOpenAI 在 openai 包中

# --- 常量 (如果 LOCAL_MODEL_NAME 在 aci_client.py 中定义，需要想办法传递或在这里重新定义/导入) ---
# 假设 LOCAL_MODEL_NAME 可以从环境变量或其他配置中获取
import os
LOCAL_MODEL_NAME = os.getenv("LOCAL_MODEL_NAME", "/home/hanwen/model/qwen2.5-7B-Instruct")
# ---

async def execute_hn_arxiv_workflow(
    session: ClientSession,
    local_llm_client: AsyncOpenAI,
    tool_args: Dict[str, Any] # 从 LLM 获取的参数，包含 user_query
) -> dict:
    """
    处理查找 Hacker News 中第一个 arXiv 相关条目并搜索总结的特定流程。
    1. 获取 Top Stories IDs.
    2. 遍历 IDs 获取 Item 详情.
    3. 查找第一个包含 'arxiv.org' 的 Item.
    4. 如果找到，使用 ARXIV__SEARCH_PAPERS 搜索并总结.
    5. 返回最终结果或未找到的消息。

    Args:
        session: MCP ClientSession 对象用于调用工具。
        local_llm_client: AsyncOpenAI 客户端用于调用本地 LLM 进行总结。
        tool_args: 从主 LLM 工具调用中获取的参数字典，应包含 'user_query'。

    Returns:
        包含工作流执行结果的字典，用作工具调用的返回内容。
    """
    logging.info("--- Starting Hacker News + arXiv Search Workflow ---")
    # 从 tool_args 获取用户查询 (如果需要的话，虽然当前逻辑似乎没直接用它)
    user_query = tool_args.get("user_query", "No query provided")
    logging.info(f"[Workflow] Received user query (via tool args): {user_query}")

    MAX_STORIES_TO_CHECK = 30
    hn_tool_name_top = "HACKERNEWS__TOP_STORIES_GET"
    hn_tool_name_item = "HACKERNEWS__ITEM_GET"
    arxiv_tool_name = "ARXIV__SEARCH_PAPERS"

    story_ids = []
    found_arxiv_item_data = None
    arxiv_url_in_item = None

    # --- 步骤 1: 获取 Top Stories IDs ---
    try:
        logging.info(f"[Workflow] Calling {hn_tool_name_top}")
        top_stories_args = {}
        result = await session.call_tool(hn_tool_name_top, top_stories_args) # 使用传入的 session

        # ... (这里是原来 _handle_hn_arxiv_search 中获取和解析 story_ids 的代码) ...
        # ... (确保所有对 self.session 的调用都改为 session) ...
        # --- 修改：正确提取 JSON 字符串 ---
        content_str = None
        if hasattr(result, 'content'):
            logging.debug(f"[Workflow] Raw result.content from {hn_tool_name_top}: {result.content}")
            if isinstance(result.content, list) and len(result.content) > 0:
                first_content_item = result.content[0]
                if hasattr(first_content_item, 'text'):
                    content_str = first_content_item.text
                else: logging.warning(f"[Workflow] First content item from {hn_tool_name_top} has no 'text'.")
            elif hasattr(result.content, 'text'):
                 content_str = result.content.text
            else: logging.warning(f"[Workflow] Result.content from {hn_tool_name_top} is not list or has no 'text'.")
        else:
            logging.error(f"[Workflow] {hn_tool_name_top} result has no 'content' attribute.")
            return {"role": "tool", "content": f"调用 {hn_tool_name_top} 工具后返回结果格式错误（缺少 content）。"} # 返回工具结果格式

        if content_str is None:
            logging.error(f"[Workflow] Could not extract text content from {hn_tool_name_top}. Content: {result.content}")
            return {"role": "tool", "content": f"调用 {hn_tool_name_top} 工具后无法提取有效的文本内容。"}

        content_str = content_str.strip()
        if not content_str:
            logging.error(f"[Workflow] {hn_tool_name_top} returned empty content after extraction.")
            return {"role": "tool", "content": f"调用 {hn_tool_name_top} 工具后提取的内容为空。"}

        data = None
        try:
            if content_str.startswith('"') and content_str.endswith('"'):
                 try:
                     intermediate_str = json.loads(content_str)
                     if isinstance(intermediate_str, str): data = json.loads(intermediate_str)
                     else: data = intermediate_str
                 except json.JSONDecodeError: pass # 继续尝试直接解码
            if data is None: data = json.loads(content_str)
        except json.JSONDecodeError as e:
            logging.error(f"[Workflow] JSONDecodeError for {hn_tool_name_top}: {e}. Content: {repr(content_str)}")
            return {"role": "tool", "content": f"调用 {hn_tool_name_top} 工具后返回的内容无法解析为 JSON 格式: {repr(content_str)}"}

        if isinstance(data, dict) and data.get("success") and isinstance(data.get("data"), list):
            story_ids = data["data"][:MAX_STORIES_TO_CHECK]
            logging.info(f"[Workflow] Got {len(story_ids)} story IDs.")
        else:
            logging.error(f"[Workflow] Failed to get valid story IDs from {hn_tool_name_top}. Response: {data}")
            return {"role": "tool", "content": f"从 Hacker News 获取报道列表失败或格式不正确。"}

    except Exception as e:
        logging.error(f"[Workflow] Error during {hn_tool_name_top} processing: {e}", exc_info=True)
        return {"role": "tool", "content": f"处理 Hacker News Top Stories 请求时出错: {e}"}

    if not story_ids:
         return {"role": "tool", "content": "未能从 Hacker News 获取到任何报道 ID。"}


    # --- 步骤 2 & 3: 遍历 IDs 获取 Item 详情并查找 arXiv 链接 ---
    for item_id in story_ids:
        try:
            logging.info(f"[Workflow] Calling {hn_tool_name_item} for ID: {item_id}")
            item_args = {"path": {"id": str(item_id)}}
            result = await session.call_tool(hn_tool_name_item, item_args) # 使用传入的 session

            # ... (这里是原来 _handle_hn_arxiv_search 中获取和解析 item_data 的代码) ...
            # ... (确保所有对 self.session 的调用都改为 session) ...
            content_str = None
            if hasattr(result, 'content'):
                if isinstance(result.content, list) and len(result.content) > 0:
                    first_content_item = result.content[0]
                    if hasattr(first_content_item, 'text'): content_str = first_content_item.text
                elif hasattr(result.content, 'text'): content_str = result.content.text
            if content_str is None:
                logging.error(f"[Workflow] Could not extract text content for ID {item_id}. Content: {result.content if hasattr(result, 'content') else 'No content'}")
                continue

            content_str = content_str.strip()
            if not content_str: continue

            item_data = None
            try:
                if content_str.startswith('"') and content_str.endswith('"'):
                     try:
                         intermediate_str = json.loads(content_str)
                         if isinstance(intermediate_str, str): item_data = json.loads(intermediate_str)
                         else: item_data = intermediate_str
                     except json.JSONDecodeError: pass
                if item_data is None: item_data = json.loads(content_str)
            except json.JSONDecodeError as e:
                logging.error(f"[Workflow] JSONDecodeError for ID {item_id}: {e}. Content: {repr(content_str)}")
                continue

            if isinstance(item_data, dict) and item_data.get("success"):
                item_details = item_data.get("data", {})
                if isinstance(item_details, dict):
                    item_url = item_details.get("url", "")
                    item_text = item_details.get("text", "")
                    if "arxiv.org" in (item_url or ""):
                        logging.info(f"[Workflow] Found arXiv URL in item {item_id}: {item_url}")
                        found_arxiv_item_data = item_details
                        arxiv_url_in_item = item_url
                        break
                    elif "arxiv.org" in (item_text or ""):
                         logging.info(f"[Workflow] Found 'arxiv.org' mention in text of item {item_id}.")
                         found_arxiv_item_data = item_details
                         arxiv_url_in_item = None
                         break
            else:
                 logging.warning(f"[Workflow] Failed to get details for item {item_id} or success=false. Response: {item_data}")

        except Exception as e:
            logging.error(f"[Workflow] Error processing item ID {item_id}: {e}", exc_info=True)


    # --- 步骤 4: 如果找到 arXiv 相关条目，则搜索 arXiv ---
    if found_arxiv_item_data:
        hn_title = found_arxiv_item_data.get("title", "Unknown Title")
        hn_item_url = f"https://news.ycombinator.com/item?id={found_arxiv_item_data.get('id')}"

        search_query = ""
        if arxiv_url_in_item and "arxiv.org/abs/" in arxiv_url_in_item:
            try:
                arxiv_id = arxiv_url_in_item.split('/abs/')[-1].split('v')[0] # 提取 ID，移除版本号
                search_query = f"id:{arxiv_id}"
                logging.info(f"[Workflow] Extracted arXiv ID: {arxiv_id}")
            except Exception as e:
                logging.warning(f"[Workflow] Failed to extract arXiv ID from URL {arxiv_url_in_item}: {e}. Falling back to title search.")
                search_query = f'ti:"{hn_title}"' # 使用标题作为备选
        else:
            # 如果没有 URL 或 URL 格式不对，或者是在文本中找到的，使用标题搜索
            search_query = f'ti:"{hn_title}"'
            logging.info(f"[Workflow] Using title for arXiv search: {search_query}")

        if not search_query:
             logging.error("[Workflow] Could not determine a valid search query for arXiv.")
             return {"role": "tool", "content": "HN_ARXIV_WORKFLOW Error: Could not determine a search query for arXiv."}

        try:
            logging.info(f"[Workflow] Calling {arxiv_tool_name} with query: {search_query}")
            arxiv_args = {"query": {"search_query": search_query}} # 使用正确的嵌套结构
            result = await session.call_tool(arxiv_tool_name, arxiv_args) # 使用传入的 session

            # ... (这里是原来 _handle_hn_arxiv_search 中解析 arxiv_data 的代码) ...
            # ... (确保所有对 self.session 的调用都改为 session) ...
            arxiv_data = {"success": False, "data": None, "error": "Unknown error"} # Default
            content_str = None
            if hasattr(result, 'content'):
                if isinstance(result.content, list) and len(result.content) > 0:
                    first_content_item = result.content[0]
                    if hasattr(first_content_item, 'text'): content_str = first_content_item.text
                elif hasattr(result.content, 'text'): content_str = result.content.text
            if content_str:
                content_str = content_str.strip()
                try:
                    if content_str.startswith('"') and content_str.endswith('"'):
                         try:
                             intermediate_str = json.loads(content_str)
                             if isinstance(intermediate_str, str): arxiv_data = json.loads(intermediate_str)
                             else: arxiv_data = intermediate_str
                         except json.JSONDecodeError: pass
                    if arxiv_data.get("success") is False: # Check default before direct parse
                         arxiv_data = json.loads(content_str)
                except json.JSONDecodeError as e:
                    logging.error(f"[Workflow] JSONDecodeError for {arxiv_tool_name}: {e}. Content: {repr(content_str)}")
                    arxiv_data["error"] = f"Failed to parse arXiv response: {e}"
            else:
                 logging.error(f"[Workflow] {arxiv_tool_name} result has no valid content. Result: {result}")
                 arxiv_data["error"] = "arXiv tool returned no valid content."


            # --- 步骤 5: 请求 LLM 总结 ---
            if isinstance(arxiv_data, dict) and arxiv_data.get("success") and arxiv_data.get("data"):
                arxiv_content_for_llm = json.dumps(arxiv_data.get("data", {}), indent=2, ensure_ascii=False)
                system_prompt = "你是一个 AI 助手，擅长阅读技术文档并生成详细的摘要。"
                user_prompt = (
                    f"请先详细说明你将如何根据以下信息总结 arXiv 论文，包括你会关注的关键点和总结的结构。\n"
                    f"然后，按照你的计划，生成一个不少于 500 字的详细总结。\n\n"
                    f"--- Hacker News 信息 ---\n"
                    f"标题: {hn_title}\n"
                    f"链接: {hn_item_url}\n\n"
                    f"--- arXiv 论文信息 ---\n"
                    f"{arxiv_content_for_llm}\n\n"
                    f"--- 要求 ---\n"
                    f"1. 首先输出你的思考过程/计划。\n"
                    f"2. 接着输出详细总结（不少于 500 字）。\n"
                    f"3. 总结内容需准确反映论文核心。\n"
                    f"4. 在总结末尾附上 Hacker News 链接和 arXiv 论文链接。\n"
                )
                logging.info("[Workflow] Sending request to local LLM for planning and summary.")
                try:
                    llm_response = await local_llm_client.chat.completions.create( # 使用传入的 client
                        model=LOCAL_MODEL_NAME,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt}
                        ],
                        max_tokens=1500,
                        temperature=0.5,
                        timeout = 120
                    )
                    summary_content = llm_response.choices[0].message.content
                    logging.info("[Workflow] LLM planning and summary generated for HN_ARXIV_WORKFLOW.")
                    # 返回包含总结的字典，作为工具结果
                    return {"role": "tool", "content": summary_content} # 返回工具结果格式

                except Exception as e:
                    logging.error(f"[Workflow] Error calling local LLM for summary: {e}", exc_info=True)
                    return {"role": "tool", "content": f"HN_ARXIV_WORKFLOW Error: Failed to generate summary - {e}"} # 返回工具结果格式
            else:
                error_msg = f"HN_ARXIV_WORKFLOW Error: Found HN item ({hn_item_url}) but failed to find/retrieve arXiv data. ArXiv response: {arxiv_data}"
                logging.warning(f"[Workflow] {error_msg}")
                return {"role": "tool", "content": error_msg} # 返回工具结果格式

        except Exception as e:
            logging.error(f"[Workflow] Error during {arxiv_tool_name} processing: {e}", exc_info=True)
            return {"role": "tool", "content": f"HN_ARXIV_WORKFLOW Error: Processing arXiv search failed - {e}"} # 返回工具结果格式

    else:
        # --- 未找到包含 arXiv 链接的 HN 条目 ---
        logging.info("[Workflow] No relevant arXiv item found in HN top stories.")
        return {"role": "tool", "content": "HN_ARXIV_WORKFLOW Info: No Hacker News top story found containing an arXiv link."} # 返回工具结果格式