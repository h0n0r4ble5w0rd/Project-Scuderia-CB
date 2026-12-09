"""Charts for the app: line charts (with a shaded band, a reference line, hollow markers and a shared hover tooltip) and horizontal bar charts.

Each function returns (html, height) for `st.components.v1.html(html, height=height)`. The page draws itself in the browser at its real width, so text keeps
its size on a phone and the charts scroll nothing. There are no extra libraries and no Streamlit imports here, so everything is testable.

Look: one dark card whatever the team theme is (a red or blue page would clash with the series colours), a validated eight-colour categorical order assigned
per entity and never cycled, thin marks, recessive hairline grid, a legend for two or more series, direct end labels when the lines stay apart, and a hover
tooltip that lists every series at that point."""
from __future__ import annotations

import html as _html
import json
import math

SURFACE, INK, INK2, GRID, AXIS = "#191919", "#EFEFEF", "#9C9C9C", "#303030", "#474747"
# dark-surface steps of the reference categorical palette, in their fixed order (blue, orange, aqua, yellow, magenta, green, violet, red)
SERIES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#0aac23", "#9887ef", "#eb6263"]
# A team keeps one colour everywhere; its name is always printed next to the mark too, so colour is never the only cue.
TEAM_COLORS = {"Edge": "#0aac23", "BMW": "#338ced", "Ferrari": "#eb6263", "Snow": "#00a888", "Carbon": "#9887ef", "Independent": "#9C9C9C"}
MAX_SERIES = 8


def series_color(slot):
    return SERIES[int(slot) % len(SERIES)]


def team_color(team):
    return TEAM_COLORS.get(str(team or "").strip(), "#9C9C9C")


def assign_slots(current, picks, size=MAX_SERIES):
    """Keep each picked entity on the same colour slot while the selection changes. `current` is the saved {name: slot}; returns the new one.
    A name that is still picked keeps its slot; a new name takes the lowest free slot."""
    keep = {n: s for n, s in (current or {}).items() if n in picks}
    used = set(keep.values())
    for n in picks:
        if n in keep:
            continue
        free = next((i for i in range(size) if i not in used), len(used) % size)
        keep[n] = free
        used.add(free)
    return keep


def _num(v):
    """A JSON-safe number or None (NaN, inf, blanks and non-numbers all become None)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if (math.isnan(f) or math.isinf(f)) else round(f, 4)


def _clean(vals):
    return [_num(v) for v in vals]


def _legend_rows(names, width=560):
    used = sum(len(str(n)) * 7 + 38 for n in names)
    return max(1, math.ceil(used / width))


def line_spec(series, x_labels, *, title="", subtitle="", note="", x_title="", y_title="", y_fmt=None, invert_y=False, y_min=None, y_max=None,
              band=None, ref=None, zero_line=False, area=False, markers=True, height=300, hollow=None, extra=None, ann_top="", ann_bottom="",
              x_values=None, end_labels=True, y_int=False, x_suffix=""):
    """Build the spec dict for a line chart.
    series: [{name, values [...None for a gap], color (hex, optional), width, dash, markers (bool), tips (per-point extra text, optional)}]
    x_labels: one label per point (days, laps, seconds). x_values: optional numbers for a true numeric axis (otherwise points are evenly spaced).
    band: {name, lo [...], hi [...]} shaded between two lines. ref: {name, values, color} a dashed reference line.
    hollow: indexes drawn as hollow markers (for example days with few entries). extra: per-point lines added to the tooltip.
    y_fmt: {dec, suffix, prefix}. invert_y puts the lowest value at the top (for placements, where 1 is best)."""
    out_series = []
    for i, s in enumerate(series[:MAX_SERIES]):
        out_series.append(dict(name=str(s["name"]), color=s.get("color") or series_color(s.get("slot", i)), values=_clean(s["values"]), width=s.get("width", 2),
                               dash=bool(s.get("dash")), markers=s.get("markers", markers), area=bool(s.get("area", area))))
    spec = dict(kind="line", title=title, subtitle=subtitle, note=note, height=height, series=out_series, xLabels=[str(x) for x in x_labels],
                xValues=_clean(x_values) if x_values is not None else None, xTitle=x_title, yTitle=y_title, yFmt=y_fmt or {}, invert=bool(invert_y),
                yMin=_num(y_min), yMax=_num(y_max), zero=bool(zero_line), hollow=sorted(set(int(i) for i in (hollow or []))),
                extra=[str(e) for e in extra] if extra else None, annTop=ann_top, annBottom=ann_bottom, endLabels=bool(end_labels), yInt=bool(y_int), xSuffix=x_suffix)
    if band:
        spec["band"] = dict(name=str(band.get("name", "Range")), lo=_clean(band["lo"]), hi=_clean(band["hi"]), color=band.get("color") or SERIES[0])
    if ref:
        spec["ref"] = dict(name=str(ref.get("name", "Reference")), values=_clean(ref["values"]), color=ref.get("color") or INK2)
    return spec


def bar_spec(rows, *, title="", subtitle="", note="", x_title="", value_fmt=None, legend=None, bar_h=16, row_h=28):
    """Build the spec dict for a horizontal bar chart.
    rows: [{label, sub (small grey text after the label, for example the team), value, color, tip [[name, value], ...], mark (for example a star)}]
    legend: [(name, color)] swatches above the chart (for example the teams that appear)."""
    rs = [dict(label=str(r["label"]), sub=str(r.get("sub", "")), value=_num(r["value"]), color=r.get("color") or SERIES[0],
               tip=[[str(a), str(b)] for a, b in (r.get("tip") or [])], mark=str(r.get("mark", ""))) for r in rows]
    return dict(kind="bars", title=title, subtitle=subtitle, note=note, rows=rs, xTitle=x_title, valueFmt=value_fmt or {}, barH=int(bar_h), rowH=int(row_h),
                legend=[[str(n), c] for n, c in (legend or [])])


def spec_height(spec):
    """Pixel height to give the iframe: header, legend, plot, note and a little air."""
    # text can wrap on a narrow phone, so allow for lines at about 58 characters
    head = 6 + (24 if spec.get("title") else 0) + 18 * min(3, math.ceil(len(spec.get("subtitle") or "") / 58)) + (2 if spec.get("subtitle") else 0)
    note = 8 + 16 * min(3, math.ceil(len(spec.get("note") or "") / 62)) if spec.get("note") else 6
    if spec["kind"] == "bars":
        leg = 30 if spec.get("legend") else 0
        return head + leg + len(spec["rows"]) * spec["rowH"] + 58 + note + 14
    names = [s["name"] for s in spec["series"]]
    if spec.get("band"):
        names.append(spec["band"]["name"])
    if spec.get("ref"):
        names.append(spec["ref"]["name"])
    leg = (14 + 24 * _legend_rows(names)) if len(names) >= 2 else 0
    return head + leg + spec["height"] + note + 14


def to_html(spec):
    """The whole document for components.html. The spec goes in as JSON; nothing in it is ever treated as markup."""
    data = json.dumps(spec, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")  # valid JSON and JS; no "<" can start a tag or close the script
    return TEMPLATE.replace("__SPEC__", data)


def chart(spec):
    return to_html(spec), spec_height(spec)


def line_chart(series, x_labels, **kw):
    return chart(line_spec(series, x_labels, **kw))


def bar_chart(rows, **kw):
    return chart(bar_spec(rows, **kw))


def table_text(spec):
    """The same numbers as plain text rows (for the table view and for tests)."""
    if spec["kind"] == "bars":
        return [[r["label"], r["value"]] for r in spec["rows"]]
    rows = []
    for i, lab in enumerate(spec["xLabels"]):
        rows.append([lab] + [s["values"][i] if i < len(s["values"]) else None for s in spec["series"]])
    return rows


TEMPLATE = r"""<!doctype html><meta charset="utf-8">
<style>
*{box-sizing:border-box}
html,body{margin:0;background:transparent;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;color:#EFEFEF}
#card{background:#191919;border:1px solid rgba(255,255,255,.10);border-radius:12px;padding:12px 14px 10px;position:relative;overflow:hidden}
#t{font-size:15px;font-weight:650;line-height:20px;margin:0}
#s{font-size:12px;color:#9C9C9C;line-height:18px;margin:1px 0 0}
#lg{display:flex;flex-wrap:wrap;gap:4px 16px;margin:9px 0 0;font-size:12px;color:#9C9C9C}
#lg span{display:inline-flex;align-items:center;gap:6px;white-space:nowrap}
#lg i{display:inline-block;width:14px;height:0;border-top:2px solid;border-radius:2px}
#lg i.sw{width:10px;height:10px;border:0;border-radius:3px}
#lg i.bd{width:14px;height:10px;border:0;border-radius:2px;opacity:.35}
#lg i.ds{border-top-style:dashed}
svg{display:block;width:100%;overflow:visible}
svg text{font-family:inherit}
#n{font-size:11.5px;color:#9C9C9C;line-height:16px;margin:4px 0 0}
#tip{position:absolute;pointer-events:none;background:#232323;border:1px solid rgba(255,255,255,.16);border-radius:8px;padding:7px 10px;font-size:12px;line-height:17px;
 box-shadow:0 6px 18px rgba(0,0,0,.45);opacity:0;transition:opacity .08s;max-width:240px;z-index:5;white-space:nowrap}
#tip b{display:block;font-weight:650;margin-bottom:3px;color:#EFEFEF}
#tip .r{display:flex;align-items:center;gap:7px;color:#EFEFEF}
#tip .r i{display:inline-block;width:9px;height:9px;border-radius:50%;flex:none}
#tip .r em{font-style:normal;color:#9C9C9C;margin-left:auto;padding-left:14px}
#tip .r .v{font-variant-numeric:tabular-nums;font-weight:600}
#tip .x{color:#9C9C9C;margin-top:3px;font-size:11.5px}
</style>
<div id="card"><div id="t"></div><div id="s"></div><div id="lg"></div><div id="p"></div><div id="n"></div><div id="tip"></div></div>
<script>
(function(){
var S=__SPEC__, INK="#EFEFEF", INK2="#9C9C9C", GRID="#303030", AXIS="#474747", SURF="#191919", NS="http://www.w3.org/2000/svg";
var card=document.getElementById("card"), plot=document.getElementById("p"), tip=document.getElementById("tip");
function el(tag,attrs,parent,text){var e=document.createElementNS(NS,tag);for(var k in attrs){e.setAttribute(k,attrs[k]);}if(text!=null){e.textContent=text;}if(parent){parent.appendChild(e);}return e;}
function h(tag,cls,parent,text){var e=document.createElement(tag);if(cls){e.className=cls;}if(text!=null){e.textContent=text;}if(parent){parent.appendChild(e);}return e;}
function fmt(v,f){if(v==null){return "-";}f=f||{};var d=f.dec==null?(Math.abs(v)>=100?0:Math.abs(v)>=10?1:2):f.dec;var s=Number(v).toFixed(d);if(f.dec==null&&s.indexOf(".")>=0){s=s.replace(/\.?0+$/,"");}return (f.prefix||"")+s+(f.suffix||"");}
function nice(lo,hi,n,int){if(!(hi>lo)){hi=lo+1;}var span=hi-lo,raw=span/Math.max(1,n),mag=Math.pow(10,Math.floor(Math.log10(raw))),r=raw/mag,st=(r<1.5?1:r<3?2:r<7?5:10)*mag;if(int){st=Math.max(1,Math.ceil(st));}var a=Math.floor(lo/st)*st,b=Math.ceil(hi/st)*st,t=[];for(var v=a;v<=b+st*0.001;v+=st){t.push(Math.round(v/st)*st);}return {lo:a,hi:b,ticks:t,step:st};}
var cx=document.createElement("canvas").getContext("2d");
function tw(s,font){cx.font=font||"12px system-ui,sans-serif";return cx.measureText(s).width;}
function header(){document.getElementById("t").textContent=S.title||"";document.getElementById("t").style.display=S.title?"block":"none";
 var s=document.getElementById("s");s.textContent=S.subtitle||"";s.style.display=S.subtitle?"block":"none";
 var n=document.getElementById("n");n.textContent=S.note||"";n.style.display=S.note?"block":"none";}
function legend(){var lg=document.getElementById("lg");lg.innerHTML="";var any=false;
 if(S.kind==="bars"){(S.legend||[]).forEach(function(l){var sp=h("span","",lg);h("i","sw",sp).style.background=l[1];sp.appendChild(document.createTextNode(l[0]));any=true;});}
 else{var items=S.series.map(function(s){return {n:s.name,c:s.color,k:s.dash?"ds":""};});
  if(S.band){items.push({n:S.band.name,c:S.band.color,k:"bd"});}
  if(S.ref){items.push({n:S.ref.name,c:S.ref.color,k:"ds"});}
  if(items.length>=2){items.forEach(function(it){var sp=h("span","",lg),i=h("i",it.k,sp);if(it.k==="bd"){i.style.background=it.c;}else{i.style.borderTopColor=it.c;}sp.appendChild(document.createTextNode(it.n));});any=true;}}
 lg.style.display=any?"flex":"none";}
function showTip(x,y,build){tip.innerHTML="";build(tip);tip.style.opacity=1;var W=card.clientWidth,tw_=tip.offsetWidth,th=tip.offsetHeight,left=x+14;if(left+tw_>W-6){left=x-tw_-14;}if(left<4){left=4;}var top=Math.max(4,Math.min(y-th/2,card.clientHeight-th-4));tip.style.left=left+"px";tip.style.top=top+"px";}
function hideTip(){tip.style.opacity=0;}
function rect(g,x,y,w,hh,r,fill){/* right-rounded bar: square at the baseline, 4px at the data end */var p;if(w>=0){var rr=Math.min(r,w,hh/2);p="M"+x+" "+y+"H"+(x+w-rr)+"Q"+(x+w)+" "+y+" "+(x+w)+" "+(y+rr)+"V"+(y+hh-rr)+"Q"+(x+w)+" "+(y+hh)+" "+(x+w-rr)+" "+(y+hh)+"H"+x+"Z";}
 else{var a=-w,rr2=Math.min(r,a,hh/2),xe=x+w;p="M"+x+" "+y+"H"+(xe+rr2)+"Q"+xe+" "+y+" "+xe+" "+(y+rr2)+"V"+(y+hh-rr2)+"Q"+xe+" "+(y+hh)+" "+(xe+rr2)+" "+(y+hh)+"H"+x+"Z";}
 return el("path",{d:p,fill:fill},g);}

function drawLine(){
 var W=Math.max(300,plot.clientWidth||card.clientWidth-28),H=S.height,narrow=W<520;
 var n=S.xLabels.length,ser=S.series,mlab=0;
 var vals=[];ser.forEach(function(s){s.values.forEach(function(v){if(v!=null){vals.push(v);}});});
 if(S.band){S.band.lo.concat(S.band.hi).forEach(function(v){if(v!=null){vals.push(v);}});}
 if(S.ref){S.ref.values.forEach(function(v){if(v!=null){vals.push(v);}});}
 if(S.zero){vals.push(0);}
 var lo=vals.length?Math.min.apply(null,vals):0,hi=vals.length?Math.max.apply(null,vals):1;
 if(S.yMin!=null){lo=S.yMin;}else{lo-=(hi-lo||1)*0.06;}
 if(S.yMax!=null){hi=S.yMax;}else{hi+=(hi-lo||1)*0.06;}
 var ny=nice(lo,hi,Math.max(3,Math.floor(H/62)),S.yInt);
 if(S.yMin!=null){ny.lo=S.yMin;ny.ticks=ny.ticks.filter(function(t){return t>ny.lo+ny.step*0.4;});ny.ticks.unshift(ny.lo);}
 if(S.yMax!=null){ny.hi=Math.max(S.yMax,ny.hi);}
 var ylabs=ny.ticks.map(function(t){return fmt(t,S.yFmt);}),yw=Math.max.apply(null,ylabs.map(function(s){return tw(s,"11.5px system-ui");}));
 var ml=Math.ceil(yw)+(S.yTitle?34:14),mr=12,mt=10,mb=(S.xTitle?50:34);
 var labelEnds=S.endLabels&&ser.length>=2&&ser.length<=4&&!narrow;
 if(labelEnds){var lw=Math.max.apply(null,ser.map(function(s){return tw(s.name,"600 12px system-ui");}));mr=Math.min(150,Math.ceil(lw)+18);}
 var pw=W-ml-mr,ph=H-mt-mb;
 var svg=el("svg",{width:W,height:H,viewBox:"0 0 "+W+" "+H,role:"img","aria-label":(S.title||"Line chart")});
 plot.innerHTML="";plot.appendChild(svg);
 var xs=S.xValues,xmin=0,xmax=Math.max(1,n-1),pad=n<=2?pw/4:8;
 if(xs){var xv=xs.filter(function(v){return v!=null;});xmin=Math.min.apply(null,xv);xmax=Math.max.apply(null,xv);if(xmax===xmin){xmax=xmin+1;}}
 function X(i){var v=xs?xs[i]:i;if(v==null){return null;}return ml+pad+(v-xmin)/(xmax-xmin)*(pw-2*pad);}
 function Y(v){var f=(v-ny.lo)/(ny.hi-ny.lo);if(S.invert){f=1-f;}return mt+ph-f*ph;}
 // grid + y ticks
 ny.ticks.forEach(function(t,i){var y=Y(t);el("line",{x1:ml,x2:ml+pw,y1:y,y2:y,stroke:GRID,"stroke-width":1},svg);el("text",{x:ml-8,y:y+4,"text-anchor":"end","font-size":11.5,fill:INK2},svg,ylabs[i]);});
 el("line",{x1:ml,x2:ml+pw,y1:mt+ph,y2:mt+ph,stroke:AXIS,"stroke-width":1},svg);
 if(S.zero&&0>=ny.lo&&0<=ny.hi){el("line",{x1:ml,x2:ml+pw,y1:Y(0),y2:Y(0),stroke:"#7a7a7a","stroke-width":1.2},svg);}
 if(S.yTitle){var yt=el("text",{transform:"translate(13 "+(mt+ph/2)+") rotate(-90)","text-anchor":"middle","font-size":11.5,fill:INK2},svg,S.yTitle);}
 if(S.annTop){el("text",{x:ml+6,y:mt+13,"font-size":11,fill:INK2},svg,S.annTop);}
 if(S.annBottom){el("text",{x:ml+6,y:mt+ph-6,"font-size":11,fill:INK2},svg,S.annBottom);}
 // x ticks, thinned so labels never touch, always ending on the last point
 if(xs){var nx=nice(xmin,xmax,Math.max(2,Math.floor(pw/90)));nx.ticks.forEach(function(t){if(t<xmin-1e-9||t>xmax+1e-9){return;}var xx=ml+pad+(t-xmin)/(xmax-xmin)*(pw-2*pad);el("line",{x1:xx,x2:xx,y1:mt+ph,y2:mt+ph+4,stroke:AXIS},svg);el("text",{x:xx,y:mt+ph+17,"text-anchor":"middle","font-size":11.5,fill:INK2},svg,fmt(t,{})+(S.xSuffix||""));});}
 else{var maxl=Math.max(2,Math.floor(pw/(Math.max.apply(null,S.xLabels.map(function(s){return tw(s,"11.5px system-ui");}))+14))),step=Math.max(1,Math.ceil(n/maxl));
 for(var i=n-1;i>=0;i-=step){var xx=X(i);if(xx==null){continue;}el("line",{x1:xx,x2:xx,y1:mt+ph,y2:mt+ph+4,stroke:AXIS},svg);el("text",{x:xx,y:mt+ph+17,"text-anchor":"middle","font-size":11.5,fill:INK2},svg,S.xLabels[i]);}}
 if(S.xTitle){el("text",{x:ml+pw/2,y:H-6,"text-anchor":"middle","font-size":11.5,fill:INK2},svg,S.xTitle);}
 // path helper that breaks at gaps
 function pathOf(vs){var d="",pen=false;vs.forEach(function(v,i){if(v==null||X(i)==null){pen=false;return;}d+=(pen?"L":"M")+X(i).toFixed(1)+" "+Y(v).toFixed(1);pen=true;});return d;}
 if(S.band){var segs=[],cur=[];S.band.lo.forEach(function(l,i){var u=S.band.hi[i];if(l==null||u==null){if(cur.length){segs.push(cur);cur=[];}}else{cur.push(i);}});if(cur.length){segs.push(cur);}
  segs.forEach(function(sg){if(sg.length<2){return;}var d="M"+sg.map(function(i){return X(i).toFixed(1)+" "+Y(S.band.hi[i]).toFixed(1);}).join("L")+"L"+sg.slice().reverse().map(function(i){return X(i).toFixed(1)+" "+Y(S.band.lo[i]).toFixed(1);}).join("L")+"Z";el("path",{d:d,fill:S.band.color,"fill-opacity":0.14},svg);});}
 if(S.ref){el("path",{d:pathOf(S.ref.values),fill:"none",stroke:S.ref.color,"stroke-width":1.6,"stroke-dasharray":"5 4","stroke-linecap":"round"},svg);}
 ser.forEach(function(s){
  if(s.area){var base=S.zero?Y(0):mt+ph,runs=[],c2=[];s.values.forEach(function(v,i){if(v==null){if(c2.length){runs.push(c2);c2=[];}}else{c2.push(i);}});if(c2.length){runs.push(c2);}
   runs.forEach(function(rn){if(rn.length<2){return;}el("path",{d:"M"+X(rn[0]).toFixed(1)+" "+base+"L"+rn.map(function(i){return X(i).toFixed(1)+" "+Y(s.values[i]).toFixed(1);}).join("L")+"L"+X(rn[rn.length-1]).toFixed(1)+" "+base+"Z",fill:s.color,"fill-opacity":0.12},svg);});}
  var ln=el("path",{d:pathOf(s.values),fill:"none",stroke:s.color,"stroke-width":s.width||2,"stroke-linejoin":"round","stroke-linecap":"round"},svg);if(s.dash){ln.setAttribute("stroke-dasharray","5 4");}
 });
 // markers: only when the points are few enough to tell apart; a lone point between gaps always gets one
 ser.forEach(function(s){s.values.forEach(function(v,i){if(v==null){return;}var alone=(i===0||s.values[i-1]==null)&&(i===n-1||s.values[i+1]==null),show=s.markers&&n<=45||alone;if(!show){return;}
  var hol=S.hollow.indexOf(i)>=0;el("circle",{cx:X(i),cy:Y(v),r:4,fill:hol?SURF:s.color,stroke:hol?s.color:SURF,"stroke-width":hol?2:2},svg);});});
 // direct end labels, only where they stay apart
 if(labelEnds){var ends=[];ser.forEach(function(s){for(var i=n-1;i>=0;i--){if(s.values[i]!=null){ends.push({y:Y(s.values[i]),x:X(i),s:s});break;}}});
  ends.sort(function(a,b){return a.y-b.y;});var lastY=-99;ends.forEach(function(e){if(e.y-lastY<14){return;}lastY=e.y;el("text",{x:e.x+9,y:e.y+4,"font-size":12,"font-weight":600,fill:INK},svg,e.s.name);});}
 // hover: crosshair + highlighted points + one tooltip listing every series
 var cross=el("line",{y1:mt,y2:mt+ph,stroke:"#7a7a7a","stroke-width":1,opacity:0},svg),dots=ser.map(function(s){return el("circle",{r:5.5,fill:s.color,stroke:SURF,"stroke-width":2,opacity:0},svg);});
 var hit=el("rect",{x:ml,y:mt,width:pw,height:ph,fill:"transparent",style:"cursor:crosshair;touch-action:pan-y"},svg);
 function at(ev){var r=svg.getBoundingClientRect(),px=ev.clientX-r.left,best=-1,bd=1e9;for(var i=0;i<n;i++){var xx=X(i);if(xx==null){continue;}var d=Math.abs(xx-px);if(d<bd){bd=d;best=i;}}return best;}
 function move(ev){var i=at(ev);if(i<0){return;}var xx=X(i);cross.setAttribute("x1",xx);cross.setAttribute("x2",xx);cross.setAttribute("opacity",1);
  ser.forEach(function(s,k){var v=s.values[i];if(v==null){dots[k].setAttribute("opacity",0);}else{dots[k].setAttribute("cx",xx);dots[k].setAttribute("cy",Y(v));dots[k].setAttribute("opacity",1);}});
  var r=svg.getBoundingClientRect(),cr=card.getBoundingClientRect();
  showTip(r.left-cr.left+xx,r.top-cr.top+mt+ph/2,function(t){h("b","",t,S.xLabels[i]);
   ser.forEach(function(s){var v=s.values[i];if(v==null){return;}var row=h("div","r",t),sw=h("i","",row);sw.style.background=s.color;h("span","",row,s.name);h("em","v",row,fmt(v,S.yFmt));});
   if(S.band&&S.band.lo[i]!=null){var rb=h("div","r",t);h("span","",rb,S.band.name);h("em","v",rb,fmt(S.band.lo[i],S.yFmt)+" to "+fmt(S.band.hi[i],S.yFmt));}
   if(S.ref&&S.ref.values[i]!=null){var rr=h("div","r",t);h("span","",rr,S.ref.name);h("em","v",rr,fmt(S.ref.values[i],S.yFmt));}
   if(S.extra&&S.extra[i]){h("div","x",t,S.extra[i]);}});}
 hit.addEventListener("pointermove",move);hit.addEventListener("pointerdown",move);
 hit.addEventListener("pointerleave",function(){cross.setAttribute("opacity",0);dots.forEach(function(d){d.setAttribute("opacity",0);});hideTip();});
}

function drawBars(){
 var W=Math.max(300,plot.clientWidth||card.clientWidth-28),rows=S.rows,rh=S.rowH,bh=Math.min(24,S.barH);
 var font="12.5px system-ui",small="11.5px system-ui";
 var labw=Math.max.apply(null,rows.map(function(r){return tw(r.label+(r.mark?" "+r.mark:""),"600 "+font)+(r.sub?8+tw(r.sub,small):0);}));
 var ml=Math.min(Math.ceil(labw)+14,Math.floor(W*0.5)),vals=rows.map(function(r){return r.value;}).filter(function(v){return v!=null;});
 var vmax=Math.max.apply(null,vals.concat([0])),vmin=Math.min.apply(null,vals.concat([0]));
 var vlabw=Math.max.apply(null,rows.map(function(r){return tw(fmt(r.value,S.valueFmt),"600 "+font);}))+10,mr=Math.ceil(vlabw)+8,pw=Math.max(60,W-ml-mr);
 var ny=nice(vmin,vmax,Math.max(2,Math.floor(pw/90))),mt=4,mb=S.xTitle?46:30,H=mt+rows.length*rh+mb;
 var svg=el("svg",{width:W,height:H,viewBox:"0 0 "+W+" "+H,role:"img","aria-label":(S.title||"Bar chart")});plot.innerHTML="";plot.appendChild(svg);
 function X(v){return ml+(v-ny.lo)/(ny.hi-ny.lo)*pw;}
 ny.ticks.forEach(function(t){var x=X(t);el("line",{x1:x,x2:x,y1:mt,y2:mt+rows.length*rh,stroke:GRID,"stroke-width":1},svg);el("text",{x:x,y:mt+rows.length*rh+16,"text-anchor":"middle","font-size":11.5,fill:INK2},svg,fmt(t,S.valueFmt));});
 if(S.xTitle){el("text",{x:ml+pw/2,y:H-6,"text-anchor":"middle","font-size":11.5,fill:INK2},svg,S.xTitle);}
 var x0=X(0);el("line",{x1:x0,x2:x0,y1:mt,y2:mt+rows.length*rh,stroke:AXIS,"stroke-width":1},svg);
 rows.forEach(function(r,i){var cy=mt+i*rh+rh/2,t=el("text",{x:ml-10,y:cy+4,"text-anchor":"end","font-size":12.5,"font-weight":600,fill:INK},svg);
  t.appendChild(document.createTextNode(r.label+(r.mark?" "+r.mark:"")));if(r.sub){var ts=el("tspan",{dx:6,"font-size":11.5,"font-weight":400,fill:INK2},t,r.sub);}
  if(r.value==null){return;}var w=X(r.value)-x0;
  var g=el("g",{},svg);rect(g,x0,cy-bh/2,w,bh,4,r.color);
  var ex=w>=0?x0+w+7:x0+w-7;el("text",{x:ex,y:cy+4,"text-anchor":w>=0?"start":"end","font-size":12.5,"font-weight":600,fill:INK},g,fmt(r.value,S.valueFmt));
  var band=el("rect",{x:0,y:mt+i*rh,width:W,height:rh,fill:"transparent",style:"cursor:default"},g);
  band.addEventListener("pointerenter",function(ev){var rc=svg.getBoundingClientRect(),cr=card.getBoundingClientRect();
   showTip(Math.min(rc.left-cr.left+X(r.value)+10,W*0.6),rc.top-cr.top+cy,function(tp){h("b","",tp,r.label+(r.sub?" · "+r.sub:""));var row=h("div","r",tp),sw=h("i","",row);sw.style.background=r.color;h("span","",row,S.xTitle||"Value");h("em","v",row,fmt(r.value,S.valueFmt));
    (r.tip||[]).forEach(function(kv){var q=h("div","r",tp);h("span","",q,kv[0]);h("em","v",q,kv[1]);});});});
  band.addEventListener("pointerleave",hideTip);});
}
function draw(){header();legend();hideTip();if(S.kind==="bars"){drawBars();}else{drawLine();}}
var rt;window.addEventListener("resize",function(){clearTimeout(rt);rt=setTimeout(draw,60);});
draw();
})();
</script>
"""
