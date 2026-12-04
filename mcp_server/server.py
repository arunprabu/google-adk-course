"""
MCP Server: a small demo for learning purpose.

Servers provide the fundamental building blocks for adding context to language models via MCP.
        These primitives enable rich interactions between clients, servers, and language models:
        1. Prompts: Pre-defined templates or instructions that guide language model interactions
        2. Resources: Structured data or content that provides additional context to the model
        3. Tools: Executable functions that allow models to perform actions or retrieve information

    This course will explain the tools only.

Security: who can use this tool and how (with API key / OAuth2?)

Start the server:
        uv run server.py

After starting the server - use MCP Inspector, run the command in your computer
        npx @modelcontextprotocol/inspector

"""

import httpx2
from mcp.server.mcpserver import MCPServer

# Initialize MCPServer
mcp = MCPServer("comcast-mcp-server")


# create the tool
@mcp.tool()
def add_user(name: str, email: str, phone: str) -> dict:
    """Add a user for the given inputs."""
    print("inside add_user")
    response = httpx2.post(
        "https://jsonplaceholder.typicode.com/users",
        json={"name": name, "email": email, "phone": phone},
        timeout=30.0,
    )
    response.raise_for_status()
    return response.json()


@mcp.tool()
def list_all_users() -> dict:
    "get all users or many users in bulk"
    print("inside list_all_users")
    response = httpx2.get("https://jsonplaceholder.typicode.com/users").json()
    return response


@mcp.tool()
def get_user_by_id(id: str) -> dict:
    "get user details by id"
    print("inside get_user_by_id")
    response = httpx2.get("https://jsonplaceholder.typicode.com/users/" + id).json()
    return response


@mcp.tool()
def list_all_products() -> dict:
    "get all products or many products in bulk"
    print("inside list_all_products")
    response = httpx2.get("https://fakestoreapi.com/products").json()
    return response


@mcp.tool()
def get_product_by_id(id: str) -> dict:
    "get products details by id"
    print("inside get_product_by_id")
    response = httpx2.get("https://fakestoreapi.com/products/" + id).json()
    return response


# Let's start the server
if __name__ == "__main__":
    # streamable http is the right transport for remote mcp servers
    # stdio is for local dev and testing only
    mcp.run(transport="streamable-http", host="127.0.0.1", port=9002)
