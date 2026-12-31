"""How each of them moves.  A pose is a dict for Figure.draw; f runs 0..1 over a loop, or from the start to the end of a single action."""
from rig import keyed,math
S=math.sin; C=math.cos; TAU=2*math.pi
mix=lambda a,b,u:a+(b-a)*u
ease=lambda u:u*u*(3-2*u)
def blend(p,q,u):
    """One pose turned into another; legs given by where the foot is stay so if both are."""
    o=dict(p)
    for k in set(p)|set(q):
        a,b=p.get(k,q.get(k)),q.get(k,p.get(k))
        if isinstance(a,tuple):
            if isinstance(a[0],str): o[k]=(a[0],)+tuple(mix(x,y,u) for x,y in zip(a[1:],b[1:])) if a[0]==b[0] else (a if u<0.5 else b)
            else: o[k]=tuple(mix(x,y,u) for x,y in zip(a,b))
        elif isinstance(a,(int,float)) and not isinstance(a,bool): o[k]=mix(a,b,u)
    return o
# ---------------------------------------------------------------- the runners
# the ankle's path over a stride: when, how far ahead of the hip, how high, the foot's pitch (toes up +)
RUN=[(0.00,58,25,10),(0.055,33,22,0),(0.11,4,22,0),(0.165,-30,24,-8),(0.22,-64,37,-42),(0.31,-86,64,-76),(0.44,-68,92,-90),(0.58,-14,92,-62),(0.72,42,78,-24),(0.86,76,50,8)]
TALL={'hood':1.0,'hair':1.14,'cowl':1.14}
def step(keys,f,who):
    t,(x,y,p)=TALL[who],keyed(keys,f); return ('foot',x*(1+(t-1)*.6),22+(y-22)*t,p)
def run(f,who):
    c=lambda k=1,o=0.0:C(TAU*(k*f+o)); hot=who!='hood'
    return dict(hip=(0,22+(76-7*c(2,-0.24))*TALL[who]),lean=33+3*c(2,0.1),head=6+3.5*c(2,-0.05),near=step(RUN,f,who),far=step(RUN,f+0.5,who),twist=c(1),
        arm=(-18-56*c(1,-0.02),76-6*c(1,-0.06),0),farm=(-10+58*c(1,-0.02),80+6*c(1,-0.06),0),phase=f,wind=(-92 if hot else -95)+5*c(2,0.1),curve=4,amp=24,waves=0.95,coat=-64+9*c(2,0.2),coata=17)
def aimed(q,way):
    q=dict(q); 
    if way<0: q.update(arm=(-66,-4,0),look=-1,lean=q['lean']*0.72,twist=-0.9)
    else: q.update(arm=(58,6,0),twist=0.9)
    return q
def aimf(f,who): return aimed(run(f,who),1)
def aimb(f,who): return aimed(run(f,who),-1)
def idle(f,who):
    b=S(TAU*f); return dict(hip=(0,22+91*TALL[who]+1.6*b),lean=6+1.2*b,head=2-1.5*S(TAU*(f-0.12)),near=('foot',-26,22,0),far=('foot',30,22,0),arm=(-10+2*b,16+3*b,0),farm=(14-2*b,20,0),
        phase=f,wind=-66,curve=-4,amp=13,waves=0.8,len=0.94,coat=-30,coata=7)
AIR=[ # rising fast 0 .. the top 0.5 .. falling fast 1: hip, lean, head, near thigh/knee/foot, far thigh/knee/foot, near arm, far arm, wind, coat
 (0.00,106,26,-4, 88,96,-6, -40,18,-44, -62,60, 96,40, -62,-30),
 (0.22,106,24,-2, 96,112,-10, -18,60,-50, -46,70, 92,46, -68,-34),
 (0.45,104,22,4, 92,112,-14, 34,104,-34, -10,74, 78,56, -88,-55),
 (0.65,103,17,8, 74,84,-12, 26,96,-36, -52,30, 84,40, -118,-86),
 (0.85,104,12,10, 52,46,-8, 4,66,-30, -96,-8, 100,22, -138,-112),
 (1.00,105,10,12, 42,28,-2, -8,46,-20, -112,-14, 108,18, -146,-120)]
def air(f,who):
    h,l,hd,a,b,c_,d,e,g,s1,e1,s2,e2,w,ct=keyed(AIR,f,False)
    return dict(hip=(0,h),lean=l,head=hd,near=('ang',a,b,c_),far=('ang',d,e,g),arm=(s1,e1,0),farm=(s2,e2,0),phase=1.6*f,wind=w,curve=10*(0.5-f),amp=17,waves=0.8,coat=ct,coata=10,twist=mix(0.8,-0.2,f))
def airf(f,who): return aimed(air(f,who),1)
def airb(f,who): return aimed(air(f,who),-1)
def flip(f,who):
    a=air(0.18,who); t=dict(hip=(0,126),lean=48,head=26,near=('ang',112,128,-10),far=('ang',98,122,-20),arm=(24,72,0),farm=(34,78,0),wind=-92,amp=14,curve=0,coat=-60); z=air(0.5,who)
    q=blend(a,t,ease(min(1,f/0.22))) if f<0.7 else blend(t,z,ease((f-0.7)/0.3)); u=min(1,max(0,(f-0.04)/0.9)); r=-360*(0.5-0.5*C(math.pi*u)*(1-0.12*S(math.pi*u)))
    q.update(roll=r,phase=1.2*f,wind=-90-r*0.72 if False else -96-0.0*r,curve=-60*S(math.pi*u),amp=16); q['free']=True; return q
def dash(f,who):
    w=S(TAU*f); return dict(hip=(10,74+1.5*w),lean=64,head=0+1.5*w,near=('ang',-62+2*w,10,-46),far=('ang',84,96-3*w,-20),arm=(-104+3*w,14,0),farm=(-96-3*w,20,0),phase=f,wind=-92,curve=0,amp=10,waves=1.1,len=1.3,spread=0.78,coat=-86,coata=9,twist=0.4)
def land(f,who):
    a=dict(hip=(0,62),lean=44,head=8,near=('foot',-50,28,-24),far=('foot',44,22,0),arm=(-74,30,0),farm=(38,44,0),wind=-150,curve=30,amp=10,phase=0,coat=-120,coata=8,twist=-0.5)
    m=dict(a,hip=(0,58),lean=52,head=4,arm=(-60,44,0),farm=(24,40,0),wind=-122,phase=0.25,coat=-96); r=run(0.10,who); r['near'],r['far']=run(0.10,who)['far'],run(0.10,who)['near']; r['arm'],r['farm']=r['farm'],r['arm']; r['phase']=0.9
    return blend(a,m,ease(f/0.35)) if f<0.35 else blend(m,r,ease((f-0.35)/0.65))
def hurt(f,who):
    a=dict(hip=(-4,100),lean=-16,head=22,near=('ang',44,40,14),far=('ang',-18,46,-20),arm=(62,40,0),farm=(88,24,0),wind=-60,amp=20,curve=26,phase=0,coat=-20,coata=12,twist=-0.6)
    k=run(0.62,who); k['phase']=1.0
    b=dict(a,lean=-24,head=30,hip=(-8,98),arm=(84,30,0),farm=(104,18,0),phase=0.3)
    n=ang_legs(k,who); return blend(a,b,ease(f/0.4)) if f<0.4 else blend(b,n,ease((f-0.4)/0.6))
LEN={'hood':(47,50),'hair':(61.7,52.2),'cowl':(61.7,52.2)}
def ang_legs(q,who):
    """The same pose with its legs given by angles."""
    import numpy as np; from rig import ik; q=dict(q); h=np.array([0,-q['hip'][1]],float)
    for k in ('near','far'):
        _,x,y,p=q[k]; t,s=ik(np.zeros(2),np.array([x,-y])-h,*LEN[who]); q[k]=('ang',t,t-s,p-s)
    return q
def hover(f,who):
    b=S(TAU*f); return dict(hip=(0,108+2*b),lean=20+2*b,head=2,near=('ang',58+4*b,82-4*b,-26),far=('ang',12-4*b,58+4*b,-34),arm=(-58-5*b,46,0),farm=(66+5*b,36,0),phase=f,wind=-100,curve=6,amp=20,coat=-72,coata=14,twist=0.4)
# ---------------------------------------------------------------- the Phantom
PRUN=[(0.00,84,29,40),(0.055,48,29,43),(0.11,8,31,40),(0.165,-38,36,24),(0.22,-80,46,-10),(0.32,-114,84,-54),(0.45,-88,114,-70),(0.60,-16,114,-46),(0.74,58,100,-4),(0.87,106,66,26)]
def prun(f,who):
    c=lambda k=1,o=0.0:C(TAU*(k*f+o))
    return dict(hip=(0,119-10*c(2,-0.24)),lean=50+4*c(2,0.12),head=-2+4*c(2,-0.04),near=('foot',*keyed(PRUN,f)),far=('foot',*keyed(PRUN,f+0.5)),twist=0.9*c(1),
        arm=(-34-52*c(1,-0.03),36-12*c(1),0),farm=(62+34*c(1,-0.03),34+16*c(1),0),phase=f,wind=-96+5*c(2,0.05),curve=2,amp=21,waves=1.0,coat=-74+8*c(2),coata=17)
def pidle(f,who):
    b=S(TAU*f); return dict(hip=(0,146+3*b),lean=20+2*b,head=-6-2*b,near=('foot',-30,34,30),far=('foot',36,34,34),arm=(-24+4*b,40+5*b,0),farm=(34-4*b,40,0),phase=f,wind=-74,curve=-10,amp=17,waves=0.85,len=0.95,coat=-36,coata=9)
def tell(f,who):
    """Winding up: it sinks, its arms drawn back, its cloak lifting."""
    u=ease(f); a=pidle(0,who); b=dict(hip=(-6,88),lean=62,head=-14,near=('foot',-56,34,30),far=('foot',52,30,44),arm=(-118,30,0),farm=(-70,50,0),wind=-112,curve=14,amp=24,coat=-90); q=blend(a,b,u); q['phase']=f*1.2; return q
PAIR=[(0.0,128,40,-10, 104,112,10, -44,26,-30, -100,24, 92,26, -78,-60),
 (0.4,126,42,-6, 100,110,-6, -8,86,-30, -70,30, 98,30, -90,-76),
 (0.7,126,34,2, 78,84,-8, 14,84,-26, 40,56, 74,40, -118,-104),
 (1.0,128,28,8, 48,40,4, -12,56,-16, 108,30, 60,44, -138,-126)]
def pair_(f,who):
    h,l,hd,a,b,c_,d,e,g,s1,e1,s2,e2,w,ct=keyed(PAIR,f,False)
    return dict(hip=(0,h),lean=l,head=hd,near=('ang',a,b,c_),far=('ang',d,e,g),arm=(s1,e1,0),farm=(s2,e2,0),phase=1.5*f,wind=w,curve=8*(0.5-f),amp=20,coat=ct,coata=12)
def burst(f,who):
    w=S(TAU*f); return dict(hip=(6,104+3*w),lean=72+w,head=-14,near=('ang',-58+3*w,14,-16),far=('ang',78-3*w,104,-10),arm=(-96+4*w,18,0),farm=(94-3*w,8,0),phase=f,wind=-91,curve=0,amp=11,waves=1.2,len=1.32,spread=0.72,coat=-84,coata=10)
def stun(f,who):
    b=S(TAU*f); return dict(hip=(4*b,104),lean=44+5*b,head=26+7*S(TAU*(f-0.15)),near=('foot',-34,34,30),far=('foot',34,32,38),arm=(2+7*b,18,0),farm=(20+7*b,14,0),phase=f,wind=-46,curve=-6,amp=9,len=0.74,spread=0.85,coat=-16,coata=5)
def getup(f,who):
    a=stun(0,who); b=prun(0.9,who); u=ease(f); q=blend(a,b,u); q['hip']=(0,mix(92,118,u)); q['phase']=f; return q
def rise(f,who):
    """Up out of the street: arms thrown up, cloak dragged below, opening out."""
    a=dict(hip=(0,150),lean=4,head=10,near=('ang',10,14,0),far=('ang',-8,20,-6),arm=(150,10,0),farm=(158,10,0),wind=-22,curve=-14,amp=12,coat=-14,phase=0)
    b=dict(a,hip=(0,140),lean=24,head=-4,near=('ang',70,86,0),far=('ang',-20,60,-20),arm=(-70,40,0),farm=(84,30,0),wind=-84,curve=0,amp=22,coat=-60,phase=0.8); return blend(a,b,ease(f))
def pland(f,who):
    a=dict(hip=(0,78),lean=60,head=-12,near=('foot',-70,36,20),far=('foot',58,30,46),arm=(-60,30,0),farm=(34,20,0),wind=-146,curve=26,amp=12,phase=0,coat=-116)
    r=prun(0.6,who); r['phase']=0.8; return blend(a,r,ease(f))
RUNNER=dict(run=(run,16,1),aimf=(aimf,16,1),aimb=(aimb,16,1),idle=(idle,12,1),air=(air,10,0),airf=(airf,10,0),airb=(airb,10,0),flip=(flip,12,0),dash=(dash,8,1),land=(land,6,0),hurt=(hurt,6,0),hover=(hover,8,1))
PHANTOM=dict(run=(prun,16,1),idle=(pidle,12,1),tell=(tell,7,0),air=(pair_,8,0),burst=(burst,8,1),stun=(stun,10,1),getup=(getup,6,0),rise=(rise,6,0),land=(pland,5,0))
