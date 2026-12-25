"""เครื่องมือสร้างโมชั่นด้วยโค้ด (กระดูก CC4/CC5: CC_Base_*)
เรียกผ่าน code_motion.py หรือ Angelo.exe -b --factory-startup ตัวละคร.blend --python-exit-code 1 -P code_motion_engine.py -- คิว.json ออก.blend [ชื่อ armature]

หลักการ: วางรอยเท้าก่อน -> คำนวณการถ่ายน้ำหนักทั้งตัวจากสมการลูกตุ้มกลับหัว -> สะโพก ขา ลำตัว แขน หัว ตามมาเอง
คิวเป็นรายการ เช่น {"do":"walk","n":4,"len":0.55,"t":0.52}
  do   = idle walk run dash side turn back sit stand
  n    = จำนวนก้าว      len = ระยะก้าว (ม.)      t = เวลาต่อก้าว (วิ)
  ds   = เวลาที่สองเท้าแตะพื้น (ลบ = ลอยตัว)    h = ยกเท้าสูง (ม.)
  off  = มุมเปิดส้นก่อนยก (องศา)   strike = มุมปลายเท้าเงยตอนส้นแตะ
  dir  = side: 1 ซ้าย -1 ขวา       deg = turn: องศา (+ ซ้าย)
  look = หันหน้าเทียบลำตัว (องศา + ซ้าย)   seat = ความสูงเก้าอี้   sec = เวลา idle/sit/stand
  arm  = ความแรงแกว่งแขน (1 = ปกติ)
"""
import bpy, sys, json, math, random
import numpy as np
from mathutils import Matrix, Vector, Quaternion
G, DT = 9.81, 1/120
DEF = dict(
 walk=dict(n=4, len=.54, t=.54, ds=.13, h=.04, off=46, strike=15),
 run =dict(n=4, len=.80, t=.31, ds=-.09, h=.15, off=46, strike=3),
 dash=dict(n=6, len=1.12, t=.27, ds=-.10, h=.17, off=58, strike=2),
 side=dict(n=2, len=.30, t=.50, ds=.14, h=.05, off=12, strike=0),
 turn=dict(n=3, deg=90, t=.46, ds=.13, h=.05, off=14, strike=0),
 back=dict(n=1, len=.25, t=.55, ds=.15, h=.05, off=8, strike=-10),
 idle=dict(sec=1.), sit=dict(sec=1.35, seat=.45), stand=dict(sec=1.25))
MOVE = ('walk', 'run', 'dash'); RUN = ('run', 'dash')

def sm(x): x=np.clip(x,0,1); return x*x*x*(x*(6*x-15)+10)
def gs(a, sec):
    if sec<=0: return a
    r=int(4*sec/DT)+1; k=np.exp(-.5*(np.arange(-r,r+1)*DT/sec)**2); k/=k.sum()
    f=lambda v: np.convolve(np.pad(v,r,'edge'),k,'valid')
    return f(a) if a.ndim==1 else np.stack([f(a[:,i]) for i in range(a.shape[1])],1)
def pch(t, ks):
    """คีย์ -> เส้นโค้งไม่เกินค่าคีย์ (monotone cubic)"""
    ks=sorted(ks); X=[ks[0][0]]; Y=[ks[0][1]]
    for a,b in ks[1:]:
        if a-X[-1]>1e-4: X.append(a); Y.append(b)
    X=np.array(X); Y=np.array(Y,float)
    if len(X)==1: return np.full_like(t,Y[0])
    h=np.diff(X); d=np.diff(Y)/h; m=np.zeros(len(X))
    for i in range(1,len(X)-1):
        if d[i-1]*d[i]>0: m[i]=2*d[i-1]*d[i]/(d[i-1]+d[i])
    i=np.clip(np.searchsorted(X,t,'right')-1,0,len(h)-1); u=np.clip((t-X[i])/h[i],0,1)
    return (2*u**3-3*u*u+1)*Y[i]+(u**3-2*u*u+u)*h[i]*m[i]+(3*u*u-2*u**3)*Y[i+1]+(u**3-u*u)*h[i]*m[i+1]
rz=lambda a: np.array([[math.cos(a),-math.sin(a)],[math.sin(a),math.cos(a)]])
fwd=lambda a: np.array([math.sin(a),-math.cos(a)])
left=lambda a: np.array([math.cos(a),math.sin(a)])

c0_def=lambda c: {**DEF[c['do']],**c}
def swing(u):
    """0->1 เร่งนุ่ม ผ่อนช้ากว่าเดิม แตะพื้นด้วยความเร็วที่เหลือเล็กน้อย"""
    u=np.clip(u,0,1); return .90*sm(u**1.18)+.10*u**2.2
def plan(cues, w):
    """คิว -> ก้าว + แทร็กเสริม"""
    t=0.; r=np.zeros(2); yaw=0.; last=None; steps=[]; run=[(0,0.)]; pw=[(0,0.)]; look=[(0,0.)]; arm=[(0,1.)]; sits=[]
    def step(c, foot):
        nonlocal t,last
        land=t+c['t']; steps.append(dict(foot=foot,lift=t+c['ds'],land=land,pos=r+left(yaw)*foot*w,yaw=yaw,h=c['h'],off=c['off'],strike=c['strike'],run=c['do']=='run'))
        t=land; last=foot
    for i,c0 in enumerate(cues):
        c={**DEF[c0['do']],**c0}; k=c['do']; pw+=[(t,pw[-1][1]),(t+.35,1. if k=='dash' else 0.)]
        if k=='dash': k='run'; c['do']='run'; c['pw']=1
        if 'look' in c: look+= [(t+.05,look[-1][1]),(t+.5,math.radians(c['look']))]
        run+=[(t+.0,run[-1][1]),(t+.4,1. if k=='run' else 0.)]; arm+=[(t,arm[-1][1]),(t+.3,c.get('arm',1.))]
        if k=='idle': t+=c['sec']; last=None
        elif k in MOVE:
            for j in range(c['n']):
                first=last is None; l=c['len']*(.75 if first else 1); brake=k=='walk' and j<2 and steps and i and cues[i-1]['do'] in RUN
                if brake: c={**c0_def(c0),'t':(.35,.44)[j],'ds':(.03,.09)[j]}; l*=(.8,.9)[j]
                elif k=='walk': c=c0_def(c0)
                if k=='run' and i+1<len(cues) and cues[i+1]['do'] not in RUN: l*=({1:.42,2:.56,3:.72,4:.87} if c.get('pw') else {1:.60,2:.78,3:.89}).get(c['n']-j,1)
                if c.get('pw') and not(i and cues[i-1]['do']=='run'): l*={0:.62,1:.82}.get(j,1)
                f=-last if last else c.get('foot',1)
                r=r+fwd(yaw)*l; step({**c,'ds':max(c['ds'],.3) if first else c['ds'],'t':c['t']+(.25 if first else 0)},f)
            nx=cues[i+1]['do'] if i+1<len(cues) else 'idle'
            if nx not in MOVE: step({**c,'do':'walk','ds':max(c['ds'],.12),'t':max(c['t'],.5),'h':.035,'off':22,'strike':3},-last); last=None
        elif k=='side':
            for j in range(c['n']):
                f=c.get('dir',1)*(1 if j%2==0 else -1)
                if j%2==0: r=r+left(yaw)*c.get('dir',1)*c['len']
                step({**c,'ds':c['ds']+(.14 if j==0 else 0),'t':c['t']+(.14 if j==0 else 0)},f)
            last=None
        elif k=='turn':
            s=1 if c['deg']>0 else -1; n=c['n']
            for j in range(n+1):
                if j<n: yaw+=math.radians(c['deg'])/n
                step({**c,'ds':c['ds']+(.14 if j==0 else 0),'t':c['t']+(.14 if j==0 else 0)},s*(1 if j%2==0 else -1))
            last=None
        elif k=='back':
            for j in range(c['n']+1):
                if j<c['n']: r=r-fwd(yaw)*c['len']
                step({**c,'ds':c['ds']+(.14 if j==0 else 0),'t':c['t']+(.14 if j==0 else 0)},1 if j%2==0 else -1)
            last=None
        elif k in('sit','stand'):
            sits.append(dict(t=t,e=t+c['sec'],v=1. if k=='sit' else 0.,seat=c.get('seat',.45),r=r.copy(),yaw=yaw)); t+=c['sec']; last=None
    return t,steps,run,look,arm,sits,pw

def solve(cues, R):
    """R = ขนาดกระดูก -> แทร็กทั้งหมดที่ 120 เฟรม/วิ"""
    w=R['w']; T,steps,run,look,arm,sits,pw=plan(cues,w); t=np.arange(0,T+DT,DT); N=len(t); F={}
    for s in(1,-1):
        P=np.tile(np.array([s*w,0.]),(N,1)); Y=np.zeros(N); Z=np.zeros(N); pk=[(0,0.)]; ld=np.ones(N); toe=np.zeros(N); p=np.array([s*w,0.]); y=0.; rl=[(0,0.)]; late=np.zeros(N)
        for q in [q for q in steps if q['foot']==s]:
            a,b=q['lift'],q['land']; u=(t-a)/(b-a); m=swing(u)
            on=u>0; P[on]=(p+np.outer(m,q['pos']-p))[on]; Y[on]=(y+m*(q['yaw']-y))[on]; ins=(u>0)&(u<1)
            Z[ins]+=q['h']*(np.sin(np.pi*np.clip(u[ins],0,1)**.68)**2)*(1.0)
            ro=.16 if q['run'] else .27; o=math.radians(q['off'])
            pk+=[(a-ro,0.),(a,o*.86),(a+(b-a)*(.28 if q['run'] else .16),o*(1.25 if q['run'] else 1.)),(b-(b-a)*.12,-math.radians(q['strike'])),(b,-math.radians(q['strike'])),(b+.10,0.)]
            k=np.clip(float((q['pos']-p)@fwd(q['yaw']))/(.9 if not q['run'] else 1.5),-1,1); rl+=[(a,.10*k),((a+b)/2,0.),(b,-.09*k),(b+.45,0.)]
            late=np.maximum(late,np.where((u>.86)&(u<1.3),1,0))
            ld[ins]=0; e=.09; ld=np.where((t>a-e)&(t<=a),np.minimum(ld,1-sm((t-a+e)/e)),ld); ld=np.where((t>=b)&(t<b+e),np.minimum(ld,sm((t-b)/e)),ld)
            rl=[z for z in rl if z[0]<=a or z[0]>a and z[0]<=b+.45]; toe=np.maximum(toe,np.where((t>a)&(t<b),sm((t-a)/.12)*sm((b-t)/.08),0)); p,y=q['pos'],q['yaw']
        F[s]=dict(P=gs(P,.014),Y=gs(Y,.02),Z=gs(Z,.018),pitch=gs(pch(t,pk),.028),roll=gs(pch(t,rl),.05),load=ld,air=toe,late=late)
    # ข้อเท้า: ช่วงติดพื้นหมุนรอบปลายเท้า/ส้น ช่วงลอยต่อเส้นโค้งจากความเร็วเดิม จึงไม่มีจังหวะหยุดก่อนเหวี่ยง
    for s,ft in F.items():
        pi=ft['pitch']; pv=np.where(pi>0,.135,-.045); fy=np.stack([np.sin(ft['Y']),-np.cos(ft['Y'])],1); x=pv*(1-np.cos(pi))+R['ank']*np.sin(pi); zz=R['ank']*np.cos(pi)+pv*np.sin(pi)
        P=np.tile(np.array([s*w,0.]),(N,1))
        for q in steps:
            if q['foot']==s: P[t>=(q['lift']+q['land'])/2]=q['pos']
        A=P+fy*x[:,None]; Az=zz.copy()
        for q in steps:
            if q['foot']!=s: continue
            a,b=q['lift'],q['land']; i0,i1=int(np.ceil(a/DT)),int(np.floor(b/DT)); i1=min(i1,N-1); D=(i1-i0)*DT; u=np.arange(i0,i1+1)*DT-i0*DT; u=u/D
            v0=(A[i0]-A[i0-2])/(2*DT)*D; z0=(zz[i0]-zz[i0-2])/(2*DT)*D; ds=A[i1]-A[i0]; v1=ds*.30; z1=-.10*D
            h1=6*u**5-15*u**4+10*u**3; g0=u-6*u**3+8*u**4-3*u**5; g1=-4*u**3+7*u**4-3*u**5; bp=28.94*u**2*(1-u)**3
            A[i0:i1+1]=A[i0]+np.outer(h1,ds)+np.outer(g0,v0)+np.outer(g1,v1); Az[i0:i1+1]=zz[i0]*(1-h1)+zz[i1]*h1+g0*z0+g1*z1+q['h']*.8*bp
        need=np.maximum(R['ank']*np.cos(pi)+pv*np.sin(pi)+.014*ft['air']-Az,0); ft['A']=gs(A,.012); ft['Az']=gs(Az+gs(need,.03)*1.15*(ft['air']>0),.012)
    # จุดรับน้ำหนัก -> จุดศูนย์กลางมวล: c - (h/g) c'' = p แก้พร้อมกันทั้งช่วง จึงถ่ายน้ำหนักล่วงหน้าเอง
    L,Rr=F[1],F[-1]; sl=L['load']+Rr['load']; cp_=lambda q:q['P']+np.stack([np.sin(q['Y']),-np.cos(q['Y'])],1)*q['roll'][:,None]; p=(cp_(L)*L['load'][:,None]+cp_(Rr)*Rr['load'][:,None])/np.maximum(sl,1e-6)[:,None]
    ok=sl>.02; p=np.stack([np.interp(t,t[ok],p[ok,i]) for i in(0,1)],1); p=gs(p,.045)
    k=(R['hip']/G)/DT**2; b=1+2*k; cp=np.zeros(N); d=np.zeros((N,2)); d[0]=p[0]
    for i in range(1,N-1): m=b+k*cp[i-1]; cp[i]=-k/m; d[i]=(p[i]+k*d[i-1])/m
    c=p.copy(); c[-1]=p[-1]
    for i in range(N-2,0,-1): c[i]=d[i]-cp[i]*c[i+1]
    rn=gs(pch(t,run),.08); pwr=gs(pch(t,pw),.10); feet_yaw=gs((L['Y']+Rr['Y'])/2,.10); lead=int(.10/DT); yaw=np.concatenate([feet_yaw[lead:],np.full(lead,feet_yaw[-1])])
    f=np.stack([np.sin(yaw),-np.cos(yaw)],1); lf=np.stack([np.cos(yaw),np.sin(yaw)],1)
    acc=gs((c-p)*G/R['hip'],.09); c=c+f*gs(.075*rn+.06*pwr,.12)[:,None]  # วิ่ง: ตัวนำหน้าเท้า ลงใกล้ตัว ส่งไกลหลัง
    vel=gs(np.gradient(c,DT,axis=0),.05); af=(acc*f).sum(1); al=(acc*lf).sum(1); vf=(vel*f).sum(1)
    # ความสูงสะโพก: ขารับน้ำหนักห้ามตึงเกิน แล้วทำให้เรียบ
    cap=np.full(N,R['hip']-.005)
    for s in(1,-1):
        ft=F[s]; hj=c+lf*s*R['hw']; an=ft['A']; az=ft['Az']; d2=((hj-an)**2).sum(1); z=np.sqrt(np.maximum((R['leg']*np.where(rn>.3,.988,.992))**2-d2,.2))+az
        cap=np.minimum(cap,np.where((ft['load']>.25)|(ft['late']>0),z,9))
    # เดิน: สะโพกสูงตามมุมเข่าขารับน้ำหนัก (ต่ำสุดตอนสองเท้าแตะ สูงสุดตอนขาตั้งตรง) แทนการย่อค้าง
    num=np.zeros(N); den=np.zeros(N)+1e-6
    for s in(1,-1):
        ft=F[s]; own=[q for q in steps if q['foot']==s]; K=np.full(N,8.); wt=ft['load'].copy()
        for i,q in enumerate(own):
            e=own[i+1]['lift'] if i+1<len(own) else q['land']+.9; D=e-q['land']
            if q['run'] and D<.6: ks=[(q['land']+D*u,k) for u,k in((0,20),(.38,41),(.55,39),(.80,25),(1,17))]
            elif D>1.2: ks=[(q['land'],13),(q['land']+.13,18),(q['land']+.42,8)]
            else: ks=[(q['land']+D*u,k) for u,k in((0,13),(.22,20),(.34,18),(.58,8),(.74,6),(.88,12),(1,28))]
            m=(t>=q['land'])&(t<=e); K[m]=pch(t,ks)[m]
            # น้ำหนักย้ายไปขาหน้าตั้งแต่ส้นแตะ
            o=[z for z in steps if z['foot']!=s and q['land']<z['land']<=e+.01]
            if o: wt=np.where((t>=o[0]['land'])&(t<=e),wt*(1-sm((t-o[0]['land'])/max(e-o[0]['land'],.02))),wt)
        hj=c+lf*s*R['hw']; l2=(R['leg']*np.cos(np.radians(K)/2))**2; zg=np.sqrt(np.maximum(l2-((hj-ft['A'])**2).sum(1),.2))+ft['Az']; num+=zg*wt; den+=wt
    goal=np.where(den>.05,num/den,9); good=sl>.12; air=~good
    gi=np.interp(t,t[good],goal[good]); ed=np.flatnonzero(np.diff(np.r_[0,air.astype(int),0])).reshape(-1,2)
    for a0,b0 in ed: tau=(np.arange(a0,b0)-a0+.5)*DT; gi[a0:b0]+=.67*G/2*tau*((b0-a0)*DT-tau)
    lim=np.minimum(cap+.012,R['hip']+.015); gi=np.where(gi>lim,lim+.25*(gi-lim),gi); mid=gs(gi,.16); runz=gs(mid+.8*(gi-mid),.026); cap=np.where(rn<.3,np.minimum(cap,goal),cap)
    q=int(.03/DT); cap=np.min(np.stack([np.roll(np.pad(cap,q,'edge'),j)[q:-q] for j in range(-q,q+1)]),0)*0+np.where(rn<.3,cap,np.min(np.stack([np.roll(np.pad(cap,q,'edge'),j)[q:-q] for j in range(-q,q+1)]),0)); z=gs(cap,.055); rb=sm(rn*1.4-.2); z=z*(1-rb)+runz*rb
    # เข่าช่วงเหวี่ยง: งอต่อเนื่องจากตอนเท้าพ้นพื้นจนถึงจุดสูงสุด ไม่ยุบกลับกลางทาง
    for s in(1,-1):
        ft=F[s]; hj=c+lf*s*R['hw']; d2=((hj-ft['A'])**2).sum(1); up=np.zeros(N)
        kn=2*np.degrees(np.arccos(np.clip(np.sqrt(d2+(z-ft['Az'])**2)/R['leg'],0,1)))
        for q in steps:
            if q['foot']!=s or q['off']<30: continue
            a,b=q['lift'],q['land']; m=(t>=a-.09)&(t<=b); u=(t-a)/(b-a); k0=float(np.interp(a-.09,t,kn)); pk=72. if q['run'] else 60.
            if k0>pk: continue
            K=pch(t,[(a-.09,k0),(a,k0+.40*(pk-k0)),(a+.30*(b-a),pk),(a+.48*(b-a),pk*.84),(a+.72*(b-a),pk*.36),(b,0)]); w_=np.zeros(N); w_[m]=1
            w_*=sm((t-a+.09)/.06); h_=z-np.sqrt(np.maximum((R['leg']*np.cos(np.radians(K)/2))**2-d2,0))-ft['Az']; up=np.maximum(up,w_*np.clip(h_,0,.10))
        ft['Az']=ft['Az']+gs(up,.022)
    fd=((Rr['P']-L['P'])*f).sum(1); fd=gs(fd,.03); lr=gs(Rr['load']-L['load'],.06)
    pyaw=yaw+.20*np.tanh(fd*1.1); proll=.055*lr*np.clip(np.abs(vf)*1.2,0,1)
    lean=.035*np.clip(vf,-1,1.4)+.17*rn+.36*pwr+.045*np.clip(af,-3,3)
    si=np.zeros(N); sp=np.zeros((N,2)); hz=np.zeros(N); tl=np.zeros(N); pp=np.zeros(N); chairs=[]
    for a in sits:
        u=(t-a['t'])/(a['e']-a['t']); v=a['v']; f0=fwd(a['yaw']); end=a['r']-f0*.40; H=a['seat']+.115
        if v: s1=sm(u*1.12); s2=sm((u-.08)/.92); chairs.append((end.tolist(),a['yaw'],a['seat']))
        else: s1=1-sm((u-.18)/.82); s2=1-sm((u-.22)/.78)
        on=(u>=0); si=np.where(on,s2,si); c=np.where(on[:,None],c*(1-s1[:,None])+end*s1[:,None],c); z=np.where(on,z*(1-s2)+H*s2,z)
        bell=np.sin(np.pi*np.clip(u if v else u*1.1,0,1))**2; tl=tl+.72*bell; pp=np.where(on,.05*bell-.10*s2,pp)
    still=gs((np.linalg.norm(vel,axis=1)<.12).astype(float),.35)*(1-si); g=np.random.default_rng(7); sw1,sw2=[gs(g.normal(size=N),.55) for _ in(0,1)]; sw1/=np.abs(sw1).max()+1e-9; sw2/=np.abs(sw2).max()+1e-9
    c=c+lf*(sw1*still*.014)[:,None]+f*(sw2*still*.008)[:,None]
    br=np.sin(2*np.pi*t/3.6); n1=gs(np.random.default_rng(3).normal(size=N),.5); n1/=max(np.abs(n1).max(),1e-6)
    dly=lambda x,s_: np.concatenate([np.full(int(s_/DT),x[0]),x])[:N]; ph=gs(dly(fd,.04),.055); ph2=gs(dly(fd,.10),.06); wr=gs(dly(np.gradient(fd,DT),.07),.05); lk=gs(pch(t,look),.08); h2=int(.22/DT); hy=np.concatenate([feet_yaw[h2:],np.full(h2,feet_yaw[-1])])
    return dict(t=t,T=T,F=F,c=c,z=z,yaw=yaw,pyaw=pyaw,proll=proll,lean=lean,rn=rn,pw=pwr,vf=vf,al=al,sit=si,tl=tl,pp=pp,br=br,n1=n1,swing=ph,swing2=ph2,wrist=wr,arm=gs(pch(t,arm),.05),gaze=gs(hy,.08)+lk,lr=lr,chairs=chairs,steps=steps)

def frame(d,f):
    d=d.normalized(); f=(f-d*f.dot(d)).normalized(); return Matrix((d,f,d.cross(f))).transposed()
RX=lambda a:Matrix.Rotation(a,3,'X'); RY=lambda a:Matrix.Rotation(a,3,'Y'); RZ=lambda a:Matrix.Rotation(a,3,'Z')
def ik(a,b,l1,l2,pole):
    d=b-a; M=l1+l2; L=max(d.length,abs(l1-l2)+.01); L=L if L<M*.988 else M*(.988+.010*(1-math.exp(-(L/M-.988)/.010))); d=d.normalized(); x=(l1*l1-l2*l2+L*L)/(2*L); y=math.sqrt(max(l1*l1-x*x,0))
    p=(pole-d*pole.dot(d)).normalized(); k=a+d*x+p*y; return (k-a).normalized(),(a+d*L-k).normalized(),p

def apply(arm, S, fps, start=1):
    """เขียนคีย์ลงกระดูก D[b] = การหมุนโลกเทียบท่าตั้งต้น"""
    W=arm.matrix_world.copy(); B=arm.data.bones; n=lambda x:'CC_Base_'+x; pos=lambda x:W@B[n(x)].head_local
    rest={b.name:(W@b.matrix_local).to_quaternion().normalized() for b in B}; scl=W.to_scale()[0]
    H=pos('Hip'); sc=bpy.context.scene; arm.animation_data_create(); arm.animation_data.action=bpy.data.actions.new('โมชั่นโค้ด'); prev={}
    for p in arm.pose.bones: p.rotation_mode='QUATERNION'; p.matrix_basis=Matrix()
    fing=[b for b in B if any(k in b.name for k in('Index','Mid','Ring','Pinky')) and '_L_' in b.name or any(k in b.name for k in('Index','Mid','Ring','Pinky')) and '_R_' in b.name]
    fing=[b for b in fing if 'Toe' not in b.name]; nf=int(S['T']*fps)+1; thumb=[b for b in B if 'Thumb' in b.name]
    for i in range(nf):
        j=min(int(round(i/fps/DT)),len(S['t'])-1); g=lambda k:float(S[k][j]); D={}; sit=g('sit'); rn=g('rn'); br=g('br'); n1=g('n1'); y=g('yaw')
        c=S['c'][j]; Dp=RZ(g('pyaw'))@RX(g('pp')+.10*rn+.16*g('pw'))@RY(g('proll')); root=Vector((c[0],c[1],0))+Vector((0,0,g('z')+H.z-HIPZ)); D['Hip']=D['Pelvis']=Dp; X=lambda b:root+Dp@(pos(b)-H)
        ln=g('lean')+g('tl')+.012*br*.5; cy=y-(g('pyaw')-y)*.9; top=RZ(cy)@RX(ln-.02*sit)@RY(-g('proll')*.7-.03*max(min(g('al'),2),-2)+.008*n1)
        qp,qt=Dp.to_quaternion(),top.to_quaternion(); D['Waist']=qp.slerp(qt,.3).to_matrix(); D['Spine01']=qp.slerp(qt,.65).to_matrix(); D['Spine02']=top@RX(-.012*br)
        hd=RZ(max(min(g('gaze'),y+1.2),y-1.2))@RX(.04+.25*g('tl')+.02*n1+.10*sit); q2=D['Spine02'].to_quaternion(); qh=hd.to_quaternion()
        D['NeckTwist01']=q2.slerp(qh,.35).to_matrix(); D['NeckTwist02']=q2.slerp(qh,.65).to_matrix(); D['Head']=hd
        sp1=X('Waist'); sp1=sp1+D['Waist']@(pos('Spine01')-pos('Waist')); sp2=sp1+D['Spine01']@(pos('Spine02')-pos('Spine01'))
        for s,Z in((1,'L_'),(-1,'R_')):
            ft=S['F'][s]; fy=RZ(float(ft['Y'][j])); a=float(ft['pitch'][j]); an=pos(Z+'Foot'); ball=pos(Z+'ToeBase'); ox=Vector((s*HW,0,0)); fo=fy@RX(a); P=ft['A'][j]; ank=Vector((P[0],P[1],float(ft['Az'][j])))+fy@Vector((0,an.y,0)); hp=X(Z+'Thigh'); kn=pos(Z+'Calf')
            pole=(fy@Vector((s*(.10+.12*sit),-1,0))+Dp@Vector((0,-1,0))); d1,d2,p=ik(hp,ank,(kn-pos(Z+'Thigh')).length,(an-kn).length,pole); f0=Vector((0,-1,0))
            D[Z+'Thigh']=frame(d1,p+d1*0)@frame(kn-pos(Z+'Thigh'),f0).transposed()
            f2=(p-d2*p.dot(d2)); f2=f2 if f2.length>.05 else p; D[Z+'Calf']=frame(d2,f2)@frame(an-kn,f0).transposed(); D[Z+'Foot']=fo
            air=float(ft['air'][j]); D[Z+'ToeBase']=(fy@RX(a*air if a>0 else a)) ; D[Z+'ToeBaseShareBone']=fo.to_quaternion().slerp(D[Z+'ToeBase'].to_quaternion(),.5).to_matrix()
            D[Z+'KneeShareBone']=D[Z+'Thigh'].to_quaternion().slerp(D[Z+'Calf'].to_quaternion(),.5).to_matrix()
            # แขนแกว่งสวนกับขา
            C=D['Spine02']; sw=s*g('swing')*g('arm'); mv=min(abs(g('vf')),1); phi=math.tanh(sw*1.5)*(.50+.25*rn+.20*g('pw'))*mv-.10*rn+.05*mv+.02*n1*s-.55*g('tl')*(-1)
            D[Z+'Clavicle']=C@RZ(-s*.0)@RZ(s*phi*-.12)@RY(s*.10); U,E,A=pos(Z+'Upperarm'),pos(Z+'Forearm'),pos(Z+'Hand'); cl=pos(Z+'Clavicle')
            sh=sp2+C@(cl-pos('Spine02'))+D[Z+'Clavicle']@(U-cl); ab=.13+.10*rn+.01*br; dU=Vector((s*math.sin(ab),-math.sin(phi)*math.cos(ab),-math.cos(phi)*math.cos(ab)))
            ff=Vector((-s*(.30+.25*rn),-1,0)); p2=math.tanh(s*g('swing2')*g('arm')*1.5)*.5*mv; be=.20+1.35*rn+.5*(p2+math.sqrt(p2*p2+.012))*(.70-.3*rn)+.25*g('tl'); Fr=frame(dU,ff); dE=Fr@Vector((math.cos(be),math.sin(be),0)); fE=Fr@Vector((-math.sin(be),math.cos(be),0)); r1,r2=frame(E-U,f0),frame(A-E,f0)
            Mu=C@Fr@r1.transposed(); Me=C@frame(dE,fE)@r2.transposed(); wa=max(min(s*g('wrist')*.07*mv,.28),-.28); Mh=C@frame(dE*math.cos(wa)-fE*math.sin(wa),fE*math.cos(wa)+dE*math.sin(wa))@r2.transposed()
            hw=float(sm(np.array((sit-.45)/.5)))
            if hw>0:
                tg=hp+(D[Z+'Thigh']@(kn-pos(Z+'Thigh')))*.62+Vector((0,0,.095))+RZ(y)@Vector((s*.035,.06,0)); e1,e2,pl=ik(sh,tg,(E-U).length,(A-E).length,RZ(y)@Vector((s*.75,.9,-.3)))
                Iu=frame(e1,-pl)@r1.transposed(); Ie=frame(e2,RZ(y)@Vector((-s*1.,-.25,.15)))@r2.transposed(); Ih=frame(D[Z+'Thigh']@(kn-pos(Z+'Thigh'))+RZ(y)@Vector((-s*.05,0,0)),RZ(y)@Vector((-s,0,0)))@frame(pos(Z+'Mid1')-A,f0).transposed()
                Mu=Mu.to_quaternion().slerp(Iu.to_quaternion(),hw).to_matrix(); Me=Me.to_quaternion().slerp(Ie.to_quaternion(),hw).to_matrix(); Mh=Mh.to_quaternion().slerp(Ih.to_quaternion(),hw).to_matrix()
            D[Z+'Upperarm']=Mu; D[Z+'Forearm']=Me; D[Z+'Hand']=Mh; D[Z+'ElbowShareBone']=Mu.to_quaternion().slerp(Me.to_quaternion(),.5).to_matrix()
        Q={n(k):v.to_quaternion() for k,v in D.items() if n(k) in B}
        for b in fing:
            d=(rest[b.name]@Vector((0,1,0))); ax=d.cross(Vector((0,0,-1))); cu=(.22+.45*rn)*(1-.65*sit)*(1.25 if 'Pinky' in b.name or 'Ring' in b.name else 1)
            Q[b.name]=(b.parent.name,Quaternion(ax,cu))
        for b in thumb:
            d=(rest[b.name]@Vector((0,1,0))); sx=1 if '_L_' in b.name else -1; Q[b.name]=(b.parent.name,Quaternion(d.cross(Vector((sx*.75,.25,-.6))).normalized(),(.20+.12*rn)*(1-.5*sit)))
        def world(b):
            if b is None: return Quaternion()
            v=Q.get(b.name)
            if v is None: v=world(b.parent)
            elif isinstance(v,tuple): v=world(b.parent)@v[1]
            Q[b.name]=v; return v
        fr=start+i
        for p in arm.pose.bones:
            b=p.bone
            if b.name not in Q: continue
            dl=world(b.parent).inverted()@world(b); q=rest[b.name].inverted()@dl@rest[b.name]
            if b.name in prev and prev[b.name].dot(q)<0: q.negate()
            prev[b.name]=q.copy(); p.rotation_quaternion=q; p.keyframe_insert('rotation_quaternion',frame=fr)
        p=arm.pose.bones[n('Hip')]; p=p.parent if p.bone.use_connect and p.parent else p; p.location=rest[p.name].inverted()@(root-H)/scl; p.keyframe_insert('location',frame=fr)
    # กะพริบตา
    rd=random.Random(2); bl=[]; x=1.2
    while x<S['T']: bl.append(x); x+=rd.uniform(2,4)
    for o in bpy.data.objects:
        if o.type=='MESH' and o.parent==arm and o.data.shape_keys:
            for k in o.data.shape_keys.key_blocks:
                if k.name in('Eye_Blink_L','Eye_Blink_R','Eye_Blink'):
                    for x in bl:
                        for dt,v in((-.08,0),(0,1),(.04,1),(.16,0)): k.value=v; k.keyframe_insert('value',frame=start+(x+dt)*fps)
    sc.frame_start,sc.frame_end=start,start+nf-1; sc.render.fps=fps; return nf

def measure(arm):
    W=arm.matrix_world; q=lambda x:W@arm.data.bones['CC_Base_'+x].head_local; h,k,a=q('L_Thigh'),q('L_Calf'),q('L_Foot')
    return dict(w=a.x,hw=h.x,hip=h.z,ank=a.z,leg=(h-k).length+(k-a).length)
def main(cues, name=None, fps=30):
    global HIPZ,HW
    arm=bpy.data.objects[name] if name else next(o for o in bpy.data.objects if o.type=='ARMATURE' and 'CC_Base_Hip' in o.data.bones)
    R=measure(arm); HIPZ,HW=R['hip'],R['w']; S=solve(cues,R); S['frames']=apply(arm,S,fps)
    if S['chairs']: q=S['chairs'][-1]; arm['เก้าอี้']=[q[0][0],q[0][1],q[1],q[2]]
    return arm,S
if __name__=='__main__' and '--' in sys.argv:
    a=sys.argv[sys.argv.index('--')+1:]; arm,S=main(json.load(open(a[0],encoding='utf-8')),a[2] if len(a)>2 else None); bpy.ops.wm.save_as_mainfile(filepath=a[1]); print('MOTION OK',S['frames'],'เฟรม')
