"""Deterministic, CPU-only indoor courier. No UI, renderer or device at import."""
import heapq
import json
import math
from pathlib import Path

import mujoco as mj
import numpy as np

DT = .005
SUBSTEPS = 4
RADIUS, TRACK = .12, .45
SCAN = 36
RANGE = 2.2
HALF_X, HALF_Y = 5.45, 3.05
WAYPOINTS = {"dock": (0., -1.95), "East": (4.25, 1.95), "West": (-4.25, 1.95),
             "east_aisle": (4.25, -1.95), "west_aisle": (-4.25, -1.95), "crossing": (0., 1.95)}
STATIONS = ("dock", "East", "West")
EDGES = (("dock","east_aisle"),("dock","west_aisle"),("dock","crossing"),
         ("crossing","West"),("crossing","East"),("West","west_aisle"),("East","east_aisle"))
RACKS = ((-2.12,0,1.23,1.08),(2.12,0,1.23,1.08))


def _layout(index):
    # Not passed to the route planner. A site map includes the permanent
    # aisles and junctions, but none of the temporary barriers.
    if index not in (0,1,2,3,4):
        raise ValueError("layout must be 0, 1, 2, 3 or 4")
    gates = []
    if index in (1,3,4):
        gates.append((2.82,-2.065,.09,.985))
    if index in (2,3,4):
        gates.append((-2.82,-2.065,.09,.985))
    if index == 4:
        gates.append((0,.18,.89,.09))
    return tuple(gates)


def _route(start, goal, blocked):
    todo = [(0., [start])]
    while todo:
        cost, path = heapq.heappop(todo)
        if path[-1] == goal:
            return path
        for edge in EDGES:
            if path[-1] not in edge or frozenset(edge) in blocked:
                continue
            nxt = edge[1] if path[-1]==edge[0] else edge[0]
            if nxt in path:
                continue
            meters = math.dist(WAYPOINTS[path[-1]], WAYPOINTS[nxt])
            # Prefer the outside aisles over the shared crossing for equal lengths.
            heapq.heappush(todo, (cost+meters+(.05 if "crossing" in edge else 0), path+[nxt]))
    return []


def _model(barriers):
    walls = ((0, HALF_Y+.06, HALF_X,.06),(0,-HALF_Y-.06,HALF_X,.06),
             (HALF_X+.06,0,.06,HALF_Y),(-HALF_X-.06,0,.06,HALF_Y))
    solids = "".join(f'<geom name="fixed{i}" type="box" pos="{x} {y} .32" size="{a} {b} .32"/>'
                     for i,(x,y,a,b) in enumerate(walls+RACKS+barriers))
    sites, sensors = [], []
    for i in range(SCAN):
        angle = 2*math.pi*i/SCAN
        sites.append(f'<site name="scan{i}" pos="0 0 .23" zaxis="{math.cos(angle)} {math.sin(angle)} 0"/>')
        sensors.append(f'<rangefinder site="scan{i}"/>')
    wheels = "".join(f"""
       <body name="{side}" pos="0 {y} -.08">
         <joint name="{side}" type="hinge" axis="0 1 0" damping=".002" armature=".002"/>
         <geom type="cylinder" size="{RADIUS} .032" euler="90 0 0" mass=".35" friction="1.3 .002 .0001"/>
       </body>""" for side,y in (("left",TRACK/2),("right",-TRACK/2)))
    xml = f"""<mujoco model="courier">
      <option timestep="{DT}" integrator="implicitfast" iterations="25" cone="elliptic"/>
      <default><geom condim="3" solref=".01 1" solimp=".95 .99 .001"/></default>
      <worldbody>
       <geom name="floor" type="plane" size="6 4 .05"/>
       {solids}
       <body name="base" pos="0 -1.95 .20">
        <freejoint/>
        <geom type="cylinder" size=".285 .09" pos="0 0 .072" mass="7"/>
        <geom type="sphere" size=".04" pos=".215 0 -.16" priority="1" friction=".002 .00001 .00001" mass=".04"/>
        <geom type="sphere" size=".04" pos="-.215 0 -.16" priority="1" friction=".002 .00001 .00001" mass=".04"/>
        <site name="imu" pos="0 0 0"/>
        {''.join(sites)}
        {wheels}
       </body>
      </worldbody>
      <actuator>
       <velocity joint="left" kv="1.4" forcerange="-2.2 2.2"/>
       <velocity joint="right" kv="1.4" forcerange="-2.2 2.2"/>
      </actuator>
      <sensor>
       <framequat objtype="site" objname="imu"/>
       <velocimeter site="imu"/>
       <jointpos joint="left"/><jointpos joint="right"/>
       {''.join(sensors)}
      </sensor>
    </mujoco>"""
    return mj.MjModel.from_xml_string(xml)


def _yaw(q):
    w,x,y,z = q
    return math.atan2(2*(w*z+x*y), 1-2*(y*y+z*z))


def _wrap(a):
    return math.atan2(math.sin(a),math.cos(a))


def _station(pose):
    return next((s for s in STATIONS if math.dist(pose[:2],WAYPOINTS[s]) <= .09), None)


class Courier:
    """Two driven wheels and two low-friction supports, in metres and seconds."""

    def __init__(self, layout=0):
        self._barriers = _layout(layout)
        self._layout_id = int(layout)
        self._m = _model(self._barriers)
        self._d = mj.MjData(self._m)
        mj.mj_forward(self._m,self._d)
        self._fixed = {i for i in range(self._m.ngeom) if self._m.geom(i).name.startswith("fixed")}
        self._pose = [*WAYPOINTS["dock"], 0.]
        self._wheel = [0.,0.]
        self._blocked = set()
        self._node = self.station = "dock"
        self.goal = None
        self.phase = "ready"
        self.fault = None
        self.steps = self.collisions = 0
        self.distance_m = self._actual_distance = 0.
        self._contact = self._busy = self._stop = False
        self._plan = []
        self._callback = self._scene = None
        self.events, self.reroutes, self.trajectory, self.legs = [], [], [], []
        self._last_detection = None
        self._emit()

    @property
    def time_s(self):
        return round(self.steps*DT, 6)

    def _ranges(self):
        return [round(min(RANGE,float(x)),4) if x >= 0 else RANGE for x in self._d.sensordata[9:]]

    def observe(self):
        """Odometry and a clipped 360 degree scan. No hidden obstacle list."""
        return dict(station=self.station, goal=self.goal, phase=self.phase, fault=self.fault,
                    pose=[round(float(x),6) for x in self._pose],
                    ranges_m=self._ranges(), range_step_deg=360/SCAN, range_limit_m=RANGE,
                    wheel_rad=[round(float(x),6) for x in self._d.sensordata[7:9]],
                    route=list(self._plan), blocked_edges=sorted(sorted(e) for e in self._blocked),
                    stations={k:list(WAYPOINTS[k]) for k in STATIONS},
                    steps=self.steps, time_s=self.time_s, distance_m=round(self.distance_m,5),
                    collisions=self.collisions, reroutes=[dict(r) for r in self.reroutes])

    def truth(self):
        """Simulation state for independent scoring. Never used by the controller."""
        q = self._d.qpos
        pose = [float(q[0]),float(q[1]),_yaw(q[3:7])]
        return dict(pose=pose, station=_station(pose), distance_m=self._actual_distance,
                    odometry_error_m=math.dist(pose[:2],self._pose[:2]), collisions=self.collisions,
                    speed_mps=math.hypot(*self._d.qvel[:2]),
                    yaw_rate_rad_s=float(self._d.qvel[5]),
                    barriers=[list(b) for b in self._barriers],
                    station_error_m={s:math.dist(pose[:2], WAYPOINTS[s]) for s in STATIONS})

    def _event(self, kind, **extra):
        e = dict(type=kind, steps=self.steps, time_s=self.time_s, **extra)
        self.events.append(e)
        return e

    def _emit(self):
        state = self.observe()
        frame = {k:state[k] for k in ("steps","time_s","distance_m","pose","station","goal","phase",
                                      "fault","route","collisions","wheel_rad")}
        frame.update(front_m=state["ranges_m"][0], ranges_m=state["ranges_m"],
                     reroute_count=len(self.reroutes))
        if self._last_detection is not None and self.time_s-self._last_detection["time_s"] <= 3.0:
            frame["detection"] = self._last_detection
        if self.trajectory and self.trajectory[-1]["steps"] == self.steps:
            self.trajectory[-1] = frame
        else:
            self.trajectory.append(frame)
        if self._callback is not None:
            self._callback(self)

    def _step(self, speed, turn):
        # The route controller sets only wheel velocity targets. No qpos or
        # qvel assignment is used for moves, stops, arrival or recovery.
        for i, v in enumerate((speed-turn*TRACK/2, speed+turn*TRACK/2)):
            v = max(-1.3,min(1.3,v))
            self._wheel[i] += max(-.04,min(.04,v-self._wheel[i]))
            self._d.ctrl[i] = self._wheel[i]/RADIUS
        for _ in range(SUBSTEPS):
            d = self._d
            x,y = d.qpos[:2]
            mj.mj_step(self._m,d)
            self.steps += 1
            self._actual_distance += math.hypot(d.qpos[0]-x,d.qpos[1]-y)
            hit = any(int(c.geom1) in self._fixed or int(c.geom2) in self._fixed for c in d.contact)
            if hit and not self._contact:
                self.collisions += 1
                self._event("collision")
            self._contact = hit
            # Integrate local velocimeter vectors with a virtual orientation sensor.
            yaw = _yaw(d.sensordata[:4])
            vx,vy = d.sensordata[4:6]
            self._pose[0] += float(DT*(vx*math.cos(yaw)-vy*math.sin(yaw)))
            self._pose[1] += float(DT*(vx*math.sin(yaw)+vy*math.cos(yaw)))
            self._pose[2] = yaw
            self.distance_m += DT*math.hypot(vx,vy)
        if self.steps % 20 == 0:
            self._emit()

    def _brake(self):
        self.phase = "braking"
        for _ in range(70):
            self._step(0.,0.)
            if max(map(abs,self._wheel))<1e-6 and np.max(np.abs(self._d.sensordata[4:6]))<.003:
                break
        for _ in range(5):
            self._step(0.,0.)

    def stop(self):
        """Request a physical stop on the next control tick, including in a frame callback."""
        if self._busy:
            self._stop = True

    def _travel(self, node):
        tx,ty = WAYPOINTS[node]
        start = self.collisions
        for _ in range(1000):
            x,y,yaw = self._pose
            dist = math.hypot(tx-x,ty-y)
            if self._stop or self.collisions != start:
                return "stopped" if self._stop else "collision"
            if dist < .024:
                return "reached"
            error = _wrap(math.atan2(ty-y,tx-x)-yaw)
            if abs(error)<.10 and dist>1.25:
                scan = self._ranges()
                if scan[0]<1.16 and min(scan[1],scan[-1])<1.25:
                    self._last_detection = self._event(
                        "obstacle", edge=[self._node,node], front_m=scan[0],
                        pose=[round(float(v),5) for v in self._pose])
                    self.phase = "braking"
                    self._emit()
                    return "route_blocked"
            turn = max(-2.7,min(2.7,4.4*error))
            speed = min(1.14,2.5*dist,math.sqrt(2.8*dist)) if abs(error)<.20 else 0.
            self.phase = "moving" if speed else "turning"
            self._step(speed,turn)
        return "timeout"

    def drive(self, goal, on_frame=None, *, replan=True):
        if goal not in STATIONS:
            raise ValueError("goal must be dock, East or West")
        if self._busy:
            raise RuntimeError("drive is already running")
        before = self.observe()
        start_distance = self.distance_m
        self._busy, self._stop, self._callback = True, False, on_frame
        self.goal, self.fault, self.phase = goal, None, "planning"
        self._last_detection = None
        self._event("request",goal=goal,replan=bool(replan))
        try:
            for _ in range(40):
                route = _route(self._node,goal,self._blocked)
                if not route:
                    self.fault = "no_route"
                    break
                # A stopped robot first physically returns to the last known
                # junction. Replanning never resets the vehicle to that node.
                recover = math.dist(self._pose[:2], WAYPOINTS[self._node]) > .08
                self._plan = route if recover else route[1:]
                self._emit()
                if not self._plan:
                    break
                self.station = None
                nxt = self._plan[0]
                reason = self._travel(nxt)
                self._brake()
                if self._stop or self.collisions>before["collisions"]:
                    self.fault = "stopped" if self._stop else "collision"
                    break
                if reason=="reached":
                    self._node = nxt
                    self._event("waypoint", node=nxt)
                    continue
                if reason=="route_blocked" and nxt!=self._node:
                    edge = [self._node,nxt]
                    self._blocked.add(frozenset(edge))
                    if replan:
                        alt = _route(self._node,goal,self._blocked)
                        if not alt:
                            self.fault = "no_route"
                            break
                        self.reroutes.append(self._event("reroute",blocked_edge=edge,route=alt))
                        self.phase = "rerouting"
                        self._plan = alt
                        self._emit()
                        continue
                self.fault = reason
                break
            else:
                self.fault = "timeout"
            self.station = _station(self._pose)
            if self.fault is None and self.station != goal:
                self.fault = "outside_station"
            self.phase = "failed" if self.fault else "arrived"
            self._plan = []
            self._event(self.phase,goal=goal,station=self.station,reason=self.fault)
            self._emit()
            result = self.observe()
            result.update(ok=self.fault is None,reason=self.fault or "arrived",
                          segment_steps=self.steps-before["steps"],
                          segment_time_s=round(self.time_s-before["time_s"],6),
                          segment_distance_m=round(self.distance_m-start_distance,5),
                          segment_collisions=self.collisions-before["collisions"],
                          segment_reroutes=len(self.reroutes)-len(before["reroutes"]))
            self.legs.append(result)
            return result
        finally:
            self._busy, self._callback = False, None

    def _renderer(self):
        if self._scene is None:
            if __package__:
                from .courier_scene import Scene
            else:
                from courier_scene import Scene
            self._scene = Scene(WAYPOINTS, RACKS, self._barriers)
        return self._scene

    def image(self):
        """RGB uint8 960 x 540 overview of the current simulation."""
        return self._renderer().image(self.trajectory)

    def save(self, directory):
        folder = Path(directory)
        folder.mkdir(parents=True,exist_ok=True)
        record = dict(schema=1,dt_s=DT,layout=self._layout_id,waypoints=WAYPOINTS,
                      range_step_deg=360/SCAN,range_limit_m=RANGE,edges=EDGES,
                      frames=self.trajectory,events=self.events,legs=self.legs)
        (folder/"trajectory.json").write_text(json.dumps(record,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
        self._renderer().replay(folder,record)
        return str(folder/"replay.html")
