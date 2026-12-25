import re, json, os
import numpy as np
OUT = r"D:\ep-audit-evidence\fsi-round60"
# y+ patch values from 800/yPlus (airframe patch), copied to host
txt = open(r"C:\Users\Darsh Gupta\yPlus_800.txt", errors="ignore").read()
m = re.search(r"airframe\s*\{\s*type\s+calculated;\s*value\s+nonuniform\s+List<scalar>\s*(\d+)\s*\((.*?)\)\s*;", txt, re.S)
v = np.array(m.group(2).split(), float)
print("y+ n=%d min=%.2f max=%.2f mean=%.2f median=%.2f" % (len(v), v.min(), v.max(), v.mean(), np.median(v)))
print("pct:", dict(zip([1, 5, 25, 50, 75, 95, 99], [round(float(x), 1) for x in np.percentile(v, [1, 5, 25, 50, 75, 95, 99])])))
print("frac y+<30: %.3f ; 30-300: %.3f ; >300: %.3f ; >1000: %.3f" % (
    (v < 30).mean(), ((v >= 30) & (v <= 300)).mean(), (v > 300).mean(), (v > 1000).mean()))
json.dump(dict(n=int(len(v)), min=float(v.min()), max=float(v.max()), mean=float(v.mean()),
               median=float(np.median(v)),
               pct={str(k): float(x) for k, x in zip([1, 5, 25, 50, 75, 95, 99], np.percentile(v, [1, 5, 25, 50, 75, 95, 99]))},
               frac_below_30=float((v < 30).mean()), frac_30_300=float(((v >= 30) & (v <= 300)).mean()),
               frac_above_300=float((v > 300).mean()), frac_above_1000=float((v > 1000).mean()),
               source="postProcessing/yPlus/0/yPlus.dat at time 800; field 800/yPlus airframe patch"),
          open(os.path.join(OUT, "yplus_stats.json"), "w"), indent=1)
