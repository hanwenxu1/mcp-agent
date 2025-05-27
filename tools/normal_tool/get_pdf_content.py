import os
import sys
import json
from typing import Dict, Any, Optional

try:
    import PyPDF2
except ImportError:
    print("PyPDF2库未安装，正在尝试安装...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "PyPDF2"])
    import PyPDF2

def extract_pdf_content(pdf_path: str) -> Dict[str, Any]:
    """
    提取PDF文件的内容，包括文本和元数据
    
    Args:
        pdf_path: PDF文件的路径
        
    Returns:
        包含PDF内容和元数据的字典
    """
    if not os.path.exists(pdf_path):
        return {"error": f"文件不存在: {pdf_path}"}
    
    try:
        result = {}
        with open(pdf_path, 'rb') as file:
            # 创建PDF阅读器对象
            pdf_reader = PyPDF2.PdfReader(file)
            
            # 提取元数据
            metadata = pdf_reader.metadata
            if metadata:
                result["metadata"] = {
                    "title": metadata.get("/Title", ""),
                    "author": metadata.get("/Author", ""),
                    "creator": metadata.get("/Creator", ""),
                    "producer": metadata.get("/Producer", ""),
                    "subject": metadata.get("/Subject", ""),
                }
            
            # 提取页数
            num_pages = len(pdf_reader.pages)
            result["num_pages"] = num_pages
            
            # 提取文本内容
            full_text = ""
            for page_num in range(num_pages):
                page = pdf_reader.pages[page_num]
                full_text += page.extract_text() + "\n\n"
            
            result["content"] = full_text
            
            return result
    except Exception as e:
        return {"error": f"提取PDF内容时出错: {str(e)}"}

def get_pdf_content(pdf_path: Optional[str] = None) -> str:
    """
    获取指定PDF文件的内容，如果未指定路径则使用默认路径
    
    Args:
        pdf_path: PDF文件的路径，如果为None则使用默认路径
        
    Returns:
        包含PDF内容的JSON字符串
    """
    # 如果未指定路径，使用默认路径
    if pdf_path is None:
        pdf_path = "/home/hanwen/mcp-agent/data/pdf/T1.pdf"
    
    # 提取PDF内容
    result = extract_pdf_content(pdf_path)
    
    # 返回JSON格式的结果
    return json.dumps(result, ensure_ascii=False, indent=2)

# 如果直接运行此脚本，则提取默认PDF文件的内容
if __name__ == "__main__":
    # 可以接受命令行参数作为PDF路径
    if len(sys.argv) > 1:
        pdf_path = sys.argv[1]
    else:
        pdf_path = "/home/hanwen/mcp-agent/data/pdf/T1.pdf"
    
    # 获取并打印PDF内容
    content = get_pdf_content(pdf_path)
    print(content)