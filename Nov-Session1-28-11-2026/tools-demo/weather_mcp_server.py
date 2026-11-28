"""
The same get_weather tool as weather_tool.py, but served by an MCP server
instead of living inside the client script.

The server knows nothing about Groq or any LLM. It only advertises its tools
(name, description, JSON schema built from the type hints and docstring) and
runs them when a client asks. Run it on its own with:

    python weather_mcp_server.py

It speaks MCP over stdio, so normally a client (weather_mcp_client.py,
Claude Desktop, Claude Code, ...) launches it as a subprocess.
"""

import json
import sys
from typing import Literal

from mcp.server.mcpserver import MCPServer

mcp = MCPServer("weather")

MOCK_WEATHER = {
    "san francisco": {"condition": "foggy", "temp_f": 58},
    "new york": {"condition": "sunny", "temp_f": 72},
    "london": {"condition": "rainy", "temp_f": 52},
    "tokyo": {"condition": "clear", "temp_f": 68},
}


@mcp.tool()
def get_weather(city: str, unit: Literal["fahrenheit", "celsius"] = "fahrenheit") -> str:
    """Get the current weather for a city.

    Args:
        city: City name, e.g. 'San Francisco'
        unit: Temperature unit to report in, 'fahrenheit' or 'celsius'. Defaults to fahrenheit.
    """
    # stdout carries the MCP protocol, so server-side logging must go to stderr.
    print(f"  [mcp server] get_weather(city={city!r}, unit={unit!r})", file=sys.stderr)

    data = MOCK_WEATHER.get(city.lower())
    if data is None:
        return json.dumps({"error": f"No weather data for '{city}'"})

    temp_f = data["temp_f"]
    temp = temp_f if unit == "fahrenheit" else round((temp_f - 32) * 5 / 9)
    return json.dumps(
        {"city": city, "condition": data["condition"], "temperature": temp, "unit": unit}
    )


if __name__ == "__main__":
    mcp.run(transport="stdio")
