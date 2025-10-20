import sys
sys.dont_write_bytecode = True
import os
import json
import asyncio
import logging
import yaml
import time                         
from dotenv import load_dotenv
from model_manager import get_model_client
from tool_manager import ToolManager
from datetime import datetime

load_dotenv()

def setup_logging():
    date_prefix = datetime.now().strftime("%m%d")
    raw_model_name = os.getenv("MODEL_NAME", "")
    model_name = os.path.basename(raw_model_name.rstrip("/"))
    input_path = os.getenv("INPUT_PATH", "")
    dataset_name = os.path.splitext(os.path.basename(input_path))[0]
    log_subdir_name = f"{date_prefix}_{model_name}_{dataset_name}"
    log_base = os.getenv("LOG_PATH", os.path.join("logs"))
    full_log_dir = os.path.join(log_base, log_subdir_name)
    os.makedirs(full_log_dir, exist_ok=True)

    log_file = os.path.join(full_log_dir, "mcp.log")
    formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s"
    )
    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    console_handler.setLevel(logging.DEBUG)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    file_handler.setLevel(logging.DEBUG)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.handlers.clear()
    root.addHandler(console_handler)
    root.addHandler(file_handler)

    logging.info(f"Logging to: {log_file}")


class MCPClient:
    def __init__(self, config_path="config_test.yaml"):
        # ---------- Configuration ----------
        self.config = {}
        if os.path.exists(config_path):
            with open(config_path) as f:
                self.config = yaml.safe_load(f)

        self.model_name = os.getenv("MODEL_NAME", self.config.get("model_name"))
        self.openai_client = get_model_client(self.model_name)
        self.tool_manager = ToolManager()

        self.temperature = self.config.get("temperature", 0.7)
        self.max_tokens = self.config.get("max_tokens", 512)
        self.prompt = self.config.get("prompt", self.config.get("SYSTEM_PROMPT"))

        # ---------- Logging helpers ----------
        self._line_log_buffer: list[str] = [] 
        self._tool_times: dict[str, float] = {} 
        self._tool_starts: dict[str, float] = {}   
        self.log_dir = None                        

    # ===================== Private logging methods =====================
    def _init_run_log_dir(self, input_path: str):                  
        if self.log_dir:
            return
        date_prefix = datetime.now().strftime("%m%d")
        model_name = os.path.basename(self.model_name.rstrip("/"))
        dataset_name = os.path.splitext(os.path.basename(input_path))[0]
        self.log_dir = os.path.join("logs", f"{date_prefix}_{model_name}_{dataset_name}")
        os.makedirs(self.log_dir, exist_ok=True)

    def _log_tag(self, tag: str, text: str):                       
        entry = f"<{tag}>\n{text}\n</{tag}>"
        logging.info(entry)  # Console + mcp.log
        self._line_log_buffer.append(entry)

    def _write_query_log(self, input_path: str, idx: int):         
        self._init_run_log_dir(input_path)
        input_base = os.path.splitext(os.path.basename(input_path))[0]
        log_file = os.path.join(self.log_dir, f"{input_base}-{idx}.log")
        with open(log_file, "w", encoding="utf-8") as f:
            f.write("\n".join(self._line_log_buffer))
        self._line_log_buffer.clear()

    async def initialize(self):
        setup_logging()
        await self.tool_manager.connect_all()

    class MCPClient:
        async def run_query(self, query: str) -> str:
            # ===================== Single query log =====================
            # ---------- Start a new log ----------
            self._line_log_buffer = []
            self._tool_times.clear()
            self._tool_starts.clear()
            self._log_tag("query", query)
            start_ts = time.perf_counter()
    
            # ========== Phase 1: tool selection ==========
            tool_selection_prompt = f"""
        You are a tool selection expert. Please select the most relevant tools from the provided tool list based on the user's query.
    
        User query: {query}
        IMPORTANT: 
        - Select only the tools that are necessary and relevant to complete the task
        - Maximum 10 tools, but you can select fewer if appropriate
        - Output format must be exactly like this (one tool name per line):
        tool_name_1
        tool_name_2
        tool_name_3
        ...
    
        No explanations, no analysis, no additional text.
        """
            # Build tool description list for model reference
            tool_descriptions = []
            for tool in self.tool_manager.available_tools:
                tool_name = tool["function"]["name"]
                tool_desc = tool["function"]["description"]
                tool_descriptions.append(f"{tool_name}: {tool_desc}")
            
            tool_list_text = "\n".join(tool_descriptions)
            
            selection_messages = [
                {"role": "system", "content": tool_selection_prompt},
                {"role": "user", "content": f"Available tools list:\n{tool_list_text}\n\nSelect the 10 most relevant tools from the provided tool list based on the user's query."}
            ]
            
            # First call: tool selection (no tools parameter provided)
            selection_resp = self.openai_client.chat.completions.create(
                model=self.model_name,
                messages=selection_messages,
                temperature=0.3,  # Lower temperature for more stable selection
                max_tokens=500,
                # extra_body={"enable_thinking": False}   # for Qwen
            )
            
            selected_tools_text = selection_resp.choices[0].message.content
            self._log_tag("tool_selection", selected_tools_text)
            
            # Parse selected tool names
            selected_tool_names = []
            for line in selected_tools_text.strip().split('\n'):
                tool_name = line.strip().rstrip(':')
                if tool_name and tool_name in self.tool_manager.session_map:
                    selected_tool_names.append(tool_name)
            
            # Limit to 10 tools
            selected_tool_names = selected_tool_names[:10]
            
            # Build filtered tool list
            relevant_tools = []
            for tool in self.tool_manager.available_tools:
                if tool["function"]["name"] in selected_tool_names:
                    relevant_tools.append(tool)
            
            # Remove this redundant logging line
            # self._log_tag("relevant_tools", f"Selected {len(relevant_tools)} tools: {', '.join(selected_tool_names)}")
            
            # ========== Phase 2: task execution ==========
            messages = [
                {"role": "system", "content": self.prompt},
                {"role": "user", "content": query},
            ]
    
            while True:
                resp = self.openai_client.chat.completions.create(
                    model=self.model_name,
                    messages=messages,
                    tools=relevant_tools,  # Use filtered tools
                    tool_choice="auto",
                    temperature=self.temperature,
                    max_tokens=self.max_tokens,
                    # extra_body={"enable_thinking": False}   # for Qwen
                )
                msg = resp.choices[0].message
    
                # ---------- Assistant thinking ----------
                if msg.content:
                    if msg.tool_calls:
                        self._log_tag("think", msg.content)
    
                # ---------- Final answer ----------
                if msg.content and not msg.tool_calls:
                    duration = time.perf_counter() - start_ts
                    inference_time = max(0.0, duration - sum(self._tool_times.values()))
                    self._tool_times["inference"] = round(inference_time, 3)
                    self._log_tag("result", msg.content)
                    self._log_tag("duration", f"{duration:.3f} s")
                    return msg.content
    
                # ---------- Tool calls ----------
                if msg.tool_calls:
                    # Record call instructions
                    call_logs = []
                    for tc in msg.tool_calls:
                        call_logs.append(f"{tc.function.name}\n{tc.function.arguments}")
                        self._tool_starts[tc.function.name] = time.perf_counter()
                    self._log_tag("tool_call", "\n".join(call_logs))
    
                    # Execute tool calls
                    tool_responses = await self.tool_manager.execute_tool_calls(msg.tool_calls)
    
                    # Record responses & elapsed time
                    for tr in tool_responses:
                        # tr format example: {"role": "tool", "name": ..., "content": ...}
                        tool_name = tr.get("name") or "unknown"
                        dt = time.perf_counter() - self._tool_starts.get(tool_name, time.perf_counter())
                        self._tool_times[tool_name] = self._tool_times.get(tool_name, 0) + dt
                        self._log_tag("tool_response", f"{tool_name}\n{tr.get('content','')}")
    
                    # Append back into conversation history
                    messages.append({"role": "assistant", "tool_calls": msg.tool_calls})
                    messages.extend(tool_responses)

    async def run_file_batch(self, input_path: str, output_path: str):
        # ===================== Batch run =====================
        self._init_run_log_dir(input_path)          

        log_list = [3, 9, 14, 17, 24, 32, 35, 37, 40, 42, 45, 49, 58, 61, 66, 67, 68, 75, 81, 87, 88, 94, 96]
        results = []
        with open(input_path, "r", encoding="utf-8") as fin:
            for idx, line in enumerate(fin, start=1):
                    
                # if idx not in log_list:
                #     continue
                # if idx < 156:
                #     continue
                obj = json.loads(line)
                query = obj.get("query", "").strip()
                if not query:
                    continue
                try:
                    # (1) Run the query once (return value unused)
                    await self.run_query(query)

                    # (2) Merge all tags after <query> as response
                    #    _line_log_buffer[0] is <query>...</query>
                    response_content = "\n".join(self._line_log_buffer[1:])

                    # (3) Write result
                    results.append(
                        {
                            "query": query,
                            "response": response_content   # ← Only change this line
                        }
                    )
                except Exception as e:
                    logging.error(f"Error: {e}")
                    self._log_tag("error", str(e))
                    # (4) Still bundle log content to aid debugging
                    error_response = "\n".join(self._line_log_buffer[1:])
                    results.append({"query": query, "error": str(e), "response": error_response})

                # (5) Write single log file (clear buffer at the end)
                self._write_query_log(input_path, idx)

        # Write batch results
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as fout:
            for item in results:
                fout.write(json.dumps(item, ensure_ascii=False) + "\n")


# ----------------------------- Entry point -----------------------------
async def main():
    client = MCPClient()
    await client.initialize()
    await client.run_file_batch(
        os.getenv("INPUT_PATH"),
        os.getenv("OUTPUT_PATH")
    )
    await client.tool_manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
