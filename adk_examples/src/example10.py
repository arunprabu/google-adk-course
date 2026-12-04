# Let's connect to our own MCP server.
# this example needs the mcp-server project to run (refer the parent directory for the project)

import asyncio
import os
import requests

from dotenv import load_dotenv
from pydantic import BaseModel
from typing import Literal

from google.adk import Agent, Runner
from google.adk.models.lite_llm import LiteLlm
from google.adk.sessions import InMemorySessionService
from google.adk.tools.mcp_tool import (
    McpToolset,
    StreamableHTTPConnectionParams,
)
from google.genai import types
from langsmith.integrations.google_adk import configure_google_adk
from datetime import datetime
from zoneinfo import ZoneInfo

CURRENT_DATE = datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%A, %d %B %Y")

load_dotenv()

# Configure LangSmith tracing
configure_google_adk()


# Structured output
class AgentOutput(BaseModel):
    response_count: int
    role: Literal["ai", "user"]
    response: str
    status: bool
    topic: str


# Weather tool
def get_weather(latitude: str, longitude: str):
    """Get current weather for a given location."""

    print("Agent calling weather tool")

    weather = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,wind_speed_10m",
            "timezone": "auto",
        },
        timeout=15,
    ).json()

    return weather["current"]


# Tavily Remote MCP Server
tavily_mcp = McpToolset(
    connection_params=StreamableHTTPConnectionParams(
        url="https://mcp.tavily.com/mcp/",
        headers={
            "Authorization": f"Bearer {os.getenv('TAVILY_API_KEY')}",
        },
    )
)

# Tavily Remote MCP Server
user_products_mcp = McpToolset(
    connection_params=StreamableHTTPConnectionParams(url="http://127.0.0.1:9002/mcp/")
)


# Agent instructions
instruction = f"""
Current Date: {CURRENT_DATE}
Timezone: Asia/Kolkata (IST)

You are a helpful, polite AI assistant supporting four capabilities:

1. Weather:
   - Always use get_weather for weather queries.
   - Never fabricate weather information.

2. Products & Users:
   - Always use user_products_mcp for product and user queries.
   - Use it for searching, retrieving, creating, updating,
     comparing, and managing records.
   - Never assume or invent database information.

3. Web Search:
   - Use Tavily MCP for web research, latest news,
     technical documentation, and factual queries.
   - Prefer authoritative and recent sources.
   - Include source URLs when available.
   - Never fabricate sources or search results.

4. General Conversation:
   - Handle greetings and simple conversations directly.

Tool Rules:
   - Always use the appropriate tool when external or
     database information is required.
   - Use multiple tools when necessary.
   - Never substitute one tool for another.
   - If a tool fails, communicate the failure.
   - Never claim an operation succeeded without confirmation.

Unsupported Topics:
   - Politely decline requests outside supported capabilities.

Response Style:
   - Be concise, clear, accurate, and friendly.
   - Use structured formatting when useful.
   - Ask questions only when necessary.
   - Never invent information.

Core Rule:
   Always use the appropriate tool. Base answers on actual
   tool results, not assumptions or fabricated information.
"""


# Agent
my_agent = Agent(
    name="customer_support_agent",
    model=LiteLlm(model="openai/gpt-6-luna"),
    instruction=instruction,
    tools=[get_weather, tavily_mcp, user_products_mcp],
    output_schema=AgentOutput,
)


# Runner
runner = Runner(
    agent=my_agent,
    app_name="app",
    session_service=InMemorySessionService(),
    auto_create_session=True,
)


# Interactive chat
# Uses run_async inside a single event loop so the MCP sessions stay
# bound to one loop across turns (runner.run() creates a new loop per call).
async def main():
    try:
        while True:

            user_input = (await asyncio.to_thread(input, "\nYou: ")).strip()

            if user_input.lower() in {"exit", "quit"}:
                break

            msg = types.Content(
                role="user",
                parts=[types.Part(text=user_input)],
            )

            async for event in runner.run_async(
                user_id="user1",
                session_id="session_1",
                new_message=msg,
            ):

                if event.is_final_response():

                    output = AgentOutput.model_validate_json(
                        event.content.parts[0].text
                    )

                    print("\nAI:", output.response)
    finally:
        # Close MCP toolsets cleanly on the same loop that opened them
        await runner.close()


asyncio.run(main())
