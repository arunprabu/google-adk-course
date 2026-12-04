# MCP (Model Context Protocol)

    * to connect to more third party tools

# MCP Server

    1. Official MCP Servers (github, jira, tavily, swiggy mcp)
    2. Custom Server -- we can build using python, js/ts, etc

# MCP Client (on the agent side)

    Can be used in any of the following transport layers.

    1. STDIO (use it for only local dev)
    	http://localhost:89438/mcp/
    2. Streamable HTTP (for remote MCP connection)
    	https://mcp.tavily.com/mcp/?tavilyApiKey=tvly-YOUR_API_KEY

# Features of MCP

# Building Our Own MCP Server and having a MCP client interacting with it

# Pending

    Module 5: Tool Integration — MCP and MCPServer

    Module 6: Multi-Agent Systems

    Module 9: Advanced Design Patterns — ReAct and Reasoning Loops

# Connecting to DB

    1. Use MCP server (official servers are recommended)
    2. Always create read-only db credentials
    3. Give access to only a few tables
    4. use NL2SQL
    	1. https://github.com/arunprabu/agentic_ai_course_jun2026/blob/agentic_rag_system/reranking_rag_plus/src/api/v1/agents/agents.py
    	2. https://github.com/arunprabu/agentic_ai_course_jun2026/blob/agentic_rag_system/reranking_rag_plus/rdbms_seed/seed.sql

# Refer Auth in MCP

    https://github.com/arunprabu/agent-harness-mcp-demo/blob/main/my_mcp_server/mcp_server/server.py
