"""
Demo: the same Groq tool-calling loop as weather_tool.py, but the tool lives
in an MCP server (weather_mcp_server.py) instead of in this script.

What changes compared with weather_tool.py:
  1. No hand-written WEATHER_TOOL schema: we ask the MCP server for its tools
     (`list_tools`) and convert each one into Groq's function-tool format.
  2. No local run_tool(): when the model requests a tool, we forward the call
     to the server (`call_tool`) and send its result back to the model.

What stays the same: the model still never runs anything. It returns
`tool_calls`, this client executes them (now via MCP), and we loop until the
model gives a final answer.

Run:
    export GROQ_API_KEY=gsk_...
    python weather_mcp_client.py
"""

import asyncio
import json
import os
import sys

from groq import Groq
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

MODEL = "openai/gpt-oss-120b"

# How to launch the MCP server. stdio = start it as a subprocess and talk over
# its stdin/stdout. Swap this for an HTTP transport to reach a remote server.
SERVER = StdioServerParameters(
    command=sys.executable,
    args=[os.path.join(os.path.dirname(os.path.abspath(__file__)), "weather_mcp_server.py")],
)


def log_step(step: str, detail: str = "") -> None:
    line = f"  >> {step}"
    if detail:
        line += f": {detail}"
    print(line)


def mcp_tool_to_groq(tool) -> dict:
    """MCP already describes tools with a JSON schema, so this is a re-wrap."""
    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description or "",
            "parameters": tool.input_schema,
        },
    }


async def run_tool(session: ClientSession, name: str, tool_args: dict) -> str:
    """Forward the model's tool call to the MCP server and return its text output."""
    result = await session.call_tool(name, tool_args)
    text = "\n".join(c.text for c in result.content if getattr(c, "type", None) == "text")
    if result.is_error:
        return json.dumps({"error": text or f"Tool '{name}' failed"})
    return text


async def ask(client: Groq, session: ClientSession, tools: list, user_message: str) -> str:
    messages = [{"role": "user", "content": user_message}]
    round_num = 0

    while True:
        round_num += 1
        print(f"\n--- round {round_num} ---")

        log_step("Calling Groq LLM", f"model={MODEL}, messages_in_history={len(messages)}")
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=tools,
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

        log_step("Response includes tool_calls", f"{len(message.tool_calls)} call(s) requested")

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

            log_step("Sending tools/call to the MCP server (no LLM involved)", name)
            result = await run_tool(session, name, args)
            log_step("MCP server returned", result)

            messages.append({"role": "tool", "tool_call_id": tool_call.id, "content": result})
            log_step("Queued tool result to send back to the LLM", f"tool_call_id={tool_call.id}")

        log_step("All tool results collected — calling the LLM again with results")


async def main():
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise SystemExit("Set the GROQ_API_KEY environment variable before running this script.")
    client = Groq(api_key=api_key)

    log_step("Starting MCP server over stdio", " ".join([SERVER.command, *SERVER.args]))
    async with stdio_client(SERVER) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            log_step("MCP handshake done (initialize)")

            listed = await session.list_tools()
            tools = [mcp_tool_to_groq(t) for t in listed.tools]
            log_step("Discovered tools via tools/list", ", ".join(t.name for t in listed.tools))

            print("\nWeather MCP demo. Ask about the weather (type 'bye' to quit).")
            print("Known cities: San Francisco, New York, London, Tokyo\n")

            while True:
                user_message = (await asyncio.to_thread(input, "You: ")).strip()
                if not user_message:
                    continue
                if user_message.lower() == "bye":
                    break
                print(f"\n===== New request: \"{user_message}\" =====")
                answer = await ask(client, session, tools, user_message)
                print("\n===== Final answer =====")
                print(f"Groq: {answer}\n")


if __name__ == "__main__":
    asyncio.run(main())
