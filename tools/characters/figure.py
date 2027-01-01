"""One of the characters: which parts it is made of, where its joints are, and how a pose is drawn."""
from rig import *
def line(base,length,phase,curve=0,amp=14,waves=0.85,off=0.0,n=32,grow=(0.25,1.0)):
    """A streaming line: its heading swings as a wave runs down it."""
    p=np.zeros(2); pts=[]; hs=[]
    for i in range(n+9):
        k=i/(n-1); h=base+curve*min(k,1.2)+amp*(grow[0]+(grow[1]-grow[0])*min(k,1.2))*math.sin(2*math.pi*(phase-waves*k+off)); pts.append(p.copy()); hs.append(h); p=p+dirv(h)*length/(n-1)
    pts,hs=np.array(pts),np.array(hs)
    def at_(k):
        x=min(max(k,0)*(n-1),n+7.999); i=int(x); u=x-i; return pts[i]*(1-u)+pts[i+1]*u,hs[i]*(1-u)+hs[i+1]*u
    return at_

class Figure:
    """One of the three.  *q* is a pose; see `draw`."""
    FAR=0.62
    def __init__(s,who):
        cowl=who=='cowl'; who='hair' if cowl else who; s.who=who; s.headk=1.0; P=lambda n,a,b=None:Part(who,n,a,b); s.p=p={}
        if who=='hood':
            s.scale=0.352; s.hipj=(715,800)
            p['torso']=P('torso',(715,800),(735,330)); p['head']=P('head',(750,335)); p['wrap']=P('wrap',(735,330)); p['pouch']=P('pouch',(715,800))
            p['upper']=P('upper',(620,400),(515,520)); p['fore']=P('fore',(515,515),(428,692)); p['hand']=P('hand',(425,700),(405,800))
            p['thigh']=P('thigh',(735,810),(778,1035)); p['shin']=P('shin',(778,1050),(800,1285)); p['foot']=P('boot',(800,1292),(800,1405))
            p['coat']=P('coat',(640,700)); s.coat=(-40,68); s.cloths=[('tail1',(625,290),-83,113,0.0),('tail2',(630,322),-65.5,101,0.37)]
            for n in ('tail1','tail2'): p[n]=P(n,dict((c[0],c[1]) for c in s.cloths)[n])
            s.farhip,s.farsh=(5,-1),(27,8)
        elif who=='hair':
            s.scale=0.330; s.hipj=(795,650)
            p['torso']=P('torso',(795,650),(800,345)); p['head']=P('head',(812,335)); p['wrap']=P('wrap',(800,345))
            p['upper']=P('upper',(712,398),(648,545)); p['fore']=P('fore',(646,548),(672,715)); p['hand']=P('hand',(676,712),(690,770))
            p['thigh']=P('thigh',(790,690),(715,925)).repaint('skin','cloth'); p['shin']=P('shin',(690,960),(630,1160)); p['foot']=P('boot',(610,1150),(610,1240))
            p['coat']=P('coat',(650,690)).repaint('skin','cloth'); s.coat=(-39,87); s.cloths=[('cape',(690,335),-64.7,158,0.0)]; p['cape']=P('cape',(690,335))
            s.farhip,s.farsh=(7,-1),(30,8)
        else:
            s.scale=0.338; s.hipj=(840,765)
            p['torso']=P('torso',(840,765),(955,425)); p['head']=P('head',(1010,470)); p['collar']=P('collar',(955,425))
            p['upper']=P('upper',(880,455),(705,512)); p['fore']=P('fore',(695,500),(595,645)); p['hand']=P('hand',(600,645),(560,770)); p['farm']=P('farm',(1030,672),(1225,775))
            p['thigh']=P('thigh',(850,800),(1105,920)); p['shin']=P('shin',(1090,945),(850,1005)); p['foot']=P('foot',(845,1000),(755,1138))
            p['flap']=P('flap',(850,755)); s.coat=(-60,69); s.cloths=[('cloak',(915,350),-78.7,204,0.0),('stream',(950,240),-109,92,0.3)]; p['cloak']=P('cloak',(915,350)); p['stream']=P('stream',(950,240))
            s.farhip,s.farsh=(6,0),(24,14)
        if cowl: p['head']=Part('hood','head',(762,345)); s.headk=1.06          # the same runner with a hood up
        k,x0,y0=SHEET[who]; s.f=lambda q:np.array([q[0]/k+x0,q[1]/k+y0]); s.L1,s.L2=p['thigh'].len,p['shin'].len
    def draw(s,c,q):
        """q: hip (x, up), lean, head, near/far leg ('foot': x, up of the ankle from the anchor, pitch) or ('ang': thigh, knee, foot),
        near/far arm (shoulder, elbow, hand), roll about the hip, cloth settings; world angles, in sheet pixels."""
        p=s.p; roll=q.get('roll',0); hip=np.array([q['hip'][0],-q['hip'][1]],float); Rl=rot(roll); W=lambda v:hip+Rl@np.asarray(v,float); lean=q['lean']; F=s.FAR
        spine=p['torso']; dT=(180-lean)-spine.rest; dT=(dT+180)%360-180; Rt=rot(dT); on=lambda j:Rt@(s.f(j)-s.f(s.hipj)); sq=q.get('squash',1.0)
        tw=q.get('twist',0.0)                               # the shoulders one way, the hips the other: a turn of the body, seen from its side
        def leg(L,off,near):
            j=np.array([off[0]-(tw*3 if near else -tw*3),off[1]],float); dk=None if near else F
            if L[0]=='foot':
                a=np.array([L[1]-hip[0],-L[2]-hip[1]]); t,sh=ik(j,a,s.L1,s.L2); ft=L[3]
            else: t,sh,ft=L[1],L[1]-L[2],L[1]-L[2]+L[3]
            knee=j+dirv(t)*s.L1; an=knee+dirv(sh)*s.L2
            foot=p['foot']; 
            c.rigid(foot,W(an),ft-(foot.rest if s.who=='phantom' else 0)+roll,dark=dk)
            c.rigid(p['shin'],W(knee),sh-p['shin'].rest+roll,dark=dk); c.rigid(p['thigh'],W(j),t-p['thigh'].rest+roll,dark=dk)
        def arm(A,sh,near):
            dk=None if near else F; j=on_sh+np.array([(tw*7 if near else -tw*7)+(0 if near else s.farsh[0]),0 if near else s.farsh[1]]); u,f=A[0],A[0]+A[1]
            el=j+dirv(u)*p['upper'].len; wr=el+dirv(f)*p['fore'].len
            if s.who=='phantom' and not near: c.rigid(p['upper'],W(j),u-p['upper'].rest+roll,dark=dk); c.rigid(p['farm'],W(el),f-p['farm'].rest+roll,dark=0.8); return
            c.rigid(p['hand'],W(wr),f+A[2]-p['hand'].rest+roll,dark=dk); c.rigid(p['fore'],W(el),f-p['fore'].rest+roll,dark=dk); c.rigid(p['upper'],W(j),u-p['upper'].rest+roll,dark=dk)
        sh={'hood':(620,400),'hair':(712,398),'phantom':(880,455)}[s.who]; on_sh=on(sh)
        ph=q.get('phase',0.0); wd=q.get('wind',-92); cv,am,wv,ln=q.get('curve',0),q.get('amp',15),q.get('waves',0.85),q.get('len',1.0)
        def cloths(names):
            for n,j,ax,l,off in s.cloths:
                if n not in names: continue
                at_=on(j) if n!='stream' else on((955,425))+rot(q['head'])@(s.f(j)-s.f((1010,470)))+np.array([11,-4]); 
                c.cloth(p[n],W(at_),line(wd+(off*22 if s.who=='hood' else 0)-(14 if n=='stream' else 0),l*ln,ph,cv,am*(1.2 if n=='stream' else 1),wv,off),ax,l,q.get('spread',1.0))
        if s.who=='phantom': cloths(('cloak',))
        arm(q['farm'],None,False); leg(q['far'],s.farhip,False)
        ca,cl=s.coat; cn='flap' if s.who=='phantom' else 'coat'
        cj={'hood':(640,700),'hair':(716,640),'phantom':(850,755)}[s.who]
        coat=lambda:c.cloth(p[cn],W(on(cj)),line(q.get('coat',-55),cl,ph,q.get('coatc',0),q.get('coata',12),0.6,0.2),ca,cl,1.0,n=14,m=6)
        if s.who!='phantom': cloths(('tail1','tail2','cape')) if q.get('scarf_behind',True) else None; coat()
        leg(q['near'],(0,0),True)
        if s.who=='phantom': coat()
        c.rigid(p['torso'],W((0,0)),dT+roll)
        if 'pouch' in p: c.rigid(p['pouch'],W((0,0)),dT+roll)
        nk={'hood':(735,330),'hair':(800,345),'phantom':(955,425)}[s.who]; hj={'hood':(750,335),'hair':(812,335),'phantom':(1010,470)}[s.who]
        if s.who=='phantom': c.rigid(p['collar'],W(on(nk)),dT*0.6+q['head']*0.4+roll); cloths(('stream',))
        back=q.get('look',1)<0; c.rigid(p['head'],W(on(nk)+rot(dT*0.7)@(s.f(hj)-s.f(nk))+np.array(q.get('headoff',(0,0)))),(q['head'] if not back else 6)+roll,scale=(-s.headk if back else s.headk,s.headk))
        if s.who!='phantom': c.rigid(p['wrap'],W(on(nk)),dT*0.8+q['head']*0.2+roll)
        arm(q['arm'],None,True)
