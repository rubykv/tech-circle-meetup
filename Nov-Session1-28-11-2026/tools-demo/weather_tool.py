"""
Demo: how tool calling works when talking to the Groq API.

The model never executes the tool itself — it responds with a `tool_calls`
entry naming the function and its arguments. This script runs that function
locally, sends the result back as a `tool` message, and loops until the
model has a final answer.
"""

import json
import os

from groq import Groq

# Read the Groq API key from the environment. Get one at https://console.groq.com/keys
#   export GROQ_API_KEY=gsk_...
GROQ_API_KEY = os.environ.get("GROQ_API_KEY")

MODEL = "openai/gpt-oss-120b"

# A tiny mock weather "database" so the demo runs with no external weather API.
MOCK_WEATHER = {
    "san francisco": {"condition": "foggy", "temp_f": 58},
    "new york": {"condition": "sunny", "temp_f": 72},
    "london": {"condition": "rainy", "temp_f": 52},
    "tokyo": {"condition": "clear", "temp_f": 68},
}

WEATHER_TOOL = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": "Get the current weather for a city.",
        "parameters": {
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": "City name, e.g. 'San Francisco'",
                },
                "unit": {
                    "type": "string",
                    "enum": ["fahrenheit", "celsius"],
                    "description": "Temperature unit to report in. Defaults to fahrenheit.",
                },
            },
            "required": ["city"],
        },
    },
}


def get_weather(city: str, unit: str = "fahrenheit") -> str:
    """The actual tool implementation — plain Python, no LLM involved."""
    data = MOCK_WEATHER.get(city.lower())
    if data is None:
        return json.dumps({"error": f"No weather data for '{city}'"})

    temp_f = data["temp_f"]
    temp = temp_f if unit == "fahrenheit" else round((temp_f - 32) * 5 / 9)
    return json.dumps(
        {"city": city, "condition": data["condition"], "temperature": temp, "unit": unit}
    )


def run_tool(name: str, tool_args: dict) -> str:
    if name == "get_weather":
        return get_weather(**tool_args)
    return json.dumps({"error": f"Unknown tool '{name}'"})


def log_step(step: str, detail: str = "") -> None:
    """Narrate each step of the loop for a live demo audience."""
    line = f"  >> {step}"
    if detail:
        line += f": {detail}"
    print(line)


def ask(client: Groq, user_message: str) -> str:
    messages = [{"role": "user", "content": user_message}]
    round_num = 0

    while True:
        round_num += 1
        print(f"\n--- round {round_num} ---")

        log_step("Calling Groq LLM", f"model={MODEL}, messages_in_history={len(messages)}")
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=[WEATHER_TOOL],
            tool_choice="auto",
        )
        message = response.choices[0].message
        log_step("LLM responded", f"finish_reason={response.choices[0].finish_reason}")

        if message.content:
            log_step("Response includes text content")
            print(f"[groq says] {message.content}")

        if not message.tool_calls:
            log_step("No tool calls in response — this is the final answer")
            return message.content

        log_step(
            "Response includes tool_calls",
            f"{len(message.tool_calls)} call(s) requested",
        )

        # Model asked for one or more tools — append its turn, then run each.
        messages.append(
            {
                "role": "assistant",
                "content": message.content,
                "tool_calls": [tc.model_dump() for tc in message.tool_calls],
            }
        )

        for i, tool_call in enumerate(message.tool_calls, start=1):
            name = tool_call.function.name
            args = json.loads(tool_call.function.arguments)
            log_step(
                f"Tool call {i}/{len(message.tool_calls)} requested by the LLM",
                f"{name}({args})",
            )

            log_step("Executing tool locally (no LLM involved)", name)
            result = run_tool(name, args)
            log_step("Tool execution finished", result)

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result,
                }
            )
            log_step("Queued tool result to send back to the LLM", f"tool_call_id={tool_call.id}")

        log_step("All tool results collected — calling the LLM again with results")


def main():
    client = Groq(api_key=GROQ_API_KEY)

    print("Weather tool-calling demo. Ask about the weather (type 'bye' to quit).")
    print("Known cities: San Francisco, New York, London, Tokyo\n")

    while True:
        user_message = input("You: ").strip()
        if not user_message:
            continue
        if user_message.lower() == "bye":
            break
        print(f"\n===== New request: \"{user_message}\" =====")
        answer = ask(client, user_message)
        print("\n===== Final answer =====")
        print(f"Groq: {answer}\n")


if __name__ == "__main__":
    if not GROQ_API_KEY:
        raise SystemExit("Set the GROQ_API_KEY environment variable before running this script.")
    main()
