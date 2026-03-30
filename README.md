# repo-docs-mcp

A simple MCP server in Python that helps summarize a local project, generate a README draft, document files, extract TODO comments, and suggest setup instructions.

## Tools

- summarize_project
- project_structure
- generate_readme
- document_file
- extract_todos
- generate_setup_instructions

## Run

```bash
pip install -r requirements.txt
python server.py
```
---

## How to run it

```bash
pip install -r requirements.txt
python server.py
```

The MCP Python docs show that FastMCP automatically turns typed Python functions and docstrings into tool definitions, which is why this structure works well for a small server.

Cline config for VS Code

Cline’s docs show local MCP servers can be added through its MCP configuration file, and the current docs name that file cline_mcp_settings.json.

Use something like this:
```
{
  "mcpServers": {
    "repo_docs_mcp": {
      "disabled": false,
      "timeout": 60,
      "type": "stdio",
      "command": "python",
      "args": ["-u", "C:/full/path/to/repo-docs-mcp/server.py"]
    }
  }
}

```
If you use a virtual environment, it is often better to point directly to that Python executable:

```
{
  "mcpServers": {
    "repo-docs-mcp": {
      "disabled": false,
      "timeout": 60,
      "type": "stdio",
      "command": "C:/full/path/to/env/Scripts/python.exe"",
      "args": ["-u", "C:/full/path/to/repo-docs-mcp/server.py"]
    }
  }
}
```

### Example prompts in Cline

After adding the server and restarting VS Code/Cline, try:

- Summarize this repo
- Generate a README for the current project
- Document the file ui.py
- Extract all TODOs from this project
- Generate setup instructions for this codebase

#### Important note

This version is intentionally grounded and deterministic:
- it reads local files
- parses Python with ast
- detects common entry points
- does not rely on remote AI APIs inside the server
