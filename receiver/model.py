"""MuJoCo model and the two fixed actuator programs for a single-item dock."""
from __future__ import annotations

import hashlib

import mujoco as mj

STEP = .002
WIDTH, HEIGHT = 640, 256
CAMERA_X, EXTENT = .055, .4096
PITCH = .20
PENDING = 0.
RECEIVED = PENDING + PITCH
HALF_ZONE = .078
HALF_ITEM = .023
PALETTE = {
    "red": (.95, .12, .10), "green": (.12, .79, .28), "blue": (.12, .38, .97),
    "amber": (1., .62, .035), "purple": (.66, .20, .88), "teal": (.05, .79, .84),
}


def color(kit: str):
    if not isinstance(kit, str) or not kit.strip():
        raise ValueError("kit must be a nonempty string")
    key = kit.strip().lower()
    return PALETTE.get(key, tuple(PALETTE.values())[hashlib.sha256(key.encode()).digest()[0] % len(PALETTE)])


def xml(mu: float, kit: str, mass: float = .085, offset_y: float = 0.) -> str:
    rgb = " ".join(str(c) for c in color(kit))
    trim = []
    ticks = "".join(
        f'<geom class="paint" type="box" mass="0" pos="{n*.04} {side*.071} .0125" '
        f'size=".004 .003 .0005" rgba=".57 .61 .65 1"/>'
        for n in range(-19, 20) for side in (-1, 1)
    )
    for n, center in enumerate((-.2, PENDING, RECEIVED, RECEIVED+PITCH)):
        shade = (".27 .30 .34", ".61 .56 .49", ".40 .59 .54", ".62 .47 .46")[n]
        for side in (-1, 1):
            trim.append(f'<geom type="box" pos="{center} {side*.106} .001" '
                        f'size="{HALF_ZONE} .013 .004" rgba="{shade} 1" class="paint"/>')
            for edge in (-1, 1):
                trim.append(f'<geom type="box" pos="{center+edge*HALF_ZONE} {side*.071} .003" '
                            f'size=".0017 .012 .003" rgba=".95 .96 .97 1" class="paint"/>')
    return f"""<mujoco model="Receiving conveyor">
        <option timestep="{STEP}" gravity="0 0 -9.81" integrator="implicitfast"
                cone="elliptic" impratio="5" iterations="40"/>
        <visual>
            <global offwidth="{WIDTH}" offheight="{HEIGHT}"/>
            <headlight ambient=".46 .46 .46" diffuse=".51 .51 .51" specular="0 0 0"/>
        </visual>
        <default>
            <geom friction=".005 .001 .0001" condim="3" solref=".006 1"
                  solimp=".93 .995 .001"/>
            <default class="paint"><geom contype="0" conaffinity="0"/></default>
        </default>
        <worldbody>
            <camera name="inspection" projection="orthographic" pos="{CAMERA_X} 0 1.0"
                    fovy="{EXTENT}"/>
            <light pos=".05 -.4 1" dir="0 .3 -1" directional="true" castshadow="false"
                   diffuse=".27 .27 .27" specular="0 0 0"/>
            <geom class="paint" type="box" pos="0 0 -.055" size=".90 .32 .02"
                  rgba=".09 .13 .17 1"/>
            <geom type="box" name="near" pos="0 -.087 .011" size=".70 .007 .018"
                  rgba=".29 .34 .39 1"/>
            <geom type="box" name="far" pos="0 .087 .011" size=".70 .007 .018"
                  rgba=".29 .34 .39 1"/>
            {''.join(trim)}
            <body name="conveyor" pos="0 0 -.012">
                <joint type="slide" name="belt" axis="1 0 0"/>
                <geom name="surface" type="box" size=".8 .079 .012" rgba=".37 .41 .45 1"
                      mass="1" priority="1" friction="{mu} .0001 .0001"/>
                {ticks}
            </body>
            <body name="slider" pos="-.292 0 .019">
                <joint type="slide" name="ram" axis="1 0 0"/>
                <geom name="face" type="box" size=".009 .049 .014" mass=".18"
                      rgba=".78 .80 .83 1"/>
                <geom class="paint" type="box" mass="0" pos="-.119 0 0"
                      size=".11 .011 .011" rgba=".52 .55 .58 1"/>
            </body>
            <body name="parcel" pos="-.255 {offset_y} .0173">
                <freejoint name="cargo"/>
                <geom name="item" type="box" size="{HALF_ITEM} .021 .017" mass="{mass}"
                      rgba="{rgb} 1"/>
            </body>
        </worldbody>
        <actuator>
            <position joint="ram" kp="8000" kv="80" forcerange="-14 14"/>
            <position joint="belt" kp="7600" kv="160" forcerange="-15 15"/>
        </actuator>
    </mujoco>"""


def release_command(t: float) -> tuple[float, float]:
    if t < .10:
        return 0., 0.
    if t < .22:
        return (t-.10)*.65, 0.
    if t < .30:
        return .078, 0.
    return max(0., .078 - (t-.30)*.35), 0.


def recover_command(t: float) -> tuple[float, float]:
    u = min(1., t/2.)
    return 0., PITCH * u**3 * (10 + u*(-15 + 6*u))


def build(mu: float, kit: str, mass: float = .085, offset_y: float = 0.):
    m = mj.MjModel.from_xml_string(xml(mu, kit, mass, offset_y))
    data = mj.MjData(m)
    mj.mj_forward(m, data)
    return m, data

