import os
import base64
from typing import Optional, Dict, Any
import requests
import json
from PIL import Image
import io
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("description_image")


def get_image_description(image_path: str, text_prompt: str, model_url: Optional[str] = None) -> Dict[str, Any]:
    """
    使用视觉语言模型(VLM)获取图像的文本描述。
    
    参数:
        image_path: 图像文件的路径
        text_prompt: 提供给VLM的文本描述或提示
        model_url: VLM API的URL，如果为None则使用默认URL
        
    返回:
        包含VLM生成的描述的字典
    """
    # 检查图像文件是否存在
    if not os.path.exists(image_path):
        return {"error": f"图像文件不存在: {image_path}"}
    
    try:
        # 读取图像并转换为base64编码
        with open(image_path, "rb") as image_file:
            image_data = image_file.read()
            base64_image = base64.b64encode(image_data).decode("utf-8")
        
        # 获取图像尺寸和格式信息
        image = Image.open(io.BytesIO(image_data))
        image_info = {
            "format": image.format,
            "width": image.width,
            "height": image.height,
            "mode": image.mode
        }
        
        # 如果未提供模型URL，使用默认URL
        if model_url is None:
            model_url = "http://localhost:8000/v1/chat/completions"  # 默认本地VLM服务
        
        # 准备请求数据
        payload = {
            "model": "vision-model",  # 可根据实际使用的模型调整
            "messages": [
                {
                    "role": "system",
                    "content": "你是一个具有视觉理解能力的助手，能够详细描述图像内容。"
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": text_prompt},
                        {
                            "type": "image_url",
                            "image_url": {
                                "url": f"data:image/{image_info['format'].lower()};base64,{base64_image}"
                            }
                        }
                    ]
                }
            ],
            "max_tokens": 1000
        }
        
        # 发送请求到VLM API
        headers = {"Content-Type": "application/json"}
        response = requests.post(model_url, headers=headers, data=json.dumps(payload))
        
        # 检查响应状态
        if response.status_code == 200:
            result = response.json()
            description = result.get("choices", [{}])[0].get("message", {}).get("content", "")
            return {
                "description": description,
                "image_info": image_info,
                "status": "success"
            }
        else:
            return {
                "error": f"API请求失败，状态码: {response.status_code}",
                "response": response.text,
                "status": "error"
            }
            
    except Exception as e:
        return {
            "error": f"处理图像时出错: {str(e)}",
            "status": "error"
        }

# 示例用法
if __name__ == "__main__":
    # 示例图像路径
    sample_image = "path/to/your/image.jpg"
    
    # 示例提示词
    sample_prompt = "请详细描述这张图片中的内容，包括可见的物体、人物、场景和任何值得注意的细节。"
    
    # 获取图像描述
    result = get_image_description(sample_image, sample_prompt)
    
    # 打印结果
    if result.get("status") == "success":
        print("图像描述:")
        print(result["description"])
        print("\n图像信息:")
        print(result["image_info"])
    else:
        print("错误:")
        print(result.get("error"))