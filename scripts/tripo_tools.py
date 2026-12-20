import argparse
import json
from pathlib import Path

from three_d_generator.integrations.tripo import start_session
from three_d_generator.paths import PROJECT_ROOT

parser = argparse.ArgumentParser(description="Dump the live Tripo Studio MCP tool schemas. Read-only, costs no credits.")
parser.add_argument("-o", "--output", default=str(PROJECT_ROOT / "docs" / "tripo-tools.json"), help="Path of the output JSON file.")
args = parser.parse_args()

session = start_session()
tools = [item["tool"] for item in session.info()["backend_tools_by_server"]]
session.close()

output = Path(args.output)
output.parent.mkdir(parents=True, exist_ok=True)
output.write_text(json.dumps(sorted(tools, key=lambda tool: tool["name"]), indent=4, ensure_ascii=False), encoding="utf-8")
print(f"{len(tools)} tools saved to {output}")
