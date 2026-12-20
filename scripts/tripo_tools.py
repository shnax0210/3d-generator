import argparse
import json
from pathlib import Path

from mcp_compressor import BackendConfig, CompressedSessionConfig, start_compressed_session

from three_d_generator.tripo import SERVER, SERVERS

parser = argparse.ArgumentParser(description="Dump the live Tripo Studio MCP tool schemas. Read-only, costs no credits.")
parser.add_argument("-o", "--output", default="docs/tripo-tools.json", help="Path of the output JSON file.")
args = parser.parse_args()

server = SERVERS[SERVER]
session = start_compressed_session(
    CompressedSessionConfig(bridge=False),
    [BackendConfig(name=SERVER, command_or_url=server["url"], oauth_app_name=server["oauth_app_name"])],
)
tools = [item["tool"] for item in session.info()["backend_tools_by_server"]]
session.close()

output = Path(args.output)
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(sorted(tools, key=lambda tool: tool["name"]), indent=4, ensure_ascii=False), encoding="utf-8")
print(f"{len(tools)} tools saved to {output}")
