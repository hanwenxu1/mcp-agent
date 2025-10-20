from google import genai
from google.genai.types import GenerateContentConfig, ThinkingConfig
from pathlib import Path
from PIL import Image
import os
import glob
import re
import json


try:
    os.environ["GOOGLE_CLOUD_PROJECT"] = ""
    os.environ["GOOGLE_CLOUD_LOCATION"] = ""
    os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = ""
    os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = ""
    client = genai.Client()
except Exception as e:
    print(f"Error configuring Google GenAI: {e}")
    print("Please ensure your GOOGLE_APPLICATION_CREDENTIALS path is correct and you have authenticated.")
    exit()

SYSTEM_PROMPT = """
    You are a tool selection evaluation expert. Please evaluate the quality of the model's tool selection based on the following criteria:

    **Evaluation Task:**
    User Query: 
    {query}
    Model Selected Tools: 
    {selected_tools}
    Available Tools List: 
    {available_tools}

    **Evaluation Criteria:**

    1. **Tool Matching Assessment (50 points)**
    - Do the selected tools directly address the specific needs in the user query?
    - Do the selected tool functions match the task requirements?
    - Are there any obvious missing essential tools?
    - Is the logic of tool selection reasonable?

    2. **Efficiency Assessment (30 points)**
    - Were redundant or duplicate-function tools selected?
    - Is the number of tools reasonable (maximum 10)?
    - Is there a more concise tool combination solution?

    3. **Completeness Assessment (20 points)**
    - Does it cover all subtasks in the user query?
    - Can the tool combination form a complete solution?

    **Scoring Rules:**
    - Total score: 100 points, allocated according to the above weights
    - Exceeding 10 tools: deduct 5 points for each additional tool
    - Missing critical tools: deduct 10 points for each missing tool
    - Selecting irrelevant tools: deduct 8 points for each irrelevant tool

    **Output Format:**
    {{
    "total_score": X,
    }}

    Please conduct the evaluation strictly according to the above criteria and provide objective, detailed analysis.
"""

def extract_query_and_tools(log_content, available_tools_path):
    """Extract <query> and <tool_selection> contents from the log"""
    query_pattern = r'<query>\s*(.*?)\s*</query>'
    tool_selection_pattern = r'<tool_selection>\s*(.*?)\s*</tool_selection>'

    tool_selection_match = re.search(tool_selection_pattern, log_content, re.DOTALL)
    query_match = re.search(query_pattern, log_content, re.DOTALL)

    query = query_match.group(1).strip() if query_match else ""
    if not tool_selection_match:
        return query, [], ""
    
    tool_selection_content = tool_selection_match.group(1).strip()

    lines = tool_selection_content.split('\n')
    selected_tools = []
    in_think_block = False
    
    for line in lines:
        line = line.strip()
        if line == '<think>' or line.startswith('<think>'):
            in_think_block = True
            continue
        elif line == '</think>' or line.endswith('</think>'):
            in_think_block = False
            continue
        elif not in_think_block and line and not line.startswith('<') and not line.endswith('>'):
            selected_tools.append(line)
    
    # Read available_tools.json
    try:
        with open(available_tools_path, 'r', encoding='utf-8') as f:
            tools_data = json.load(f)
    except Exception as e:
        return query, selected_tools, f"Error reading available_tools.json: {e}"
    
    # Build a mapping from tool name to description
    tool_descriptions = {}
    for tool in tools_data.get('tools', []):
        if 'function' in tool:
            name = tool['function']['name']
            description = tool['function']['description']
            tool_descriptions[name] = description
    
    # Match selected tools with descriptions
    tool_selection_with_descriptions = []
    for tool_name in selected_tools:
        description = tool_descriptions.get(tool_name, "Description not found")
        tool_selection_with_descriptions.append({
            'name': tool_name,
            'description': description
        })
    
    # Generate content for all available tools
    all_tools_content = "\n".join([
        f"{name}: {desc}" for name, desc in tool_descriptions.items()
    ])
    
    return query, tool_selection_with_descriptions, all_tools_content
    
def clean_response(response_text):
    """Extract key fields using regex and build a standard JSON object"""
    total_score = re.search(r'"total_score"\s*:\s*(\d+)', response_text)
    total_score = int(total_score.group(1)) if total_score else 0
    
    # Build the normalized result dict
    result = {
        "total_score": total_score
    }
    
    return result

def generate_with_gemini_eval(prompt, log_file_path, available_tools_path, output_path) -> str:
    """
    Input: prompt text, log folder path, available tools path, output file path
    Output: Generated evaluation per log file, written to output_path
    """
    log_files = glob.glob(os.path.join(log_file_path, '*.log'))

    response_all = []
    for file_path in log_files:
        with open(file_path, 'r') as f:
            log_content = f.read()
        query, selected_tools, available_tools = extract_query_and_tools(log_content, available_tools_path)
        prompt = SYSTEM_PROMPT.format(query=query, selected_tools=selected_tools, available_tools=available_tools)

        model_contents=[prompt]
        generation_config = GenerateContentConfig(
            thinking_config=ThinkingConfig(
                    thinking_budget=0           # Set to 0 to disable the internal "thinking" phase
                )
        )
        
        # Send request
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=model_contents,
            config=generation_config
        )
        result_data = {
            "file_path": file_path,
            "response": clean_response(response.text)
        }
        response_all.append(result_data)
        print(result_data)

    with open(output_path, 'w', encoding='utf-8') as f:
        for item in response_all:
            f.write(json.dumps(item, ensure_ascii=False) + '\n')

log_file_path = ""
available_tools_path = ""
output_path = ""
generate_with_gemini_eval(SYSTEM_PROMPT, log_file_path, available_tools_path, output_path)


