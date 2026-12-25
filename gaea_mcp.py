"""Local Gaea 3 tools. Only public terrain files, bundled reference and command line."""
import io
import json
import os
import re
import subprocess
import uuid
from datetime import datetime, timezone
from functools import cache
from graphlib import TopologicalSorter
from itertools import count
from pathlib import Path
from typing import Literal

from mcp.server.fastmcp import FastMCP, Image
from PIL import Image as Raster
from pydantic import BaseModel, ConfigDict, Field

override = Path(__file__).with_name("gaea-dir.txt")
GAEA = (Path(override.read_text(encoding="utf-8-sig").strip().strip('"')) if override.is_file()
        else Path(os.environ.get("ProgramW6432") or os.environ.get("ProgramFiles", "C:/Program Files")) / "QuadSpinner/Gaea 3")
if not GAEA.is_absolute():
    raise ValueError("gaea-dir.txt must contain an absolute path to the Gaea 3 installation")
RES = GAEA / "Resources"
BASE = RES / "Examples/Landscape/RealisticMountain.terrain"
SWARM = GAEA / "Gaea.Swarm.exe"
SIZES = Literal[256, 512, 1024, 2048, 4096, 8192]
mcp = FastMCP("Gaea 3", instructions="Use local absolute paths. Save a new revision, build it, then review the exported images. Never assume an unsaved GUI graph is accessible.")


def local(path, suffix=None):
    p = Path(path)
    if not p.is_absolute() or p.drive.startswith("\\\\") or ":" in str(p)[2:]:
        raise ValueError("Provide an absolute local Windows path")
    p = p.resolve()
    if suffix and p.suffix.lower() != suffix:
        raise ValueError(f"Expected {suffix}")
    return p


def read(path):
    doc = json.loads(path.read_text(encoding="utf-8-sig"))
    assets = doc["Assets"]["$values"]
    metadata = doc["Metadata"]
    if len(assets) != 1 or not (metadata.get("ModifiedVersion") or metadata.get("Version", "")).startswith("3."):
        raise ValueError("Save a single-terrain project in Gaea 3 first")
    return doc, assets[0]


def nodes(asset):
    return {n["Id"]: n for n in asset["Terrain"]["Nodes"].values() if isinstance(n, dict)}


def kind(n):
    return n["$type"].split(",")[0].split(".")[-1]


def ports(n, direction):
    return {p["Name"]: p for p in n["Ports"]["$values"] if direction in p["Type"].split(",")[0]}


def params(n):
    return {k: v for k, v in n.items() if not k.startswith("$") and k not in
            ("Id", "Name", "Version", "NodeSize", "PortCount") and isinstance(v, (int, float, str))}


@cache
def library():
    samples, examples, controls = {}, [], {}
    for path in sorted(RES.rglob("*.terrain")):
        try:
            _, a = read(path)
        except (ValueError, KeyError):
            continue
        if "Examples" in path.parts:
            examples.append(str(path))
        for n in nodes(a).values():
            if kind(n) not in {"Export", "Draw"}:
                samples.setdefault(kind(n), n)
    for entry in json.loads((RES / "Documentation/Help.json").read_text(encoding="utf-8-sig")):
        fields = controls.setdefault(entry["Name"], {})
        for item in entry.get("Flubs", []):
            t = item.get("Type")
            if t in ("Single", "Boolean", "Int32", "String", "Guid", "Enum"):
                name = item["Name"].replace(" ", "")
                fields.setdefault(name, [v["Name"] for v in item["Flubs"]] if t == "Enum" else t)
    return samples, examples, controls


@mcp.tool()
def gaea_catalog(node_type: str = "") -> dict:
    """List local templates and available node types. Pass one exact type for ports and suggested scalar parameters from Gaea Help. Some UI labels can differ from serialization keys."""
    samples, examples, controls = library()
    if not node_type:
        return {"types": sorted(samples), "examples": examples, "swarm": str(SWARM)}
    n = samples[node_type]
    return {"type": node_type, "inputs": {k: p["Type"] for k, p in ports(n, "In").items()},
            "outputs": list(ports(n, "Out")), "controls": controls.get(node_type, {}),
            "example_values": params(n)}


@mcp.tool()
def gaea_inspect(project: str) -> dict:
    """Read a saved .terrain, its node IDs, settings, connections, variables and exports."""
    _, a = read(local(project, ".terrain"))
    graph = []
    for n in nodes(a).values():
        links = {k: f"{r['From']}.{r['FromPort']}" for k, p in ports(n, "In").items() if (r := p.get("Record"))}
        graph.append({"id": n["Id"], "type": kind(n), "name": n["Name"], "params": params(n),
                      "inputs": links, "ports": list(ports(n, "Out")),
                      "export": n.get("SaveDefinition", {}).get("Format"),
                      "export_ports": [k for k, p in ports(n, "Out").items() if p.get("IsExporting")]})
    return {"nodes": graph, "width": a["Terrain"]["Width"], "height": a["Terrain"]["Height"],
            "resolution": a["BuildDefinition"]["Sizing"]["Resolution"],
            "variables": {k: v.get("Value") for k, v in a["Automation"]["Variables"].items() if isinstance(v, dict)}}


class Node(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: int = Field(gt=0, le=2147483647)
    type: str | None = None
    params: dict[str, int | float | str | bool] = {}
    inputs: dict[str, str | None] = {}


class Export(BaseModel):
    model_config = ConfigDict(extra="forbid")
    node: int
    name: str = Field(pattern=r"^[\w-]{1,64}$")
    ports: list[str] = Field(default=["Out"], min_length=1)
    format: Literal["UshortRaw16", "FloatRaw32", "PNG8", "TIFF16", "EXR"] = "UshortRaw16"


def make_node(spec, uid):
    sample = library()[0][spec.type]
    ref = uid()
    n = {"$id": ref, "$type": sample["$type"], "Id": spec.id, "Name": spec.type,
         "Directives": [], "Ports": {"$id": uid(), "$values": []}, "Modifiers": {"$id": uid(), "$values": []}}
    for k in ("Version", "PortCount", "CLUT", "LibraryItem"):
        if k in sample:
            n[k] = sample[k]
    for p in sample["Ports"]["$values"]:
        n["Ports"]["$values"].append({"$id": uid(), "Name": p["Name"], "Type": p["Type"],
            "DisplayName": p.get("DisplayName", p["Name"]), "Parent": {"$ref": ref}})
    return n


def set_params(node, values):
    samples, _, controls = library()
    fields = controls.get(kind(node), {})
    known = params(samples.get(kind(node), node)) | params(node)
    for k, v in values.items():
        t = fields.get(k)
        if t is None and k not in known:
            raise ValueError(f"Unknown parameter {kind(node)}.{k}. Check gaea_catalog.")
        if isinstance(t, list) and v not in t:
            raise ValueError(f"{k} must be one of {t}")
        if isinstance(t, str) and type(v) not in {"Boolean": (bool,), "Single": (int, float),
                "Int32": (int,), "String": (str,), "Guid": (str,)}[t]:
            raise ValueError(f"{k} expects {t}")
        node[k] = v


def layout(graph, added, uid):
    parents = {i: set() for i in graph}
    for i, n in graph.items():
        for p in ports(n, "In").values():
            r = p.get("Record")
            if r:
                if r["From"] not in graph or r["FromPort"] not in ports(graph[r["From"]], "Out"):
                    raise ValueError(f"Invalid source for {i}.{p['Name']}")
                parents[i].add(r["From"])
            elif "Required" in p["Type"] and i in added:
                raise ValueError(f"Missing input {i}.{p['Name']}")
    placed = [n["Position"] for i, n in graph.items() if i not in added]
    for i in TopologicalSorter(parents).static_order():
        if i in added:
            x = max((graph[j]["Position"]["X"] + 300 for j in parents[i]), default=26300)
            y = 25980
            while any(abs(p["X"] - x) < 280 and abs(p["Y"] - y) < 200 for p in placed):
                y += 240
            graph[i]["Position"] = {"$id": uid(), "X": x, "Y": y}
            placed.append(graph[i]["Position"])


def set_exports(graph, exports, uid):
    if len({s.node for s in exports}) != len(exports) or len({s.name.lower() for s in exports}) != len(exports):
        raise ValueError("Use one export per node and distinct names")
    for n in graph.values():
        n.pop("SaveDefinition", None)
        for p in n["Ports"]["$values"]:
            p.pop("IsExporting", None)
    for s in exports:
        n = graph[s.node]
        n["SaveDefinition"] = {"$id": uid(), "Node": s.node, "Filename": s.name, "Format": s.format,
                               "IsEnabled": True, "DisabledInProfiles": {"$id": uid(), "$values": []}}
        for key in s.ports:
            ports(n, "Out")[key]["IsExporting"] = True


@mcp.tool()
def gaea_save(destination: str, changes: list[Node], source: str | None = None,
              exports: list[Export] | None = None, resolution: SIZES | None = None) -> dict:
    """Create a new .terrain or save an edited copy of source. Use unique positive integer IDs. Set type for new nodes. inputs maps each destination port to 'sourceID.port' or null to unlink. Example changes: [{"id":1,"type":"Mountain","params":{"Seed":512}},{"id":2,"type":"Erosion2","inputs":{"In":"1.Out"}}]. Providing exports replaces all existing export marks, e.g. [{"node":2,"name":"Terrain","ports":["Out","Flow"]}]. Use UshortRaw16 for height and masks, PNG8 for color. Never overwrites."""
    dest = local(destination, ".terrain")
    doc, a = read(local(source, ".terrain") if source else BASE)
    terrain = a["Terrain"]
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ")
    if not source:
        terrain["Nodes"] = {"$id": terrain["Nodes"]["$id"]}
        doc["Metadata"]["DateCreated"] = now
        doc["Metadata"].pop("DateLastBuilt", None)
        doc["Metadata"].pop("Edition", None)
    doc["Metadata"]["DateLastSaved"] = now
    doc["Id"], terrain["Id"] = uuid.uuid4().hex[:8], str(uuid.uuid4())
    seq = count(1 + max(map(int, re.findall(r'"\$id": "(\d+)"', json.dumps(doc)))))

    def uid():
        return str(next(seq))

    graph = nodes(a)
    added = set()
    if len({s.id for s in changes}) != len(changes):
        raise ValueError("Duplicate node IDs")
    for spec in changes:
        if spec.id not in graph:
            if not spec.type:
                raise ValueError(f"Node {spec.id} needs a type")
            graph[spec.id] = terrain["Nodes"][str(spec.id)] = make_node(spec, uid)
            added.add(spec.id)
        node = graph[spec.id]
        if spec.type and kind(node) != spec.type:
            raise ValueError(f"ID {spec.id} belongs to {kind(node)}")
        set_params(node, spec.params)
        for key, link in spec.inputs.items():
            p = ports(node, "In")[key]
            if link is None:
                if "Required" in p["Type"]:
                    raise ValueError(f"Cannot disconnect required input {key}")
                p.pop("Record", None)
            else:
                start, out = link.split(".", 1)
                p["Record"] = {"$id": uid(), "From": int(start), "To": spec.id,
                               "FromPort": out, "ToPort": key, "IsValid": True}
    if not graph:
        raise ValueError("Empty graph")
    layout(graph, added, uid)
    if not source:
        width = max(n["Position"]["X"] for n in graph.values()) - 25900
        terrain["GraphTabs"]["$values"][0]["ZoomFactor"] = min(0.8, 950 / width)
    if added:
        a["State"]["SelectedNode"] = changes[-1].id
    if exports is not None:
        set_exports(graph, exports, uid)
    if resolution or not source:
        a["BuildDefinition"]["Sizing"]["Resolution"] = resolution or 1024
    data = json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=2)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("x", encoding="utf-8") as file:
        file.write(data)
    return {"project": str(dest), "nodes": len(graph), "new_ids": sorted(added)}


def check_file(path, size):
    info = {"path": str(path), "bytes": path.stat().st_size}
    ext = path.suffix.lower()
    if ext in (".r16", ".r32"):
        if info["bytes"] != size * size * (2 if ext == ".r16" else 4):
            raise ValueError(f"Invalid raw dimensions in {path}")
        if ext == ".r16":
            # Encode the original unsigned samples directly. Gaea 3.0.0.3000 can write 8-bit RGB under PNG16.
            raw = Raster.frombytes("I;16", (size, size), path.read_bytes())
            dest = path.with_suffix(".png")
            with dest.open("xb") as file:
                raw.save(file, format="PNG", compress_level=2)
            info.update(png16=str(dest), value_range=raw.getextrema())
    elif ext in (".png", ".tif"):
        with Raster.open(path) as image:
            info.update(mode=image.mode, size=image.size)
            image.verify()
    if not info["bytes"]:
        raise ValueError(f"Empty export {path}")
    return info


@mcp.tool()
def gaea_build(project: str, resolution: SIZES | None = None, output_dir: str | None = None) -> dict:
    """Build a trusted local standard project via Swarm in a new directory. No embedded scripts, custom output nodes or overwrites. Returns validated export paths, including grayscale PNG16 companions for R16 files. Start with 512 or 1024."""
    src = local(project, ".terrain")
    doc, a = read(src)
    build = a["BuildDefinition"]
    if build["Mode"]["Type"] != "Standard" or set(build["Runtime"]) - {"$id"}:
        raise ValueError("Use a standard build without custom runtime actions")
    names = set()
    expected = 0
    for n in nodes(a).values():
        if kind(n) in ("Export", "Mesher", "Unreal"):
            raise ValueError("Use marked output ports instead of dedicated file writers")
        save = n.get("SaveDefinition")
        if save and save.get("IsEnabled"):
            name = save["Filename"]
            if not re.fullmatch(r"[\w -]+", name) or name.lower() in names:
                raise ValueError("Export names must be distinct plain filenames")
            names.add(name.lower())
            expected += sum(bool(p.get("IsExporting")) for p in ports(n, "Out").values())
    if not expected:
        raise ValueError("No marked output ports. Set exports with gaea_save first.")
    size = resolution or build["Sizing"]["Resolution"]
    out = local(output_dir) if output_dir else src.parent / (src.stem + "_" + uuid.uuid4().hex[:8])
    out.mkdir(parents=True, exist_ok=False)
    # This Swarm version may prefer the saved destination over --BuildPath.
    build["Output"]["Destination"] = str(out)
    build["Sizing"]["Resolution"] = size
    tmp = out / (src.stem + ".terrain")
    tmp.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    try:
        proc = subprocess.run([str(SWARM), "--Filename", str(tmp), "--Resolution", str(size),
                               "--BuildPath", str(out)], cwd=out, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=900,
                              creationflags=subprocess.CREATE_NO_WINDOW)
    finally:
        tmp.unlink(missing_ok=True)
    report_path = out / "report.txt"
    report = report_path.read_text(encoding="utf-8-sig") if report_path.exists() else ""
    fields = dict(line.split(": ", 1) for line in report.splitlines() if ": " in line)
    files = sorted(p for p in out.rglob("*") if p.is_file() and p.suffix.lower() in
                   {".r16", ".r32", ".png", ".tif", ".exr", ".jpg", ".raw"})
    if (proc.returncode or fields.get("Result") != "Success" or fields.get("Node failure events") != "0"
            or fields.get("Resolution") != str(size) or len(files) < expected
            or int(fields.get("Export completion events", 0)) < expected):
        raise RuntimeError(f"Swarm exit {proc.returncode}, exports {len(files)}/{expected}. "
                           + proc.stdout.decode("utf-8", "replace")[-1500:] + report[-600:])
    return {"project": str(src), "resolution": size, "duration": fields.get("Duration"),
            "report": str(report_path), "exports": [check_file(p, size) for p in files]}


@mcp.tool()
def gaea_preview(path: str) -> Image:
    """View an exported PNG or TIFF in chat at up to 1024 px. Use a Render or Shade node to see relief."""
    src = local(path)
    if src.suffix.lower() not in (".png", ".tif", ".tiff"):
        raise ValueError("Use the PNG companion for R16")
    buf = io.BytesIO()
    with Raster.open(src) as image:
        if image.mode.startswith("I;16"):
            image = image.convert("I").point(lambda x: x / 257).convert("L")
        image.thumbnail((1024, 1024))
        image.save(buf, format="PNG")
    return Image(data=buf.getvalue(), format="png")


@mcp.tool()
def gaea_open(project: str) -> dict:
    """Request opening a saved project in Gaea 3. Only call when the user wants an editor window."""
    src = local(project, ".terrain")
    read(src)
    # Let the desktop own the interactive window so disconnecting MCP cannot close unsaved work.
    explorer = Path(os.environ.get("SystemRoot", "C:/Windows")) / "explorer.exe"
    subprocess.run([str(explorer), str(src)], stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
    return {"requested": str(src)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
