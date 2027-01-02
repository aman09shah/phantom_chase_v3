"""The droid and the Phantom, large: the same two designs, lit as a close-up is, for the main menu's visions
(phantom_chase/visions.py).  Writes assets/menu/visions/*.png.

    python tools/make_menu_visions.py
"""
import math, numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageChops
S=2
def blur(m,r): return m.filter(ImageFilter.GaussianBlur(r*S))
def spline(p,n=14,closed=True):
    o=[];m=len(p)
    for i in range(m if closed else m-1):
        a,b,c,d=(p[(i+k)%m] if closed else p[max(0,min(m-1,i+k))] for k in(-1,0,1,2))
        for j in range(n):
            t=j/n;o.append(tuple(.5*(2*B+(C-A)*t+(2*A-5*B+4*C-D)*t*t+(3*B-A-3*C+D)*t**3) for A,B,C,D in zip(a,b,c,d)))
    return o if closed else o+[p[-1]]
class Pic:
    def __init__(s,w,h,org,k): s.w,s.h,s.o,s.k=w,h,org,k; s.im=Image.new('RGBA',(w*S,h*S),(0,0,0,0))
    def px(s,p): return [((s.o[0]+x*s.k)*S,(s.o[1]+y*s.k)*S) for x,y in p]
    def mask(s,p,close=True):
        m=Image.new('L',s.im.size,0); ImageDraw.Draw(m).polygon(s.px(p),fill=255); return m
    def rrect(s,x,y,w,h,r,rot=0,about=None):
        pts=[]
        for cx,cy,a0 in((x+w-r,y+r,-90),(x+w-r,y+h-r,0),(x+r,y+h-r,90),(x+r,y+r,180)):
            for i in range(9): a=math.radians(a0+i*90/8); pts.append((cx+r*math.cos(a),cy+r*math.sin(a)))
        if rot:
            a=math.radians(rot); ox,oy=about; pts=[(ox+(X-ox)*math.cos(a)-(Y-oy)*math.sin(a),oy+(X-ox)*math.sin(a)+(Y-oy)*math.cos(a)) for X,Y in pts]
        return pts
    def put(s,m,col,a=1.):
        m=m.point(lambda v:int(v*a)) if a<1 else m; lay=Image.new('RGBA',s.im.size,(*col,0)); lay.putalpha(m); s.im=Image.alpha_composite(s.im,lay)
    def grad(s,m,c0,c1,ang=90,box=None):
        """Filled from c0 to c1 along *ang* (90: down)."""
        b=m.getbbox()
        if not b: return
        w,h=b[2]-b[0],b[3]-b[1]; y,x=np.mgrid[0:h,0:w]; a=math.radians(ang); t=(x/w-.5)*math.cos(a)+(y/h-.5)*math.sin(a); t=np.clip(t/(abs(math.cos(a))+abs(math.sin(a)))+.5,0,1)[...,None]
        c=(np.array(c0)*(1-t)+np.array(c1)*t).astype(np.uint8); g=Image.new('RGB',s.im.size); g.paste(Image.fromarray(c),b[:2]); g=g.convert('RGBA'); g.putalpha(m); s.im=Image.alpha_composite(s.im,g)
    def rim(s,m,d,col,soft=1.2,a=1.):
        """The light along the edge that faces *d* (px)."""
        sh=ImageChops.offset(m,int(-d[0]*S),int(-d[1]*S)); r=ImageChops.subtract(m,sh); s.put(ImageChops.multiply(blur(r,soft),m),col,a)
    def shade(s,m,d,soft,a=.6,col=(4,3,12)):
        sh=ImageChops.subtract(m,ImageChops.offset(m,int(d[0]*S),int(d[1]*S))); s.put(ImageChops.multiply(blur(sh,soft),m),col,a)
    def glow(s,m,col,r,a=1.):
        g=np.asarray(blur(m,r)).astype(float)/255*a; b=np.asarray(s.im).astype(float); al=b[...,3:]/255
        rgb=b[...,:3]*al+np.array(col)*g[...,None]*(1); na=np.clip(al+g[...,None]*.9,0,1); out=np.concatenate([np.clip(rgb/np.maximum(na,1e-3),0,255),na*255],2); s.im=Image.fromarray(out.astype(np.uint8),'RGBA')
    def done(s): return s.im.resize((s.w,s.h),Image.LANCZOS)
AMBER,PINK=(255,176,40),(255,60,190)
def phantom(w,h,org,k,lit=1.,reach=0.,eye=1.,void_only=False):
    """org: where its feet would be; k: px to one of the run's."""
    P=Pic(w,h,org,k); K=(8,4,12)
    body=spline([(-15,-49),(-8,-46.4),(-2,-46.2),(6,-44),(12,-40),(15,-34),(14,-27),(10.4,-24),(14,-18),(13,-8),(17,2)],12,False)+[(17,12),(-26,12)]+spline([(-25,-4),(-21,-16),(-18.5,-28),(-17.6,-40)],12,False)
    m=P.mask(body)
    for i in range(7):                                             # its cloak coming away behind it
        y=-38+6.2*i; p=spline([(-17,y),(-26-3*(i%3),y+1.5),(-36-4*((i*2)%3),y-1.5+(i%2)*3),(-27,y+4.6),(-18,y+6)],10); q=P.mask(p); P.grad(q,(20,3,9),(150,18,34),0); P.rim(q,(0,3),(255,52,70),1.5,.5*lit)
    P.glow(m,(255,30,60),26,.34*lit); P.grad(m,(118,18,32),(30,5,14),72)
    P.shade(m,(-34,-22),30,.75)
    for a,b,c,wd in(((-8,-46),(-14,-24),(-12,6),2.1),((-2,-45),(-6.5,-26),(-3,8),1.5),((9,-24),(4,-10),(7,10),1.9),((12,-17),(9,-6),(13,9),1.2)):      # folds
        l=spline([a,b,c],16,False); r=[(x+wd*(.25+.75*math.sin(math.pi*i/len(l))),y) for i,(x,y) in enumerate(l)]; f=P.mask(l+r[::-1]); P.put(ImageChops.multiply(blur(f,2),m),(14,2,8),.62); P.put(ImageChops.multiply(blur(ImageChops.offset(f,-int(.7*k*S),0),1.5),m),(206,44,56),.26*lit)
    hood=spline([(-3,-43),(5,-42.4),(12,-38.6),(15,-33),(13.6,-27.4),(8,-24.4),(0,-25.4),(-4.6,-31),(-5.4,-37.6)],12); hm=ImageChops.multiply(P.mask(hood),m)
    P.grad(hm,(156,28,40),(66,10,22),60); P.rim(hm,(3.5,-3.5),(255,96,92),1.3,.8*lit); P.shade(hm,(18,14),14,.5)
    vo=spline([(-.8,-38.6),(5,-39.6),(11,-37.2),(14,-32.6),(12.4,-28),(7.4,-26.2),(1,-27.4),(-2,-32)],12); v=ImageChops.multiply(P.mask(vo),m); P.put(v,K); P.shade(v,(-10,-8),9,.55,(120,16,30))
    for (x,y),sg in(((4,-33.2),1),((10.9,-32.6),-1)):               # two slits, slanting in
        u=lambda a,b:(x+a*1.06,y+b*eye); e=spline([u(-2.9*sg,-1.5),u(-.6*sg,-.95),u(1.9*sg,.5),u(1.5*sg,1.25),u(-.8*sg,1.15),u(-2.5*sg,.2)],10)
        q=P.mask(e)
        if eye>.05: P.glow(q,(255,120,20),30,.7*eye); P.glow(q,AMBER,9,.9*eye); P.grad(q,(255,246,206),(255,160,30),90)
    P.rim(m,(4,-3),(255,70,80),1.6,.95*lit); P.rim(m,(1.5,-1.2),(255,178,160),.7,.8*lit)
    if reach:                                                      # an arm out of it, and claws
        R=lambda x,y:(x+(1-reach)*-9,y)
        arm=spline([R(7,-22),R(16,-24.5),R(24,-22.6),R(29,-21.2),R(29.4,-18.2),R(23,-17.4),R(14,-15.6),R(6,-15)],12); q=P.mask(arm); P.glow(q,(255,30,60),14,.3); P.grad(q,(150,24,38),(44,6,16),80)
        for a,b,c in(((28,-21.4),(33.4,-25.4),(40,-24.6)),((29,-20.4),(35.6,-21.8),(42.4,-19)),((28.6,-18.8),(34.4,-18),(39.8,-13.6)),((26.6,-18),(29.6,-14.4),(31.4,-10))):
            l=spline([R(*a),R(*b),R(*c)],14,False); n=len(l); top=[(X,Y-1.25*(1-i/n)) for i,(X,Y) in enumerate(l)]; bot=[(X,Y+1.25*(1-i/n)) for i,(X,Y) in enumerate(l)]; c_=P.mask(top+bot[::-1]); P.grad(c_,(140,22,36),(70,10,22),0); P.rim(c_,(1,-3),(255,110,100),1,.95)
        P.rim(q,(1,-4),(255,92,90),1.5,.95)
    return P.done()
def droid(w,h,org,k,look=0.,back=1.,turn=0.,lit=1.,legs=False):
    """look: -1 behind it, 1 ahead.  back: how much red light falls on it from behind (its left)."""
    P=Pic(w,h,org,k); O=(8,10,18); hi,bd,lo=(104,214,214),(14,128,134),(6,46,62)
    def slab(x,y,ww,hh,r,c0=None,c1=None,rot=0,about=None,edge=1.1,dim=0):
        g=P.mask(P.rrect(x-edge,y-edge,ww+2*edge,hh+2*edge,r+edge*.8,rot,about)); P.put(g,O); m=P.mask(P.rrect(x,y,ww,hh,r,rot,about)); f=lambda c:tuple(int(v*(1-dim)) for v in c)
        P.grad(m,f(c0 or (24,158,162)),f(c1 or lo),78); P.rim(m,(0,-.75*k),f(hi),.16*k,.62*lit); P.shade(m,(0,-1.5*k),.7*k,.55)
        if back: P.rim(m,(-.55*k,.1*k),(255,50,74),.2*k,.95*back*(1-dim)); P.rim(m,(-.2*k,0),(255,170,160),.06*k,.8*back*(1-dim))
        return m
    def line(a,b,wd,col=O,al=.8):
        dx,dy=b[0]-a[0],b[1]-a[1]; n=math.hypot(dx,dy); q=[(a[0]-dy/n*wd/2,a[1]+dx/n*wd/2),(b[0]-dy/n*wd/2,b[1]+dx/n*wd/2),(b[0]+dy/n*wd/2,b[1]-dx/n*wd/2),(a[0]+dy/n*wd/2,a[1]-dx/n*wd/2)]; P.put(P.mask(q),col,al)
    def dot(x,y,r,col,al=1.): P.put(P.mask([(x+r*math.cos(a*.314),y+r*math.sin(a*.314)) for a in range(20)]),col,al)
    if legs: slab(-9.6,-8,8,9.4,2.6,dim=.4); slab(1.6,-8,9,10.4,2.8)
    slab(-16,-28,7,9,3,dim=.35); slab(-16,-20.5,6.4,14,3,dim=.4)
    slab(-5.4,-32.6,11.4,5,1.6,(20,70,84),(8,30,44)); [line((-5,y),(5.6,y),.35) for y in(-31.4,-30.2)]
    t=slab(-12,-29,25,24,4.4)
    line((-8,-24.6),(9,-24.6),.5); line((-8,-24.1),(9,-24.1),.22,(120,226,226),.35); line((.5,-24.6),(.5,-16),.35)
    c=P.mask(P.rrect(-3.6,-21.6,8.4,5.2,1.3)); P.put(c,O); c=P.mask(P.rrect(-2.7,-20.8,6.6,3.6,.9)); P.grad(c,(50,16,52),(110,20,90)); P.glow(P.mask(P.rrect(-2,-19.5,5.2,1,.5)),PINK,5,.8); P.put(P.mask(P.rrect(-2,-19.5,5.2,1,.5)),(255,170,230))
    for x,y in((-10,-26.8),(11,-26.8),(-10,-14),(11,-14)): dot(x,y,.55,O,.9); dot(x-.12,y-.14,.28,(120,220,220),.6)
    slab(10,-29,8.6,10,3); slab(10.8,-20,7.4,16,3); line((10.6,-21.6),(18,-21.6),.4); [line((12+i*1.6,-27.4),(11.4+i*1.6,-24.4),.55,(255,190,50),.5) for i in range(3)]
    # the head, turned a little to where it looks
    a=(1.5,-31); R=dict(rot=turn,about=a)
    th=math.radians(turn); W=lambda x,y:(a[0]+(x-a[0])*math.cos(th)-(y-a[1])*math.sin(th),a[1]+(x-a[0])*math.sin(th)+(y-a[1])*math.cos(th))
    line(W(-6,-44),W(-11.4,-52.6),1.9,O,1); line(W(-6,-44),W(-11.4,-52.6),.9,(30,120,128),1); x,y=W(-11.6,-53); dot(x,y,2,O); q=P.mask([(x+1.3*math.cos(i*.314),y+1.3*math.sin(i*.314)) for i in range(20)]); P.glow(q,PINK,12,.9); P.put(q,(255,120,214)); dot(x-.35,y-.4,.4,(255,235,250))
    slab(-10.6,-40.6,3.6,7,1.2,dim=.1,**R)
    hd=slab(-9,-46,21.6,16,4.6,**R); P.put(ImageChops.multiply(blur(P.mask(P.rrect(-6,-45.2,14,1.5,.7,**R)),1.4),hd),(200,255,255),.5*lit)
    line(W(7.6,-45.8),W(7.6,-42.7),.3); line(W(-8.6,-34),W(-6.6,-34),.3)
    shift=look*1.1; fc=P.mask(P.rrect(-6.6+shift,-43,18,10.4,2.7,**R)); P.put(fc,O); fi=P.mask(P.rrect(-5.9+shift,-42.3,16.6,9,2.2,**R)); P.grad(fi,(22,22,40),(8,7,16)); P.rim(fi,(0,.3*k),(70,90,120),.15*k,.5)
    vi=P.mask(P.rrect(-4.5+shift,-40.5,13.8,5.3,1.5,**R)); P.glow(vi,(255,40,170),2.1*k,.55); P.glow(vi,PINK,.5*k,.6); P.grad(vi,(255,120,214),(226,22,140))
    px=2.4+shift+look*4.4; pu=P.mask(P.rrect(px-1.9,-39.9,3.8,4.1,1,**R)); P.glow(pu,(255,210,240),.45*k,.9); P.put(ImageChops.multiply(pu,vi),(255,246,252))
    g=P.mask([W(-2+shift,-43),W(1.4+shift,-43),W(-3+shift,-32.7),W(-5.6+shift,-32.7)]); P.put(ImageChops.multiply(g,fc),(255,255,255),.07)     # the glass catching the light
    return P.done()


def claws(w, h, side):
    """A hand coming in from *side* (-1 left, 1 right): four long hooked blades, black, lit along their edges."""
    P = Pic(w, h, (w/2, h/2), 1)
    X = lambda x: side*x
    for root, mid, tip, wide in (((900, -90), (330, -210), (118, -60), 62), ((920, 40), (330, -70), (96, 46), 70),
                                 ((920, 180), (340, 74), (112, 138), 66), ((900, 290), (380, 236), (166, 224), 56)):
        line = spline([(X(x), y) for x, y in (root, mid, tip)], 40, False)     # long: they reach on across the middle
        n = len(line)
        up = [(x, y-wide*(1-i/n)**.75) for i, (x, y) in enumerate(line)]
        down = [(x, y+wide*.55*(1-i/n)**.75) for i, (x, y) in enumerate(line)]
        m = P.mask(up+down[::-1])
        P.glow(m, (255, 20, 46), 16, .28)
        P.grad(m, (26, 4, 12), (6, 2, 8), 90)
        P.rim(m, (0, -7), (255, 56, 72), 2.4, .95)
        P.rim(m, (0, -2.5), (255, 190, 170), 1, .85)
        for k in (.34, .62):                                # its knuckles
            i = int(n*k)
            x, y = line[i]
            q = P.mask([(x+9*math.cos(a*.314), y-wide*(1-k)**.75*.25+wide*(1-k)*.62*math.sin(a*.314)) for a in range(20)])
            P.put(ImageChops.multiply(blur(q, 3), m), (150, 20, 36), .55)
    return P.done()


def feather(im, left=.16, right=.16, top=.05, bottom=.30):
    """Gone at its edges, so it stands in the haze and has no frame."""
    w, h = im.size
    x, y = np.linspace(0, 1, w)[None], np.linspace(0, 1, h)[:, None]
    s = lambda v: np.clip(v, 0, 1)**2*(3-2*np.clip(v, 0, 1))
    a = np.array(im)
    a[..., 3] = (a[..., 3]*s(x/left)*s((1-x)/right)*s(y/top)*s((1-y)/bottom)).astype(np.uint8)
    return Image.fromarray(a)


def hazed(im, rgb, much):
    """Its own light on the haze round it, in the picture: drawn live, it cost the menu as much as the picture did."""
    w, h = im.size
    y, x = np.mgrid[0:h, 0:w]
    r = np.clip(1 - np.hypot((x - w*.5) / (w*.5), (y - h*.48) / (h*.46)), 0, 1)
    back = np.zeros((h, w, 4), np.uint8)
    back[..., :3], back[..., 3] = rgb, (255 * much * r**1.5).astype(np.uint8)
    back = Image.fromarray(back)
    back.alpha_composite(im)
    return back


def main():
    import os
    out = os.path.join(os.path.dirname(__file__), '..', 'assets', 'menu', 'visions')
    w, h = 1180, 930
    far, near = dict(left=.42, bottom=.46), dict(left=.46, bottom=.42)
    art = {}
    for name, org, k, lit, f in (('rise', (620, 1120), 19, .8, far), ('near', (600, 1270), 24, 1., near)):
        shut, opened = (np.array(phantom(w, h, org, k, lit, eye=e)).astype(int) for e in (.02, 1))
        art[name] = feather(Image.fromarray(shut.astype(np.uint8)), **f)
        # its eyes on a layer of their own, to open and to shut: where the light of them is
        more = np.abs(opened[..., :3]-shut[..., :3]).sum(2)
        opened[..., 3] = np.clip(more*2, 0, 255)
        art[name+'_eyes'] = Image.fromarray(opened.astype(np.uint8))
    for name, look, back, turn in (('droid_on', 1, .5, 3), ('droid_turning', 0, .9, -1), ('droid_back', -1, 1, -5)):
        art[name] = feather(droid(w, h, (600, 1090), 17.5, look, back, turn))
    # the last: the droid small and alone, and it rising behind, all shadow but its eyes and its edge
    art['prey'] = feather(droid(w, h, (600, 886), 3.7, -1, 1, -7, legs=True), .01, .01, .01, .01)
    shut, opened = (np.array(phantom(w, h, (400, 1500), 31, 1.15, eye=e)).astype(float) for e in (.02, 1))
    dark = shut.copy()
    bright = shut[..., :3].max(2, keepdims=True)/255
    dark[..., :3] *= .10+.95*bright**2.2                       # only what the light catches
    art['loom'] = feather(Image.fromarray(dark.astype(np.uint8)), .30, .14, .02, .46)
    opened[..., 3] = np.clip(np.abs(opened[..., :3]-shut[..., :3]).sum(2)*2, 0, 255)
    art['loom_eyes'] = Image.fromarray(opened.astype(np.uint8))
    for name, side in (('claw_left', -1), ('claw_right', 1)):
        art[name] = feather(claws(1800, h, side), .36 if side < 0 else .01, .10 if side > 0 else .01, .01, .01)
    # what the droid goes into: the dark of its cloak, down from under the hood and shut round it
    y, x = np.mgrid[0:h, 0:w]
    r = np.hypot((x - 612) / np.where(y < 760, 330, 300), (y - 760) / np.where(y < 760, 420, 262))
    dark = np.zeros((h, w, 4), np.uint8)
    dark[..., :3], dark[..., 3] = (5, 2, 9), (255 * np.clip((1 - r) / .42, 0, 1) ** 1.3).astype(np.uint8)
    art['grasp'] = Image.fromarray(dark)
    for name, rgb, much in (('rise', (190, 20, 44), .30), ('near', (190, 20, 44), .36), ('loom', (200, 14, 40), .34),
                            *((n, (0, 120, 136), .30) for n in ('droid_on', 'droid_turning', 'droid_back'))):
        art[name] = hazed(art[name], rgb, much)
    for name, im in art.items():
        im.save(os.path.join(out, name+'.png'), optimize=True)
        print(name, im.getbbox(), os.path.getsize(os.path.join(out, name+'.png'))//1024, 'KB')


if __name__ == '__main__':
    main()
