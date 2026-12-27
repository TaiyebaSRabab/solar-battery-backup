"""Create a self-contained outage replay with no hosted dependencies."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAGE = """<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Solar backup outage replay</title>
<style>
:root{font-family:system-ui,sans-serif;color:#192e50;background:#eff2fb;color-scheme:light}
*{box-sizing:border-box}main{max-width:980px;margin:auto;padding:34px 20px}
h1{font-size:clamp(2rem,6vw,3.4rem);margin:8px 0 10px;line-height:1.05}
p{line-height:1.5;margin:8px 0 18px}.tag{font-size:.8rem;letter-spacing:.09em;color:#675490;font-weight:700}
.panel{background:white;border:1px solid #dee3f1;border-radius:15px;padding:20px;margin:18px 0}
.controls,.values{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(145px,1fr))}
label,small{display:block;font-size:.83rem;color:#49616a;font-weight:650}
select,button{width:100%;border:1px solid #a8b4cb;border-radius:7px;background:#fafaff;padding:9px;font:inherit;color:#192e50;margin-top:5px}
button{background:#675490;color:white;cursor:pointer;max-width:104px;margin:0}
strong{display:block;font-size:1.22rem;margin-bottom:5px}
.timeline{display:flex;gap:12px;align-items:center;margin:18px 0}
input[type=range]{width:100%;accent-color:#675490}
svg{width:100%;height:auto;font:13px system-ui,sans-serif;display:block}
@media(max-width:590px){.panel{padding:14px}.controls,.values{grid-template-columns:1fr 1fr}}
</style>
<main>
<div class="tag">BEFORE THE GRID GOES DARK / SIMULATED DATA</div>
<h1>Solar backup outage replay</h1>
<p>Choose an event and dispatch policy. Drag the hour slider or play the outage from the selected hour. The shaded region marks lost grid service.</p>
<section class="panel">
<div class="controls">
<label>Outage event<select id="event">
<option value="ensemble">Worst across all runs</option>
<option value="reference">Worst 10 kWh forecast run</option>
</select></label>
<label>Battery (kWh)<select id="cap"><option>5</option><option>10</option><option>15</option></select></label>
<label>Dispatch policy<select id="policy"><option value="self_use">Solar self-use</option><option value="fixed">Fixed 65% reserve</option><option value="forecast">Forecast reserve</option></select></label>
</div>
<div class="timeline"><button type="button" id="play">Play</button>
<input aria-label="Hour relative to grid failure" type="range" id="hour"></div>
<div class="values">
<div><strong id="time"></strong><small>From grid loss</small></div>
<div><strong id="grid"></strong><small>Grid at the start of hour</small></div>
<div><strong id="soc"></strong><small>Stored energy at hour start</small></div>
<div><strong id="pv"></strong><small>Solar that hour</small></div>
<div><strong id="unmet"></strong><small>Unmet essential that hour</small></div>
</div>
</section>
<section class="panel" aria-label="Outage traces">
<svg id="trace" viewBox="0 0 900 360" role="img" aria-label="Battery state of charge and cumulative unmet essential demand"></svg>
<p>Unmet energy can stop accumulating when daytime solar restores service. Continuous backup ends at the first hour with a shortfall.</p>
</section>
</main>
<script id="simulation" type="application/json">__DATA__</script>
<script>
const byId = key => document.getElementById(key);
const inputs = Object.fromEntries(["event","cap","policy","hour","play"].map(key => [key,byId(key)]));
const data = JSON.parse(byId("simulation").textContent);
let timer = null;
let points = [];
let finish = 0;
let start = 0;
const left = 62, right = 865;
const color = {soc:"#7460a3", unmet:"#995f38", ink:"#263b45"};
function stop() {
  clearInterval(timer);
  timer = null;
  inputs.play.textContent = "Play";
}
function select(resetHour = false) {
  stop();
  const series = data[inputs.event.value][inputs.cap.value + "-" + inputs.policy.value];
  start = series.start;
  finish = series.duration;
  let cumulative = 0;
  points = series.points.map((row,i) => {
    const prior = cumulative;
    cumulative += row[3];
    return {hour:i-start, grid:row[0], stored:row[1], solar:row[2], unmet:row[3], cumulative:prior};
  }).filter(p => p.hour >= -12 && p.hour <= finish + 3);
  inputs.hour.min = -12;
  inputs.hour.max = finish + 2;
  if (resetHour) inputs.hour.value = 0;
  render();
}
function drawTrace(selected) {
  const X = hour => left + (hour+12)*(right-left)/(finish+15);
  const cap = Number(inputs.cap.value), maxMissed = Math.max(1,...points.map(p => p.cumulative));
  const svg = [
    '<rect x="' + X(0) + '" y="28" width="' + (X(finish)-X(0)) + '" height="273" fill="#f3ead9"/>',
    '<text x="62" y="20" fill="#192e50">Battery state of charge (%)</text>',
    '<text x="62" y="184" fill="#192e50">Cumulative unmet essentials (kWh)</text>'
  ];
  const panels = [
    {top:37,bottom:144,max:100,color:color.soc,read:p => 100*p.stored/cap},
    {top:202,bottom:301,max:maxMissed,color:color.unmet,read:p => p.cumulative}
  ];
  for (const panel of panels) {
    const Y = value => panel.bottom - (panel.bottom-panel.top)*value/panel.max;
    for (const tick of [0,panel.max/2,panel.max]) {
      svg.push('<path d="M'+left+','+Y(tick)+' H'+right+'" stroke="#dce4f1"/>');
      svg.push('<text x="53" y="'+(Y(tick)+4)+'" text-anchor="end" fill="#49616a">'+Number(tick.toFixed(1))+'</text>');
    }
    const coords = points.map(p => X(p.hour) + "," + Y(panel.read(p))).join(" ");
    svg.push('<polyline points="'+coords+'" fill="none" stroke="'+panel.color+'" stroke-width="3"/>');
    svg.push('<circle cx="'+X(selected.hour)+'" cy="'+Y(panel.read(selected))+'" r="5" fill="'+panel.color+'"/>');
  }
  for (let hour = -12; hour <= finish + 3; hour += 6) {
    svg.push('<text x="'+X(hour)+'" y="325" text-anchor="middle" fill="#49616a">'+hour+'</text>');
  }
  svg.push('<path d="M'+X(selected.hour)+',28 V301" stroke="#344648" stroke-dasharray="4 4"/>');
  svg.push('<text x="465" y="349" text-anchor="middle" fill="#49616a">Hours from grid loss</text>');
  byId("trace").innerHTML = svg.join("");
}
function render() {
  const hour = Number(inputs.hour.value);
  const selected = points.find(p => p.hour === hour);
  byId("time").textContent = (hour > 0 ? "+" : "") + hour + " h";
  byId("grid").textContent = selected.grid ? "Available" : "Outage";
  byId("soc").textContent = selected.stored.toFixed(2) + " kWh";
  byId("pv").textContent = selected.solar.toFixed(2) + " kWh";
  byId("unmet").textContent = selected.unmet.toFixed(2) + " kWh";
  drawTrace(selected);
}
inputs.event.addEventListener("change", () => {
  inputs.cap.value = inputs.event.value === "reference" ? "10" : "5";
  inputs.policy.value = inputs.event.value === "reference" ? "forecast" : "self_use";
  select(true);
});
inputs.cap.addEventListener("change", () => select());
inputs.policy.addEventListener("change", () => select());
inputs.hour.addEventListener("input", () => {stop(); render();});
inputs.play.addEventListener("click", () => {
  if (timer !== null) {stop(); return;}
  if (Number(inputs.hour.value) >= Number(inputs.hour.max)) inputs.hour.value = 0;
  inputs.play.textContent = "Pause";
  timer = setInterval(() => {
    inputs.hour.stepUp();
    render();
    if (Number(inputs.hour.value) >= Number(inputs.hour.max)) stop();
  },340);
});
select(true);
</script>
</html>
"""


def build_event(filename):
    result = {}
    with (ROOT/"data"/filename).open(newline="") as file:
        for row in csv.DictReader(file):
            key = f'{row["capacity_kWh"]}-{row["policy"]}'
            series = result.setdefault(key, {
                "start": int(row["outage_hour"]),
                "duration": int(row["outage_duration_h"]),
                "points": [],
            })
            series["points"].append([
                int(float(row["grid_available"])),
                round(float(row["soc_start_kWh"]),6),
                round(float(row["pv_kWh"]),6),
                round(float(row["unmet_essential_kWh"]),6),
            ])
    assert len(result) == 9 and all(len(s["points"]) == 96 for s in result.values())
    return result


if __name__ == "__main__":
    events = {
        "ensemble": build_event("worst_ensemble_replay.csv"),
        "reference": build_event("worst_reference_replay.csv"),
    }
    (ROOT/"Outage_Replay.html").write_text(PAGE.replace("__DATA__",json.dumps(events,separators=(",",":"))))
