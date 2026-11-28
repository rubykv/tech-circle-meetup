# tools-demo

A minimal example of **tool use** (function calling) with the Groq API: a weather lookup tool that the model decides when and how to call.

## How it works

1. We describe a `get_weather` function to the model (name, description, JSON parameter schema) alongside the user's message.
2. If the model decides it needs the tool, the response includes a `tool_calls` entry with the function name and arguments — the model does **not** run any code itself.
3. The script runs the real `get_weather()` Python function locally with those arguments.
4. The result is sent back as a `role: "tool"` message, and the loop repeats until the model replies with a final text answer.

Weather data is a small hardcoded mock (San Francisco, New York, London, Tokyo) so the demo needs no external weather API — just a Groq API key.

## Prerequisites

- Python 3.9+
- A Groq API key from https://console.groq.com/keys

## Install dependencies

```bash
pip install -r requirements.txt
```

## Configure

Set your key as an environment variable:

```bash
export GROQ_API_KEY=gsk_...
```

## Run

```bash
python weather_tool.py
```

Then ask things like:

```
You: What's the weather in Tokyo?
You: Is it warmer in New York or London right now?
You: bye
```

The console prints each step — `[tool_call]` when the model requests the tool and `[tool_result]` when the local function responds — so you can see the back-and-forth between the model and your code.

## Same demo, with the tool behind an MCP server

`weather_tool.py` defines the tool schema and runs the function inside the same script. The MCP version splits that out:

| File | Role |
|---|---|
| `weather_mcp_server.py` | MCP server that exposes `get_weather`. It has no LLM code; the schema comes from the function's type hints and docstring. |
| `weather_mcp_client.py` | The same Groq loop, but it gets the tool list from the server (`tools/list`) and sends each tool call to the server (`tools/call`). |

The flow becomes: **user → client → Groq (returns `tool_calls`) → client → MCP server (runs the tool) → client → Groq → final answer.** The model still never runs anything; the only change is *where* the tool lives and how the client finds it.

```bash
pip install -r requirements.txt
export GROQ_API_KEY=gsk_...
python weather_mcp_client.py   # starts weather_mcp_server.py itself, over stdio
```

Because the server speaks standard MCP, any MCP client can use it unchanged, e.g. Claude Code:

```bash
claude mcp add weather -- python /absolute/path/to/weather_mcp_server.py
```
