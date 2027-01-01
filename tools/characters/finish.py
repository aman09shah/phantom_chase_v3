import numpy as np
from rig import ID
def shift(a,dy,dx,fill=0):
    o=np.full_like(a,fill); h,w=a.shape[:2]; o[max(0,dy):h+min(0,dy),max(0,dx):w+min(0,dx)]=a[max(0,-dy):h+min(0,-dy),max(0,-dx):w+min(0,-dx)]; return o
def outline(col,mat,who):
    """An ink line round it, and its neon along the edges the light behind it catches."""
    S=mat>0; n4=shift(S,1,0,False)|shift(S,-1,0,False)|shift(S,0,1,False)|shift(S,0,-1,False); ring=n4&~S
    cl=(mat==ID['scarf']); nearcloth=(shift(cl,1,0,False)|shift(cl,-1,0,False)|shift(cl,0,1,False)|shift(cl,0,-1,False))
    m=mat.copy(); m[ring]=ID['ink']; c=col.copy(); c[ring]=(10,4,20)
    # the rim: outer pixels up and behind
    T=m>0; edge=T&~(shift(T,1,0,False)&shift(T,0,1,False)&shift(T,1,1,False)); body=~shift(cl,0,0,False)
    rim=edge&ring&~nearcloth
    if who=='phantom': rim=ring&~nearcloth
    m[rim]=ID['rim']; c[rim]=(225,70,235) if who=='phantom' else (150,60,215)
    return c,m
