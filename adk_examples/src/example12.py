# Multi agent system - Sequential Workflow

import asyncio

from dotenv import load_dotenv

from google.adk import Agent, Runner
from google.adk.models.lite_llm import LiteLlm
from google.adk.sessions import InMemorySessionService
from google.genai import types
from datetime import datetime
from google.adk import Workflow
from pydantic import BaseModel
from google.adk import Event

load_dotenv()


class CityTime(BaseModel):
    time_info: str  # time information
    city: str  # city name


# Agent 1
writer_agent = Agent(
    name="writer",
    model=LiteLlm(model="openai/gpt-6-luna"),
    instruction="""
		You are a creative writer . Write a first draft (max 300 words) for the users' request.
		Output only the draft, no commentary.
	""",
)


def lookup_time_function(node_input: str):
    """Simulate returning the current time in the specified city."""
    return CityTime(time_info="10:10 AM", city=node_input)


# Agent 2
editor_agent = Agent(
    name="editor",
    model=LiteLlm(model="openai/gpt-6-luna"),
    instruction="""
		You are a senior editor in a media company with 20 years of experience.
		You will receive a draft
		1. Fix grammar and clarity, cut filler words, keep it under 300 words.
		2. Output the final edited version, which will be ready-to-publish in our news website.
		3. You can add necessary sections in the post. But give a summary of the edits made. 
		4. Your output should carry final_version and edit_summary
	""",
)


def completed_message_function(node_input: str):
    return Event(
        message=f"{node_input}\n WORKFLOW COMPLETED.",
    )


root_agent = Workflow(
    name="writer_editor_workflow",
    edges=[
        (
            "START",
            writer_agent,  # agent 1
            lookup_time_function,  # node
            editor_agent,  # agent 2
            completed_message_function,  # node
        )
    ],
)


# -----------------------------------
# Terminal execution
# -----------------------------------


async def main():

    app_name = "writer_editor_app"
    user_id = "terminal_user"
    session_id = "writer_editor_session"

    # Create session service
    session_service = InMemorySessionService()

    # Create runner
    runner = Runner(
        agent=root_agent,
        app_name=app_name,
        session_service=session_service,
    )

    # Create session
    await session_service.create_session(
        app_name=app_name,
        user_id=user_id,
        session_id=session_id,
    )

    print("\n" + "=" * 55)
    print("       WRITER -> EDITOR AI WORKFLOW")
    print("=" * 55)
    print("Writer  : OpenAI")
    print("Editor  : OpenAI")
    print("=" * 55)

    print("\nEnter your request below.")
    print("Type 'exit' or 'quit' to stop.\n")

    try:
        while True:

            # Get input from terminal
            user_input = input("\nYou: ").strip()

            if not user_input:
                continue

            if user_input.lower() in ["exit", "quit"]:
                print("\nGoodbye!")
                break

            print("\nRunning Writer -> Editor workflow...")

            # Convert input into ADK message
            message = types.Content(
                role="user",
                parts=[types.Part(text=user_input)],
            )

            # Execute workflow
            writer_output = None
            editor_output = None

            async for event in runner.run_async(
                user_id=user_id,
                session_id=session_id,
                new_message=message,
            ):

                if event.content and event.content.parts:

                    for part in event.content.parts:

                        if part.text:
                            # event.author tells us which agent produced it
                            if event.author == "writer":
                                writer_output = part.text
                            elif event.author == "editor":
                                editor_output = part.text

            # Print both outputs
            print("\n" + "=" * 55)
            print("              WRITER OUTPUT (DRAFT)")
            print("=" * 55)
            print(writer_output or "No output from writer.")

            print("\n" + "=" * 55)
            print("              EDITOR OUTPUT (FINAL)")
            print("=" * 55)
            print(editor_output or "No output from editor.")

            print("\n" + "=" * 55)

            # Append both outputs to a log file for comparison
            with open("writer_editor_log.txt", "a") as log_file:
                log_file.write("\n" + "=" * 55 + "\n")
                log_file.write(f"Time    : {datetime.now()}\n")
                log_file.write(f"Request : {user_input}\n")
                log_file.write("\n--- WRITER OUTPUT (DRAFT) ---\n")
                log_file.write((writer_output or "No output from writer.") + "\n")
                log_file.write("\n--- EDITOR OUTPUT (FINAL) ---\n")
                log_file.write((editor_output or "No output from editor.") + "\n")

            print("Saved to writer_editor_log.txt")

    except KeyboardInterrupt:
        print("\n\nExecution interrupted.")

    finally:
        await runner.close()


# -----------------------------------
# Start application
# -----------------------------------

if __name__ == "__main__":
    asyncio.run(main())
