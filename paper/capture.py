"""Render paper stills from the recorded operator commands on the pinned stack."""
from pathlib import Path
import json
from PIL import Image
import mujoco as mj
from roboshift.env import Shift
from roboshift.scenarios import suite

root=Path(__file__).resolve().parents[1]
out=root/"paper"/"figures"
out.mkdir(exist_ok=True)
data=json.loads((root/"results/operators/desk-a/shift-03.json").read_bytes())
with Shift(suite(9)["second-shift"],"physics") as s:
    for n,event in enumerate(data["transcript"],1):
        result=s.step(event["action"],expected=event["expected"])
        if n==2:
            arm=s.arm
            model=arm._model
            d=mj.MjData(model)
            tick,phase,cmd,qpos,_=arm._trace[len(arm._trace)//2]
            d.qpos[:]=qpos
            d.ctrl[:]=cmd
            d.time=tick
            mj.mj_forward(model,d)
            with mj.Renderer(model,width=768,height=576) as renderer:
                renderer.update_scene(d,camera="side")
                Image.fromarray(renderer.render()).save(out/"lift.png")
        if n in (4,5):
            Image.fromarray(s.cart.image()).save(out/("west.png" if n==4 else "east.png"))
        if n in (8,10):
            Image.fromarray(s._chutes["R1"].image()).save(out/f"check-{n}.png")
    assert s.evidence()["sha256"]==data["sha256"]
    print(data["sha256"])
