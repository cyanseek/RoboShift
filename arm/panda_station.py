"""Build a six-cell tabletop in memory using the Apache-2.0 Menagerie Panda.

The upstream files stay byte-for-byte unchanged. This task adds a calibrated
camera pair, bins and loose packages, and configures robot gravity compensation,
servo gains and contact materials. See THIRD_PARTY.md.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import xml.etree.ElementTree as ET

import mujoco as mj
import numpy as np

PANDA = Path(__file__).resolve().parent / "panda"
W, H = 768, 576
DT, REPEAT = .002, 10
PERIOD = DT * REPEAT
POINTS = {"S1": (.351, -.174), "S2": (.351, 0.), "S3": (.525, -.174),
          "S4": (.525, 0.), "A": (.351, .174), "B": (.525, .174)}
PALETTE = {"red": ".96 .105 .08 1", "blue": ".045 .265 .98 1",
           "green": ".07 .795 .30 1", "yellow": "1 .80 .055 1"}
COLORS = tuple(PALETTE)
HOME = np.array([.255, -.205, .196])
HEIGHT = .045
VIEW = np.array([.63, 0, 1.06])
AIM = np.array([.412, 0, .012])
FOV = 29.


def numbers(values):
    return " ".join(str(float(x)) for x in values)


def axes(eye, aim):
    back = np.subtract(eye, aim)
    back /= np.linalg.norm(back)
    right = np.cross([0, 0, 1], back)
    right /= np.linalg.norm(right)
    return np.stack((right, np.cross(back, right), back))


def box(parent, name, center, half, color, physical=False, **extra):
    attrs = {} if physical else {"contype": "0", "conaffinity": "0", "mass": "0"}
    return ET.SubElement(parent, "geom", name=name, type="box", pos=numbers(center),
                         size=numbers(half), rgba=color, **attrs, **extra)


def fixture(world, handoff=False):
    if handoff:
        # Physical aperture for both tray elevators. The sliding covers park
        # beneath the thin outboard ledge while the trays are at desk height.
        surface = ".33 .385 .445 1"
        for name, x0, x1, y0, y1, depth in (
            ("main", -.136, .848, -.365, .101, .05),
            ("rear", -.136, .271, .101, .247, .05),
            ("front", .605, .848, .101, .247, .05),
            ("ledge", -.136, .848, .247, .395, .002),
        ):
            box(world, "bench_" + name, ((x0+x1)/2, (y0+y1)/2, -depth/2),
                ((x1-x0)/2, (y1-y0)/2, depth/2), surface, True, solref=".005 1")
    else:
        box(world, "bench", (.356, 0, -.025), (.492, .365, .025), ".33 .385 .445 1",
            True, friction="1 .005 .0002", solref=".005 1")
        box(world, "trim", (.356, 0, -.048), (.495, .368, .012), ".13 .16 .20 1")
    for slot, (x, y) in POINTS.items():
        dispatch = len(slot) == 1
        rim = ".25 .39 .46 1" if dispatch else ".42 .49 .54 1"
        surface = ".68 .76 .79 1" if dispatch else ".815 .84 .85 1"
        if not (dispatch and handoff):
            box(world, "floor_" + slot, (x, y, .00005), (.079, .079, .00005), surface)
        for axis in range(2):
            for sign in (-1, 1):
                size = [.080, .080, .006 if dispatch else .0005]
                size[axis] = .003
                pos = [x, y, size[2]]
                pos[axis] += sign * .077
                box(world, f"border_{slot}_{axis}_{sign}", pos, size, rim, dispatch)
        if dispatch and handoff:
            continue
        for side in (-1, 1):
            box(world, f"guide_{slot}_{side}", (x, y + side * .048, .00017),
                (.019, .0011, .00005), ".48 .55 .58 1")
    for side in (-1, 1):
        for end in (-1, 1):
            box(world, f"leg_{side}_{end}", (.36 + end * .430, side * .322, -.39),
                (.027, .027, .33), ".19 .22 .25 1")
    box(world, "ground", (0, 0, -.745), (4, 4, .02), ".16 .18 .21 1", True)


def add_elevators(root, world):
    for slot in ("A", "B"):
        x, y = POINTS[slot]
        box(world, "jack_" + slot, (x, y, -.275), (.024, .025, .105), ".26 .31 .37 1")
        box(world, "mount_" + slot, (x, y, -.377), (.050, .035, .009), ".44 .50 .53 1")
        for part, axis, pos, travel in (
            ("lift", "0 0 1", (x, y, -.003), .13),
            ("cover", "0 1 0", (x, .322, -.006), .148),
        ):
            name = part + "_" + slot
            body = ET.SubElement(world, "body", name=name, pos=numbers(pos), gravcomp="1")
            ET.SubElement(body, "joint", name=name, type="slide", axis=axis,
                          range=f"{-travel-.002} .002", damping="2")
            box(body, name, (0, 0, 0), (.069, .069, .003), ".68 .76 .79 1",
                True, mass=".76", friction="1 .005 .0002", solref=".005 1")
            if part == "lift":
                box(body, "post_" + slot, (0, 0, -.108), (.013, .013, .105),
                    ".53 .58 .63 1")
                box(body, "bracket_" + slot, (0, 0, -.009), (.035, .033, .006),
                    ".28 .33 .39 1")
            ET.SubElement(root.find("actuator"), "position", name=name, joint=name,
                          kp="3000", kv="95", ctrlrange=f"{-travel} 0",
                          forcerange="-65 65")


@lru_cache(maxsize=4)
def model_for(layout, detail=False, handoff=False):
    root = ET.parse(PANDA / "panda.xml").getroot()
    root.remove(root.find("keyframe"))
    root.find("compiler").set("meshdir", "")
    root.find("option").attrib.update(timestep=str(DT), cone="elliptic", impratio="8")
    ET.SubElement(root, "statistic", center=".345 0 .245", extent="1.4")
    visual = ET.SubElement(root, "visual")
    ET.SubElement(visual, "global", offwidth="1280", offheight="960")
    ET.SubElement(visual, "quality", shadowsize="2048", offsamples="2")
    ET.SubElement(visual, "headlight", ambient=".42 .42 .42",
                  diffuse=".34 .34 .34", specular=".07 .07 .07")
    world = root.find("worldbody")
    for body in world.iter("body"):
        body.set("gravcomp", "1")
        name = body.get("name", "")
        for geom in list(body.findall("geom")):
            if geom.get("class") == "visual":
                if not detail:
                    body.remove(geom)
                continue
            dark = name in {"link0", "link4", "link7", "left_finger", "right_finger"}
            geom.set("rgba", ".16 .19 .22 1" if dark else ".86 .88 .91 1")
            if not detail:
                geom.set("group", "2")
            if "finger" in name:
                geom.attrib.update(condim="4", priority="1", solref=".0045 1",
                                   solimp=".95 .99 .001", friction="1.35 .004 .0001")
    hand = world.find(".//body[@name='hand']")
    ET.SubElement(hand, "site", name="pinch", pos="0 0 .103", size=".001",
                  rgba="0 0 0 0")
    jaw = root.find("./actuator/general[@tendon='split']")
    jaw.attrib.update(gainprm=str(1250 * .04 / 255), biasprm="0 -1250 -20",
                      forcerange="-34 34")
    for name, eye, aim, fov in (
        ("overhead", VIEW, AIM, FOV),
        ("wide", [1.23, -.79, .89], [.305, 0, .275], 44),
        ("side", [.94, .055, .26], [.42, 0, .101], 49),
        ("dock", [.438, .722, -.105], [.438, .174, -.060], 31),
    ):
        ET.SubElement(world, "camera", name=name, pos=numbers(eye),
                      xyaxes=numbers(axes(eye, aim)[:2].ravel()), fovy=str(fov))
    ET.SubElement(world, "light", pos=".75 -.44 1.45", dir="-.15 .26 -1",
                  diffuse=".32 .32 .32", specular=".12 .12 .12", castshadow="true",
                  type="directional")
    fixture(world, handoff)
    for i, color in enumerate(layout):
        x, y = POINTS[f"S{i + 1}"]
        body = ET.SubElement(world, "body", name=f"parcel_{i}",
                             pos=numbers([x, y, HEIGHT / 2 + .0003]))
        ET.SubElement(body, "freejoint", name=f"free_{i}")
        box(body, f"carton_{i}", (0, 0, 0), (.024, .021, HEIGHT / 2),
            PALETTE[color], True, mass=".068", friction=".74 .004 .0002", solref=".005 1")
        box(body, f"tape_{i}", (0, 0, HEIGHT / 2 + .00012), (.0021, .021, .0001),
            ".94 .91 .81 1")
        box(body, f"label_{i}", (-.012, -.007, HEIGHT / 2 + .00013),
            (.006, .009, .0001), ".99 .99 .99 1")
        for j in range(3):
            box(body, f"mark_{i}_{j}", (-.015 + j * .0024, -.007, HEIGHT / 2 + .00027),
                (.0006, .006 - j * .0008, .00007), ".20 .20 .20 1")
    if handoff:
        add_elevators(root, world)
    assets = root.find("asset")
    ET.SubElement(assets, "texture", type="skybox", builtin="gradient", width="256",
                  height="1536", rgb1=".16 .19 .23", rgb2=".16 .18 .21")
    used = {g.get("mesh") for g in world.iter("geom")}
    meshes = {}
    for mesh in assets.findall("mesh"):
        filename = mesh.get("file")
        if mesh.get("name", Path(filename).stem) not in used:
            assets.remove(mesh)
            continue
        path = PANDA / "assets" / filename
        if not path.exists():
            path = PANDA.parent / "detail_assets" / filename
        meshes[filename] = path.read_bytes()
    return mj.MjModel.from_xml_string(ET.tostring(root, encoding="unicode"), meshes)


class Kinematics:
    """Solve position plus tool quaternion on a separate non-simulated data buffer."""
    def __init__(self, model):
        self.m = model
        self.scratch = mj.MjData(model)
        self.scratch.qpos[:7] = [0., -.41, 0., -2.15, 0., 1.74, .7853981634]
        self.scratch.qpos[7:9] = .04
        self.tip = model.site("pinch").id
        self.jac = np.empty((6, model.nv))
        self.tgt = np.array([0., 1., 0., 0.])
        self.orientation = np.empty(4)
        self.error = np.empty(6)
        self.low = model.jnt_range[:7, 0] + .006
        self.high = model.jnt_range[:7, 1] - .006

    def inverse(self, goal):
        m, d, jac = self.m, self.scratch, self.jac
        q = d.qpos[:7]
        for _ in range(60):
            mj.mj_fwdPosition(m, d)
            self.error[:3] = goal - d.site_xpos[self.tip]
            mj.mju_mat2Quat(self.orientation, d.site_xmat[self.tip])
            mj.mju_subQuat(self.error[3:], self.tgt, self.orientation)
            self.error[3:] = d.site_xmat[self.tip].reshape(3, 3) @ self.error[3:]
            if self.error @ self.error < 1e-10:
                return q.copy()
            mj.mj_jacSite(m, d, jac[:3], jac[3:], self.tip)
            J = jac[:, :7]
            normal = np.einsum("ik,jk->ij", J, J)
            normal.flat[::7] += .0001
            solved = np.empty(6)
            mj.mju_cholFactor(normal, 1e-12)
            mj.mju_cholSolve(solved, normal, self.error)
            velocity = J.T @ solved
            q[:] = np.clip(q + velocity / max(1., np.abs(velocity).max() / .15),
                           self.low, self.high)
        raise ValueError(f"Tool pose outside working envelope {goal}")
