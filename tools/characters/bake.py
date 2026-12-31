"""Draw every frame of the characters into assets/characters.

    python tools/characters/bake.py            # all of them (about a minute)
    python tools/characters/bake.py phantom    # one

Each figure is cut from Aman's own design sheets (parts/), posed (poses.py) and brought down to
pixels.  A sheet holds palette numbers, not colours: every number is one stuff (cloth, scarf,
hair...) at one brightness, so a colour in the game is a different palette over the same sheet
(phantom_chase/figures.py) and costs no art.
"""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from PIL import Image
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import poses
from figure import Figure, Canvas
from finish import outline
from rig import ID
OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','..','assets','characters')
BOX={'runner':(195,150,129,132),'phantom':(237,186,153,165)}        # wide, high, and where the feet are, at 1.5 pixels to one of the game's
SHADES=dict(ink=2,cloth=10,hood=9,scarf=12,skin=5,metal=6,leather=5,accent=8,eye=5,mask=5,rim=4)
BIG=('run','idle','dash','tell','burst','hurt')                      # the moves the menus and the intro show large, drawn at twice the size too
def frame(job):
    who,move,i,k=job; kind='phantom' if who=='phantom' else 'runner'; W,H,X,Y=(v*k for v in BOX[kind]); f=Figure(who); fn,n,loop=(poses.PHANTOM if kind=='phantom' else poses.RUNNER)[move]
    c=Canvas(W,H,X,Y,f.scale*k); f.draw(c,fn(i/n if loop else i/(n-1),who)); return outline(*c.down(),who)
def pack(sizes,wide=2048):
    at,x,y,h=[],0,0,0
    for w,t in sizes:
        if x+w>wide: x,y,h=0,y+h+1,0
        at.append((x,y)); x+=w+1; h=max(h,t)
    return at,y+h
def bake(who,pool):
    table=poses.PHANTOM if who=='phantom' else poses.RUNNER; info={'box':BOX['phantom' if who=='phantom' else 'runner'],'moves':{},'frames':[],'big':{},'eyes':[]}
    small=[(who,m,i,1) for m,(_,n,_l) in table.items() for i in range(n)]; big=[(who,m,i,2) for m,(_,n,_l) in table.items() if m in BIG for i in range(n)]
    a=0
    for m,(_,n,loop) in table.items(): info['moves'][m]=[a,n,bool(loop)]; a+=n
    a=0
    for m,(_,n,_l) in table.items():
        if m in BIG: info['big'][m]=a; a+=n
    done=list(pool.map(frame,small+big,chunksize=4)); lum=lambda c:c@np.array([.3,.59,.11])
    # brightnesses of each stuff, and the mean colour the sheets have there
    pal,first,cuts=[[0,0,0]],{},{}
    for m,n in SHADES.items():
        px=np.concatenate([c[t==ID[m]] for c,t in done]); L=lum(px) if len(px) else np.zeros(1); lo,hi=np.percentile(L,[1,99]) if len(px) else (0,1); e=np.linspace(lo,hi,n+1)[1:-1]; cuts[m]=e; first[m]=len(pal); q=np.digitize(L,e)
        for j in range(n): pal.append([round(float(v)) for v in (px[q==j].mean(0) if len(px) and (q==j).any() else pal[-1])])
    info['palette']=pal; info['stuff']={m:[first[m],SHADES[m]] for m in SHADES}
    for name,part in (('',done[:len(small)]),('_big',done[len(small):])):
        ims=[]; rects=[]
        for c,t in part:
            o=np.zeros(t.shape,np.uint8); L=lum(c)
            for m in SHADES: g=t==ID[m]; o[g]=first[m]+np.digitize(L[g],cuts[m])
            ys,xs=np.nonzero(o); b=(xs.min(),ys.min(),xs.max()+1,ys.max()+1); ims.append(o[b[1]:b[3],b[0]:b[2]]); rects.append(b)
            if not name:
                ey,ex=np.nonzero(t==ID['eye']); X,Y=info['box'][2:]; info['eyes'].append([round(float(ex.mean()-X),1),round(float(ey.mean()-Y),1)] if len(ex) else None)
        at,h=pack([(i.shape[1],i.shape[0]) for i in ims]); sheet=np.zeros((h,2048),np.uint8)
        for i,(x,y) in zip(ims,at): sheet[y:y+i.shape[0],x:x+i.shape[1]]=i
        im=Image.fromarray(sheet,'P'); im.putpalette([v for c in pal for v in c]+[0]*(768-3*len(pal))); im.save(os.path.join(OUT,who+name+'.png'),optimize=True)
        info['frames' if not name else 'big_frames']=[[int(v) for v in (x,y,i.shape[1],i.shape[0],b[0],b[1])] for i,(x,y),b in zip(ims,at,rects)]
    with open(os.path.join(OUT,who+'.json'),'w') as f: json.dump(info,f,separators=(',',':'))
    print(who,len(small),'frames',len(pal),'colours')
if __name__=='__main__':
    os.makedirs(OUT,exist_ok=True)
    with ProcessPoolExecutor(2) as pool:
        for who in sys.argv[1:] or ('hood','hair','cowl','phantom'): bake(who,pool)
