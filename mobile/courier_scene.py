"""CPU-only orthographic observer. Metres project into the same scene as physics."""
import base64
from functools import lru_cache
from io import BytesIO
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont

W, H = 960, 540
SPRITE, CTR, ANGLES = 96, 48, 72
INK, MINT, BLUE = "#14283b", "#62f1cc", "#3164c3"


@lru_cache(None)
def _font(size, bold=True):
    for name in (("segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf") if bold else
                 ("segoeui.ttf", "DejaVuSans.ttf", "Arial.ttf")):
        try:
            return ImageFont.truetype(name,size)
        except OSError:
            continue
    return ImageFont.load_default()


def _point(x,y,z=0):
    return (480+77*x+6*y, 291+4.5*x-57.75*y-51.6*z)


def _ellipse(x,y,a,b,n=32):
    return [(x+a*math.cos(i*math.tau/n),y+b*math.sin(i*math.tau/n)) for i in range(n)]


def _box(x,y,a,b):
    return [(x-a,y-b),(x+a,y-b),(x+a,y+b),(x-a,y+b)]


class Painter:
    def __init__(self,w=W,h=H,scale=2,yaw=None,bg="#d6e0e3"):
        self.s, self.w, self.h = scale,w,h
        self.yaw = yaw
        self.im=Image.new("RGBA",(w*scale,h*scale),bg)
        self.d=ImageDraw.Draw(self.im)

    def xy(self,x,y,z=0):
        if self.yaw is not None:
            a=self.yaw
            x,y=x*math.cos(a)-y*math.sin(a),x*math.sin(a)+y*math.cos(a)
        u,v=_point(x,y,z)
        if self.yaw is not None:
            u,v=u-480+CTR,v-291+CTR+8
        return round(u*self.s),round(v*self.s)

    def line(self,pts,color,width=1,z=0):
        self.d.line([self.xy(x,y,z) for x,y in pts],fill=color,width=max(1,round(width*self.s)),joint="curve")

    def face(self,pts,color,z=0):
        self.d.polygon([self.xy(x,y,z) for x,y in pts],fill=color)

    def solid(self,pts,low,high,top,edge=None):
        for a,b in zip(pts,pts[1:]+pts[:1]):
            p,q=self.xy(*a,low),self.xy(*b,low)
            if q[0]<=p[0]:
                continue
            factor=.76+.11*(q[1]-p[1])/max(1,math.dist(q,p))
            shade=tuple(round(c*factor) for c in ImageColor.getrgb(top))
            self.d.polygon([p,q,self.xy(*b,high),self.xy(*a,high)],fill=shade)
        self.face(pts,top,high)
        if edge:
            self.line(pts+[pts[0]],edge,.85,high)

    def shade(self,pts,dx,dy,blur,opacity):
        mask=Image.new("L",self.im.size,0)
        ImageDraw.Draw(mask).polygon([self.xy(x+dx,y+dy) for x,y in pts],fill=opacity)
        mask=mask.filter(ImageFilter.GaussianBlur(blur*self.s))
        self.im.paste("#122637",mask=mask)

    def badge(self,x,y,text,color,size=13,z=.05):
        u,v=self.xy(x,y,z)
        font=_font(size*self.s)
        hw=(font.getlength(text)+19*self.s)/2
        hh=(size+9)*self.s/2
        self.d.rounded_rectangle((u-hw,v-hh,u+hw,v+hh),radius=6*self.s,fill=color)
        self.d.text((u,v-.5*self.s),text,font=font,fill="white",anchor="mm")

    def finish(self):
        return self.im.resize((self.w,self.h),Image.Resampling.LANCZOS)


def _rack(p,x,y,a,b):
    p.solid(_box(x,y,a,b),.035,.17,"#718699","#b1bfcc")
    p.solid(_box(x,y,a-.035,b-.035),.17,.21,"#bac7cd")
    colors=["#e6af78","#ebbc83","#e3ad70","#eac99d","#e7b382","#c99666"]
    order=1 if x>0 else 0
    for row in range(3):
        for col in range(4):
            i,j=x+(col-1.5)*.575,y+(.645-.64*row)
            index=(col*3+row*5+order)%6
            h=.42+.085*((index+col)%4)
            if (col+row*3+order)%6==1:
                p.solid(_box(i,j,.254,.273),.21,.55,"#5f97a6","#b9dbde")
                p.solid(_box(i,j,.266,.285),.526,.585,"#80b7c0","#a9dee2")
                p.face(_box(i,j,.219,.23),"#76aeb8",.586)
                p.face(_box(i+.05,j,.074,.045),"#eff6f1",.59)
                continue
            p.solid(_box(i,j,.249,.27),.21,h,colors[index],"#bd8e5e")
            p.face(_box(i,j,.042,.265),"#f7dcac",h+.003)
            p.line([(i,j-.25),(i,j+.26)],"#c6a06c",.58,h+.005)
            p.face(_box(i+.131,j-.133,.072,.08),"#faf6ee",h+.006)
            for k in range(3):
                p.line([(i+.084+.032*k,j-.176),(i+.084+.032*k,j-.097)],"#697681",.58,h+.007)
    for side in (-1,1):
        p.solid(_box(x+side*(a-.034),y,.032,b),.16,.35,"#60788e","#b6c7ce")
    p.solid(_box(x,y-b+.02,a-.04,.03),.165,.29,"#7e94a3","#eff4f0")
    p.badge(x,y-b,"A  02" if x>0 else "A  01","#314960",size=10,z=.19)


def _gate(p,x,y,a,b):
    p.solid(_box(x,y,a,b),.015,.08,"#43556a")
    for u in (-1,1):
        i,j=(x,y+u*(b-.11)) if b>a else (x+u*(a-.11),y)
        p.solid(_box(i,j,.10,.105),.08,.70,"#ed7e35","#ae4928")
        p.solid(_ellipse(i,j,.076,.07,12),.70,.74,"#ffe07f")
    p.solid(_box(x,y,a*.92,b*.92),.29,.62,"#f09241","#b45a2b")
    for k in range(-3,4,2):
        if b>a:
            p.face(_box(x,y+b*k*.22,a*.93,b*.097),"#473c3b",.623)
        else:
            p.face(_box(x+a*k*.22,y,a*.097,b*.93),"#473c3b",.623)


def _floor(waypoints,racks,gates):
    p=Painter()
    p.shade(_box(0,0,5.55,3.12),.012,-.115,11,95)
    p.solid(_box(0,0,5.56,3.155),-.16,.00,"#aebfc8","#6d8393")
    p.face(_box(0,0,5.45,3.05),"#e7edec")
    for i in range(-10,11):
        p.line([(i*.5,-3.05),(i*.5,3.05)],"#d5dfe1",.7)
    for j in range(-6,7):
        p.line([(-5.45,j*.5),(5.45,j*.5)],"#d5dfe1",.7)
    a,b=waypoints["East"]
    lanes=[(-a,-b),(-a,b),(a,b),(a,-b),(-a,-b)]
    for route in (lanes,[(0,-b),(0,b)]):
        p.line(route,"#dfe7e6",45)
        p.line(route,"#f5f8f7",1.35)
    for y in (-b,b):
        for x in (-3.32,-2.63,-1.94,-1.25,1.25,1.94,2.63,3.32):
            p.line([(x-.14,y+.205),(x+.14,y+.205)],"#f9fcfb",1.8)
            p.line([(x-.14,y-.205),(x+.14,y-.205)],"#f9fcfb",1.8)
    for station,c in (("West","#2767a5"),("East","#8555bb"),("dock","#14786f")):
        x,y=waypoints[station]
        p.face(_box(x,y,.615,.635),"#c5d1d8")
        p.face(_box(x,y,.575,.588),"#f5f9f7")
        p.face(_box(x,y,.47,.49),"#d7e3e1")
        for s in (-1,1):
            for t in (-1,1):
                p.line([(x+.27*s,y+.55*t),(x+.54*s,y+.55*t),(x+.54*s,y+.27*t)],c,3.7)
        p.face(_ellipse(x,y,.17,.17),c)
        p.face(_ellipse(x,y,.11,.11),"#e8efef")
    for args in racks+gates:
        p.shade(_box(*args),.04,-.08,6,73)
    p.solid(_box(0,3.11,5.56,.06),.00,.48,"#f7f9fc","#a2b2be")
    for sign in (-1,1):
        p.solid(_box(sign*5.51,0,.06,3.1),0,.28,"#d6e0e6","#93a6b4")
    for name,c in (("West","#2767a5"),("East","#754aa8")):
        x,y=waypoints[name]
        p.solid(_box(x,2.89,.85,.14),0,.40,"#284058","#a7bcc6")
        p.solid(_box(x,2.89,.64,.115),.4,.44,"#bfd2db","#bdcbd2")
        p.badge(x,2.91,name,c,size=14,z=.42)
    p.badge(0,-2.77,"dock","#146c63",size=14)
    for rack in racks:
        _rack(p,*rack)
    for gate in gates:
        _gate(p,*gate)
    p.solid(_box(0,-3.105,5.56,.055),-.02,.07,"#c1cdd6","#8da3ae")
    return p.finish().convert("RGB")


@lru_cache(ANGLES)
def _vehicle(slot):
    p=Painter(SPRITE,SPRITE,scale=3,yaw=slot*math.tau/ANGLES,bg=(0,0,0,0))
    p.shade(_ellipse(0,0,.323,.323),.026,-.031,3,115)
    for y in (-.225,.225):
        p.solid(_box(0,y,.138,.046),.02,.24,"#20303c","#566773")
    p.solid(_ellipse(0,0,.285,.285),.13,.27,"#233646","#0f2430")
    p.solid(_ellipse(0,0,.29,.29),.245,.285,"#26d8b3","#135f5f")
    p.solid(_ellipse(0,0,.282,.282),.281,.365,"#f8fdfd","#556f7e")
    p.solid(_ellipse(0,0,.216,.216),.366,.384,"#224454","#e2e9e6")
    p.face([(.164,0),(-.102,.128),(-.047,0),(-.102,-.128)],"#69ffda",.391)
    for y in (-.086,.086):
        p.solid(_box(.23,y,.019,.039),.366,.379,"#44bfa9")
    p.solid(_ellipse(-.223,0,.037,.037),.364,.414,"#496578","#29485a")
    return p.finish()


def _hud(draw,f):
    def label(x,y,s,n=14,color="#e5f0f3",anchor="lm"):
        draw.text((x,y),s,font=_font(n),fill=color,anchor=anchor)
    draw.rounded_rectangle((24,10,936,55),radius=15,fill=INK)
    draw.rounded_rectangle((35,19,63,46),radius=8,fill="#275060")
    draw.polygon([(39,33),(57,24),(52,41),(48,34)],fill=MINT)
    label(72,31,"Courier",17,"white")
    label(159,31,"/",16,"#7693a7")
    label(179,31,f["goal"] or "dock",16,MINT)
    status=f["fault"] or f["phase"]
    if f.get("detection") and not f["fault"]:
        status="Obstacle · braking" if f["phase"]=="braking" else "Detour · "+status
    color="#ffc376" if f["fault"] or f.get("detection") else MINT
    label(369,31,status.replace("_"," ").capitalize(),15,color,"mm")
    label(590,31,f'{f["time_s"]:.1f} s',15,"white","rm")
    label(713,31,f'{f["distance_m"]:.2f} m',15,"white","rm")
    label(912,31,f'{f["reroute_count"]} reroute'+('' if f["reroute_count"]==1 else 's'),14,color,"rm")
    label(35,518,"MUJOCO    /    SIMULATION",12,"#485f70")
    label(625,518,f'Front  {f["front_m"]:.2f} m',13,INK,"rm")
    label(914,518,f'Contacts  {f["collisions"]}',13,INK,"rm")


def _dash(draw,a,b,color):
    dist=math.dist(a,b)
    for i in range(0,int(dist),13):
        t0=i/dist
        t1=min(1,(i+7)/dist)
        draw.line([(a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])) for t in (t0,t1)],color,3)


class Scene:
    def __init__(self,waypoints,racks,gates):
        self.waypoints=waypoints
        self.background=_floor(waypoints,racks,gates)

    def image(self,frames):
        im=self.background.copy()
        draw=ImageDraw.Draw(im)
        f=frames[-1]
        path=[_point(*x["pose"][:2]) for x in frames]
        pos=path[-1]
        if len(path)>1:
            draw.line(path,"#519e92",width=3,joint="curve")
        route=[pos]+[_point(*self.waypoints[node]) for node in f["route"]]
        for a,b in zip(route,route[1:]):
            _dash(draw,a,b,BLUE)
        if f.get("detection"):
            obs=f["detection"]
            x,y,yaw=obs["pose"]
            r=obs["front_m"]
            a,b=_point(x+r*math.cos(yaw),y+r*math.sin(yaw),.23)
            if f["phase"]=="braking":
                draw.line([_point(x,y,.23),(a,b)],"#ff7a3d",3)
            draw.ellipse((a-12,b-12,a+12,b+12),outline="#fff7e8",width=5)
            draw.ellipse((a-11,b-11,a+11,b+11),outline="#d45129",width=3)
        icon=_vehicle(round(f["pose"][2]*ANGLES/math.tau)%ANGLES)
        im.paste(icon,(round(pos[0])-CTR,round(pos[1])-CTR-8),icon)
        _hud(draw,f)
        return np.array(im,dtype=np.uint8)

    def replay(self,folder,record):
        def embedded(image):
            output=BytesIO()
            image.save(output,format="PNG",optimize=True)
            return "data:image/png;base64,"+base64.b64encode(output.getvalue()).decode()
        sprites=Image.new("RGBA",(SPRITE*12,SPRITE*6))
        for i in range(ANGLES):
            sprites.paste(_vehicle(i),((i%12)*SPRITE,(i//12)*SPRITE))
        data=dict(background=embedded(self.background),vehicles=embedded(sprites),
                  frames=record["frames"],waypoints=self.waypoints,events=record["events"])
        source=Path(__file__).with_name("courier_replay.html").read_text(encoding="utf-8")
        payload=json.dumps(data,ensure_ascii=True,separators=(",",":")).replace("<","\\u003c")
        (folder/"replay.html").write_text(source.replace("/*COURIER_DATA*/null",payload),encoding="utf-8")
