#!/usr/bin/env python3
"""Builds the static demo page (GitHub Pages) from demo/data/demo_data.json.

    env -u PYTHONPATH .venv/bin/python demo/build_static.py      ->  docs/demo/index.html

Single self-contained file (data embedded; Plotly from a CDN). Same logic as demo/core.py, ported to JavaScript.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
data = json.loads((ROOT / "demo" / "data" / "demo_data.json").read_text(encoding="utf-8"))
payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")

HTML = r"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hava Trafik Analizi: demo</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
body{font:15px/1.5 system-ui,sans-serif;margin:0;color:#222;background:#fafafa}
header{background:#1f3a5f;color:#fff;padding:14px 24px}header h1{margin:0;font-size:20px}header p{margin:4px 0 0;opacity:.85;font-size:13px}
nav{display:flex;flex-wrap:wrap;gap:4px;background:#e9edf3;padding:6px 24px}
nav button{border:0;background:none;padding:8px 14px;cursor:pointer;border-radius:6px;font-size:14px}nav button.on{background:#fff;font-weight:600;box-shadow:0 1px 2px #0003}
#val,#rs{max-height:420px;overflow:auto}
main{padding:18px 24px;max-width:1200px;margin:auto}section{display:none}section.on{display:block}
table{border-collapse:collapse;font-size:13px;margin:8px 0}th,td{border:1px solid #d4d8de;padding:3px 8px;text-align:right}th{background:#eef1f5}td:first-child,th:first-child{text-align:left}
select,input,button.act,textarea{font:inherit;padding:5px 8px;border:1px solid #bbb;border-radius:5px}button.act{background:#1f3a5f;color:#fff;border-color:#1f3a5f;cursor:pointer}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:end;margin:8px 0}.row label{display:flex;flex-direction:column;font-size:12px;color:#555;gap:2px}.row input{width:96px}
.note{background:#fff7e0;border-left:4px solid #e0a800;padding:8px 12px;margin:10px 0;font-size:13px}.res{background:#eef6ee;border-left:4px solid #3a8a3a;padding:8px 12px;margin:10px 0}
.scroll{max-height:280px;overflow:auto;border:1px solid #d4d8de}.scroll table{margin:0;width:100%}.scroll tr{cursor:pointer}.scroll tr:hover{background:#eef6ff}.scroll tr.sel{background:#cfe3ff}
</style></head><body>
<header><h1>Hava Trafik Analizi: demo</h1><p>MobilityDB / ST-SQL ile İstanbul hava sahası. Veritabanı gerekmez; toplu sonuçlar ve takma kimlikli (U#####) CPA olayları; mutlak konum ve ham yörünge yok.</p></header>
<nav id="nav"></nav><main>
<section id="t0"><p>Bu sayfa, raporun sonuçlarını denemek içindir. Aday yakınlaşmalar ADS-B tabanlı adaylardır; <b>ihlal tespiti değildir</b>. Hesaplayıcılar sabit hızlı doğrusal hareket varsayar; raporun SQL işlevleri gerçek yörünge üzerinde çalışır (MobilityDB <code>nearestApproachDistance</code> ile 30 rastgele çiftte fark 0,000 m).</p>
<p>Veri: OpenSky Network (27 Haziran 2022 haftalık örnek, Kasım 2026 canlı toplama). Ham satır, mutlak konum, tam yörünge, çağrı işareti, ICAO24 ve GADM geometrisi bu sayfada yoktur; olay başına yalnızca CPA orta noktasına göre göreli konum parçaları vardır.</p>
<ul><li><b>Kalkış ve iniş:</b> saatlik sayılar ve EUROCONTROL karşılaştırması</li><li><b>CPA olayları:</b> tüm aday olaylar, birini seçince uzaklık-zaman grafiği ve göreli plan</li><li><b>CPA hesaplayıcı</b> ve <b>Kalkış/iniş kuralı</b>: kendi girdinizle deneyin</li><li><b>Güvenlik ve gürültü</b>, <b>Doğrulama</b>: toplu tablolar</li></ul>
<div class="note">Tam arayüz (SQL sandbox dahil) için yerelde <code>python demo/app.py</code> (Gradio).</div></section>
<section id="t1"><div class="row"><label>Veri<select id="q3s"><option value="weekly">2022 haftalık</option><option value="live">2026 canlı</option></select></label><label>Havalimanı<select id="q3i"><option>LTFM</option><option>LTFJ</option></select></label></div><div id="q3p"></div><div id="q3t"></div><h4>EUROCONTROL IFR karşılaştırması (27 Haziran 2022)</h4><div id="eu"></div></section>
<section id="t2"><p><b>Tüm adaylar tek haritada</b> (3 NM / 245 m, 158 olay; renk CPA uzaklığı, sağ üstte yakınlaştırılmış kesit). Aşağıdaki dağılım grafiğinde bir noktaya tıklayarak olayı seçebilirsiniz.</p><img src="cpa_overview.png" alt="158 aday olay" style="max-width:100%;max-height:640px;display:block;margin:6px 0"><div id="cov"></div><div class="row"><label>Ölçüt<select id="cthr"><option value="H3_V245">3 NM ve 245 m</option><option value="H5_V245">5 NM ve 245 m</option></select></label><span id="ccnt"></span></div><div class="scroll"><table id="ctab"></table></div><div id="cinfo" class="res"></div><div id="cplot"></div></section>
<section id="t3"><div class="row"><label>Hazır örnek<select id="pre"></select></label></div><div class="row" id="inp"></div><div class="row"><button class="act" id="gocpa">Hesapla</button></div><div id="cres" class="res"></div><div id="cpplot"></div></section>
<section id="t4"><p>Basitleştirilmiş kural gösterimi: SQL'deki kuralın yükseklik ve dikey hız koşulları (bölge geometrisi yok). 196 elle etiketli kartta bu basit kural SQL kararıyla 162 kartta uyuşur; 34 farkın tamamı SQL'in "hareket yok" dediği, basit kuralın hareket bulduğu kartlardır (SQL'de yükseklik koşullarına ek koşullar vardır). Her satır: <code>süre_s, alan_kotundan_yükseklik_m</code>.</p><textarea id="mp" rows="7" cols="30">0, 120
30, 360
60, 620
90, 900
120, 1250</textarea><div class="row"><label>A (m)<input id="ma" type="number" value="800"></label><label>G (m)<input id="mg" type="number" value="100"></label><button class="act" id="gom">Sınıflandır</button></div><div id="mres" class="res"></div><div id="mplot"></div></section>
<section id="t5"><h4>Eşik duyarlılığı</h4><div id="sens"></div><h4>Süzgeç hunisi</h4><div id="fun"></div><h4>İlçe bazlı alçak irtifa geçişleri</h4><div class="row"><label>Veri<select id="ns"><option value="weekly">2022</option><option value="live">2026</option></select></label><label>Eşik (m)<select id="nh"><option>1000</option><option>2000</option></select></label></div><div id="noise"></div></section>
<section id="t6"><h4>SQL ve Python karşılaştırması</h4><div id="val"></div><h4>196 kartlık elle doğrulama (kesinlik/duyarlılık)</h4><div id="ms"></div><h4>Karışıklık tablosu (satır: SQL, sütun: elle etiket)</h4><div id="mc"></div><h4>Eşik çözümlemesi (örneklem içi)</h4><div id="rs"></div></section>
</main>
<script>
const D=__DATA__,NM=1852,$=i=>document.getElementById(i);
const tabs=["Giriş","Kalkış ve iniş","CPA olayları","CPA hesaplayıcı","Kalkış/iniş kuralı","Güvenlik ve gürültü","Doğrulama"];
tabs.forEach((n,i)=>{const b=document.createElement("button");b.textContent=n;b.onclick=()=>show(i);$("nav").appendChild(b)});
function show(i){[...$("nav").children].forEach((b,j)=>b.classList.toggle("on",i==j));for(let j=0;j<tabs.length;j++)$("t"+j).classList.toggle("on",i==j);if(i==2&&!$("ctab").dataset.k)cthr();document.querySelectorAll("#t"+i+" .js-plotly-plot").forEach(g=>Plotly.Plots.resize(g));window.dispatchEvent(new Event("resize"))}
const tbl=(t,rows)=>{t=D.tables[t];const f=x=>x==null?"":typeof x=="number"?(Number.isInteger(x)?x:+x.toFixed(3)):x;return"<table><tr>"+t.columns.map(c=>"<th>"+c+"</th>").join("")+"</tr>"+t.rows.filter(rows||(()=>1)).map(r=>"<tr>"+r.map(x=>"<td>"+f(x)+"</td>").join("")+"</tr>").join("")+"</table>"};
const col=(t,c)=>D.tables[t].columns.indexOf(c);
function q3(){const s=$("q3s").value,i=$("q3i").value,T=D.tables.peak_hours,a=col("peak_hours","source"),b=col("peak_hours","ident"),h=col("peak_hours","local_hour"),d=col("peak_hours","dep"),r=col("peak_hours","arr");
 const rows=T.rows.filter(x=>x[a]==s&&x[b]==i).sort((p,q)=>p[h]-q[h]);
 Plotly.newPlot("q3p",[{x:rows.map(x=>x[h]),y:rows.map(x=>x[d]),type:"bar",name:"Kalkış"},{x:rows.map(x=>x[h]),y:rows.map(x=>x[r]),type:"bar",name:"İniş"}],{barmode:"group",title:i+": saatlik ortalama kalkış ve iniş",xaxis:{title:"Yerel saat"},yaxis:{title:"Hareket / saat"},height:400,margin:{t:50}},{responsive:true});
 $("q3t").innerHTML=tbl("events_totals",x=>x[0]==s&&x[1]==i);$("eu").innerHTML=tbl("eurocontrol_compare")}
$("q3s").onchange=$("q3i").onchange=q3;q3();
const C=e=>D.cpa.filter(x=>x.thr==$("cthr").value);let sel=null;
function cthr(){const L=C();ov();$("ctab").dataset.k=1;$("ccnt").textContent=L.length+" olay";
 $("ctab").innerHTML="<tr><th>olay</th><th>A</th><th>B</th><th>saat</th><th>alan</th><th>CPA (m)</th><th>dz (m)</th><th>süre (s)</th></tr>"+L.map(e=>`<tr data-id="${e.id}"><td>${e.id}</td><td>${e.a}</td><td>${e.b}</td><td>${e.t}</td><td>${e.area}</td><td>${e.cpa_m}</td><td>${e.dz_m}</td><td>${e.dur_s}</td></tr>`).join("");
 [...$("ctab").querySelectorAll("tr[data-id]")].forEach(r=>r.onclick=()=>ev(+r.dataset.id));if(L.length)ev(L[0].id)}
function ov(){const L=C(),T=[["terminal","#c0392b"],["airspace","#2c6fbb"]];
 Plotly.newPlot("cov",T.map(([a,c])=>{const r=L.filter(e=>e.area==a);return{x:r.map(e=>e.cpa_m),y:r.map(e=>e.dz_m),customdata:r.map(e=>e.id),mode:"markers",name:a,marker:{color:c,size:8,opacity:.7},text:r.map(e=>`olay ${e.id}: ${e.a}–${e.b} ${e.t}`),hoverinfo:"text+x+y"}}),{title:`Tüm aday olaylar (${L.length}): CPA uzaklığı ve CPA anındaki düşey fark`,xaxis:{title:"CPA uzaklığı (m)"},yaxis:{title:"Düşey fark (m)"},height:360,margin:{t:50}},{responsive:true});
 $("cov").on("plotly_click",d=>{const id=d.points[0].customdata;ev(id);$("cinfo").scrollIntoView({behavior:"smooth"})})}
function ev(id){const e=D.cpa.find(x=>x.id==id);[...$("ctab").querySelectorAll("tr")].forEach(r=>r.classList.toggle("sel",r.dataset.id==id));
 const s=e.s,hn=(e.thr=="H3_V245"?3:5)*NM,k=s.reduce((m,p,i)=>Math.abs(p[0])<Math.abs(s[m][0])?i:m,0);
 $("cinfo").innerHTML=`<b>Olay ${e.id}</b> (${e.thr=="H3_V245"?"3":"5"} NM ve 245 m, ${e.area}): ${e.a} ve ${e.b}, yerel saat ${e.t}. CPA uzaklığı <b>${e.cpa_m} m</b> (${(e.cpa_m/NM).toFixed(2)} NM), CPA anında düşey fark <b>${e.dz_m} m</b>, olay süresi ${e.dur_s} s, irtifalar ${e.za} / ${e.zb} m. Bu bir ihlal değil, aday olaydır.<br><i>CPA, mavi gölgeli olay penceresi içinde hesaplanır (iki eşiğin birlikte sağlandığı dönem); pencere dışında uzaklık daha küçük olabilir.</i>`;
 const t=s.map(p=>p[0]);
 Plotly.newPlot("cplot",[{x:t,y:s.map(p=>p[1]),name:"Yatay uzaklık (m)",line:{color:"#c0392b"},xaxis:"x",yaxis:"y"},{x:t,y:s.map(p=>p[2]),name:"Düşey fark (m)",line:{color:"#7f8c8d"},xaxis:"x",yaxis:"y"},
  {x:s.map(p=>p[3]),y:s.map(p=>p[4]),name:e.a,mode:"lines+markers",line:{color:"#2c6fbb"},xaxis:"x2",yaxis:"y2"},{x:s.map(p=>p[5]),y:s.map(p=>p[6]),name:e.b,mode:"lines+markers",line:{color:"#e8912d"},xaxis:"x2",yaxis:"y2"},
  {x:[s[k][3],s[k][5]],y:[s[k][4],s[k][6]],name:"CPA bağlantısı",mode:"lines",line:{color:"#c0392b",width:4},xaxis:"x2",yaxis:"y2"}],
  {grid:{rows:1,columns:2,pattern:"independent"},xaxis:{title:"CPA anına göre süre (s)",domain:[0,.52]},yaxis:{title:"m"},xaxis2:{title:"doğu (m)",domain:[.58,1]},yaxis2:{title:"kuzey (m)",scaleanchor:"x2"},height:480,margin:{t:30},
   shapes:[{type:"line",xref:"paper",x0:0,x1:.52,yref:"y",y0:hn,y1:hn,line:{dash:"dot",color:"#c0392b"}},{type:"line",xref:"paper",x0:0,x1:.52,yref:"y",y0:245,y1:245,line:{dash:"dot",color:"#7f8c8d"}},{type:"line",xref:"x",x0:0,x1:0,yref:"paper",y0:0,y1:1,line:{dash:"dash",color:"#000"}},{type:"rect",xref:"x",x0:e.w0,x1:e.w1,yref:"paper",y0:0,y1:1,fillcolor:"#2c6fbb",opacity:.10,line:{width:0}}],legend:{orientation:"h",y:-.2}},{responsive:true})}
$("cthr").onchange=cthr;
const PRE={"Karşılıklı yaklaşma, aynı irtifa":[-20000,0,9000,200,90,0,20000,0,9000,200,270,0],"Kesişen rotalar, 600 m düşey ayrım":[-15000,-15000,9000,220,45,0,15000,-15000,9600,220,315,0],"Yakın ama düşeyde ayrık (1500 m)":[-20000,1000,9000,200,90,0,20000,-1000,10500,200,270,0],"Paralel rota, 4 NM":[0,0,9000,220,0,0,7408,0,9000,220,0,0]};
const lab=["x","y","z (m)","hız (m/s)","yön (°)","düşey hız"];
["A","B"].forEach((n,j)=>lab.forEach((l,k)=>{const L=document.createElement("label");L.innerHTML=n+" "+l+'<input type="number" id="p'+(j*6+k)+'">';$("inp").appendChild(L)}));
$("inp").insertAdjacentHTML("beforeend",'<label>Yatay eşik (NM)<input id="hnm" type="number" value="3"></label><label>Düşey eşik (m)<input id="vm" type="number" value="245"></label><label>Pencere (s)<input id="win" type="number" value="240"></label>');
Object.keys(PRE).forEach(k=>$("pre").add(new Option(k,k)));
function lp(){PRE[$("pre").value].forEach((v,i)=>$("p"+i).value=v)}$("pre").onchange=lp;lp();
const at=(a,t)=>{const h=a[4]*Math.PI/180;return[a[0]+a[3]*Math.sin(h)*t,a[1]+a[3]*Math.cos(h)*t,a[2]+a[5]*t]};
$("gocpa").onclick=()=>{const v=[...Array(12).keys()].map(i=>+$("p"+i).value),a=v.slice(0,6),b=v.slice(6),H=$("hnm").value*NM,V=+$("vm").value,W=+$("win").value;
 const ha=a[4]*Math.PI/180,hb=b[4]*Math.PI/180,dvx=a[3]*Math.sin(ha)-b[3]*Math.sin(hb),dvy=a[3]*Math.cos(ha)-b[3]*Math.cos(hb),dx=a[0]-b[0],dy=a[1]-b[1],v2=dvx*dvx+dvy*dvy;
 const tc=v2==0?0:Math.min(Math.max(-(dx*dvx+dy*dvy)/v2,0),W),pa=at(a,tc),pb=at(b,tc),h=Math.hypot(pa[0]-pb[0],pa[1]-pb[1]),z=Math.abs(pa[2]-pb[2]);
 const T=[],hh=[],dd=[],A=[],B=[],hold=[];for(let t=0;t<=W;t++){const p=at(a,t),q=at(b,t),hx=Math.hypot(p[0]-q[0],p[1]-q[1]),zz=Math.abs(p[2]-q[2]);T.push(t);hh.push(hx);dd.push(zz);A.push(p);B.push(q);if(hx<H&&zz<V)hold.push(t)}
 $("cres").innerHTML=`CPA anı <b>${tc.toFixed(0)} s</b>, yatay uzaklık <b>${h.toFixed(0)} m</b> (${(h/NM).toFixed(2)} NM), CPA anında düşey fark <b>${z.toFixed(0)} m</b>.<br>`+(hold.length?`<b>Aday olay.</b> Her iki ölçüt ${hold[0]}–${hold[hold.length-1]} s arasında birlikte sağlanır (süre ${hold[hold.length-1]-hold[0]+1} s).`:(h<H?"<b>Aday olay değil.</b> Yatay ölçüt sağlanıyor ama düşey ayrım yeterli: yalnız yatay yakınlık çatışma anlamına gelmez.":"<b>Aday olay değil.</b> Yatay uzaklık eşiğin altına inmiyor."));
 Plotly.newPlot("cpplot",[{x:T,y:hh,name:"Yatay uzaklık (m)",line:{color:"#c0392b"}},{x:T,y:dd,name:"Düşey fark (m)",line:{color:"#7f8c8d"}},{x:A.map(p=>p[0]),y:A.map(p=>p[1]),name:"A",xaxis:"x2",yaxis:"y2",line:{color:"#2c6fbb"}},{x:B.map(p=>p[0]),y:B.map(p=>p[1]),name:"B",xaxis:"x2",yaxis:"y2",line:{color:"#e8912d"}},{x:[pa[0],pb[0]],y:[pa[1],pb[1]],name:"CPA",mode:"lines+markers",xaxis:"x2",yaxis:"y2",line:{color:"#c0392b",width:4}}],
  {grid:{rows:1,columns:2,pattern:"independent"},xaxis:{title:"s",domain:[0,.5]},yaxis:{title:"m"},xaxis2:{title:"doğu (m)",domain:[.58,1]},yaxis2:{title:"kuzey (m)",scaleanchor:"x2"},height:460,margin:{t:30},legend:{orientation:"h",y:-.2}},{responsive:true})};
$("gocpa").click();
$("gom").onclick=()=>{try{const P=$("mp").value.trim().split(/\n/).map(l=>l.trim().split(/[,;\s]+/).slice(0,2).map(Number)),t=P.map(p=>p[0]),z=P.map(p=>p[1]),A=+$("ma").value,G=+$("mg").value;if(P.length<2||P.some(p=>p.some(isNaN)))throw"en az iki geçerli satır gerekir";
 const vr=[];for(let i=0;i<z.length-1;i++)if(t[i+1]>t[i])vr.push((z[i+1]-z[i])/(t[i+1]-t[i]));const g=z[z.length-1]-z[0];
 const dep=z[0]<A&&g>G&&vr.some(v=>v>=1&&v<=50),arr=z[z.length-1]<A&&-g>G&&vr.some(v=>v<=-1&&v>=-50),r=dep&&arr?"DEP+ARR":dep?"DEP":arr?"ARR":"none";
 $("mres").innerHTML="Kural kararı: <b>"+r+"</b> ("+({DEP:"kalkış",ARR:"iniş","DEP+ARR":"hem kalkış hem iniş",none:"kalkış veya iniş yok"})[r]+").";
 Plotly.newPlot("mplot",[{x:t,y:z,mode:"lines+markers"}],{xaxis:{title:"Süre (s)"},yaxis:{title:"Alan kotundan yükseklik (m)"},shapes:[{type:"line",xref:"paper",x0:0,x1:1,y0:A,y1:A,line:{dash:"dot",color:"#c0392b"}}],height:360,margin:{t:20}},{responsive:true})}catch(e){$("mres").textContent="Girdi okunamadı: "+e}};$("gom").click();
$("sens").innerHTML=tbl("safety_sensitivity");$("fun").innerHTML=tbl("safety_funnel");
function noise(){const s=$("ns").value,h=+$("nh").value,T=D.tables.noise_districts,c=n=>T.columns.indexOf(n);const R=T.rows.filter(r=>r[c("source")]==s&&r[c("h_m")]==h).sort((a,b)=>b[c("flights")]-a[c("flights")]).slice(0,15);
 Plotly.newPlot("noise",["day","evening","night"].map((k,i)=>({y:R.map(r=>r[c("name")]),x:R.map(r=>r[c(k)]),type:"bar",orientation:"h",name:["Gündüz","Akşam","Gece"][i]})),{barmode:"stack",yaxis:{autorange:"reversed"},height:520,margin:{t:30,l:130},xaxis:{title:"Uçuş"}},{responsive:true})}
$("ns").onchange=$("nh").onchange=noise;noise();
$("val").innerHTML=tbl("validation_summary");$("ms").innerHTML=tbl("manual_scores");$("mc").innerHTML=tbl("manual_confusion");$("rs").innerHTML=tbl("rule_sensitivity");
show(Math.min(6,Math.max(0,parseInt(location.hash.slice(1))||0)));
</script></body></html>
"""
out = ROOT / "docs" / "demo" / "index.html"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(HTML.replace("__DATA__", payload), encoding="utf-8")
import shutil; shutil.copy(ROOT / "demo" / "assets" / "cpa_overview.png", out.parent / "cpa_overview.png")
print("yazıldı", out, f"{out.stat().st_size/1e3:.0f} kB")
