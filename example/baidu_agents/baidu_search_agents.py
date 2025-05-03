import json
import urllib.parse
import asyncio
import requests
from typing import Dict, List, Any, Optional
from mcp.server.fastmcp import FastMCP

# Initialize FastMCP
BOCHA_API_KEY = "sk-fe8c495b31d643dfb361a0f5eb0d9406" 
mcp = FastMCP("BochaSearchServer") 

async def local_baidu_search(query: str, result_count: int = 10) -> List[Dict[str, str]] | str:
    """
    执行博查搜索查询并返回结果列表或错误字符串 (使用 Bocha API v1/web-search)

    Args:
        query: 搜索查询字符串
        result_count: 返回结果数量

    Returns:
        List[Dict[str, str]] | str: 成功时返回结果列表，失败时返回错误信息字符串
    """
    print("--- Entering local_baidu_search (Bocha API v1/web-search) ---")
    print(f"Query: {query}, Count: {result_count}")
    # 使用 curl 示例中提供的正确端点
    bocha_api_url = "https://api.bochaai.com/v1/web-search"
    headers = {
        # 使用 Bearer token 认证
        "Authorization": f"Bearer {BOCHA_API_KEY}",
        "Content-Type": "application/json"
    }
    # 构建符合 curl 示例的 JSON payload
    payload = {
        "query": query,
        "count": result_count
        # 可以根据需要添加 "freshness": "oneYear", "summary": True 等参数
        # "freshness": "oneYear",
        # "summary": True
    }
    timeout = 20 # 稍微增加超时时间

    try:
        print(f"Requesting Bocha API URL: {bocha_api_url} with payload: {json.dumps(payload)}")
        # 使用 POST 方法发送请求
        response = requests.post(bocha_api_url, headers=headers, json=payload, timeout=timeout)

        print(f"Response Status Code: {response.status_code}")

        if response.status_code == 200:
            try:
                data = response.json()

                # --- 修改开始：直接定位到 data['webPages']['value'] ---
                results_list = None
                error_msg = None

                if isinstance(data, dict) and 'data' in data and isinstance(data['data'], dict) and \
                   'webPages' in data['data'] and isinstance(data['data']['webPages'], dict) and \
                   'value' in data['data']['webPages'] and isinstance(data['data']['webPages']['value'], list):
                    
                    results_list = data['data']['webPages']['value']
                    print("Successfully located results list at data['webPages']['value']")
                
                else:
                    # 如果结构不完全匹配，尝试提供更具体的错误信息
                    if not isinstance(data, dict):
                        error_msg = "博查 API 响应不是一个有效的 JSON 对象"
                    elif 'data' not in data or not isinstance(data.get('data'), dict):
                        error_msg = f"博查 API 响应中缺少 'data' 字典或类型错误 (keys: {list(data.keys())})"
                    elif 'webPages' not in data['data'] or not isinstance(data['data'].get('webPages'), dict):
                        error_msg = f"博查 API 响应的 'data' 字典中缺少 'webPages' 字典或类型错误 (keys: {list(data['data'].keys())})"
                    elif 'value' not in data['data']['webPages'] or not isinstance(data['data']['webPages'].get('value'), list):
                        error_msg = f"博查 API 响应的 'data.webPages' 字典中缺少 'value' 列表或类型错误 (keys: {list(data['data']['webPages'].keys())})"
                    else:
                        error_msg = "解析博查 API 响应时遇到未知结构问题" # 备用错误

                    print(f"Error: {error_msg}")
                    # 打印调试信息
                    print("--- Debugging Bocha API Response Structure ---")
                    print(f"Top-level keys: {list(data.keys())}")
                    if 'data' in data and isinstance(data.get('data'), dict):
                         print(f"Keys under 'data': {list(data['data'].keys())}")
                         if 'webPages' in data['data'] and isinstance(data['data'].get('webPages'), dict):
                              print(f"Keys under 'data.webPages': {list(data['data']['webPages'].keys())}")
                    print(f"Raw response snippet: {response.text[:500]}...")
                    print("--- End Debugging ---")
                    return error_msg

                # --- 修改结束 ---

                # --- 使用找到的 results_list 继续处理 ---
                search_results = []
                if results_list: # 确保 results_list 不是 None 或空
                    for item in results_list:
                        # --- 修改开始：使用 'name', 'url', 'snippet' ---
                        title = item.get('name', '无标题')
                        link = item.get('url', '')
                        # 清理 URL 中的反引号（如果存在）
                        if isinstance(link, str):
                            link = link.strip().strip('`').strip()
                        content = item.get('snippet', '无描述')
                        # --- 修改结束 ---

                        search_results.append({
                            'title': title,
                            'link': link,
                            'content': content
                        })
                        # 确保不超过请求的数量
                        if len(search_results) >= result_count:
                            break
                else:
                     print("Warning: Located results list (data['webPages']['value']) but it is empty.")


                # if not search_results: # 允许返回空列表
                #     print("Warning: Bocha API returned successfully but with no results extracted.")
                    # return "博查 API 未返回有效搜索结果列表" # 改为返回空列表

                print(f"--- Exiting local_baidu_search (Success) --- Found {len(search_results)} results.")
                return search_results # 返回列表，即使是空列表

            except json.JSONDecodeError:
                print(f"Error: Failed to decode JSON response from Bocha API. Response text: {response.text[:500]}")
                return f"无法解析博查 API 的响应 (非 JSON 格式): {response.text[:100]}"
            except Exception as e:
                print(f"Error processing Bocha API response: {str(e)}")
                import traceback
                traceback.print_exc()
                return f"处理博查 API 响应时出错: {str(e)}"

        else:
            error_message = f"博查 API 请求失败，状态码: {response.status_code}"
            try:
                error_details = response.json()
                error_message += f", 详情: {json.dumps(error_details, ensure_ascii=False)}"
            except json.JSONDecodeError:
                error_message += f", 响应内容: {response.text[:200]}"
            print(error_message)
            return error_message

    except requests.exceptions.Timeout:
        print("博查 API 请求超时")
        return "博查 API 请求超时"
    except requests.exceptions.RequestException as e:
        print(f"博查 API 网络请求错误: {str(e)}")
        return f"博查 API 网络请求错误: {str(e)}"
    except Exception as e:
        print(f"调用博查 API 时发生未知错误: {str(e)}")
        import traceback
        traceback.print_exc()
        return f"调用博查 API 时发生未知错误: {str(e)}"

async def process_website_content(url: str, query: str) -> Dict[str, Any]:
    """
    处理网站内容，提取与查询相关的信息
    
    Args:
        url: 网站URL
        query: 搜索查询
        
    Returns:
        Dict[str, Any]: 包含URL和相关内容的字典
    """
    try:
        # 设置请求超时
        timeout = 15
        
        # 发送请求获取网页内容
        response = requests.get(
            url,
            timeout=timeout,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/96.0.4664.110 Safari/537.36"}
        )
        
        if response.status_code == 200:
            # 简单提取网页内容，实际应用中可能需要更复杂的HTML解析
            content = response.text
            
            # 截取部分内容，避免返回过大的数据
            max_content_length = 10000
            if len(content) > max_content_length:
                content = content[:max_content_length] + "..."
            
            return {
                "url": url,
                "content": content
            }
        else:
            return {
                "url": url,
                "content": f"无法获取网页内容，状态码: {response.status_code}"
            }
            
    except Exception as e:
        return {
            "url": url,
            "content": f"处理网站内容时出错: {str(e)}"
        }

def get_website_from_query(query: str) -> Dict[str, Any]:
    """
    从查询中提取网站URL
    
    Args:
        query: 搜索查询
        
    Returns:
        Dict[str, Any]: 包含查询和URL信息的字典
    """
    # 使用正则表达式匹配URL
    url_regex = r'https?://[^\s]+'
    import re
    
    # 查找所有URL
    urls = re.findall(url_regex, query)
    
    if not urls:
        return {
            "queryWithoutUrls": query,
            "url": "",
            "hasUrl": False
        }
    
    # 获取第一个URL
    url = urls[0]
    
    # 从查询中移除URL
    query_without_urls = query.replace(url, "").strip()
    
    return {
        "queryWithoutUrls": query_without_urls,
        "url": url,
        "hasUrl": True
    }

def format_search_results(data: Dict[str, Any], pretty_format: bool = False) -> str:
    """
    格式化搜索结果，可选择JSON或人类可读格式
    
    Args:
        data: 要格式化的搜索数据 (应包含 "results" 或 "error" 键)
        pretty_format: 是否使用人类可读格式，默认为False（使用JSON格式）
    
    Returns:
        str: 格式化后的字符串
    """
    if "error" in data:
        error_msg = data["error"]
        return f"搜索错误: {error_msg}" if pretty_format else json.dumps(data, ensure_ascii=False, indent=2)

    results = data.get("results", [])
    if not results:
        no_result_msg = "没有找到相关结果。"
        return no_result_msg if pretty_format else json.dumps({"results": []})

    if pretty_format:
        output_lines = ["搜索结果:"]
        for i, result in enumerate(results, 1):
            title = result.get('title', 'N/A')
            link = result.get('link', 'N/A')
            content = result.get('content', 'N/A')
            # 限制摘要长度
            if len(content) > 200:
                content = content[:200] + "..."
            output_lines.append(f"\n{i}. {title}")
            output_lines.append(f"   链接: {link}")
            output_lines.append(f"   摘要: {content}")
        return "\n".join(output_lines)
    else:
        # 返回 JSON 字符串
        return json.dumps(data, ensure_ascii=False, indent=2)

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
    search_results = await local_baidu_search(query, result_count)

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

@mcp.tool()
async def get_webpage_content(url: str, pretty_print: bool = True) -> str:
    """
    获取指定网页的内容
    
    Args:
        url: 网页URL
        pretty_print: 是否使用友好格式打印结果（默认为True，使用人类可读格式）
        
    Returns:
        str: 网页内容
    """
    print(f"--- Entering get_webpage_content ---")
    print(f"URL: {url}, Pretty Print: {pretty_print}")
    try:
        # 获取网页内容
        result = await process_website_content(url, "")
        print(f"Raw webpage content result: {str(result)[:200]}...")
        
        # 构建结果数据
        result_data = {
            "url": url,
            "content": result["content"][:5000]  # 限制内容长度
        }
        
        # 如果需要友好打印
        if pretty_print:
            formatted_result = f"网页: {url}\n\n内容摘要:\n{result_data['content'][:1000]}...\n"
            print(f"--- Exiting get_webpage_content (pretty) --- Result: {formatted_result[:200]}...")
            return formatted_result
        else:
            # 返回JSON格式
            formatted_result = json.dumps(result_data, ensure_ascii=False, indent=2)
            print(f"--- Exiting get_webpage_content (JSON) --- Result: {formatted_result[:200]}...")
            return formatted_result
        
    except Exception as e:
        print(f"Error during get_webpage_content: {e}")
        result_data = {
            "url": url,
            "error": f"获取网页内容时出错: {str(e)}"
        }
        
        if pretty_print:
            formatted_result = f"获取网页内容时出错: {str(e)}"
            print(f"--- Exiting get_webpage_content (error, pretty) --- Result: {formatted_result[:200]}...")
            return formatted_result
        else:
            formatted_result = json.dumps(result_data, ensure_ascii=False, indent=2)
            print(f"--- Exiting get_webpage_content (error, JSON) --- Result: {formatted_result[:200]}...")
            return formatted_result

async def print_search_results(json_data: str) -> str:
    """
    格式化并打印搜索结果，将JSON数据转换为可读性更好的格式
    
    Args:
        json_data: JSON格式的搜索结果数据
        
    Returns:
        str: 格式化后的可读性结果
    """
    print(f"--- Entering print_search_results ---")
    print(f"Input JSON data: {json_data[:200]}...")
    try:
        # 将JSON字符串解析为Python对象
        data = json.loads(json_data)
        
        # 使用格式化函数处理数据
        formatted_result = format_search_results(data, True)
        print(f"--- Exiting print_search_results --- Result: {formatted_result[:200]}...")
        return formatted_result
        
    except json.JSONDecodeError as e:
        print(f"Error during print_search_results (JSONDecodeError): {e}")
        error_result = f"错误: 无法解析JSON数据: {json_data[:100]}..."
        print(f"--- Exiting print_search_results (JSONDecodeError) --- Result: {error_result[:200]}...")
        return error_result
    except Exception as e:
        print(f"Error during print_search_results: {e}")
        error_result = f"格式化搜索结果时出错: {str(e)}"
        print(f"--- Exiting print_search_results (error) --- Result: {error_result[:200]}...")
        return error_result

if __name__ == "__main__":
    # 确保使用 stdio transport
    mcp.run(transport='stdio')