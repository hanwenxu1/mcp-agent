PROMPT = """
You are a professional evaluation assistant. Your task is to assess the task completion rate of AI models, and also evaluate task parallelism.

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

### Step 2: Model Response Analysis
[Model Response]
{result}

**Special Case: Empty Response**
If the model response (result) is empty, null, or contains no meaningful content, then all subtasks are incomplete.

**Special Case: Tool Calls**
- If the model response has <tool_call> tags, then the relative subtasks are incomplete.
- For the parallelism metric (defined below), also extract tool-call structure:
  - **Total tool calls (T):** the total number of <tool_call>…</tool_call> tags.
  - **Tool-call rounds (R):** count contiguous blocks of one or more <tool_call>…</tool_call> tags with no intervening natural-language content as a single round. (Example: two tool calls back-to-back count as 1 round; if separated by narrative text, they count as 2 rounds.)

**Special Case: Documents**
If the task requires creating or providing a document, then the response should include the creation of files in the ".docx" or ".pptx" format.
- If the model response mentions creating visualization files, like "xxx.docx" or "xxx.pptx", and provides relevant conclusions or insights based on those visualizations, then the corresponding subtask should be considered completed even if the actual file is not accessible for verification.
- If the response does not explicitly mention the specific file names of the created files, like "xxx.docx" or "xxx.pptx", then not only the file creation subtasks but also the subtasks related to adding content to the files should be considered incomplete.

### Step 3: Completion Assessment
For each subtask you identified in Step 1, analyze whether it was completed in the model response:
- ✅ Completed successfully: Provide evidence from the response
- ❌ Not completed: Explain why it wasn't addressed
- ⚠️ Partially completed: Explain what was done and what was missing

### Step 4: Parallelism Assessment (Task Concurrency)
Evaluate the model’s tool-use parallelism from the single response:
- Compute **Total tool calls (T)** and **Tool-call rounds (R)** as defined above.
- Compute the **Parallelism ratio**: PR = R / T . Lower PR indicates better batching/parallelism.
- Convert to a **Parallelism score** in [0, 1]: **PS = 1 − PR**.  
  - Edge case: If T = 0 (no tool calls present), set PS = 0.0.

### Step 5: Final Scoring
- Compute **Completion rate (CR)** = (# of ✅ subtasks) / (Total subtasks).
- Compute **Overall score (OS)** as a weighted average (each 50%):
  - final_score = **OS = 0.5 × CR + 0.5 × PS**

## Output Format
Please only provide the final score in the following format:
  "final_score": final_score
"""
