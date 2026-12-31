"""The jointed figures: parts cut from Aman's sheets, posed bone by bone, cloth bent along a line, then brought down to pixels."""
import json, math, os
import numpy as np
from PIL import Image
HERE=os.path.join(os.path.dirname(os.path.abspath(__file__)),"parts")
BOX=json.load(open(os.path.join(HERE,"parts.json")))
# joints are written as they were read off zoomed crops of the sheets: (zoom, left, top) turns them back
SHEET={"hood":(5,1115,45),"hair":(4,14,95),"phantom":(4,14,430)}
D=math.degrees; R=math.radians
MATS=['none','ink','cloth','hood','scarf','skin','metal','leather','accent','eye','mask','rim']
ID={m:i for i,m in enumerate(MATS)}
def dirv(a): return np.array([math.sin(R(a)),math.cos(R(a))])        # 0 is down, + is forward (right)
def rot(d): c,s=math.cos(R(d)),math.sin(R(d)); return np.array([[c,s],[-s,c]])
def ang(v): return D(math.atan2(v[0],v[1]))

def materials(who,part,a):
    """Which stuff each pixel of a part is, so a colour can be changed without touching the rest."""
    r,g,b=[a[...,i].astype(float) for i in range(3)]; lum=.3*r+.59*g+.11*b; mx,mn=np.maximum(np.maximum(r,g),b),np.minimum(np.minimum(r,g),b); sat=(mx-mn)/(mx+1)
    m=np.full(lum.shape,ID['cloth']); pink=(b>120)&(r>105)&(g<0.62*np.minimum(r,b))
    skin=(r>150)&(r>b*1.12)&(g>70); leather=(r>70)&(r>b*1.18)&~skin; metal=(lum>88)&(sat<0.45)&~skin; glow=(b>125)&(r>100)&(g<0.6*np.minimum(r,b))&(lum>44) if who=='hair' else (b>130)&(sat>0.6)&(lum>30)
    if part in ('tail1','tail2','cape','cloak','stream','scrap','wrap','collar'): m[:]=ID['scarf']
    elif part=='head':
        m[:]=ID['hood']
        if who=='hood':
            m[(lum>120)]=ID['mask']; m[(b>150)&(sat>0.5)&(lum<150)]=ID['eye']
        if who=='hair': m[skin|((r>95)&(r>b*1.25)&(g>30))]=ID['skin']; m[pink&(b>140)]=ID['rim']; m[(lum>150)&(sat<.3)]=ID['rim']
        if who=='phantom':
            h,w=lum.shape; X,Y=np.meshgrid(np.arange(w),np.arange(h)); face=(X>32)&(X<78)&(Y>52)&(Y<92)
            m[(lum>40)&face&(X<76)]=ID['eye']; m[pink&(b>150)&~face]=ID['rim']
    else:
        m[glow]=ID['accent']; m[metal]=ID['metal']; m[leather]=ID['leather']; m[skin]=ID['skin']
        if who=='phantom': m[pink&(b>150)]=ID['rim']; m[leather|skin]=ID['cloth']
    m[(lum<13)]=ID['ink']
    return m

class Part:
    def __init__(s,who,part,a,b=None):
        im=Image.open(os.path.join(HERE,f'{who}_{part}.png')).convert('RGBA'); box=BOX[f'{who}_{part}']; s.rgb=np.asarray(im)[...,:3].copy(); al=np.asarray(im)[...,3]>127; s.box=box; s.name=part
        k,x0,y0=SHEET[who]; f=lambda p:np.array([p[0]/k+x0,p[1]/k+y0])
        s.a=f(a); s.b=f(b) if b else None; s.len=float(np.hypot(*(s.b-s.a))) if b else 0; s.rest=ang(s.b-s.a) if b else 0
        s.mat=np.where(al,materials(who,part,s.rgb),0)
    def repaint(s,frm,to):                                    # what a neighbour left on it, painted over with its own cloth
        t=s.mat==ID[frm]; c=(s.mat==ID[to]); s.rgb[t]=np.median(s.rgb[c],0); s.mat[t]=ID[to]; return s

SS=4
class Canvas:
    """Drawn at SS times its final size; a unit is one pixel of the sheets."""
    def __init__(s,w,h,ox,oy,scale):
        s.w,s.h,s.k=w,h,scale*SS; s.o=np.array([ox*SS,oy*SS],float); s.rgb=np.zeros((h*SS,w*SS,3),np.uint8); s.mat=np.zeros((h*SS,w*SS),np.uint8)
    def px(s,p): return np.asarray(p)*s.k+s.o
    def rigid(s,part,at_,delta,scale=(1,1),dark=None):
        """*part*, its joint a at world point *at_*, turned by *delta* degrees."""
        M=rot(delta)@np.diag(scale); h,w=part.mat.shape; cs=np.array([[0,0],[w,0],[0,h],[w,h]],float)+np.array(part.box[:2])-part.a
        q=s.px(cs@M.T+at_); lo=np.maximum(0,np.floor(q.min(0)).astype(int)); hi=np.minimum([s.w*SS,s.h*SS],np.ceil(q.max(0)).astype(int)+1)
        if (hi<=lo).any(): return
        X,Y=np.meshgrid(np.arange(lo[0],hi[0])+.5,np.arange(lo[1],hi[1])+.5); W=(np.stack([X,Y],-1)-s.o)/s.k-at_
        S=W@np.linalg.inv(M).T+part.a-np.array(part.box[:2]); s._put(part,S,lo,hi,None,dark)
    def _put(s,part,S,lo,hi,ok,dark):
        i,j=np.floor(S[...,1]).astype(int),np.floor(S[...,0]).astype(int); h,w=part.mat.shape; g=(i>=0)&(i<h)&(j>=0)&(j<w)
        if ok is not None: g&=ok
        i,j=np.where(g,i,0),np.where(g,j,0); m=np.where(g,part.mat[i,j],0); g=m>0; v=(slice(lo[1],hi[1]),slice(lo[0],hi[0])); c=part.rgb[i,j]
        if dark is not None: c=(c*dark).astype(np.uint8)
        s.rgb[v][g]=c[g]; s.mat[v][g]=m[g]
    def cloth(s,part,at_,line,axis,length,spread=1.0,dark=None,n=26,m=7):
        """A piece of cloth bent along *line*: k in 0..1 -> (point, heading).  *axis*: which way it lies on the sheet, from its root."""
        ax=dirv(axis); nr=np.array([-ax[1],ax[0]]); h,w=part.mat.shape; cs=np.array([[0,0],[w,0],[0,h],[w,h]],float)+np.array(part.box[:2])-part.a
        us,vs=cs@ax,cs@nr; u0,u1,v0,v1=us.min(),us.max(),vs.min(),vs.max(); src=np.zeros((n,m,2)); dst=np.zeros((n,m,2))
        for i in range(n):
            u=u0+(u1-u0)*i/(n-1); p,hd=line(max(0,u)/length); d=dirv(hd); e=np.array([-d[1],d[0]])
            if u<0: p=p+d*u
            for j in range(m):
                v=v0+(v1-v0)*j/(m-1); src[i,j]=part.a+ax*u+nr*v-np.array(part.box[:2]); dst[i,j]=s.px(at_+p+e*v*spread)
        for i in range(n-1):
            for j in range(m-1):
                a,b,c,d_=(i,j),(i,j+1),(i+1,j+1),(i+1,j)
                for t in ((a,b,c),(a,c,d_)):
                    q=np.array([dst[z] for z in t]); r=np.array([src[z] for z in t]); lo=np.maximum(0,np.floor(q.min(0)).astype(int)); hi=np.minimum([s.w*SS,s.h*SS],np.ceil(q.max(0)).astype(int)+1)
                    if (hi<=lo).any(): continue
                    X,Y=np.meshgrid(np.arange(lo[0],hi[0])+.5,np.arange(lo[1],hi[1])+.5); A=np.array([q[1]-q[0],q[2]-q[0]]).T; det=np.linalg.det(A)
                    if abs(det)<1e-6: continue
                    W=(np.stack([X,Y],-1)-q[0])@np.linalg.inv(A).T; ok=(W[...,0]>=-1e-6)&(W[...,1]>=-1e-6)&(W.sum(-1)<=1+1e-6)
                    s._put(part,r[0]+W[...,:1]*(r[1]-r[0])+W[...,1:]*(r[2]-r[0]),lo,hi,ok,dark)

    def down(s):
        """To pixels: each takes the stuff most of it is, and that stuff's own mean colour."""
        h,w=s.h,s.w; m=s.mat.reshape(h,SS,w,SS).transpose(0,2,1,3).reshape(h,w,-1); c=s.rgb.reshape(h,SS,w,SS,3).transpose(0,2,1,3,4).reshape(h,w,-1,3).astype(float)
        cnt=np.stack([(m==i).sum(-1) for i in range(len(MATS))],-1).astype(float); solid=cnt[...,1:].sum(-1)>=SS*SS*0.5
        wt=cnt.copy(); wt[...,0]=0; wt[...,ID['ink']]*=0.62; wt[...,ID['eye']]*=2.2; wt[...,ID['skin']]*=1.3; wt[...,ID['rim']]*=1.2; wt[...,ID['metal']]*=1.15
        k=wt.argmax(-1); g=(m==k[...,None])[...,None]; col=(c*g).sum(2)/np.maximum(1,g.sum(2)); mat=np.where(solid,k,0); return col*(mat>0)[...,None],mat
    def raw(s,bg=(150,170,160)):
        o=np.where((s.mat>0)[...,None],s.rgb,np.array(bg,np.uint8)); return Image.fromarray(o.astype(np.uint8))

def ik(hip,foot,l1,l2,bend=1):
    """Angles of a two-bone limb from *hip* to *foot*: (first, second) directions; the joint is pushed forward for bend 1, back for -1."""
    v=foot-hip; d=min(np.hypot(*v),(l1+l2)*0.998); d=max(d,abs(l1-l2)+1); a=ang(v); c=(l1*l1+d*d-l2*l2)/(2*l1*d); x=D(math.acos(max(-1,min(1,c))))
    t=a+bend*x; knee=hip+dirv(t)*l1; e=hip+(v/np.hypot(*v))*d; return t,ang(e-knee)

def keyed(keys,f,closed=True):
    """Values along timed keys [(t, a, b, ..)], eased through them (a cubic with finite differences)."""
    n=len(keys); ks=[tuple(map(float,k)) for k in keys]
    if closed: ks=[(k[0]-1,)+k[1:] for k in ks[-2:]]+ks+[(k[0]+1,)+k[1:] for k in ks[:3]]; f=f%1.0
    else: f=max(ks[0][0],min(ks[-1][0],f)); ks=[(2*ks[0][0]-ks[1][0],)+ks[0][1:]]+ks+[(2*ks[-1][0]-ks[-2][0],)+ks[-1][1:]]
    i=max(j for j in range(1,len(ks)-2) if ks[j][0]<=f+1e-9); a,b,c,d=ks[i-1:i+3]; h=c[0]-b[0]; u=(f-b[0])/h; out=[]
    for A,B,C_,D_ in zip(a[1:],b[1:],c[1:],d[1:]):
        m0=(C_-A)/(c[0]-a[0])*h; m1=(D_-B)/(d[0]-b[0])*h; out.append((2*u**3-3*u*u+1)*B+(u**3-2*u*u+u)*m0+(-2*u**3+3*u*u)*C_+(u**3-u*u)*m1)
    return out
