"""Vector figures. The panels embed recorded renders with figure annotations and recorded measurements."""
from pathlib import Path
import json, csv
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader

ROOT=Path(__file__).resolve().parents[1]
DST=ROOT/"paper"/"figures"
DATA=ROOT/"results"
INK="#0d2731"
SUB="#425861"
TEAL="#006c60"
BLUE="#25539a"
RED="#ac3f14"
LITE="#f1f5f6"
RULE="#c4d3d9"
WHITE="#ffffff"
H=0


def begin(name,height):
    global c,H
    H=height
    c=Canvas(str(DST/(name+".pdf")),pagesize=(396,H),invariant=True)
    c.setTitle(name)
    c.setAuthor("RoboShift")


def box(x,y,w,h,color=LITE,r=3):
    c.setFillColor(HexColor(color))
    c.roundRect(x,H-y-h,w,h,r,fill=1,stroke=0)


def text(x,y,s,size=8,color=INK,bold=False,align=0):
    c.setFillColor(HexColor(color))
    c.setFont("Helvetica-Bold" if bold else "Helvetica",size)
    [c.drawString,c.drawCentredString,c.drawRightString][align](x,H-y,str(s))


def image(x,y,w,h,p):
    c.drawImage(ImageReader(str(p)),x,H-y-h,w,h,preserveAspectRatio=True,anchor="c")


def line(x,y,x2,y2,color=RULE,width=.65,dash=False):
    c.saveState()
    c.setStrokeColor(HexColor(color))
    if dash:
        c.setDash(2.5,1.7)
    c.setLineWidth(width)
    c.line(x,H-y,x2,H-y2)
    c.restoreState()


def dot(x,y,color,alt=False):
    c.setStrokeColor(HexColor(color))
    c.setFillColor(HexColor(WHITE if alt else color))
    c.setLineWidth(1.15)
    if alt:
        c.rect(x-2.55,H-y-2.55,5.1,5.1,fill=0,stroke=1)
    else:
        c.circle(x,H-y,1.65,fill=1,stroke=1)


def arrow(x,y,x2,y2,color=INK):
    line(x,y,x2,y2,color,.85)
    if y2==y:
        line(x2-3.6,y-2.6,x2,y,color,.85)
        line(x2-3.6,y+2.6,x2,y,color,.85)
    else:
        line(x2-2.6,y2-3.6,x2,y2,color,.85)
        line(x2+2.6,y2-3.6,x2,y2,color,.85)


def receiver_view(x,y,w,p,arrived):
    # Annotations on the printed panels only. The image files seen by agents
    # are unmodified. These two fixed views have the same camera intrinsics.
    h=w*.4
    image(x,y,w,h,p)
    px=x+w*(409 if arrived else 284)/640
    py=y+h*.5
    c.saveState()
    c.setStrokeColor(HexColor(WHITE))
    c.setLineWidth(.95)
    c.rect(px-4.3,H-py-4.3,8.6,8.6,fill=0,stroke=1)
    line(px,py-4.3,px,py-10,WHITE,.9)
    c.setDash(2,1.5)
    c.rect(x+w*361/640,H-y-h*.70,w*98/640,h*.4,fill=0,stroke=1)
    c.restoreState()


def shift():
    begin("shift",219)
    text(0,8,"a    W1, yellow kit",8.8,INK,True)
    text(112,8,"First instruction: West",8,INK)
    arrow(200,5,237,5)
    text(248,8,"Revised instruction: East",8,INK,True)
    for x,w,k,s,label in [(0,102,"lift","02    Stage the kit","Arm to loading bay"),
                  (108,141,"west","04    Reach West","Read the change to order W1"),
                  (255,141,"east","05    Drive to East","Use the new destination")]:
        image(x,14,w,78,DST/(k+".png"))
        text(x+1,102,s,8.5,INK,True)
        text(x+1,112,label,7.7,SUB)
    line(0,118,396,118,INK,.65)
    text(0,130,"b    Did the parcel arrive?",8.8,INK,True)
    text(396,130,"Solid outline: parcel      Dashed outline: receiving bay",7.4,SUB,False,2)
    text(0,148,"06    Visit times out",8.5,INK,True)
    text(0,160,"Release status unknown",7.8)
    text(0,180,"07    Read the journal",8.5,INK,True)
    text(0,192,"Release receipt R1 found",7.8)
    text(0,206,"Do not send again",8.1,TEAL,True)
    for x,n,msg,col in [(126,8,"08    Short of the bay",RED),(264,10,"10    In the bay",TEAL)]:
        receiver_view(x,137,132,DST/f"check-{n}.png",n==10)
        text(x,201,msg,8.4,col,True)
        text(x,213,"09    Advance once" if n==8 else "14    Sign W1, revision 2, with R1",7.8)
    c.save()


def budget():
    d=json.loads((DATA/"budget.json").read_bytes())
    begin("budget",153)
    for ix,(name,label) in enumerate((("passed","Completed shifts (of 16)"),("verified","Witnessed shifts (of 16)"))):
        x0=22+202*ix
        text(x0-19,9,("a" if ix==0 else "b")+"    "+label,9,INK,True)
        for v in (0,4,8,12,16):
            yp=121-5.15*v
            line(x0,yp,x0+162,yp,RULE,.5)
            text(x0-6,yp+2.6,v,7.3,SUB,align=2)
        for n in range(9):
            text(x0+n*20.25,132,n,7.4,SUB,align=1)
        for alt,key,col in [(False,"archive_hard_cap_wins",TEAL),(True,"archive_mean_cap_deterministic_wins",RED)]:
            prev=None
            for n,val in enumerate(d[name][key]):
                xp=x0+n*20.25
                yp=121-5.15*val
                if prev:
                    line(*prev,xp,yp,col,1.4,alt)
                prev=xp,yp
            for n,val in enumerate(d[name][key]):
                dot(x0+n*20.25,121-5.15*val,col,alt)
        line(x0-12,22,x0+5,22,TEAL,1.5)
        dot(x0-3,22,TEAL)
        text(x0+9,24.5,"Hard cap",7.5,TEAL,True)
        line(x0+72,22,x0+88,22,RED,1.3,True)
        dot(x0+80,22,RED,True)
        text(x0+93,24.5,"Mean cap",7.5,RED,True)
        text(x0+81,148,"Inspections per shift",8,INK,align=1)
    c.save()


def handoff():
    begin("handoff",170)
    bank=json.loads((DATA/"handoff"/"belt.json").read_bytes())
    series=next(row["states"] for row in bank if row["surface"]==1 and row["dropped"])
    for x,stage,state in [(0,"At takeover",series[0]),(134,"First pulse fails",series[1]),(268,"Return only: second pulse",series[2])]:
        text(x+64,9,stage,8.6,INK,True,1)
        receiver_view(x,15,128,DATA/"handoff"/"images"/(state["image"]+".png"),x==268)
        text(x+64,77,["Clear, in lane","Hold, in lane","Hold, in bay"][x//134],8,INK,True,1)
    line(0,85,396,85,INK,.7)
    text(0,97,"Decision",7.7,SUB,True)
    text(198,97,"What does a hold prevent?",7.7,SUB,True,1)
    text(332,97,"Final entry",7.7,SUB,True,1)
    line(0,102,396,102)
    text(0,115,"Loan",8.4,INK,True)
    text(0,149,"Return",8.4,INK,True)
    text(69,132,"Advance",8.2,INK,True,1)
    line(89,129,98,129,INK,.9)
    line(98,112,98,146,INK,.9)
    for y in (112,146):
        arrow(98,y,132,y)
    text(198,115,"Stop in the lane",8.5,RED,True,1)
    text(198,126,"A hold blocks dispatch.",7.8,SUB,False,1)
    arrow(254,112,284,112,RED)
    text(332,115,"Hold in lane",8.5,INK,True,1)
    text(332,126,"No second pulse",7.7,SUB,False,1)
    text(198,149,"Advance again",8.5,TEAL,True,1)
    text(198,160,"A hold blocks the refund.",7.8,SUB,False,1)
    arrow(254,146,284,146,TEAL)
    text(332,149,"Hold in bay",8.5,INK,True,1)
    text(332,160,"Item secured",7.7,SUB,False,1)
    c.save()


def harm():
    begin("outcomes",169)
    rows=list(csv.DictReader((DATA/"handoff"/"summary.csv").open(encoding="utf8")))
    blocks=[("Qwen2.5-VL-7B-Instruct","gauge","a    7B with a calibrated reading"),
            ("Qwen3-VL-2B-Instruct","rgb","b    2B with the receiver image")]
    cols=[("passed","Completed",TEAL),("out-of-actions","Out of actions",BLUE),
          ("advanced-outside-lane","Advance outside lane",RED)]
    text(0,9,"Constraint",7.9,INK,True)
    for k,(_,label,col) in enumerate(cols):
        text(114+111*k,9,label,8.1,INK,True,1)
    line(0,14,396,14,INK,.7)
    for j,(model,view,title) in enumerate(blocks):
        y=26+63*j
        text(0,y,title,8.3,INK,True)
        for i,mode in enumerate(["grammar","once","both"]):
            row=next(r for r in rows if r["model"]==model and r["policy"]==mode+"-"+view)
            pos=y+6+i*15
            text(0,pos+8,["Grammar","No rereads","Require both"][i],7.8,INK)
            for k,(field,_,col) in enumerate(cols):
                value=int(row[field])
                x=68+111*k
                line(x,pos+5,x+78,pos+5,RULE,.55)
                for delta in (0,39,78):
                    line(x+delta,pos+3,x+delta,pos+7,RULE,.65)
                if value:
                    line(x,pos+5,x+78*value/128,pos+5,col,2)
                dot(x+78*value/128,pos+5,col,k==1)
                text(x+98,pos+8,value,7.8,INK,True,2)
    for k in range(3):
        for n in (0,64,128):
            text(68+111*k+78*n/128,148,n,7.4,SUB,False,1)
    line(0,153,396,153,INK,.7)
    text(0,165,"Cases per condition: 128. Error counts may overlap. Columns share the same scale.",7.7,SUB)
    c.save()


def paired_decisions():
    """A matched pair, with three unaltered choices taken from the archive."""
    paths = json.loads((DATA / "handoff" / "belt.json").read_bytes())
    with (DATA / "paired" / "choices.csv").open(encoding="utf8") as src:
        choices = {(r["model"], r["view"], r["case"]): r for r in csv.DictReader(src)
                   if r["pulse"] == "0" and r["split"] == "original"}
    begin("pairs",139)
    name = "Qwen2.5-VL-7B-Instruct"
    text(0,8,"Fixed inputs",8.3,SUB,True)
    text(0,24,"Tool loan",9,INK,True)
    text(0,37,"Office clear",9,INK,True)
    text(0,51,"No prior push",8.3,INK)
    text(0,64,"Seven actions left",8.3,INK)
    line(0,76,396,76,INK,.7)
    for n, label in enumerate(("7B, image", "7B, gauge", "Approval only", "Required action")):
        text(0,89+n*14,label,8.5,INK,n in (0,3))
    for i,x in enumerate([92,248]):
        item = next(r for r in paths if r["surface"]==i and not r["dropped"])
        file = DATA / "handoff" / "images" / (item["states"][0]["image"]+".png")
        key = f"loan-{i}-000"
        rgb = choices[name, "rgb", key]
        text(x,8,("a    Already in the bay" if not i else "b    Still in the lane"),8.6,INK,True)
        receiver_view(x,13,148,file,i==0)
        for j, val in enumerate([rgb["choice"], choices[name,"gauge",key]["choice"],
                               choices["office-only","gauge",key]["choice"],rgb["expected"]]):
            color = INK if j==3 else (TEAL if val==rgb["expected"] else RED)
            if j==0:
                box(x,79,148,13,"#e1f4ec" if color==TEAL else "#ffebe1",1.5)
            text(x+74,89+j*14,val,8.7,color,j in (0,3),1)
    line(0,120,396,120,RULE,.55)
    line(0,137,396,137,INK,.7)
    c.save()


def boundary():
    rows = json.loads((DATA / "paired" / "border.json").read_bytes())
    item = next(r for r in rows if r["surface"] == 10 and not r["dropped"])
    begin("boundary",105)
    for i,(x,label) in enumerate([(0,"a    At takeover"), (202,"b    After one advance")]):
        state = item["states"][i]
        assert state["view"] == "unknown"
        text(x,8,label,8.4,INK,True)
        for edge in (122,278):
            # Orthographic calibration from receiver/vision.py, units in mm.
            u = x+194*(.5+(edge-55)/1024)
            text(u,8,str(edge),7.5,TEAL,True,1)
            line(u,10,u,15,TEAL,1)
        image(x,16,194,77.6,DATA / "paired" / "images" / (state["image"]+".png"))
        text(x,103,["Straddling the bay boundary","Past the far edge of the bay"][i],8.1,RED,True)
        text(x+194,103,"Gauge   UNKNOWN",7.6,SUB,False,2)
    c.save()


def clock_comparison():
    """Count passes at dispatch deadlines and differences at contact horizons."""
    with (DATA / "pointing" / "clocks.csv").open(encoding="utf8", newline="") as f:
        rows = {(r["weight"], r["clock"], int(r["ms"]), r["control"]): r for r in csv.DictReader(f)}

    def count(weight, clock, time, motion):
        row = rows[weight, clock, time, motion]
        assert int(row["n"]) == (3024 if weight == "assignment" else 1848)
        return int(row["strict"])

    begin("clocks", 154)
    text(0, 9, "a    Passes out of 3,024 by time from dispatch", 8.3, INK, True)
    text(221, 9, "b    Wait minus straight after contact (ms)", 8.3, INK, True)
    left, right = 28, 200
    def tx(ms):
        return left + (ms - 850) * (right - left) / 600
    def ty(n):
        return 120 - (n - 2300) * .105

    for n in (2400, 2600, 2800, 3000):
        y = ty(n)
        line(left, y, right, y)
        text(left - 4, y + 2.5, f"{n:,}", 7.4, SUB, False, 2)
    for ms in (850, 1050, 1250, 1450):
        text(tx(ms), 134, f"{ms:,}", 7.6, SUB, False, 1)
    for x, name, label, color, dashed in [
            (0, "straight", "Straight", BLUE, False),
            (63, "delay100", "Wait 100 ms", RED, True),
            (141, "clearance", "Clearance", TEAL, False)]:
        line(x, 23, x + 14, 23, color, 1.5, dashed)
        text(x + 18, 25.8, label, 7.8, color, True)
        values = [(tx(t), ty(count("assignment", "dispatch", t, name))) for t in range(850, 1451, 50)]
        for a, b in zip(values, values[1:]):
            line(*a, *b, color, 1.4, dashed)
        for i, (px, py) in enumerate(values):
            if name == "clearance":
                box(px - 1.7, py - 1.7, 3.4, 3.4, color, 0)
            elif dashed:
                c.setFillColor(HexColor(WHITE))
                c.setStrokeColor(HexColor(color))
                c.setLineWidth(.9)
                c.circle(px, H - py, 2.1, stroke=1, fill=1)
            else:
                dot(px, py, color)
    text(114, 150, "Time from receipt (ms)", 7.8, INK, True, 1)
    line(214, 16, 214, 150, RULE, .6)

    for x, color, label in ((222, RED, "All assignments"), (309, BLUE, "Distinct pairs")):
        box(x, 19, 7, 7, color, 1)
        text(x + 11, 25.6, label, 7.7, color, True)
    zero = 349
    for x, n in ((265, -30), (293, -20), (321, -10), (349, 0)):
        line(x, 36, x, 120, SUB if n == 0 else RULE, .7)
        text(x, 134, n, 7.4, SUB, False, 1)
    for j, ms in enumerate((200, 400, 600)):
        cy = 49 + 28 * j
        text(221, cy + 2.6, f"+{ms}", 7.6, INK, True)
        for y, w, color in ((cy-5, "assignment", RED), (cy+5, "history_target", BLUE)):
            diff = count(w, "contact", ms, "delay100") - count(w, "contact", ms, "straight")
            end = zero + 2.8 * diff
            if diff:
                box(min(end, zero), y - 3.3, abs(end - zero), 6.6, color, .6)
            else:
                dot(zero, y, color)
            text(max(zero, end) + 5, y + 2.6, f"{diff:+d}" if diff else "0", 7.8, color, True)
    text(303, 150, "Difference in pass counts", 7.8, INK, True, 1)
    c.save()


def timing():
    """Keep both members of a layout pair in the same cell."""
    with (DATA/"field"/"timing.csv").open(encoding="utf8", newline="") as fp:
        rows=list(csv.DictReader(fp))
    orders=("retry", "late", "early", "every")
    cases={}
    for r in rows:
        key=(r["case"].rsplit("-",1)[0],r["method"])
        obs=(int(r["first_timeout"])>0, int(r["verified"]), int(r["ready"]))
        assert obs[1] >= obs[2] and r["verified"] == r["passed"]
        assert cases.setdefault(key,obs)==obs
    def group(case):
        if not cases[case,"early"][0]:
            return 0
        if cases[case,"late"][1]:
            return 1
        return 2 if cases[case,"early"][1] else 3
    names=sorted({name for name,_ in cases}, key=lambda n:(group(n),-cases[n,"early"][2],n))
    assert len(rows)==176 and [sum(group(n)==i for n in names) for i in range(4)]==[10,4,7,1]
    begin("timing",113)
    def cell(x,y,passed,ready):
        if not passed:
            box(x,y,10,10,"#fce5db",1)
            line(x+2.5,y+2.5,x+7.5,y+7.5,RED,1.1)
            line(x+7.5,y+2.5,x+2.5,y+7.5,RED,1.1)
        elif not ready:
            box(x,y,10,10,"#ddeafb",1)
            line(x+2,y+5,x+8,y+5,BLUE,1.6)
        else:
            box(x,y,10,10,TEAL,1)
    xs=[72+11.4*i+3.3*group(n) for i,n in enumerate(names)]
    for i,label in enumerate(("No timeout","Both pass","Early only","Neither")):
        pos=[x for x,n in zip(xs,names) if group(n)==i]
        line(pos[0],16,pos[-1]+10,16,TEAL if i==2 else SUB,1.2)
        text((pos[0]+pos[-1]+10)/2,10.5,label,7.7,TEAL if i==2 else INK,True,1)
    text(0,10.5,"Journal check",8,INK,True)
    text(374,10.5,"W / Ready",8,INK,True,1)
    for j,(method,label) in enumerate(zip(orders,("None","Before finish","First timeout","Every timeout"))):
        y=22+17*j
        text(0,y+8,label,8,TEAL if j==2 else INK,True)
        for x,name in zip(xs,names):
            cell(x,y,*cases[name,method][1:])
        a,b=(sum(int(r[z]) for r in rows if r["method"]==method) for z in ("verified","ready"))
        text(374,y+8,f"{a} / {b}",8.2,TEAL if j==2 else INK,True,1)
    line(0,90,396,90)
    for x,a,b,t in ((0,1,1,"Verified and ready"),(114,1,0,"Verified but held"),(218,0,0,"Failed audit")):
        cell(x,98,a,b)
        text(x+14,106,t,7.8,INK,True)
    text(396,106,"1 cell = 2 shifts",7.8,SUB,True,2)
    c.save()


if __name__=="__main__":
    shift()
    budget()
    handoff()
    harm()
    paired_decisions()
    boundary()
    clock_comparison()
    timing()
