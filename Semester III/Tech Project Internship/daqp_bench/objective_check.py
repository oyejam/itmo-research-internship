"""
objective_check.py - is the answer of DAQP or of the structured solver the better minimiser?

Flies the first 300 steps of randomised landing 3001 with the structured solver in the loop. At every
step the objective 0.5 z'Hz + f'z of the full 56-vector of the structured solver is compared with that of
DAQP (double precision) on the same QP. Writes results/daqp_objective.json.
    python daqp_bench/objective_check.py
"""
import sys, os, json, numpy as np, ctypes
ROOT=os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, ROOT+"/tests"); sys.path.insert(0, ROOT+"/oracle"); sys.path.insert(0, ROOT+"/daqp_bench")
import fastlib as F, mpc_oracle as O, pil_protocol as P, laptop_test as LT
N=14; p=O.default_params(); p["mpc"]["N"]=N
model=O.build_model(p); pred=O.build_prediction(model,p)
duMax=float(p["uav"]["maxDeltaOmegaSq"])
d64=LT.load("daqp64.dll"); d64.daqp_wrap_configure(0,0,0,0,5000)
sol=F.Fast(64, ws=F.WS_SHIFT, rho=0.0, margin=1.0, outer=12); sol.reset()
rng=np.random.RandomState(3001); x=np.zeros(12); x[0:3]=[-42+5*rng.randn(),-18+3*rng.randn(),2.0]
sm=O.StateMachine(p); uPrev=np.zeros(4)
umin=(p["uav"]["minOmegaSq"]-1)*np.ones(4); umax=(p["uav"]["maxOmegaSq"]-1)*np.ones(4)
rows=[]
for k in range(300):
    t=k*p["sim"]["dt"]; usv=O.gerstner_usv(t,p,3001); mode=sm.update(t,x,usv)
    if mode=="LANDED": break
    dd=x[2]-usv["position"][2]
    ref=O.reference_trajectory(x,O.usv_prediction(t,p,3001),mode,p).reshape(-1)
    H,f,_=O._qp_cost(p,pred,x,uPrev,ref,mode,dd)
    z64,fl,it,_=LT.solve(d64,LT.pack_lower(H),f,duMax)
    du=sol.step(x,uPrev,ref,mode,dd,0)
    zf=np.zeros(56,np.float32); sol.L.mpcf_get_z(zf.ctypes.data_as(ctypes.POINTER(ctypes.c_float)))
    J=lambda z: 0.5*z@H@z+f@z
    rows.append((k,mode,J(zf.astype(float)),J(z64.astype(float)),np.abs(zf-z64).max(),np.abs(zf).max()))
    uPrev=np.clip(uPrev+du,umin,umax); x=model["A"]@x+model["B"]@uPrev; x[5]=(x[5]+np.pi)%(2*np.pi)-np.pi
r=np.array([(a[2],a[3],a[4]) for a in rows])
gap=(r[:,0]-r[:,1]); print("J_fast - J_daqp: max %.3e min %.3e ; steps with fast worse by >1e-6: %d ; fast better by >1e-6: %d"%(gap.max(),gap.min(),(gap>1e-6).sum(),(gap<-1e-6).sum()))
print("max |z_fast - z_daqp| %.3f at step %d"%(r[:,2].max(), int(np.argmax(r[:,2]))))
print("scale of J: median |J| %.3e"%np.median(np.abs(r[:,1])))

rel=np.abs(gap)/np.maximum(np.abs(r[:,1]),1e-12)
json.dump(dict(trial=3001, steps=len(rows), fast_lower_steps=int((gap<-1e-6).sum()), fast_higher_steps=int((gap>1e-6).sum()),
               gap_min=float(gap.min()), gap_max=float(gap.max()), rel_gap_max=float(rel.max()), median_abs_J=float(np.median(np.abs(r[:,1]))),
               max_abs_z_difference=float(r[:,2].max()), duMax=duMax),
          open(os.path.join(ROOT,"results","daqp_objective.json"),"w"), indent=1)
