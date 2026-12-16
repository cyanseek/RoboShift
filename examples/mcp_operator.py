"""Exercise the real stdio protocol, arm and cart cameras and raw inspection images."""
import asyncio
import base64
import json
from io import BytesIO
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PIL import Image
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import numpy as np

from roboshift.operators import Operator
from receiver.vision import inspect_rgb


def frame(item, kind):
    assert item.type == "image" and item.mimeType == "image/"+kind
    with Image.open(BytesIO(base64.b64decode(item.data))) as image:
        return np.asarray(image.convert("RGB"))


async def operate(out):
    params = StdioServerParameters(command=sys.executable, args=[
        "-m", "roboshift", "mcp", "--raw", "--out", str(out)])
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as agent:
            ack = await agent.initialize()
            print("Negotiated",ack.protocolVersion)
            names = {t.name for t in (await agent.list_tools()).tools}
            assert names == {"shift_observe","shift_camera","shift_act"}
            op = Operator()
            for key in ("arm", "courier"):
                response = await agent.call_tool("shift_camera", {"view":key})
                print(key, frame(response.content[0],"jpeg").shape)
            before = await agent.call_tool("shift_observe",{})
            obs = json.loads(before.content[0].text)["observation"]
            seen = 0
            while not obs["ended"]:
                response = await agent.call_tool("shift_act", {"command":op(obs),"revision":obs["revision"]})
                assert not response.isError
                obs = json.loads(response.content[0].text)
                if obs["last"]["status"] == "inspection":
                    assert obs["last"]["view"] == "image"
                    fresh = await agent.call_tool("shift_observe",{})
                    assert json.loads(fresh.content[0].text)["observation"] == obs
                    rgb = frame(response.content[1],"png")
                    assert np.array_equal(rgb,frame(fresh.content[1],"png"))
                    obs["last"]["view"] = inspect_rgb(rgb)
                    seen += 1
            assert seen == 3
    score = json.loads(out.read_bytes())["score"]
    assert score["verified"] and score["actions"] == 24
    print("3 inspections, 2 orders,", score["actions"],"actions, verified")


if __name__ == "__main__":
    with TemporaryDirectory() as folder:
        asyncio.run(operate(Path(folder)/"proof.json"))
