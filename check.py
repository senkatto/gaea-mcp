"""Verify the extracted stdio server and write example config files next to it."""
import asyncio
import base64
import io
import json
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

HERE = Path(__file__).resolve().parent
COMMAND = sys.executable
ARGS = ["-I", "-B", str(HERE / "gaea_mcp.py")]
TOOLS = {"gaea_" + name for name in ("catalog", "inspect", "save", "build", "preview", "open")}


async def check():
    params = StdioServerParameters(command=COMMAND, args=ARGS)
    async with stdio_client(params) as (r, w), ClientSession(r, w) as mcp:
        await mcp.initialize()
        found = {tool.name for tool in (await mcp.list_tools()).tools}
        if not TOOLS <= found:
            raise RuntimeError(f"Missing MCP tools: {TOOLS - found}")

        async def call(tool, **kw):
            res = await mcp.call_tool("gaea_" + tool, kw)
            if res.isError:
                raise RuntimeError(res.content[0].text)
            if tool == "preview":
                return base64.b64decode(res.content[0].data)
            return res.structuredContent or json.loads(res.content[0].text)

        catalog = await call("catalog")
        print(f"MCP OK: {len(found)} tools, {len(catalog['types'])} node types.")
        with tempfile.TemporaryDirectory(prefix="Gaea MCP ") as tmp:
            project = str(Path(tmp) / "Check.terrain")
            await call("save", destination=project, changes=[dict(id=1, type="Mountain")],
                       exports=[dict(node=1, name="Height")], resolution=256)
            info = await call("inspect", project=project)
            if info["nodes"][0]["type"] != "Mountain":
                raise RuntimeError("Project read-back failed")
            if "--build" in sys.argv:
                result = await call("build", project=project, resolution=256)
                item = result["exports"][0]
                with Image.open(item["png16"]) as im:
                    if im.size != (256, 256) or im.tobytes() != Path(item["path"]).read_bytes():
                        raise RuntimeError("PNG16 and RAW height data differ")
                with Image.open(io.BytesIO(await call("preview", path=item["png16"]))) as preview:
                    preview.verify()
                print("Swarm OK: 256 x 256, R16, PNG16, preview.")


def examples():
    data = {"mcpServers": {"gaea": {"command": COMMAND, "args": ARGS}}}
    (HERE / "mcp.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    toml = ("[mcp_servers.gaea]\ncommand = " + json.dumps(COMMAND, ensure_ascii=False)
            + "\nargs = " + json.dumps(ARGS, ensure_ascii=False) + "\ntool_timeout_sec = 930\n")
    (HERE / "codex.toml").write_text(toml, encoding="utf-8")
    print("Ready. Use mcp.json or codex.toml from this folder. See README.md.")


if __name__ == "__main__":
    try:
        asyncio.run(check())
    except Exception:
        print("Check the Gaea 3 path, Resources and dependencies. See README.md.", file=sys.stderr)
        raise
    examples()
