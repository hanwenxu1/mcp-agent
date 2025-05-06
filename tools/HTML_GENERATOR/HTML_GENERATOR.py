import logging
import os
from typing import Dict, Any
import html # 用于转义特殊字符

# 确保日志配置在你的主程序或服务器启动时已设置好
# logging.basicConfig(level=logging.INFO)

def generate_html_page(tool_args: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generates an HTML file based on the provided summary and links.

    Args:
        tool_args: A dictionary containing 'summary_text', 'hn_link',
                   'arxiv_link', 'output_filename', and 'title'.
                   'output_filename' should be the full desired path.

    Returns:
        A dictionary indicating success or failure, including the output path.
    """
    try:
        summary = tool_args.get("summary_text", "No summary provided.")
        hn_link = tool_args.get("hn_link", "#")
        arxiv_link = tool_args.get("arxiv_link", "#")
        # output_filename 现在应该包含完整路径
        output_filepath = tool_args.get("output_filename", "output.html")
        page_title = tool_args.get("title", "Summary Page")

        # 基本的文件名验证
        if not output_filepath.endswith(".html"):
            # 如果用户只给了文件名，我们默认保存在当前目录
            if os.path.dirname(output_filepath) == "":
                 output_filepath = os.path.abspath(output_filepath + ".html")
            else:
                 # 如果给了路径但没给 .html 后缀，加上
                 output_filepath += ".html"
        else:
            # 如果用户给了完整路径，确保它是绝对路径
            output_filepath = os.path.abspath(output_filepath)


        # 确保目标目录存在
        output_dir = os.path.dirname(output_filepath)
        try:
            os.makedirs(output_dir, exist_ok=True) # exist_ok=True 避免目录已存在时报错
            logging.info(f"Ensured directory exists: {output_dir}")
        except OSError as e:
            logging.error(f"Failed to create directory {output_dir}: {e}", exc_info=True)
            return {
                "success": False,
                "message": f"Error creating directory: {e}"
            }


        logging.info(f"Generating HTML page '{page_title}' to file: {output_filepath}")

        # 对用户输入进行 HTML 转义，防止 XSS
        safe_title = html.escape(page_title)
        # 将换行符转换成 <br> 标签，并转义其他 HTML 特殊字符
        safe_summary = html.escape(summary).replace('\n', '<br>\n')
        safe_hn_link = html.escape(hn_link)
        safe_arxiv_link = html.escape(arxiv_link)

        # 构建 HTML 内容
        html_content = f"""<!DOCTYPE html>
<html lang="zh-CN"> 
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{safe_title}</title>
    <style>
        body {{ font-family: sans-serif; line-height: 1.6; padding: 20px; max-width: 800px; margin: auto; }}
        h1 {{ color: #333; }}
        h2 {{ color: #555; margin-top: 30px; }}
        p {{ color: #444; }}
        a {{ color: #007bff; text-decoration: none; }}
        a:hover {{ text-decoration: underline; }}
        .links {{ margin-top: 20px; }}
    </style>
</head>
<body>
    <h1>{safe_title}</h1>

    <h2>总结</h2> 
    <p>{safe_summary}</p>

    <div class="links">
        <h2>相关链接</h2> 
        <p><a href="{safe_hn_link}" target="_blank">Hacker News 讨论</a></p> 
        <p><a href="{safe_arxiv_link}" target="_blank">arXiv 论文</a></p> 
    </div>

</body>
</html>
"""

        # 写入文件
        try:
            # 使用修正后的 output_filepath 和 utf-8 编码
            with open(output_filepath, 'w', encoding='utf-8') as f:
                f.write(html_content)
            logging.info(f"Successfully wrote HTML to {output_filepath}")
            return {
                "success": True,
                "message": f"HTML file generated successfully at {output_filepath}",
                "output_path": output_filepath # 返回正确的路径
            }
        except IOError as e:
            logging.error(f"Failed to write HTML file to {output_filepath}: {e}", exc_info=True)
            return {
                "success": False,
                "message": f"Error writing file: {e}"
            }

    except Exception as e:
        logging.error(f"Error in generate_html_page: {e}", exc_info=True)
        return {
            "success": False,
            "message": f"An unexpected error occurred: {e}"
        }

# # Example usage (for testing)
# if __name__ == '__main__':
#     test_args = {
#         "summary_text": "这是论文的总结。\n它有多行。",
#         "hn_link": "https://news.ycombinator.com/item?id=12345",
#         "arxiv_link": "https://arxiv.org/abs/2401.0001",
#         "output_filename": "/home/hanwen/mcp-agent/html/test_summary.html", # <-- 使用完整路径测试
#         "title": "测试论文总结"
#     }
#     # 确保测试时 html 目录存在或代码能创建它
#     # os.makedirs(os.path.dirname(test_args["output_filename"]), exist_ok=True)
#     result = generate_html_page(test_args)
#     print(result)