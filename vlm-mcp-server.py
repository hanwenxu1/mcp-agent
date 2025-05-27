import asyncio
import json
from mcp.server.fastmcp import FastMCP
import shlex # 用于安全地转义参数
from transformers import AutoProcessor
from vllm import LLM, SamplingParams
from openai import AsyncOpenAI
from qwen_vl_utils import process_vision_info
import sys # 导入sys模块以使用sys.stderr
import base64
import mimetypes
import os
import sys
import json # for error handling
import traceback # for error handling

# Add new imports for video frame processing
import numpy as np
from PIL import Image, ImageDraw, ImageFont # Added ImageDraw, ImageFont
from io import BytesIO
import ast # Added ast

from openai import AsyncOpenAI
from mcp.server.fastmcp import FastMCP # Assuming this is defined in your project

mcp = FastMCP("VLMServer") 

@mcp.tool()
async def process_vision_with_vlm(llm_query: str, image_path: str, video_path: str, is_image: bool) -> str:
    print(f"[VLM Tool] analyze_llm_content_with_vlm function CALLED. Query: '{llm_query}', Image: '{image_path}', Video: '{video_path}', IsImage: {is_image}", file=sys.stderr) # 新增：函数被调用的打印
    """
    使用VLM分析LLM生成的内容，可以询问图片或者视频的内容。
    如果需要获取图片中的物体的位置，需要明确向vlm提问，要求输出物体的位置坐标以及对应的json格式
    它会尝试启动一个VLM实例（通过一个可配置的vllm命令）并传递内容进行分析。

    Args:
        llm_query (str): LLM生成的内容字符串。
        image_path (str): 图像文件的路径 (如果 is_image is True)。
        video_path (str): 视频文件的路径 (如果 is_image is False)。
        is_image (bool): True表示处理图像，False表示处理视频。

    Returns:
        str: VLM分析结果的JSON字符串，或错误信息的JSON字符串。
    """
    MODEL_PATH = "/home/hanwen/Qwen2.5-VL/Qwen2.5-VL-7B"
    local_vlm_client = AsyncOpenAI(
            base_url="http://127.0.0.1:8002/v1",
            api_key="no-key-required",
            timeout=120.0, # <-- 增加超时设置，例如 60 秒
        )
    try:
        print(f"[VLM Tool] TRY BLOCK ENTERED. Target Model (via client): {MODEL_PATH}", file=sys.stderr)

        # Prepare messages for the OpenAI client
        system_message = {"role": "system", "content": "You are a helpful assistant."}
        user_content_parts = []
        user_content_parts.append({"type": "text", "text": llm_query})

        media_path = image_path if is_image else video_path
        if not os.path.exists(media_path):
            print(f"[VLM Tool] Error: Media file not found at {media_path}", file=sys.stderr)
            return json.dumps({"error": f"Media file not found: {media_path}"})

        try:
            if is_image:
                with open(media_path, "rb") as media_file:
                    media_bytes = media_file.read()
                encoded_media = base64.b64encode(media_bytes).decode('utf-8')
                
                mime_type, _ = mimetypes.guess_type(media_path)
                if not mime_type:
                    # Fallback for unknown mime types
                    ext = os.path.splitext(media_path)[1].lower()
                    if ext == ".jpg" or ext == ".jpeg": mime_type = "image/jpeg"
                    elif ext == ".png": mime_type = "image/png"
                    elif ext == ".gif": mime_type = "image/gif"
                    elif ext == ".webp": mime_type = "image/webp"
                    else: mime_type = "application/octet-stream"
                    print(f"[VLM Tool] Warning: Could not guess mime type for {media_path} using mimetypes. Guessed as: {mime_type}", file=sys.stderr)
                
                data_url = f"data:{mime_type};base64,{encoded_media}"
                user_content_parts.append({
                    "type": "image_url",
                    "image_url": {"url": data_url}
                })
                print(f"[VLM Tool] Prepared image content. Mime type: {mime_type}", file=sys.stderr)
            else: # is_video - New logic for video processing
                print(f"[VLM Tool] Preparing video content using frame extraction for: {media_path}", file=sys.stderr)
                
                # Construct the message structure for process_vision_info
                # Using file path directly as qwen_vl_utils can handle local paths
                video_message_payload_for_frames = [
                    {"role": "user", "content": [
                        {
                            "type": "video",
                            "video": media_path, # Use the direct path to the video file
                            "total_pixels": 20480 * 28 * 28, # From your example
                            "min_pixels": 16 * 28 * 2      # From your example
                        }
                    ]}
                ]
                
                # Note: process_vision_info might not be async, ensure it's called appropriately
                # If it's CPU bound and long, consider running in a thread pool executor for async context
                # For now, assuming it's acceptable to call directly
                _, video_inputs, video_kwargs = process_vision_info(video_message_payload_for_frames, return_video_kwargs=True)
                
                if video_inputs is None:
                    print(f"[VLM Tool] Error: video_inputs is None after process_vision_info for {media_path}", file=sys.stderr)
                    return json.dumps({"error": f"Failed to process video frames for {media_path}"})

                # Assuming video_inputs is a tensor of frames. The example uses .pop() which suggests a list.
                # Let's adjust based on typical output of such functions (often a single tensor for all frames or list of tensors)
                # The example script does: video_input = (video_inputs.pop()).permute(0, 2, 3, 1).numpy().astype(np.uint8)
                # This implies video_inputs is a list containing one tensor.
                if not video_inputs: # Check if the list is empty
                    print(f"[VLM Tool] Error: video_inputs list is empty after process_vision_info for {media_path}", file=sys.stderr)
                    return json.dumps({"error": f"No video frames processed for {media_path}"})

                video_input_tensor = video_inputs.pop() # Get the tensor
                # Permute and convert: (Batch, Channels, Height, Width) -> (Batch, Height, Width, Channels) for PIL
                video_frames_np = video_input_tensor.permute(0, 2, 3, 1).cpu().numpy().astype(np.uint8)
                
                print(f"[VLM Tool] Video frames processed. Shape: {video_frames_np.shape}, video_kwargs: {video_kwargs}", file=sys.stderr)
                
                base64_frames = []
                for frame_np in video_frames_np:
                    img = Image.fromarray(frame_np)
                    output_buffer = BytesIO()
                    img.save(output_buffer, format="JPEG") # Ensure JPEG format
                    byte_data = output_buffer.getvalue()
                    base64_str = base64.b64encode(byte_data).decode("utf-8")
                    base64_frames.append(base64_str)
                
                if not base64_frames:
                    print(f"[VLM Tool] Error: No frames were encoded for video {media_path}", file=sys.stderr)
                    return json.dumps({"error": f"No frames encoded for video {media_path}"})

                video_data_url = f"data:video/jpeg;base64,{','.join(base64_frames)}"
                
                user_content_parts.append({
                    "type": "video_url", # Use "video_url" as per your example
                    "video_url": {"url": video_data_url}
                })
                print(f"[VLM Tool] Prepared video content with {len(base64_frames)} frames (as video/jpeg).", file=sys.stderr)

        except Exception as e:
            print(f"[VLM Tool] Error reading or encoding media file {media_path}: {type(e).__name__}: {e}", file=sys.stderr)
            traceback.print_exc(file=sys.stderr)
            return json.dumps({"error": f"Error processing media file {media_path}: {str(e)}"})

        messages_payload = [
            system_message,
            {"role": "user", "content": user_content_parts}
        ]
        
        print(f"[VLM Tool] Sending request to VLM via AsyncOpenAI client. Model: {MODEL_PATH}", file=sys.stderr)
        
        completion = await local_vlm_client.chat.completions.create(
            model=MODEL_PATH, 
            messages=messages_payload,
            max_tokens=512,
            temperature=0.1,
            top_p=0.001
        )
        
        generated_text = completion.choices[0].message.content
        print(f"[VLM Tool] Generation complete via client. Output (first 100 chars): {generated_text[:100]}...", file=sys.stderr)
        
    
        # 在 process_vision_with_vlm 函数返回前增加 JSON 完整性校验
        try:
            # 修复 JSON 截断问题
            if not generated_text.strip().endswith(']') and not generated_text.strip().endswith('}'):
                # 尝试找到最后一个完整的对象
                last_brace = generated_text.rfind('}')
                if last_brace != -1:
                    generated_text = generated_text[:last_brace+1] + ']'
                else:
                    generated_text += ']'  # 添加缺失的结束符
            
            # 强制转换中文引号为 Unicode 转义
            generated_text = generated_text.replace('"', '\\"').encode('unicode_escape').decode('utf-8')
            
        except Exception as e:
            print(f"[VLM Tool] JSON repair error: {str(e)}", file=sys.stderr)

        return generated_text

    except Exception as e:
        print(f"[VLM Tool] EXCEPTION CAUGHT in analyze_llm_content_with_vlm (client_version): {type(e).__name__}: {e}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        return json.dumps({"error": f"{type(e).__name__}: {str(e)}", "traceback": traceback.format_exc()})

@mcp.tool()
async def plot_bounding_boxes(im, bounding_boxes) -> str:
    """
    在图像上绘制边界框
    
    Args:
        im: PIL图像对象
        bounding_boxes: 边界框列表，格式为[{"bbox_2d": [y1, x1, y2, x2], "label": str}]
    """
    try:
        img = Image.open(im)
        input_width, input_height = img.size
        img.thumbnail([640,640], Image.Resampling.LANCZOS)
        width, height = img.size
        print(f"Image size: {img.size}")
        
        draw = ImageDraw.Draw(img)
        
        colors = [
            'red', 'green', 'blue', 'yellow', 'orange', 'pink', 'purple', 'brown',
            'gray', 'beige', 'turquoise', 'cyan', 'magenta', 'lime', 'navy',
            'maroon', 'teal', 'olive', 'coral', 'lavender', 'violet', 'gold', 'silver'
        ]
        
        # 删除所有JSON解析相关代码
        if not isinstance(bounding_boxes, list):
            return json.dumps({"error": "bounding_boxes必须是列表类型"})

        # Load font (ensure NotoSansCJK-Regular.ttc is accessible by the server)
        try:
            font = ImageFont.truetype("NotoSansCJK-Regular.ttc", size=14)
        except IOError:
            try:
                font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size=14) # Fallback font
            except IOError:
                font = ImageFont.load_default() # Absolute fallback
            print("Warning: NotoSansCJK-Regular.ttc not found. Using fallback font.", file=sys.stderr)


        # Iterate over the bounding boxes
        for i, bounding_box in enumerate(bounding_boxes):
            if not isinstance(bounding_box, dict) or "bbox_2d" not in bounding_box:
                print(f"Warning: Skipping invalid bounding_box item: {bounding_box}", file=sys.stderr)
                continue
            
            bbox_2d = bounding_box["bbox_2d"]
            if not (isinstance(bbox_2d, list) and len(bbox_2d) == 4):
                print(f"Warning: Skipping invalid bbox_2d format in item: {bounding_box}", file=sys.stderr)
                continue

            color = colors[i % len(colors)]

            # Convert normalized coordinates to absolute coordinates
            abs_x1 = int(float(bbox_2d[0]) / float(input_width) * width)
            abs_y1 = int(float(bbox_2d[1]) / float(input_height) * height)
            abs_x2 = int(float(bbox_2d[2]) / float(input_width) * width)
            abs_y2 = int(float(bbox_2d[3]) / float(input_height) * height)

            # Ensure x1 < x2 and y1 < y2
            if abs_x1 > abs_x2:
                abs_x1, abs_x2 = abs_x2, abs_x1
            if abs_y1 > abs_y2:
                abs_y1, abs_y2 = abs_y2, abs_y1

            # Draw the bounding box
            draw.rectangle(
                ((abs_x1, abs_y1), (abs_x2, abs_y2)), outline=color, width=4
            )

            # Draw the text
            if "label" in bounding_box:
                label_text = str(bounding_box["label"]) # Ensure label is string
                # Position text slightly inside the box
                text_x = abs_x1 + 8
                text_y = abs_y1 + 6
                
                # Basic check to keep text within image bounds (simple version)
                if text_y < height - 10 and text_x < width - 10 : # 10 is arbitrary margin for text size
                     draw.text((text_x, text_y), label_text, fill=color, font=font)


        # Save the image to a temporary path
        base_name = os.path.basename(im)
        name, ext = os.path.splitext(base_name)
        
        # 创建结果目录（如果不存在）
        result_dir = "/home/hanwen/mcp-agent/result"
        os.makedirs(result_dir, exist_ok=True)
        
        output_filename = f"output_{name}_{os.urandom(4).hex()}{ext}"
        output_image_path = os.path.join(result_dir, output_filename)
        
        img.save(output_image_path)
        
        return json.dumps({"status": "success", "output_image_path": output_image_path})

    except FileNotFoundError:
        return json.dumps({"error": f"Image file not found: {im}", "status": "error"})
    except Exception as e:
        print(f"Error in plot_bounding_boxes: {type(e).__name__}: {e}", file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        return json.dumps({"error": f"{type(e).__name__}: {str(e)}", "traceback": traceback.format_exc(), "status": "error"})

if __name__ == "__main__":
    print("[VLM Tool Server] __main__ block started.", file=sys.stderr) # 新增：进入 __main__ 的打印
    print("[VLM Tool Server] Starting local MCP server via stdio...", file=sys.stderr)
    mcp.run(transport='stdio')
    print("[VLM Tool Server] MCP server stopped.", file=sys.stderr)