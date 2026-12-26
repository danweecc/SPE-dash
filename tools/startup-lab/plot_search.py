"""Plot the ordered commands and the firmware reading for each settled C code."""
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

with open("search-14050.csv") as f:
    rows = list(csv.DictReader(f))
moves = [r for r in rows if r["event"]=="move"]
assert len(moves)==625
plt.rcParams.update({"text.color":"#172f49","axes.labelcolor":"#172f49","axes.spines.top":False,
                     "axes.spines.right":False,"axes.edgecolor":"#b4c2cb","font.size":10})
fig,(a,b) = plt.subplots(2,1,figsize=(11,6.4))
fig.subplots_adjust(left=.09,right=.965,top=.82,bottom=.11,hspace=.64)
fig.text(.06,.925,"Why 55 settings took 625 changes",size=19,weight="bold")
fig.text(.06,.877,"14.050 MHz   /   TR0003   /   1.3K-FA June 2026 V3   /   simulated operation",size=11)
for p,col in enumerate(["#0c797d","#af511f"]):
    take=[r for r in rows if int(r["pass_index"])==p]
    a.step([float(r["ms"])/1000 for r in take],[int(r["C"]) for r in take],where="post",c=col,lw=1.6)
    a.text(.6+15.6*p,28,f"Side {1-p}    /    8 rounds",color=col,weight="bold")
a.axvline(15.941,c="#8395aa",lw=1,ls="--")
a.set(xlim=(0,32),ylim=(-1,32),ylabel="C code",xlabel="Seconds from PTT",yticks=[0,8,16,25])
a.grid(axis="y",alpha=.18)
scores={int(r["ram_C"]):int(r["ratio100"])/100 for r in moves if r["state"] in ("5","6") and r["rounds_done"]=="0" and r["pass_index"]=="0"}
assert all(scores[k]==1.84 for k in range(8,25))
b.axvspan(7.5,24.5,color="#d9efed")
b.plot(*zip(*sorted(scores.items())),"o-",color="#174873",ms=4)
b.text(16,1.89,"17 codes read as 1.84",ha="center",weight="bold")
b.text(16,1.868,"The search continues through ties in both directions.",ha="center")
b.set(xlabel="C code measured during the first round with L = 0",ylabel="Firmware SWR",xticks=[0,4,7,8,12,16,20,24,25],yticks=[1.84,1.87,1.90,1.92],ylim=(1.83,1.93))
fig.savefig("search-14050.png",dpi=120)
