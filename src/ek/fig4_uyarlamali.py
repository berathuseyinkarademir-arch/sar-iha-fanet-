import os
import pandas as pd, numpy as np, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
for f in ["regular","bold","italic"]:
    fm.fontManager.addfont(f"/usr/share/texmf/fonts/opentype/public/tex-gyre/texgyrepagella-{f}.otf")
plt.rcParams.update({"font.family":"TeX Gyre Pagella","font.size":9,"axes.spines.top":False,"axes.spines.right":False,
                     "axes.formatter.use_locale":False})
e=pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","results","experiments.csv")); e=e[e.exp=="filtre"]
m2=pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","results","ek","hoca_m2.csv"))
S=[("mesh_hetero","Örgü"),("chain_hetero","Zincir"),("mesh_40","Örgü, 40 afetzede")]
N=[1,2,5,10]; X=np.arange(4)
fig,ax=plt.subplots(2,3,figsize=(6.7,3.7),sharey=True,sharex=True)
fmt=lambda v,_: ("%g"%v).replace(".",",")
for j,(s,t) in enumerate(S):
    g=e[e.scenario==s].groupby("variant")[["found_victims","delivery_ratio"]].mean()
    ad=m2[(m2.scenario==s)&(m2.n==10)&(m2.variant=="uyarlanir")][["UAO","TO"]].mean()
    for i,(col,c2) in enumerate([("found_victims","UAO"),("delivery_ratio","TO")]):
        a=ax[i,j]
        var=[g.loc[f"var_{n}",col] for n in N]; yok=[g.loc[f"yok_{n}",col] for n in N]
        uy=var[:3]+[ad[c2]]   # k>=3 iken uyarlamalı kural sabit 2/3 ile aynıdır
        a.plot(X,var,"-o",color="#0072B2",ms=4,lw=1.3,label="Sabit 2/3 teyit")
        a.plot(X,yok,"--^",color="#D55E00",ms=4,lw=1.3,label="Filtre yok")
        a.plot(X,uy,":s",color="#009E73",ms=3.5,lw=1.5,label="Uyarlamalı teyit")
        a.set_ylim(0,1.05); a.set_yticks([0,0.5,1]); a.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(fmt))
        a.grid(color="#e5e5e5",lw=0.6); a.set_xticks(X,[str(n) for n in N])
        if i==0: a.set_title(t,fontsize=10)
        else: a.set_xlabel("İşleme aralığı (s)")
ax[0,0].set_ylabel("Ulaşan afetzede oranı"); ax[1,0].set_ylabel("Teslim oranı")
h,l=ax[0,0].get_legend_handles_labels()
fig.legend(h,l,loc="lower center",ncol=3,frameon=False,bbox_to_anchor=(0.5,-0.01))
fig.tight_layout(rect=(0,0.06,1,1))
fig.savefig(os.path.join(os.path.dirname(os.path.abspath(__file__)),"..","..","results","figures","fig4_uyarlamali.png"),dpi=300)
