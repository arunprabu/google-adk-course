"""Hierarchical multi-agent demo (Google ADK 2.x): a social media campaign team.

A CAMPAIGN MANAGER plans the campaign and delegates to three specialists.
Each specialist has its own job, and two have their own tools.

                    Campaign Manager (root)
          /                  |                   \
   Copywriter         Graphic Designer      Social Media Specialist
  (key message,       (visual brief +       (per-platform posts,
   headline, CTA)      image prompt)         hashtags, scheduling)
                       tool: get_brand_kit   tool: schedule_post


Run from the adk_examples/ folder:
    uv run src/example13.py

Try: "Launch campaign for our new AI sales copilot, targeting B2B founders in India.
      Post on LinkedIn and Instagram next Tuesday."
"""

import asyncio
from datetime import datetime

from dotenv import load_dotenv

from google.adk import Agent, Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import AgentTool
from google.genai import types

load_dotenv()

MODEL = "openai/gpt-6-sol"


# ---------- Tools used by the specialists (mocked for the demo) ----------


def get_brand_kit() -> dict:
    """Returns the company's brand kit: colours, fonts, logo rules and visual style."""
    return {
        "brand": "Superdom AI",
        "primary_colors": ["#1A1A2E (deep navy)", "#6C63FF (electric violet)"],
        "accent_color": "#00D9A5 (mint)",
        "fonts": {"headline": "Inter Bold", "body": "Inter Regular"},
        "logo_rules": "Logo top-left or bottom-right, never on busy backgrounds.",
        "style": "Clean, minimal, futuristic; abstract shapes; no stock photos of people.",
    }


def schedule_post(platform: str, post_text: str, publish_time: str) -> dict:
    """Schedules a social media post.

    Args:
        platform: One of LinkedIn, Instagram, X.
        post_text: The final text of the post, including hashtags.
        publish_time: When to publish, e.g. "Tuesday 10:00 IST".
    """
    # In a real system this would call Buffer, Hootsuite or the platform's API.
    return {
        "status": "scheduled",
        "platform": platform,
        "publish_time": publish_time,
        "post_id": f"{platform.lower()}-demo-001",
    }


# ---------- Specialists ----------

copywriter = Agent(
    name="copywriter",
    model=MODEL,
    description="Writes the core campaign message: headline, key message and call to action.",
    instruction="""You are a B2B SaaS copywriter.
		From the campaign brief, write:
		HEADLINE: max 8 words
		KEY MESSAGE: 2 sentences on the main benefit
		CTA: one short call to action
		Output only these three parts.""",
)

graphic_designer = Agent(
    name="graphic_designer",
    model=MODEL,
    description="Creates a visual design brief and an image-generation prompt that follows the brand kit.",
    instruction="""You are a graphic designer.
		First call get_brand_kit and follow it strictly.
		From the brief and headline you receive, output:
		CONCEPT: one line describing the visual idea
		LAYOUT: where the headline, visual and logo go
		SIZES: 1200x627 for LinkedIn, 1080x1080 for Instagram
		IMAGE PROMPT: one detailed prompt ready for an image model (e.g. Imagen),
		using the brand colours and style.""",
    tools=[get_brand_kit],
)

social_media_specialist = Agent(
    name="social_media_specialist",
    model=MODEL,
    description="Adapts campaign copy for each platform, adds hashtags and schedules the posts.",
    instruction="""You are a social media specialist.
		You receive the copy, the platforms and the timing.
		For each platform:
		- LinkedIn: professional, 80-120 words, 3 hashtags
		- Instagram: casual, short caption, emojis allowed, 8-10 hashtags
		- X: under 270 characters, 2 hashtags
		Write the post, then call schedule_post for it.
		Output each final post with its scheduling confirmation.""",
    tools=[schedule_post],
)


# ---------- Manager (root) ----------

campaign_manager = Agent(
    name="campaign_manager",
    model=MODEL,
    description="Plans social media campaigns and coordinates a team of specialists.",
    instruction="""You are a campaign manager leading a small marketing team.
		Your team:
		- copywriter: headline, key message, CTA
		- graphic_designer: visual brief and image prompt
		- social_media_specialist: platform posts, hashtags, scheduling

		Process:
		1. Turn the user's request into a brief: product, audience, goal, tone,
		platforms and timing. If platforms or timing are missing, assume
		LinkedIn and "next Tuesday 10:00 IST" and say so.
		2. Call copywriter with the brief.
		3. Review the copy. If it is vague or off-brief, send it back once with feedback.
		4. Then call graphic_designer (brief + headline) and
		social_media_specialist (brief + copy + platforms + timing).
		5. Reply to the user with a campaign summary:
		- Brief
		- Copy
		- Visual brief and image prompt
		- Scheduled posts

		Never do the specialists' work yourself; always delegate.""",
    tools=[
        AgentTool(agent=copywriter),
        AgentTool(agent=graphic_designer),
        AgentTool(agent=social_media_specialist),
    ],
)

root_agent = campaign_manager


# -----------------------------------
# Terminal execution
# -----------------------------------

SPECIALISTS = ["copywriter", "graphic_designer", "social_media_specialist"]


async def main():

    app_name = "campaign_team_app"
    user_id = "terminal_user"
    session_id = "campaign_team_session"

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
    print("       SOCIAL MEDIA CAMPAIGN TEAM")
    print("=" * 55)
    print("Manager     : campaign_manager")
    print("Specialists : " + ", ".join(SPECIALISTS))
    print("Model       : " + MODEL)
    print("=" * 55)

    print("\nDescribe the campaign you want to launch.")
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

            print("\nCampaign manager is planning and delegating...\n")

            # Convert input into ADK message
            message = types.Content(
                role="user",
                parts=[types.Part(text=user_input)],
            )

            # Collect each specialist's output and the manager's summary
            specialist_outputs = {}
            manager_output = None

            async for event in runner.run_async(
                user_id=user_id,
                session_id=session_id,
                new_message=message,
            ):

                # The manager delegates by calling a specialist as a tool
                for call in event.get_function_calls():
                    if call.name in SPECIALISTS:
                        print(f"  -> campaign_manager called {call.name}")

                # The specialist's answer comes back as that tool's response
                for response in event.get_function_responses():
                    if response.name in SPECIALISTS:
                        specialist_outputs[response.name] = response.response.get(
                            "result"
                        )

                # Plain text from the manager is its reply to the user
                if (
                    event.author == "campaign_manager"
                    and event.content
                    and event.content.parts
                ):
                    for part in event.content.parts:
                        if part.text:
                            manager_output = part.text

            # Print each specialist's output, then the manager's summary
            for name in SPECIALISTS:
                print("\n" + "=" * 55)
                print(f"              {name.upper()} OUTPUT")
                print("=" * 55)
                print(specialist_outputs.get(name) or f"{name} was not called.")

            print("\n" + "=" * 55)
            print("              CAMPAIGN MANAGER SUMMARY")
            print("=" * 55)
            print(manager_output or "No summary from campaign manager.")

            print("\n" + "=" * 55)

            # Append all outputs to a log file for comparison
            with open("campaign_team_log.md", "a") as log_file:
                log_file.write("\n" + "=" * 55 + "\n")
                log_file.write(f"Time    : {datetime.now()}\n")
                log_file.write(f"Request : {user_input}\n")
                for name in SPECIALISTS:
                    log_file.write(f"\n--- {name.upper()} OUTPUT ---\n")
                    log_file.write(
                        (specialist_outputs.get(name) or f"{name} was not called.")
                        + "\n"
                    )
                log_file.write("\n--- CAMPAIGN MANAGER SUMMARY ---\n")
                log_file.write(
                    (manager_output or "No summary from campaign manager.") + "\n"
                )

            print("Saved to campaign_team_log.txt")

    except KeyboardInterrupt:
        print("\n\nExecution interrupted.")

    finally:
        await runner.close()


# -----------------------------------
# Start application
# -----------------------------------

if __name__ == "__main__":
    asyncio.run(main())
