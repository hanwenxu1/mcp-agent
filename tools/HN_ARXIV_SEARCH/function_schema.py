hn_arxiv_workflow_schema = {
    "type": "function",
    "function": {
        "name": "HN_ARXIV_WORKFLOW",
        "description": "Searches the latest Hacker News top stories (up to 30) for the first mention of an arXiv link, retrieves the corresponding paper details from arXiv, and generates a detailed summary of the paper. Use this for requests specifically asking to find and summarize arXiv papers mentioned on Hacker News.",
        "parameters": {
            "type": "object",
            "properties": {
                "user_query": {
                    "type": "string",
                    "description": "The original user query that triggered this workflow."
                }
            },
            "required": ["user_query"] # 如果你决定让它成为必需参数
            # 如果不需要参数，可以设置 "properties": {} 和 "required": []
        }
    }
}