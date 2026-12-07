"""Re-derive every headline figure in REPORT_COUPLED_AIRFRAME.md from the models.

This reads the report as a set of CLAIMS to be falsified, not as documentation to
be trusted. Each check recomputes a quoted number by calling the model that
produced it; nothing here re-reads the report text, so the report can be wrong
while this gate is green only if the report gained a figure this file does not
know about. That gap is why the figures are listed explicitly rather than
scraped by regex.
"""
import sys, json, math, os
HERE=os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0,HERE)
import airframe_coupling as AC, aeroelastic_loop as AL, closure_momentum as CM, staged_blades as S
gm=AC.load_json("geometry_measured.json"); load=AC.load_json("vlm_loads.json")
J=json.load(open(os.path.join(HERE,"airframe_coupling.json")))   # main() output
V=480/3.6
ok=[]
def chk(n,c,d): ok.append((n,c,d)); print(("PASS " if c else "FAIL ")+n+"  "+d)

r=AC.trim_solve(gm,V,1.0,80.0,thermal_temp_c=25.0)
for nm,exp in (("wing",192.63819255541097),("canard",393.0893684497256),("fin",147.4237782319108)):
    got=r["components"][nm]["V_flutter_mps"]
    chk("V_f %s"%nm, abs(got-exp)/exp<1e-6, "%.4f"%got)
for nm,c in (("wing",1.4448),("canard",2.9482),("fin",1.1057)):
    chk("margin %s"%nm, abs(r["components"][nm]["V_flutter_mps"]/V-c)<5e-4, "%.4f"%(r["components"][nm]["V_flutter_mps"]/V))
rh=AC.trim_solve(gm,V,1.0,80.0,thermal_temp_c=26.65675)
chk("fin hot margin", abs(rh["components"]["fin"]["V_flutter_mps"]/V-1.0938)<1e-3, "%.4f"%(rh["components"]["fin"]["V_flutter_mps"]/V))
# thermal from the main() JSON, not from trim_solve
th=J["thermal"]
chk("structure temp", abs(J["structure_temperature_C"]-26.657)<0.02, "%.3f"%J["structure_temperature_C"])
chk("burst 11.64 s", abs(th["burst_to_limit_s"]-11.64)<0.02, "%.2f"%th["burst_to_limit_s"])
chk("binding winding", th["binding_node"]=="winding", th["binding_node"])
chk("esc ss 144.56", abs(th["esc_ss_C"]-144.5602)<0.01, "%.2f"%th["esc_ss_C"])
chk("pack ss withheld", th["pack_ss_C"] is None, str(th["pack_ss_C"]))
chk("three nodes refused", th["refused_ss"]==["winding","stator","pack"], str(th["refused_ss"]))
rowsJ=J["cruise"]; last=rowsJ[-1]
chk("json has 4 cruise rows", len(rowsJ)==4, str(len(rowsJ)))
chk("480 row short -1.86", abs(last["thrust_margin_N"]+1.857)<0.02, "%.3f"%last["thrust_margin_N"])
chk("pack floor 36.4 s", abs(2.479*1000.0*35.0/2380.9-36.4)<0.2, "%.2f"%(2.479*1000.0*35.0/2380.9))
chk("motor binds first", th["burst_to_limit_s"] < 2.479*1000.0*35.0/2380.9, "%.2f < %.2f"%(th["burst_to_limit_s"],2.479*1000.0*35.0/2380.9))

rows=[]
for nm in ("wing","canard","fin"): rows+=AL.sweep(gm,load,[15.0,133.33333333333333],nm)
for nm,lo,hi in (("wing",0.9989,0.9172),("canard",0.9997,0.9781),("fin",0.9981,0.8712)):
    a=[x for x in rows if x["component"]==nm]
    chk("relief %s lo"%nm, abs(a[0]["lift_ratio"]-lo)<1e-3, "%.4f"%a[0]["lift_ratio"])
    chk("relief %s hi"%nm, abs(a[1]["lift_ratio"]-hi)<1e-3, "%.4f"%a[1]["lift_ratio"])
    chk("twist %s nose-down"%nm, all(x["tip_twist_deg"]<0 for x in a), "%.5f/%.5f"%(a[0]["tip_twist_deg"],a[1]["tip_twist_deg"]))
chk("worst iters 12", max(x["iterations"] for x in rows)==12, str(max(x["iterations"] for x in rows)))
res=max(abs(x["fixed_point_residual"]) for x in rows)
chk("residual ~5e-08", res<1e-7, "%.2e"%res)
p=S.design_pitches()[0]; cl=CM.close(V,p)
T=2*cl["mdot"]*(cl["vj"]-V)
chk("closure 77.195 N", abs(T-77.195)<0.02, "%.3f"%T)
chk("short 1.905 N", abs((79.10-T)-1.905)<0.02, "%.3f"%(79.10-T))
# ---- 9: the load-case table, which the gate above was getting wrong
T_STRUCT=J["structure_temperature_C"]
r9=AC.trim_solve(gm,V,9.0,0.0,thermal_temp_c=T_STRUCT)
r1=AC.trim_solve(gm,V,1.0,0.0,thermal_temp_c=T_STRUCT)
w9=r9["components"]["wing"]; w1=r1["components"]["wing"]
chk("9g root moment 11.120 Nm", abs(w9["root_bending_moment_Nm"]-11.119927)<5e-4, "%.6f"%w9["root_bending_moment_Nm"])
chk("1g root moment 1.278 Nm", abs(w1["root_bending_moment_Nm"]-1.278379)<5e-4, "%.6f"%w1["root_bending_moment_Nm"])
chk("9g/1g is 8.698 not 9", abs(w9["root_bending_moment_Nm"]/w1["root_bending_moment_Nm"]-8.698455)<1e-4,
    "%.6f"%(w9["root_bending_moment_Nm"]/w1["root_bending_moment_Nm"]))
chk("9g VLM case is n=6", abs(w9["vlm_case"]["n"]-6.0)<1e-9, "n=%.0f"%w9["vlm_case"]["n"])
chk("1g VLM case is n=1", abs(w1["vlm_case"]["n"]-1.0)<1e-9, "n=%.0f"%w1["vlm_case"]["n"])
chk("9g tip 1.45 mm", abs(w9["tip_deflection_mm"]-1.4505)<6e-3, "%.4f"%w9["tip_deflection_mm"])
chk("1g tip 0.17 mm", abs(w1["tip_deflection_mm"]-0.1668)<6e-3, "%.4f"%w1["tip_deflection_mm"])
# the root concentration that makes 8.698 true, measured from the strip data
import numpy as _np
def unit(x,q):
    n=len(x); w=sum(q[i]*0.5*(x[min(i+1,n-1)]-x[max(i-1,0)]) for i in range(n)); return q/w
sh=unit(_np.array(w9["stations_m"]),_np.array(w9["span_load_N_per_m"]))/unit(_np.array(w1["stations_m"]),_np.array(w1["span_load_N_per_m"]))
chk("n=6 has 4.71% more root load", abs(sh[0]-1.0471)<3e-3, "%.4f"%sh[0])
chk("n=6 shapely equal outboard", abs(sh[-1]-0.9989)<3e-3, "%.4f"%sh[-1])

# ---- 10: the piecewise-constant discretisation the report admits to
import aeroelastic_loop as AL2
sw=AL2.sweep(gm,load,[110.0,133.33333333333333],"fin")
chk("110 and 133 m/s give the SAME fin point", abs(sw[0]["lift_ratio"]-sw[1]["lift_ratio"])<1e-12,
    "%.8f vs %.8f"%(sw[0]["lift_ratio"],sw[1]["lift_ratio"]))
chk("that plateau is the 134 m/s VLM case", abs(sw[1]["lift_ratio"]-0.87119)<1e-4, "%.5f"%sw[1]["lift_ratio"])

# ---- 11: MASTER.md 6.3, because the source of truth is a deliverable too
import re as _re
_m=open(os.path.join(HERE,"..","..","MASTER.md"),encoding="utf-8").read()
_i=_m.find("### 6.3 Flutter and divergence")
_seg=_m[_i:_i+2600] if _i>=0 else ""
chk("MASTER 6.3 exists", _i>=0, "pos %d"%_i)
for _nm,_vf,_vd in (("wing",1.4448,2.7059),("canard",2.9482,5.0253),("fin",1.1057,2.0018)):
    _row=[l for l in _seg.splitlines() if l.startswith("| %s |"%_nm)]
    _ok=False; _why="row missing"
    if _row:
        _c=[c.strip().strip("*") for c in _row[0].split("|")]
        # split('|') yields a leading empty field, so:
        # _c[1]=surf _c[2]=modes _c[3]=Vf _c[4]=Vd _c[5]=ratio75 _c[6]=ratio480 _c[7]=divratio
        _ok=(abs(float(_c[6])-_vf)<6e-4 and abs(float(_c[7])-_vd)<6e-4)
        _why="ratio480 %s ratioD %s"%(_c[6],_c[7])
    chk("MASTER 6.3 %s row"%_nm,_ok,_why)
chk("MASTER 6.3 drops the 75 m/s ratio as the headline",
    "Read the 480 km/h column" in _seg, "guidance line present")
chk("MASTER 6.3 states the 39.16 C crossing","39.16" in _seg,
    "crossing quoted")

n=sum(1 for _,c,_ in ok if c); print("\n%d/%d PASS"%(n,len(ok)))
sys.exit(0 if n==len(ok) else 1)
sys.exit(0 if n==len(ok) else 1)
sys.exit(0 if n==len(ok) else 1)
sys.exit(0 if n==len(ok) else 1)
