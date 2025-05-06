html_generator_schema = {
    "type": "function",
    "function": {
        "name": "HTML_GENERATOR",
        "description": "Generates a simple HTML file to display a summary text and related links (e.g., Hacker News, arXiv).",
        "parameters": {
            "type": "object",
            "properties": {
                "summary_text": {
                    "type": "string",
                    "description": "The main summary content to display."
                },
                "hn_link": {
                    "type": "string",
                    "description": "The URL link to the Hacker News discussion."
                },
                "arxiv_link": {
                    "type": "string",
                    "description": "The URL link to the arXiv paper."
                },
                "output_filename": {
                    "type": "string",
                    "description": "The desired filename for the output HTML file (e.g., 'summary.html'). Should end with .html."
                },
                 "title": {
                    "type": "string",
                    "description": "The title for the HTML page (will appear in the browser tab)."
                }
            },
            "required": ["summary_text", "hn_link", "arxiv_link", "output_filename", "title"]
        }
    }
}