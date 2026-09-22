import numpy as np, pandas as pd, json, warnings, sys
import statsmodels.api as sm
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
sys.path.insert(0,"")
from modello import carica, trend, QUANTO, FORMA, GRADO_TREND, BLOCCO_M

SERIE=["#2a78d6","#eb6834"]; INK,INK2="#0b0b0b","#52514e"; SUP="#fcfcfb"; GRIGIO="#8d8b85"
def pulisci(ax):
    ax.set_facecolor(SUP)
    for l in ("top","right"): ax.spines[l].set_visible(False)
    for l in ("left","bottom"): ax.spines[l].set_color("#d8d7d2")
    ax.tick_params(labelsize=8.5,colors=INK2,length=3)
    ax.set_axisbelow(True)

d=carica(); u=d[d.urbano].copy()
for c in ("frac_verde","frac_agricolo","frac_acqua","frac_strada"): u[c]=u[c].fillna(0.)
p=u.dropna(subset=QUANTO+FORMA+["lst"]).copy()
nt=trend(p,GRADO_TREND)
tr=json.load(open("storico/griglia.json"))["transform"]; lato=int(round(BLOCCO_M/tr[0]))
p["blocco"]=(p.riga//lato).astype(str)+"_"+(p.colonna//lato).astype(str)
Z=p[QUANTO+FORMA].apply(lambda s:(s-s.mean())/s.std()); Z[nt]=p[nt]
y=p.lst.values; X=sm.add_constant(Z[nt+QUANTO+FORMA])
m=sm.OLS(y,X); ing=m.fit()
with warnings.catch_warnings():
    warnings.simplefilter("ignore"); rob=m.fit(cov_type="cluster",cov_kwds={"groups":p.blocco.values})
r2=[]
for cols in (nt, nt+QUANTO, nt+QUANTO+FORMA):
    r2.append(sm.OLS(y,sm.add_constant(Z[cols])).fit().rsquared)

ETI={"lambda_p":"suolo edificato  λp","frac_verde":"verde (DBT)","frac_agricolo":"agricolo (DBT)",
 "frac_acqua":"acqua (DBT)","frac_strada":"strade e marciapiedi","ndvi":"vegetazione viva  NDVI",
 "svf":"Sky View Factor","h_media":"altezza media","h_sd":"rugosità delle altezze","elongazione":"elongazione",
 "convessita":"convessità","quota_muri_condivisi":"muri condivisi","rapporto_facciate":"facciate / suolo"}

fig=plt.figure(figsize=(14,7.2),facecolor=SUP)
gs=fig.add_gridspec(1,2,width_ratios=[1.35,1],wspace=.30)
fig.suptitle("A parità di quanto è costruito e quanto è verde, la forma conta ancora",
             fontsize=14,color=INK,y=.97)

a=fig.add_subplot(gs[0,0]); pulisci(a); a.grid(axis="x",color="#eceae5",lw=.8)
ordine=QUANTO+FORMA
yy=np.arange(len(ordine))[::-1]
for k,c in enumerate(ordine):
    col=SERIE[0] if c in QUANTO else SERIE[1]
    b=ing.params[c]
    a.plot([b-1.96*ing.bse[c],b+1.96*ing.bse[c]],[yy[k]]*2,color=col,lw=5,alpha=.22,
           solid_capstyle="butt")
    a.plot([b-1.96*rob.bse[c],b+1.96*rob.bse[c]],[yy[k]]*2,color=col,lw=2,solid_capstyle="round")
    a.plot([b],[yy[k]],"o",color=col,ms=7,markeredgecolor=SUP,markeredgewidth=1.4,zorder=3)
a.axvline(0,color="#c8ccd0",lw=1.2)
a.set_yticks(yy); a.set_yticklabels([ETI[c] for c in ordine],fontsize=9.5,color=INK2)
a.set_xlabel("°C per deviazione standard del predittore",fontsize=9.5,color=INK2)
a.set_title("(a) i coefficienti\nbarra spessa = errore a blocchi da 1,25 km · "
            "ombra = errore ingenuo",fontsize=10.5,color=INK,loc="left",pad=8)
a.plot([],[],"o-",color=SERIE[0],label="QUANTO — copertura e vegetazione")
a.plot([],[],"o-",color=SERIE[1],label="CHE FORMA — geometria del costruito")
a.legend(fontsize=9,frameon=False,loc="lower left",labelcolor=INK2)
a.annotate("il segno previsto da B1,\ndopo aver tolto verde, asfalto,\ncostruito e posizione",
           xy=(ing.params["svf"],yy[ordine.index("svf")]),xytext=(-0.98,3.1),
           fontsize=9,color=SERIE[1],ha="left",
           arrowprops=dict(arrowstyle="->",color=SERIE[1],lw=1.2,
                           connectionstyle="arc3,rad=-0.25"))

e=fig.add_subplot(gs[0,1]); pulisci(e); e.grid(axis="y",color="#eceae5",lw=.8)
nomi=["solo\nposizione","+ QUANTO\ncopertura, verde","+ FORMA\ngeometria"]
col=[GRIGIO,SERIE[0],SERIE[1]]
e.bar(range(3),r2,color=col,width=.62)
for i,v in enumerate(r2):
    e.annotate(f"{v:.3f}",(i,v),xytext=(0,6),textcoords="offset points",
               ha="center",fontsize=10.5,color=INK)
e.annotate("",xy=(2,r2[2]),xytext=(2,r2[1]),
           arrowprops=dict(arrowstyle="<->",color=INK2,lw=1.4))
e.annotate(f"+{r2[2]-r2[1]:.3f}  ·  il {(r2[2]-r2[1])/(1-r2[1]):.0%} di quello che\nal «quanto» restava da spiegare",
           xy=(2,(r2[1]+r2[2])/2),xytext=(-0.42,.605),
           fontsize=9.5,color=INK2,va="center",ha="left",
           arrowprops=dict(arrowstyle="->",color=INK2,lw=1.1,
                           connectionstyle="arc3,rad=0.2"))
e.set_xticks(range(3)); e.set_xticklabels(nomi,fontsize=9,color=INK2)
e.set_ylabel("R² del modello",fontsize=9.5,color=INK2); e.set_ylim(0,.65)
e.set_title(f"(b) i modelli annidati\n{len(p):,} celle urbane · "
            f"{p.blocco.nunique()} blocchi spaziali",
            fontsize=10.5,color=INK,loc="left",pad=8)

fig.text(.5,.015,"errori standard raggruppati su blocchi da 1,25 km — la lunghezza di "
         "correlazione del residuo dopo aver tolto il trend di grande scala",
         ha="center",fontsize=8.5,style="italic",color=INK2)
fig.subplots_adjust(left=.155,right=.975,top=.86,bottom=.13)
fig.savefig("analisi/modello_b1.png",dpi=140,facecolor=SUP)
print("ok · R2:",[round(v,4) for v in r2])
