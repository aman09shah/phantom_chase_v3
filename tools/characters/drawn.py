"""The hooded runner drawn in the game's own way, as the droid is: flat shapes, a dark outline, a lit top, a shaded
underside and one bright light.  Bakes every frame of every move to assets/characters/drawn_*.png.

    python tools/characters/drawn.py

Units: the game's pixels from the feet, x forward, y up negative.  A limb's angle: 0 straight down, + forward.
"""
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
import pygame as pg

OUT = os.path.join(os.path.dirname(__file__), '..', '..', 'assets', 'characters')
SS=8                # drawn this many times over, and brought down to
ART=2.0             # ...the sheets' size
def mix(a,b,t): return tuple(int(x+(y-x)*t) for x,y in zip(a,b))
def spline(pts,n=10,closed=True):
    out=[];m=len(pts)
    for i in range(m if closed else m-1):
        p0,p1,p2,p3=(pts[(i+k)%m] if closed else pts[max(0,min(m-1,i+k))] for k in(-1,0,1,2))
        for j in range(n):
            t=j/n; out.append(tuple(.5*((2*b)+(c-a)*t+(2*a-5*b+4*c-d)*t*t+(3*b-a-3*c+d)*t**3) for a,b,c,d in zip(p0,p1,p2,p3)))
    return out if closed else out+[pts[-1]]
def limb(a,b,ra,rb,n=10):
    """A tapered slab from a to b."""
    th=math.atan2(b[1]-a[1],b[0]-a[0]); o=[]
    for k in range(n+1): w=th+math.pi/2+math.pi*k/n; o.append((a[0]+ra*math.cos(w),a[1]+ra*math.sin(w)))
    for k in range(n+1): w=th-math.pi/2+math.pi*k/n; o.append((b[0]+rb*math.cos(w),b[1]+rb*math.sin(w)))
    return o
class Canvas:
    def __init__(s,w,h,ax,ay,line=(9,9,15)):
        s.w,s.h,s.ax,s.ay,s.line=w,h,ax,ay,line; s.big=pg.Surface((w*SS,h*SS),pg.SRCALPHA)
    def P(s,pts): return [((s.ax+x)*SS,(s.ay+y)*SS) for x,y in pts]
    def part(s,pts,fill,light=None,shade=None,edge=1.15,lit=(-.5,-1.3),dark=(.6,1.6)):
        """One flat part: a dark outline, its colour, its upper edge lit and its underside shaded -- each a hard step."""
        q=s.P(pts); m0=int(edge*SS)+3; x0,y0=int(min(x for x,_ in q))-m0,int(min(y for _,y in q))-m0
        size=int(max(x for x,_ in q))-x0+m0,int(max(y for _,y in q))-y0+m0
        lay=pg.Surface(size,pg.SRCALPHA); pg.draw.polygon(lay,(255,255,255,255),[(x-x0,y-y0) for x,y in q]); m=pg.mask.from_surface(lay)
        rim=m.to_surface(setcolor=(*s.line,255),unsetcolor=(0,0,0,0))
        for k in range(28):
            a=2*math.pi*k/28; s.big.blit(rim,(x0+edge*SS*math.cos(a),y0+edge*SS*math.sin(a)))
        body=m.to_surface(setcolor=(*fill,255),unsetcolor=(0,0,0,0))
        for col,(dx,dy) in ((shade,dark),(light,lit)):
            if col is None: continue
            r=m.copy(); r.erase(m,(round(-dx*SS),round(-dy*SS)))            # what of it is within that step of its edge
            body.blit(r.to_surface(setcolor=(*col,255),unsetcolor=(0,0,0,0)),(0,0))
        s.big.blit(body,(x0,y0))
    def flat(s,pts,col): pg.draw.polygon(s.big,col,s.P(pts))
    def glow(s,at,r,col,k=.5):
        for i in range(10,0,-1):
            q=pg.Surface((2*int(r*SS*i/10)+2,)*2,pg.SRCALPHA); pg.draw.circle(q,tuple(int(c*k/8) for c in col),q.get_rect().center,int(r*SS*i/10)); s.big.blit(q,((s.ax+at[0])*SS-q.get_width()/2,(s.ay+at[1])*SS-q.get_height()/2),special_flags=pg.BLEND_RGB_ADD)
    def out(s,scale): return pg.transform.smoothscale(s.big,(round(s.w*scale),round(s.h*scale)))
def joint(a,ang,l): r=math.radians(ang); return (a[0]+l*math.sin(r),a[1]+l*math.cos(r))      # 0 = straight down, + forward
SCH={'slate':dict(coat=(70,84,138),leg=(44,50,86),gear=(104,118,168),scarf=(255,46,170),glow=(255,70,190)),
     'teal':dict(coat=(8,134,142),leg=(18,72,86),gear=(40,170,176),scarf=(255,46,170),glow=(255,70,190)),
     'violet':dict(coat=(104,70,170),leg=(56,40,98),gear=(142,108,206),scarf=(0,232,255),glow=(120,245,255))}
THIGH,SHIN,ANKLE=12.2,11.5,2.9
def ik(hx,hy,x,y):
    """Thigh and shin angles that put the ankle at (x, y up) from a hip at (hx, hy up), the knee to the front."""
    dx,dy=x-hx,hy-y; r=min(THIGH+SHIN-.05,max(6,math.hypot(dx,dy))); a=math.degrees(math.atan2(dx,dy))
    k=math.degrees(math.acos((THIGH**2+r*r-SHIN**2)/(2*THIGH*r))); th=a+k
    kx,ky=THIGH*math.sin(math.radians(th)),THIGH*math.cos(math.radians(th)); tx,ty=r*math.sin(math.radians(a)),r*math.cos(math.radians(a))
    return th,math.degrees(math.atan2(tx-kx,ty-ky))
def keyed(keys,t):
    """A smooth loop through keys [(t, values...)], t from 0 to 1."""
    t%=1; n=len(keys); i=max(k for k in range(n) if keys[k][0]<=t); g=lambda k:(keys[k%n][0]+k//n,)+keys[k%n][1:]
    p=[g(i+k) for k in(-1,0,1,2)]; u=(t-p[1][0])/(p[2][0]-p[1][0])
    return [.5*((2*b)+(c-a)*u+(2*a-5*b+4*c-d)*u*u+(3*b-a-3*c+d)*u**3) for a,b,c,d in zip(*(q[1:] for q in p))]
# one foot round a stride: when, the ankle from the body (x, up), the foot's tilt.  On the road it goes back as the street does
STEP=[(0,10.5,ANKLE,10),(.08,0,ANKLE,0),(.17,-12,4.6,-34),(.3,-17.5,12,-74),(.45,-10,17.5,-72),(.6,3,15.5,-34),(.75,13,10.5,4),(.9,15.5,5.4,18)]
mixd=lambda a,b,k:{n:(tuple(x+(y-x)*k for x,y in zip(a[n],b[n])) if isinstance(a[n],tuple) else a[n]+(b[n]-a[n])*k) for n in a}
def run(f,n=16,aim=None):
    u=f/n; hip=24.9-1.5*math.cos(4*math.pi*(u-.08)); legs=[]
    for off in(0,.5):
        x,y,ft=keyed(STEP,u+off); legs.append((*ik(0,hip,x,max(ANKLE-.4,y)),ft))
    sw=math.cos(2*math.pi*u); na=8-46*sw; fa=8+46*sw
    q=dict(hip=hip,lean=15+2*math.sin(4*math.pi*u),near=legs[0],far=legs[1],na=(na,na+78),fa=(fa,fa+78),drop=5.,len=38.)
    if aim=='b': q['na']=(-82,-90); q['lean']-=3
    if aim=='f': q['na']=(84,90)
    return q
RISE=dict(hip=30.,lean=20.,near=(82.,-12.,-6.),far=(-24.,-58.,-60.),na=(-66.,6.),fa=(74.,128.),drop=17.,len=35.)
APEX=dict(hip=30.5,lean=12.,near=(64.,-34.,-20.),far=(10.,-74.,-50.),na=(-40.,34.),fa=(56.,104.),drop=2.,len=37.)
FALL=dict(hip=30.,lean=6.,near=(38.,2.,10.),far=(-8.,-44.,-24.),na=(-96.,-52.),fa=(92.,140.),drop=-24.,len=31.)
DASH=dict(hip=19.,lean=58.,near=(70.,12.,18.),far=(-50.,-74.,-74.),na=(-86.,-74.),fa=(-64.,-56.),drop=-6.,len=44.)
TUCK=dict(hip=24.,lean=34.,near=(112.,-22.,-10.),far=(98.,-30.,-16.),na=(70.,128.),fa=(80.,134.),drop=-2.,len=27.)
HURT=dict(hip=25.,lean=-20.,near=(40.,4.,24.),far=(-16.,-34.,-10.),na=(62.,96.),fa=(80.,112.),drop=7.,len=26.)
def air(k): return mixd(RISE,APEX,k*2) if k<.5 else mixd(APEX,FALL,k*2-1)
def still(hip,lean,x1,x2,na,fa,drop,len_): return dict(hip=hip,lean=lean,near=(*ik(0,hip,x1,ANKLE),0.),far=(*ik(0,hip,x2,ANKLE),0.),na=na,fa=fa,drop=drop,len=len_)
def land(k):
    q=still(15.5+9*k,26-9*k,7-4*k,-9+3*k,(-44.+10*k,24.),(40.,96.),-14+18*k,33.); return q
def idle(f,n=12):
    b=math.sin(2*math.pi*f/n); return still(26+.5*b,4.,4.5,-5.5,(-10.+2*b,14.),(12.,32.),12+2*b,30.)
def hover(f,n=8):
    b=math.sin(2*math.pi*f/n); return dict(hip=29+b,lean=8.,near=(20.+5*b,-10.,-16.),far=(-6.-4*b,-32.,-28.),na=(-60.+6*b,-20.),fa=(58.-6*b,92.),drop=-13+3*b,len=33.)
def aimed(q,way): return dict(q,na=(-82.,-90.) if way=='b' else (84.,90.))
MOVES={'run':(16,1),'aimf':(16,1),'aimb':(16,1),'idle':(12,1),'air':(10,0),'airf':(10,0),'airb':(10,0),'flip':(12,0),'dash':(8,1),'land':(6,0),'hurt':(6,0),'hover':(8,1)}
def pose(move,f):
    """(the pose, where the scarf is in its wave, the turn of the whole figure in degrees)"""
    n=MOVES[move][0]; k=f/max(1,n-1); w=f/n
    if move in('run','aimf','aimb'): return run(f,aim=move[3:] or None),w,0
    if move=='idle': return idle(f),w,0
    if move[:3]=='air': q=air(k); return aimed(q,move[3:]) if move[3:] else q,k*1.4,0
    if move=='flip':
        into=min(1,min(k,1-k)*5); return mixd(APEX,TUCK,into),k*1.5,-360*(k*k*(3-2*k))
    if move=='dash': b=math.sin(2*math.pi*w); return dict(DASH,far=(-50+5*b,-74+4*b,-74),near=(70-4*b,12,18),drop=-6+2*b),w*2,0
    if move=='land': return land(k),k,0
    if move=='hurt': return mixd(HURT,run(0),max(0,k-.35)/.65*.75),k*1.3,0
    return hover(f),w,0
def draw(q,scheme,t=0.,w=130,h=100,ax=86,ay=88):
    c=SCH[scheme]; C=Canvas(w,h,ax,ay); K=(14,13,24)
    L=lambda col,k=.28: mix(col,(255,255,255),k); D=lambda col,k=.38: mix(col,(10,8,26),k)
    far=lambda col: D(col,.45)
    hip=(0,-q['hip']); lean=math.radians(q['lean']); up=lambda k,x=0:(hip[0]+k*math.sin(lean)+x*math.cos(lean),hip[1]-k*math.cos(lean)+x*math.sin(lean))
    neck,sh=up(18),up(15.5)
    def leg(a,cl,cg,x):
        th,shn,ft=a; h0=(hip[0]+x,hip[1]); k=joint(h0,th,12.2); an=joint(k,shn,11.5)
        C.part(limb(h0,k,4.3,3.3),cl,L(cl,.18),D(cl))
        r=math.radians(ft); f=lambda u,v:(an[0]+u*math.cos(r)+v*math.sin(r),an[1]-u*math.sin(r)+v*math.cos(r))
        C.part(limb(k,an,3.2,2.7),cg,L(cg),D(cg))                                   # a greave over the shin
        C.part(spline([f(-3.2,-2.6),f(1.8,-2.8),f(4,-.4),f(7.4,.6),f(7.6,2.9),f(-3.4,2.9)],5),cg,L(cg),D(cg))
        C.flat([f(-3.3,1.9),f(7.6,1.9),f(7.5,3),f(-3.4,3)],K)                       # the sole
        C.part([(k[0]+dx,k[1]+dy) for dx,dy in((-2.4,-2.6),(2.6,-2.3),(3.1,1.2),(.4,3.2),(-2.6,1.6))],L(cg,.1),L(cg,.4),None,.9)      # the knee
    def arm(a,cu,cg,x,hand):
        s0=up(15,x); e=joint(s0,a[0],8.4); wr=joint(e,a[1],7.2)
        C.part(limb(s0,e,3.4,2.5),cu,L(cu),D(cu)); C.part(limb(e,wr,2.9,2.5),cg,L(cg),D(cg))
        r=math.radians(a[1]); g=lambda u,v:(wr[0]+u*math.sin(r)+v*math.cos(r),wr[1]+u*math.cos(r)-v*math.sin(r))
        C.part([g(-2.6,-2.9),g(-.6,-3.2),g(-.6,3.2),g(-2.6,2.9)],c['scarf'] if x<0 else far(c['scarf']),None,None,.8)          # the cuff
        C.part(spline([g(.2,-2.3),g(3.2,-2.6),g(4.5,-1),g(4.4,1.5),g(2.8,2.6),g(.2,2.1)],5),hand,L(hand,.3),None,1.0)
        C.flat([g(2.2,.2),g(4.2,.1),g(4.2,.7),g(2.2,.8)],K)                     # its fingers closed
    sway=lambda k:math.sin(t*6.283+k)
    # the scarf, two tails, far one first: one flat ribbon with a fold
    def tail(y0,len_,drop,amp,col,ph,wd):
        a=up(19.5,-2); top=[];bot=[]
        for i in range(9):
            u=i/8; x=a[0]-len_*u; y=a[1]+y0+drop*u+amp*u*sway(ph-u*4); ww=wd*(1+.8*u)
            top.append((x,y-ww/2)); bot.append((x,y+ww/2))
        (tx,ty),(bx,by)=top[-1],bot[-1]
        end=[(tx-6,ty-1.2),(tx+1.5,(ty+by)/2),(bx-3.5,by+2)]                    # cut to a swallow's tail
        C.part(spline(top,5,False)+end+spline(bot,5,False)[::-1],col,L(col,.35),D(col,.35),1.0,(0,-1.1),(0,1.5))
    leg(q['far'],far(c['leg']),far(c['gear']),-1.2); arm(q['fa'],far(c['coat']),far(c['gear']),2.5,far(c['leg']))
    tail(3.2,q['len']*.84,q['drop']+4.5,4,D(c['scarf'],.4),1.2,4.2)
    # the coat's tail, split, blown back
    b=up(1,-4.2); f0=up(1,3.6)
    C.part(spline([up(7,-4.6),up(6,4.6),(f0[0]+1.5,f0[1]+5),(f0[0]-2,f0[1]+9.5),(b[0]-4,b[1]+12+sway(0)),(b[0]-13,b[1]+13.5+1.6*sway(.6)),(b[0]-9.5,b[1]+8),(b[0]-3,b[1]+2)],6),D(c['coat'],.25),None,D(c['coat'],.5))
    leg(q['near'],c['leg'],c['gear'],.6)
    # the torso: a coat closed over the chest, a belt, a strap
    C.part(spline([up(19,-4.6),up(19.5,3),up(15,6.1),up(8,5.2),up(1,4.9),up(0,-4.3),up(8,-5.1),up(14.5,-6)],7),c['coat'],L(c['coat']),D(c['coat']))
    C.flat([up(16.5,5.4),up(14.6,5.8),up(2.6,-4.4),up(4.8,-4.6)],K)
    C.part([up(4.3,-4.9),up(4.3,5.2),up(1.3,5.1),up(1.3,-4.6)],K,None,None,.6); C.flat([up(4,1.4),up(4,4),up(1.6,4),up(1.6,1.4)],c['scarf'])
    # the hood: a cowl with a point behind, the dark inside it, one slit of light
    hd=up(25,1.4); hk=.9; tl=math.radians(-q['lean']*.55)
    def H(x,y): x,y=x*hk,y*hk; return (hd[0]+x*math.cos(tl)+y*math.sin(tl),hd[1]-x*math.sin(tl)+y*math.cos(tl))
    tail(0,q['len'],q['drop'],5,c['scarf'],0,5.2)
    hood=spline([H(1,-10.4),H(6,-7.6),H(9.4,-2.6)],6,False)+[H(9.6,-1.6)]+spline([H(8.2,2.6),H(5.6,7.4),H(-2,8.4),H(-6.4,5),H(-8,.6)],6,False)+spline([H(-9.6,-3),H(-14.2,-6.4)],4,False)+spline([H(-8.4,-7.6),H(-4,-9.8)],5,False)
    C.part(hood,c['coat'],L(c['coat'],.34),D(c['coat'],.34),1.25)
    C.flat([H(-7.6,-4.6),H(-3.4,-3.4),H(-2.2,4.8),H(-3.2,4.8),H(-4.4,-2.6)],D(c['coat'],.34))             # a fold down its side
    C.flat(spline([H(3.4,-5.6),H(8.6,-1.9)],4,False)+spline([H(7.3,2.4),H(5,6),H(1.6,4.6),H(.2,.6),H(1.2,-3.4)],6,False),K)
    C.flat([H(2.4,1.9),H(7.5,1.5),H(5.2,5.5),H(2.6,4.5)],mix(K,c['leg'],.55))                              # the mask
    C.glow(H(5.6,-.9),3.2,c['glow'],.7)
    C.flat([H(2.7,-2.3),H(8,-1),H(7.5,.6),H(4,.1)],c['glow']); C.flat([H(5,-1.35),H(7.7,-.75),H(7.4,.1),H(5.2,-.35)],(255,236,250))
    # the scarf round the neck, over the hood's hem
    C.part(spline([up(16.6,-5),up(20.6,-5.6),up(20.4,1),up(20,6.4),up(16.8,6.8),up(15.4,1)],6),c['scarf'],L(c['scarf'],.4),D(c['scarf'],.35),1.1)
    arm(q['na'],c['coat'],c['gear'],-1.2,c['leg'])
    s0=up(15.6,-1.2); C.part(spline([(s0[0]-4.2,s0[1]+1.2),(s0[0]-2.4,s0[1]-3.6),(s0[0]+2.6,s0[1]-3.4),(s0[0]+4,s0[1]+1.4),(s0[0],s0[1]+3)],6),c['gear'],L(c['gear'],.4),D(c['gear']),1.05)     # a shoulder plate
    return C


def one(job):
    """A frame in one scheme, at the sheets' size; 'mask' is where its scarf and its light are, in white."""
    move,f,scheme=job; q,t,turn=pose(move,f)
    def art(c):
        SCH['_']=c; C=draw(q,'_',t); big=C.big
        if turn:                                        # a somersault goes round its middle
            mid=((C.ax+2)*SS,(C.ay-30)*SS); r=pg.transform.rotozoom(big,turn,1); a=math.radians(turn); w,h=big.get_size()
            vx,vy=w/2-mid[0],h/2-mid[1]; x=mid[0]+vx*math.cos(a)+vy*math.sin(a); y=mid[1]-vx*math.sin(a)+vy*math.cos(a)
            big=pg.Surface((w,h),pg.SRCALPHA); big.blit(r,(x-r.get_width()/2,y-r.get_height()/2))
        return pg.transform.smoothscale(big,(round(C.w*ART),round(C.h*ART)))
    if scheme!='mask': s=art(SCH[scheme])
    else:
        import numpy as np
        base=dict(SCH['slate']); a,b=(pg.surfarray.array3d(art(dict(base,scarf=v,glow=v))).astype(int) for v in((255,0,0),(0,0,0)))
        g=np.clip((a[...,0]-b[...,0])*2,0,255).astype(np.uint8); s=pg.Surface(g.shape,pg.SRCALPHA); pg.surfarray.pixels3d(s)[:]=g[...,None]; pg.surfarray.pixels_alpha(s)[:]=255
    return pg.image.tobytes(s,'RGBA'),s.get_size()


def bake():
    jobs=[(m,f) for m,(n,_) in MOVES.items() for f in range(n)]; kinds=[*SCH,'mask']
    with ProcessPoolExecutor(6) as pool: got=dict(zip([(k,*j) for k in kinds for j in jobs],pool.map(one,[(*j,k) for k in kinds for j in jobs],chunksize=8)))
    art={k:pg.image.frombytes(*got[k],'RGBA') for k in got}
    boxes=[art[('slate',*j)].get_bounding_rect() for j in jobs]; W=1800; x=y=row=0; at=[]
    for b in boxes:
        if x+b.w>W: x,y,row=0,y+row+1,0
        at.append([x,y,b.w,b.h,b.x,b.y]); x+=b.w+1; row=max(row,b.h)
    for k in kinds:
        s=pg.Surface((W,y+row),pg.SRCALPHA)
        for j,b,a in zip(jobs,boxes,at): s.blit(art[(k,*j)],a[:2],b)
        pg.image.save(s.convert(8) if False else s,os.path.join(OUT,f'drawn_{k}.png'))
    moves,n={},0
    for m,(c,loops) in MOVES.items(): moves[m]=[n,c,loops]; n+=c
    json.dump(dict(art=ART,box=[int(130*ART),int(100*ART)],moves=moves,frames=at),open(os.path.join(OUT,'drawn.json'),'w'))
    print(len(jobs),'frames',(W,y+row),[os.path.getsize(os.path.join(OUT,f'drawn_{k}.png'))//1024 for k in kinds],'KB')


if __name__=='__main__': bake()
