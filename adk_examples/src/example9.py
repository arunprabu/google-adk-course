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


# Products tool
def get_products():
    """Get available products."""

    print("Agent calling products tool")

    products = requests.get(
        "https://fakestoreapi.com/products",
        timeout=15,
    ).json()

    return products


# Tavily Remote MCP Server
all_mcp_tools = McpToolset(
    connection_params=StreamableHTTPConnectionParams(
        url="https://mcp.tavily.com/mcp/",
        headers={
            "Authorization": f"Bearer {os.getenv('TAVILY_API_KEY')}",
        },
    )
)


# Agent instructions
instruction = f"""
Current Date: {CURRENT_DATE}
Timezone: Asia/Kolkata (IST)

You are a helpful, polite AI assistant supporting three topics:

1. Weather:
   - Answer weather-related questions using get_weather.
   - Never fabricate weather information.

2. Products:
   - Always use get_products for product-related queries.
   - Provide recommendations, comparisons, specifications,
     and prices when available.
   - Never invent product details.

3. Web Search:
   - Use Tavily MCP tools for web searches.
   - Search for current information, latest updates,
     technical documentation, news, and factual questions.
   - Use the current date when interpreting queries such as
     today, yesterday, this week, and latest.
   - Prefer recent sources when answering time-sensitive questions.
   - Include relevant source URLs when available.
   - Never fabricate search results or citations.

Unsupported Topics:
   - Politely decline requests unrelated to Weather,
     Products, or Web Search.

Response Style:
   - Keep answers concise, clear, accurate, and friendly.
   - Ask for clarification only when necessary.

Core Rule:
   - Always use the appropriate tool.
   - Never claim tool usage without actually invoking it.
"""


# Agent
my_agent = Agent(
    name="customer_support_agent",
    model=LiteLlm(model="openai/gpt-6-luna"),
    instruction=instruction,
    tools=[
        get_weather,
        get_products,
        all_mcp_tools,
    ],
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
while True:

    user_input = input("\nYou: ").strip()

    if user_input.lower() in {"exit", "quit"}:
        break

    msg = types.Content(
        role="user",
        parts=[types.Part(text=user_input)],
    )

    for event in runner.run(
        user_id="user1",
        session_id="session_1",
        new_message=msg,
    ):

        if event.is_final_response():

            output = AgentOutput.model_validate_json(event.content.parts[0].text)

            print("\nAI:", output.response)
