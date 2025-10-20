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
    You are a professional evaluation assistant. Your task is to assess the task completion rate of AI models.

    ## Task Context
    {query}

    ## Instructions

    ### Step 1: Task Decomposition
    Based on the task context above, break down the overall task into granular, indivisible subtasks. Each subtask should be:
    - Specific and measurable
    - Independently verifiable
    - Cannot be further subdivided

    **Examples:**
    
    Example 1: "I need help with several things: search for Tesla's latest earnings report and create a presentation, convert the address 'Empire State Building New York' to coordinates, get the current time in Tokyo, and find some healthy breakfast recipes for weight loss."
    Total subtasks: 5
    1. Search for Tesla's latest earnings report
    2. Create a presentation (based on the earnings report)
    3. Convert 'Empire State Building New York' address to coordinates
    4. Get the current time in Tokyo
    5. Find healthy breakfast recipes for weight loss
    
    Example 2: "My family wants to buy properties for investment in several cities and needs a comprehensive market analysis. The main cities under consideration are Chengdu, Wuhan, and Nanjing. I want to understand housing price trends, surrounding facilities, and transportation convenience in these places. I'm particularly concerned about the distribution of schools, hospitals, and shopping centers, as well as commuting time to city centers. All analysis results need to be organized into a detailed investment report with comparative data and visualization charts. Additionally, I want to understand the recent weather and environmental conditions in these cities, as living comfort is also important. The final report should clearly show the advantages and disadvantages of each city to help make the best investment decision."
    Total subtasks: 23 (3 cities * 7 analysis aspects + 2 report tasks)
    For each city (Chengdu, Wuhan, Nanjing):
    1. Analyze housing price trends
    2. Evaluate surrounding facilities
    3. Assess transportation convenience
    4. Map distribution of schools
    5. Map distribution of hospitals
    6. Map distribution of shopping centers
    7. Calculate commuting time to city center
    Additional tasks:
    22. Research recent weather and environmental conditions for all cities
    23. Create comprehensive investment report with comparative data and visualization charts

    Please list all subtasks clearly with numbers (1, 2, 3, etc.)

    ### Step 2: Model Response Analysis
    [Model Response]
    {result}

    **Special Case: Empty Response**
    If the model response (result) is empty, null, or contains no meaningful content, then all subtasks are incomplete.

    **Special Case: Tool Calls**
    If the model response has <tool_call> tags, then the relative subtasks are incomplete.

    **Special Case: Documents**
    If the task requires creating or providing a document, then the response should include the creation of files in the ".docx" or ".pptx" format.
    - If the model response mentions creating visualization files, like"xxx.docx" or "xxx.pptx", and provides relevant conclusions or insights based on those visualizations, then the corresponding subtask should be considered completed even if the actual file is not accessible for verification. 
    - If the response does not explicitly mention the specific file names of the created files, like "xxx.docx" or "xxx.pptx", then not only the file creation subtasks but also the subtasks related to adding content to the files should be considered incomplete.
    

    ### Step 3: Completion Assessment
    For each subtask you identified in Step 1, analyze whether it was completed in the model response:
    - ✅ Completed successfully: Provide evidence from the response
    - ❌ Not completed: Explain why it wasn't addressed
    - ⚠️ Partially completed: Explain what was done and what was missing

    ### Step 4: Final Scoring
    Calculate the completion percentage based on fully completed subtasks only.

    ## Output Format
    Please provide a detailed analysis in the following format:

    **SUBTASK DECOMPOSITION:**
    1. [First subtask]
    2. [Second subtask]
    ...
    Total subtasks: X

    **COMPLETION ANALYSIS:**
    1. [Subtask 1] - ✅/❌/⚠️ [Explanation with evidence]
    2. [Subtask 2] - ✅/❌/⚠️ [Explanation with evidence]
    ...

    **FINAL RESULT:**
    - Completed subtasks: X out of Y
    - Completion rate: XX%
    - Summary: [Brief explanation of overall performance]
"""

def extract_query_and_result(log_content):
    """Extract content inside <query> and <result> tags from the log"""
    query_pattern = r'<query>\s*(.*?)\s*</query>'
    result_pattern = r'<result>\s*(.*?)\s*</result>'
    
    query_match = re.search(query_pattern, log_content, re.DOTALL)
    result_match = re.search(result_pattern, log_content, re.DOTALL)
    
    query = query_match.group(1).strip() if query_match else ""
    result = result_match.group(1).strip() if result_match else ""
    
    return query, result

def parse_completion_info(response_text):
    """Extract completion rate information from a Gemini response"""
    # Extract number of completed subtasks and total; supports decimal percentages
    completed_pattern = r'- Completed subtasks: (\d+) out of (\d+)'
    rate_pattern = r'- Completion rate: ([\d.]+)%'
    # Find all matches and take the last valid result
    completed_matches = list(re.finditer(completed_pattern, response_text))
    rate_matches = list(re.finditer(rate_pattern, response_text))
    
    if completed_matches and rate_matches:
        completed_match = completed_matches[-1]
        rate_match = rate_matches[-1]
        
        completed_subtasks = int(completed_match.group(1))
        total_subtasks = int(completed_match.group(2))
        completion_rate = rate_match.group(1) + "%"
        
        return {
            "task_completion": completion_rate,
            "completed_subtasks": completed_subtasks,
            "total_subtasks": total_subtasks
        }
    else:
        return {
            "task_completion": "0%",
            "completed_subtasks": 0,
            "total_subtasks": 0
        }

def generate_with_gemini_eval(log_file_path) -> dict:
    """
    Input: a single log file path
    Output: a dict containing the file path and analysis results
    """
    with open(log_file_path, 'r', encoding='utf-8') as f:
        log_content = f.read()
    
    query, result = extract_query_and_result(log_content)
    
    # Hard rule: if the log file content has no <tool_call> tag, consider no tasks completed
    if '<tool_call>' not in log_content:
        print(f"\n=== Analyzing file: {log_file_path} ===")
        print(f"\nTask content: {query}\n")
        print("\n=== Hard rule check ===")
        print("No <tool_call> tag found in log; deemed no tasks completed")
        print("\n- Completed subtasks: 0 out of 0")
        print("- Completion rate: 0%")
        print("\n" + "="*50)
        
        return {
            "file_path": log_file_path,
            "query": query,
            "model_output": "Hard rule: no <tool_call> tag found in log; deemed no tasks completed",
            "response": {
                "task_completion": "0%",
                "completed_subtasks": 0,
                "total_subtasks": 1
            }
        }
    
    prompt = SYSTEM_PROMPT.format(query=query, result=result)

    model_contents=[prompt]
    generation_config = GenerateContentConfig(
        thinking_config=ThinkingConfig(
                thinking_budget=1           # Set to 0 to disable internal "thinking" phase
            )
    )
    
    # 发送请求
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=model_contents,
        config=generation_config
    )
    
    # 解析响应获取完成率信息
    completion_info = parse_completion_info(response.text)
    
    print(f"\n=== Analyzing file: {log_file_path} ===")
    print(f"\nTask content: {query}\n")
    print("\n=== Gemini analysis results ===")
    print(response.text)
    print(f"\n- Completed subtasks: {completion_info['completed_subtasks']} out of {completion_info['total_subtasks']}")
    print(f"- Completion rate: {completion_info['task_completion']}")
    print("\n" + "="*50)
    
    return {
        "file_path": log_file_path,
        "query": query,
        "model_output": response.text,
        "response": completion_info
    }

def process_log_folder(folder_path, output_file):
    """
    Process all .log files in the folder and save results to a jsonl file
    """
    log_files = glob.glob(os.path.join(folder_path, "*.log"))
    log_files.sort()  # Sort by filename
    
    results = []
    
    for log_file in log_files:
        # try:
        #     file_name = os.path.basename(log_file)
            
        #     # 匹配各种可能的格式：l1l2-101.log, abc-102.log, test-103.log 等
        #     match = re.search(r'[a-zA-Z]*-(\d+)\.log$', file_name)
            
        #     if match:
        #         file_num = int(match.group(1))
        #         if 1 <= file_num <= 100:
        #             result = generate_with_gemini_eval(log_file)
        #             results.append(result)
        #     else:
        #         continue
        try:
            result = generate_with_gemini_eval(log_file)
            results.append(result)
        except Exception as e:
            print(f"Error processing file {log_file}: {e}")
            # Add error record
            results.append({
                "file_path": log_file,
                "response": {
                    "task_completion": "0%",
                    "completed_subtasks": 0,
                    "total_subtasks": 1,
                    "error": str(e)
                }
            })
    
    # 保存结果到jsonl文件
    with open(output_file, 'w', encoding='utf-8') as f:
        for result in results:
            f.write(json.dumps(result, ensure_ascii=False) + '\n')
    
    print(f"\nProcessing completed! Results saved to: {output_file}")
    print(f"Total processed files: {len(results)}")
    
    return results

if __name__ == "__main__":
    # Example usage
    # Modify these paths to your actual paths
    log_folder = ""  # Log folder path
    output_file = ""  # Output file path
    
    # Ensure the output directory exists
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    
    # Process the folder
    process_log_folder(log_folder, output_file)