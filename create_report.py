"""Build the solar backup portfolio report from the simulated outputs."""
import json
from pathlib import Path
import sys

from PIL import Image
from reportlab.lib.colors import HexColor, white
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parent
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "Solar_Backup_Engineering_Study.pdf"
results = json.loads((ROOT / "data" / "results.json").read_text())
summary = {(s["capacity_kWh"], s["policy"]): s for s in results["summaries"]}
worst = results["overall_worst"]
paired = results["crossover"]["10"]
names = {"fixed": "Fixed reserve", "forecast": "Forecast reserve", "self_use": "Self-use"}
INK = HexColor("#192e50")
TEAL = HexColor("#604e90")
MUTE = HexColor("#485973")
LIGHT = HexColor("#dfe5f1")
PALE = HexColor("#eff2fa")
GOLD = HexColor("#F3E5CA")
W, H = 612, 792
L, R = 43, 569
c = canvas.Canvas(str(OUT), pagesize=(W,H), pageCompression=1)
c.setTitle("Before the Grid Goes Dark | Solar Battery Backup Planner")
c.setAuthor("Taiyeba S. Rabab")


def box(x,y,w,h,fill):
    c.setFillColor(fill)
    c.rect(x,y,w,h,fill=1,stroke=0)


def text(x,y,value,size=10,color=INK,weight=False):
    c.setFillColor(color)
    c.setFont("Helvetica-Bold" if weight else "Helvetica",size)
    c.drawString(x,y,str(value))


def paragraph(top,value,width=R-L,x=L,size=10.4,leading=14.9,color=MUTE):
    p = Paragraph(value,ParagraphStyle("main",fontName="Helvetica",textColor=color,
                                       fontSize=size,leading=leading))
    _, height = p.wrap(width,650)
    p.drawOn(c,x,top-height)
    return top-height


def rule(y):
    c.setStrokeColor(LIGHT)
    c.setLineWidth(.8)
    c.line(L,y,R,y)


def footer(num):
    rule(42)
    text(L,25,"SOLAR BACKUP STUDY  /  ALL RESULTS SIMULATED",7.9,MUTE,True)
    text(R-12,25,f"{num:02}",8.0,MUTE,True)


def heading(num,title,desc):
    text(L,750,"TAIYEBA S. RABAB  /  ELECTRICAL ENGINEERING PORTFOLIO",9,TEAL,True)
    text(L,708,title,30,INK,True)
    paragraph(685,desc)
    rule(646)
    footer(num)


def section(y,title):
    text(L,y,title,14,INK,True)


def image(name,top,max_height=None):
    path = ROOT / "figures" / f"{name}.png"
    with Image.open(path) as im:
        ratio = im.width/im.height
    w = min(R-L,max_height*ratio) if max_height else R-L
    height = w/ratio
    c.drawImage(str(path), L+(R-L-w)/2, top-height, w, height)
    return top-height


def table(y,heads,rows,widths,row_h=20):
    box(L,y-23,sum(widths),23,INK)
    x = L
    for head,w in zip(heads,widths):
        text(x+8,y-15,head,8.1,white,True)
        x += w
    y -= 23
    for i,row in enumerate(rows):
        if i%2 == 0:
            box(L,y-row_h,sum(widths),row_h,PALE)
        x = L
        for j,(cell,w) in enumerate(zip(row,widths)):
            text(x+8,y-row_h+7,cell,8.6,INK,j==0)
            x += w
        y -= row_h
    return y


def mini_heading(x,y,title,description):
    text(x,y,title,13,INK,True)
    return paragraph(y-10,description,width=248,x=x)


# 1: make the decision legible before showing model detail.
box(0,467,W,325,PALE)
box(L,693,36,4,TEAL)
text(L,750,"TAIYEBA S. RABAB  /  ELECTRICAL ENGINEERING PORTFOLIO",9,TEAL,True)
text(L,641,"Before the Grid",46,INK,True)
text(L,590,"Goes Dark",46,INK,True)
paragraph(559,"Solar battery backup planner",size=20,leading=25,color=TEAL)
paragraph(517,"A 5 kW photovoltaic system, three battery sizes, and three dispatch policies tested across 135 synthetic outages, each with three forecast assumptions.",width=485,size=11.2)
best = summary[(15,"fixed")]
forecast = summary[(10,"forecast")]
for i,(big,small) in enumerate([
    (f'{best["mean_backup_h"]:.1f} h',"BEST MEAN CONTINUOUS BACKUP"),
    (f'{paired["all"]["win"]} / {results["cases"]}',"10 kWh FORECAST WINS VS 15 kWh SELF-USE"),
    (f'{forecast["mean_unmet_kWh"]:.2f} kWh',"MEAN UNMET WITH 10 kWh FORECAST"),
]):
    x=L+175*i
    box(x,389,168,62,PALE if i!=1 else GOLD)
    text(x+9,420,big,24,INK,True)
    text(x+9,402,small,6.7,TEAL,True)
section(349,"The design choice")
paragraph(335,"The <b>15 kWh fixed-reserve</b> setup delivered the strongest backup in the sweep. It averaged "
              f"<b>{best['mean_backup_h']:.2f} hours</b>, served entire outages in <b>270 of 405</b> runs, "
              f"and left <b>{best['mean_unmet_kWh']:.2f} kWh</b> of essential demand unmet on average.")
section(268,"When dispatch made up for smaller storage")
paragraph(254,"In overcast conditions, the forecast policy protected a usable charge buffer while larger self-use "
              "batteries could spend theirs before grid loss. The <b>10 kWh forecast</b> configuration won all "
              "135 overcast head-to-head tests against 15 kWh self-use. The larger self-use battery won all 135 clear tests.")
section(178,"How much can a better starting charge change?")
paragraph(164,"At the 90% charge ceiling, the 15 kWh battery could cover <b>128 of 135</b> distinct outages. Seven still exceeded its usable capacity. Page 5 separates the effect of starting charge from the limits of battery size.")
paragraph(96,"Synthetic profiles and illustrative costs are used throughout. See the methods and source data for assumptions.",size=9.1)
footer(1)
c.showPage()

# 2: capital cost and operational trade-offs.
heading(2,"What each battery buys","The cost chart uses the same installed 5 kW PV system in every run. "
        "Battery-system cost is an illustrative $1,800 fixed cost plus $500 per kWh of nameplate capacity.")
bottom = image("cost_vs_backup",631)
paragraph(bottom-5,"Backup time counts uninterrupted, fully served hours from grid loss. The 10th percentile represents the lower tail across the simulated events.",size=9.1,leading=12.0)
rows=[]
for capacity in (5,10,15):
    for policy in ("self_use","fixed","forecast"):
        r=summary[(capacity,policy)]
        rows.append((f"{capacity} kWh",names[policy],f'{r["mean_backup_h"]:.2f}',
                     f'{r["p10_backup_h"]:.0f}',f'{r["full_pct"]:.1f}%',
                     f'{r["mean_unmet_kWh"]:.2f}',f'${r["mean_adjusted_cost_USD"]:.2f}'))
low = table(405,["Battery","Dispatch","Mean h","P10 h","Full outage","Unmet kWh","Energy cost"],
          rows,[67,116,57,56,76,76,78],20)
paragraph(low-10,"Unmet essential energy and energy cost are means. Energy cost covers the 96-hour simulation and credits the difference between initial and final battery inventory. Tariff assumptions are $0.18/kWh import and $0.06/kWh export.",size=9.15,leading=12.3)
section(137,"What the reserve costs to hold")
paragraph(124,"At 15 kWh, fixed reserve added <b>1.88 h</b> of mean backup over forecast reserve and reduced unmet essentials by <b>0.58 kWh</b>. Its inventory-adjusted energy cost was <b>$0.83 higher</b> over the modeled four days.",size=9.6,leading=13.4)
c.showPage()

# 3: actual worst event, with matched-policy traces.
heading(3,"Replay the worst outage","Grid loss began at 17:00 on an overcast day and lasted 30 hours. "
        "The most affected self-use run lost 11.86 kWh of the 15.55 kWh essential demand.")
y = image("worst_ensemble_outage",638,max_height=346)
selected = [r for r in results["worst_ensemble_metrics"] if r["capacity_kWh"]==5]
table(y-9,["5 kWh dispatch","Start SOC","End SOC","Backup","Unmet essential"],
      [(names[r["policy"]],f'{r["outage_start_soc_kWh"]:.2f} kWh',f'{r["outage_end_soc_kWh"]:.2f} kWh',
        f'{r["backup_h"]} h',f'{r["unmet_kWh"]:.2f} kWh') for r in selected],
      [143,94,94,76,119])
section(177,"The starting reserve mattered immediately")
paragraph(163,"The 5 kWh self-use battery was already at its 20% floor when the grid dropped. Both reserve policies held <b>2.95 kWh</b> at outage onset and carried essentials for <b>two full hours</b>. Weak daylight later reduced the rate of unmet demand. All three 5 kWh batteries ended the outage at the floor.")
paragraph(101,"The offline replay in the source package also includes the worst specific 10 kWh forecast case, where the forecast was optimistic and unmet essential demand reached 9.73 kWh.",size=9.3,leading=13)
c.showPage()

# 4: paired comparisons, forecast error, reproducibility.
heading(4,"Dispatch or another 5 kWh?","Each head-to-head comparison uses the same weather, forecast bias, "
        "outage start and duration for both configurations.")
y = image("dispatch_or_storage",639,max_height=152)
counts=paired["all"]
paragraph(y-4,f"Against 15 kWh self-use, 10 kWh forecast reserve won <b>{counts['win']}</b>, tied <b>{counts['tie']}</b> "
              f"and lost <b>{counts['loss']}</b> of 405 paired runs. Equal initial usable energy produced the same win/tie/loss counts.")
wins=paired["largest_win"]
loss=paired["largest_loss"]
mini_heading(L,435,"When the smaller battery won",
             f"In the largest win ({wins['outage_duration_h']} h, overcast), the 10 kWh forecast case held "
             f"{wins['forecast_start_deliverable_kWh']:.2f} kWh of deliverable reserve at grid loss and covered "
             f"{wins['forecast_backup_h']} h. The 15 kWh self-use case started at its floor and covered {wins['larger_backup_h']} h.")
mini_heading(312,435,"When the bigger battery won",
             f"Under broken cloud, a 30 h outage gave the 15 kWh self-use battery {loss['larger_backup_h']} h of coverage "
             f"versus {loss['forecast_backup_h']} h for the 10 kWh forecast case. It started with more deliverable energy and served the full event.")
rule(325)
section(309,"Forecast error and model boundaries")
y=paragraph(295,"Overcast 10 kWh forecast cases averaged <b>6.13 h</b> with the neutral forecast and <b>4.07 h</b> "
            "when PV was overpredicted. The reserve updates hourly from the available forecast and completed-hour PV observations. "
            "It can preserve charge already in the battery. Replenishment depends on PV surplus.")
y=paragraph(y-12,"The model assumes a 3 kW battery power limit, 95% one-way efficiency and a 20-90% SOC window. "
            "Main runs begin at 55% SOC except the equal-energy sensitivity. Battery inventory is tracked at the end of the outage "
            "and at the 96-hour horizon. During outages, flexible loads are shed to prioritize essentials.")
y=paragraph(y-12,"The reproducible package contains the NumPy model, Matplotlib plots, hourly energy balances and offline replay. "
            "Hourly simulations do not resolve inverter surge load, transfer time, or battery aging.")
c.showPage()

import csv
with (ROOT/'data/sizing_bounds.csv').open() as source:
    bounds=list(csv.DictReader(source))
assert len(bounds)==135
heading(5,'When is the battery too small?', 'Start each outage at the maximum allowed charge of 90%. This isolates storage limits from the amount of solar energy the controller could save before the grid failed.')
section(616,'Outages fully served at the charge ceiling')
rows=[]
for d in ('18','24','30','All'):
    group=[r for r in bounds if d=='All' or r['duration_h']==d]
    counts=[str(sum(int(r[f'pass_{n}kWh']) for r in group))+' / '+str(len(group)) for n in (5,10,15)]
    rows.append([d+' h' if d!='All' else d,*counts,'%.3f kWh'%max(float(r['min_nameplate_kWh']) for r in group)])
table(597,['Duration','5 kWh','10 kWh','15 kWh','Largest minimum*'],rows,[94,90,90,100,152],26)
paragraph(459,'* Smallest nameplate capacity that covers every event in the row, rounded to 0.001 kWh. Forecast bias does not change realized sunlight, so each physical scenario appears once.',size=9.5)
section(401,'Why the 15 kWh system fell short')
for i,(v,label,desc,col) in enumerate([('90','Fully served','Fixed reserve',INK),('38','Charge limited','Recoverable at 90% SOC',TEAL),('7','Capacity limited','Still short at 90% SOC',INK)]):
    x=L+178*i
    box(x,301,170,81,PALE if i!=2 else GOLD)
    text(x+10,351,v,23,col,True)
    text(x+10,330,label,11,INK,True)
    text(x+10,313,desc,9,MUTE)
paragraph(285,'The fixed reserve covered 90 of 135 distinct events. Starting at 90% could close the gap in 38 more, if enough energy were available beforehand. All seven remaining failures occurred in 30-hour outages.')
section(213,'The hardest case started at 5 p.m.')
paragraph(199,'Overcast sample 4 required <b>17.835 kWh</b> of nameplate storage for 30 hours of essential service. The 15 kWh bank has only 10.5 kWh between its charge limits. At 95% discharge efficiency, it can deliver 9.975 kWh from that initial window before accounting for solar recharge.')
rule(138)
paragraph(126,'<b>Calculation.</b> Track the energy deficit from full charge. Divide each hourly shortfall by 0.95 and credit surplus at 95% efficiency up to the charge limit. The deficit cannot drop below zero. Divide its peak by the usable fraction of 0.70. For all 135 cases, the hourly model passed at the calculated size and failed 1 Wh below it. This bound excludes aging and design margin.',size=9.7,leading=13)
c.showPage()
c.save()
