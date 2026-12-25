<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="Gaea MCP — build Gaea 3 terrain from your MCP client on Windows">
</p>

<p align="center">
  <strong><a href="https://github.com/senkatto/gaea-mcp/releases/latest/download/GaeaMCP-Windows.zip">Download for Windows</a></strong> · <a href="#quick-start">Quick start</a> · <a href="#tools">Tools</a> · <a href="./README.ru.md">Русский</a>
</p>

**Gaea MCP** lets an AI assistant create a Gaea 3 node graph, edit a saved `.terrain` file, run a local Swarm build and show you the result. Each revision gets its own file, so you can compare two landscapes without losing the original.

<p align="center">
  <a href="./assets/readme/plan.webp"><img src="./assets/readme/plan.webp" width="36.6%" alt="Gaea plan view of the summer valley, with two channels meeting below the ridge"></a>
  <a href="./assets/readme/valley.webp"><img src="./assets/readme/valley.webp" width="61.6%" alt="Oblique Blender render of the same valley using the exported height and color maps"></a>
</p>

**Summer valley** · 5 × 5 km · 2048 × 2048<br>
The river follows a hand-drawn route. We prepared the channel masks and vegetation textures separately, then assembled and built the graph with Gaea MCP. The left image is the Gaea output. The right is a Blender render with added canopy relief.

## Quick start

You need Windows, a local **Gaea 3** installation with its examples, and a client that can launch [MCP servers over stdio](https://modelcontextprotocol.io/specification/latest/basic/transports). Install [uv](https://docs.astral.sh/uv/getting-started/installation/) or [Python 3.11–3.14](https://www.python.org/downloads/windows/). Setup downloads the Python dependencies.

1. Extract the [Windows ZIP](https://github.com/senkatto/gaea-mcp/releases/latest/download/GaeaMCP-Windows.zip) to a permanent, writable folder. If Gaea is outside `C:\Program Files\QuadSpinner\Gaea 3`, put the path to the folder containing `Gaea.exe` on one line in `gaea-dir.txt` next to `setup.cmd`.
2. Run **`setup.cmd`**. It creates a local `.venv`, connects to the server and checks a temporary graph. Look for **`MCP OK: 6 tools`**.
3. Add the generated entry to your client, keeping any existing servers. Reload the client.

- **JSON clients** — Merge the `gaea` entry from `mcp.json` into the existing `mcpServers` object.
- **Codex** — Copy the `[mcp_servers.gaea]` section from `codex.toml` into `~/.codex/config.toml`.
- **Custom harnesses** — Launch the `command` in `mcp.json` with its `args` array over stdio. Allow 930 seconds for long builds.

The two files are **local configuration examples**. Setup leaves your client settings untouched. If you move the folder, rerun setup and update the paths in your client.

> [!TIP]
> ### ⚡ Or just ask your AI agent to install Gaea MCP for you
>
> Copy this prompt into an agent that can run commands on your Windows PC.
>
> ```text
> Install Gaea MCP from https://github.com/senkatto/gaea-mcp
> using the latest Windows release. Add it to this MCP client
> without changing my other servers. Verify that setup finds
> all six tools and tell me if I need to restart the client.
> ```

## First terrain

Try this prompt in a client with access to your local server.

> Use gaea_catalog to check the Mountain and Erosion2 ports. Connect Mountain to Erosion2 and save a new terrain in my project folder. Export Out and Flow at 512 × 512. Show both previews and tell me where the files are.

Swarm builds require an edition with command-line automation. You can test the entire path from PowerShell in the extracted folder. The check builds a 256 × 256 mountain, compares the R16 and PNG16 samples, verifies the preview and removes the temporary project.

```powershell
.\.venv\Scripts\python check.py --build
```

## Tools

| Tool | What it does |
| --- | --- |
| `gaea_catalog` | Discover local examples, supported node types, ports and suggested scalar parameters. |
| `gaea_inspect` | Read a saved graph, its connections, exposed variables and export settings. |
| `gaea_save` | Create a graph or change parameters, connections and exports in a new revision. |
| `gaea_build` | Run Swarm in a new output folder, check its report and return export paths. |
| `gaea_preview` | Send a PNG or TIFF preview up to 1024 px to an image-capable client. |
| `gaea_open` | Open a saved project through the Windows application associated with `.terrain`. |

<details>
<summary><strong>Example tool arguments for a mountain and a flow mask</strong></summary>

Use a new absolute destination on your PC. Pass this object to <code>gaea_save</code>.

```json
{
  "destination": "C:/Terrain/Ridge-01.terrain",
  "resolution": 512,
  "changes": [
    {"id": 1, "type": "Mountain", "params": {"Seed": 31}},
    {"id": 2, "type": "Erosion2", "inputs": {"In": "1.Out"}}
  ],
  "exports": [
    {"node": 2, "name": "Ridge", "ports": ["Out", "Flow"]}
  ]
}
```

Pass <code>{"project":"C:/Terrain/Ridge-01.terrain"}</code> to <code>gaea_build</code>. Use the returned <code>png16</code> paths with <code>gaea_preview</code>.

</details>

## Before you build

- **Save in Gaea first.** The server reads files on disk. It cannot see unsaved changes in an editor window.
- **Use trusted projects and absolute local paths.** The server runs with your Windows account's file access. It supports single-terrain projects, standard builds and marked output ports. Custom runtime actions and dedicated export nodes are outside this workflow.
- **Keep the full-resolution maps.** For heights and masks the default export is unsigned R16. The server also writes a grayscale PNG16 with the same samples. Chat previews are for inspection.
- **Check your version.** Tested on Windows with Gaea 3.0.0.3000, Python 3.11 and 3.14. Node availability depends on the examples installed with Gaea.

## Gaea and licensing

Independent project by [senkatto](https://github.com/senkatto). QuadSpinner does not sponsor or endorse this integration. Gaea, its examples and license keys are supplied separately. The server works with [saved terrain files and the documented CLI](https://quadspinner.com/features/all). See [Gaea’s automation terms](https://www.quadspinner.com/license) and [EULA §4.3](https://www.quadspinner.com/PDF/Gaea3-2026-12.pdf#page=4) before using or distributing an integration. Methods outside the authorized interfaces require prior written permission.

Assets created with QuadSpinner Gaea.
