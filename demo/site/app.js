const D=__DATA__,NM=1852,$=i=>document.getElementById(i);
const TB=[["CPA olayları","t2"],["CPA hesaplayıcı","t3"],["Kalkış/iniş kuralı","t4"],["Kalkış ve iniş","t1"],["Güvenlik ve gürültü","t5"],["Doğrulama","t6"],["ST-SQL","t8"]];
TB.forEach(([n],i)=>{const b=document.createElement("button");b.type="button";b.setAttribute("role","tab");b.textContent=n;b.onclick=()=>show(i);$("chips").appendChild(b)});
function show(i){const id=TB[i][1];[...$("chips").children].forEach((b,j)=>{b.classList.toggle("on",i==j);b.setAttribute("aria-selected",i==j)});TB.forEach(([,x])=>$(x).classList.toggle("on",x==id));if(id=="t2"&&!$("ctab").dataset.k)cthr();document.querySelectorAll("#"+id+" .js-plotly-plot").forEach(g=>Plotly.Plots.resize(g));window.dispatchEvent(new Event("resize"))}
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
function ov(){const L=C(),T=[["terminal","#d93025"],["airspace","#1a73e8"]];
 Plotly.newPlot("cov",T.map(([a,c])=>{const r=L.filter(e=>e.area==a);return{x:r.map(e=>e.cpa_m),y:r.map(e=>e.dz_m),customdata:r.map(e=>e.id),mode:"markers",name:a,marker:{color:c,size:8,opacity:.7},text:r.map(e=>`olay ${e.id}: ${e.a}–${e.b} ${e.t}`),hoverinfo:"text+x+y"}}),{title:`Tüm aday olaylar (${L.length}): CPA uzaklığı ve CPA anındaki düşey fark`,xaxis:{title:"CPA uzaklığı (m)"},yaxis:{title:"Düşey fark (m)"},height:360,margin:{t:50}},{responsive:true});
 $("cov").on("plotly_click",d=>{const id=d.points[0].customdata;ev(id);$("cinfo").scrollIntoView({behavior:"smooth"})})}
function ev(id){const e=D.cpa.find(x=>x.id==id);[...$("ctab").querySelectorAll("tr")].forEach(r=>r.classList.toggle("sel",r.dataset.id==id));
 const s=e.s,hn=(e.thr=="H3_V245"?3:5)*NM,k=s.reduce((m,p,i)=>Math.abs(p[0])<Math.abs(s[m][0])?i:m,0);
 $("cinfo").innerHTML=`<b>Olay ${e.id}</b> (${e.thr=="H3_V245"?"3":"5"} NM ve 245 m, ${e.area}): ${e.a} ve ${e.b}, yerel saat ${e.t}. CPA uzaklığı <b>${e.cpa_m} m</b> (${(e.cpa_m/NM).toFixed(2)} NM), CPA anında düşey fark <b>${e.dz_m} m</b>, olay süresi ${e.dur_s} s, irtifalar ${e.za} / ${e.zb} m. Bu bir ihlal değil, aday olaydır.<br><i>CPA, mavi gölgeli olay penceresi içinde hesaplanmıştır (iki eşiğin birlikte sağlandığı dönem). Pencere dışında uzaklık daha küçük olabilmektedir.</i>`;
 const im=$("evimg");im.hidden=false;im.onerror=()=>{im.hidden=true};im.alt=`Olay ${e.id}: ${e.a} ve ${e.b} uçaklarının izleri ve CPA bağlantısı`;im.src=`events/e${e.id}.jpg`;
 const t=s.map(p=>p[0]);
 Plotly.newPlot("cplot",[{x:t,y:s.map(p=>p[1]),name:"Yatay uzaklık (m)",line:{color:"#d93025"},xaxis:"x",yaxis:"y"},{x:t,y:s.map(p=>p[2]),name:"Düşey fark (m)",line:{color:"#5f6368"},xaxis:"x",yaxis:"y"},
  {x:s.map(p=>p[3]),y:s.map(p=>p[4]),name:e.a,mode:"lines+markers",line:{color:"#1a73e8"},xaxis:"x2",yaxis:"y2"},{x:s.map(p=>p[5]),y:s.map(p=>p[6]),name:e.b,mode:"lines+markers",line:{color:"#f29900"},xaxis:"x2",yaxis:"y2"},
  {x:[s[k][3],s[k][5]],y:[s[k][4],s[k][6]],name:"CPA bağlantısı",mode:"lines",line:{color:"#d93025",width:4},xaxis:"x2",yaxis:"y2"}],
  {grid:{rows:1,columns:2,pattern:"independent"},xaxis:{title:"CPA anına göre süre (s)",domain:[0,.52]},yaxis:{title:"m"},xaxis2:{title:"doğu (m)",domain:[.58,1]},yaxis2:{title:"kuzey (m)",scaleanchor:"x2"},height:480,margin:{t:30},
   shapes:[{type:"line",xref:"paper",x0:0,x1:.52,yref:"y",y0:hn,y1:hn,line:{dash:"dot",color:"#d93025"}},{type:"line",xref:"paper",x0:0,x1:.52,yref:"y",y0:245,y1:245,line:{dash:"dot",color:"#5f6368"}},{type:"line",xref:"x",x0:0,x1:0,yref:"paper",y0:0,y1:1,line:{dash:"dash",color:"#202124"}},{type:"rect",xref:"x",x0:e.w0,x1:e.w1,yref:"paper",y0:0,y1:1,fillcolor:"#1a73e8",opacity:.10,line:{width:0}}],legend:{orientation:"h",y:-.2}},{responsive:true})}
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
 $("cres").innerHTML=`CPA anı <b>${tc.toFixed(0)} s</b>, yatay uzaklık <b>${h.toFixed(0)} m</b> (${(h/NM).toFixed(2)} NM), CPA anında düşey fark <b>${z.toFixed(0)} m</b>.<br>`+(hold.length?`<b>Aday olay.</b> Her iki ölçüt ${hold[0]}–${hold[hold.length-1]} s arasında birlikte sağlanmaktadır (süre ${hold[hold.length-1]-hold[0]+1} s).`:(h<H?"<b>Aday olay değil.</b> Yatay ölçüt sağlanmaktadır, ancak düşey ayrım yeterlidir. Yalnızca yatay yakınlık çatışma çıkarımı için yeterli değildir.":"<b>Aday olay değil.</b> Yatay uzaklık eşiğin altına inmemektedir."));
 Plotly.newPlot("cpplot",[{x:T,y:hh,name:"Yatay uzaklık (m)",line:{color:"#d93025"}},{x:T,y:dd,name:"Düşey fark (m)",line:{color:"#5f6368"}},{x:A.map(p=>p[0]),y:A.map(p=>p[1]),name:"A",xaxis:"x2",yaxis:"y2",line:{color:"#1a73e8"}},{x:B.map(p=>p[0]),y:B.map(p=>p[1]),name:"B",xaxis:"x2",yaxis:"y2",line:{color:"#f29900"}},{x:[pa[0],pb[0]],y:[pa[1],pb[1]],name:"CPA",mode:"lines+markers",xaxis:"x2",yaxis:"y2",line:{color:"#d93025",width:4}}],
  {grid:{rows:1,columns:2,pattern:"independent"},xaxis:{title:"s",domain:[0,.5]},yaxis:{title:"m"},xaxis2:{title:"doğu (m)",domain:[.58,1]},yaxis2:{title:"kuzey (m)",scaleanchor:"x2"},height:460,margin:{t:30},legend:{orientation:"h",y:-.2}},{responsive:true})};
$("gocpa").click();
$("gom").onclick=()=>{try{const P=$("mp").value.trim().split(/\n/).map(l=>l.trim().split(/[,;\s]+/).slice(0,2).map(Number)),t=P.map(p=>p[0]),z=P.map(p=>p[1]),A=+$("ma").value,G=+$("mg").value;if(P.length<2||P.some(p=>p.some(isNaN)))throw"en az iki geçerli satır gerekir";
 const vr=[];for(let i=0;i<z.length-1;i++)if(t[i+1]>t[i])vr.push((z[i+1]-z[i])/(t[i+1]-t[i]));const g=z[z.length-1]-z[0];
 const dep=z[0]<A&&g>G&&vr.some(v=>v>=1&&v<=50),arr=z[z.length-1]<A&&-g>G&&vr.some(v=>v<=-1&&v>=-50),r=dep&&arr?"DEP+ARR":dep?"DEP":arr?"ARR":"none";
 $("mres").innerHTML="Kural kararı: <b>"+r+"</b> ("+({DEP:"kalkış",ARR:"iniş","DEP+ARR":"hem kalkış hem iniş",none:"kalkış veya iniş yok"})[r]+").";
 Plotly.newPlot("mplot",[{x:t,y:z,mode:"lines+markers"}],{xaxis:{title:"Süre (s)"},yaxis:{title:"Alan kotundan yükseklik (m)"},shapes:[{type:"line",xref:"paper",x0:0,x1:1,y0:A,y1:A,line:{dash:"dot",color:"#d93025"}}],height:360,margin:{t:20}},{responsive:true})}catch(e){$("mres").textContent="Girdi okunamadı: "+e}};$("gom").click();
$("sens").innerHTML=tbl("safety_sensitivity");$("fun").innerHTML=tbl("safety_funnel");
function noise(){const s=$("ns").value,h=+$("nh").value,T=D.tables.noise_districts,c=n=>T.columns.indexOf(n);const R=T.rows.filter(r=>r[c("source")]==s&&r[c("h_m")]==h).sort((a,b)=>b[c("flights")]-a[c("flights")]).slice(0,15);
 Plotly.newPlot("noise",["day","evening","night"].map((k,i)=>({y:R.map(r=>r[c("name")]),x:R.map(r=>r[c(k)]),type:"bar",orientation:"h",name:["Gündüz","Akşam","Gece"][i]})),{barmode:"stack",yaxis:{autorange:"reversed"},height:520,margin:{t:30,l:130},xaxis:{title:"Uçuş"}},{responsive:true})}
$("ns").onchange=$("nh").onchange=noise;noise();
$("val").innerHTML=tbl("validation_summary");$("ms").innerHTML=tbl("manual_scores");$("mc").innerHTML=tbl("manual_confusion");$("rs").innerHTML=tbl("rule_sensitivity");
(function(){const I=D.info,E=x=>String(x).replace(/&/g,"&amp;").replace(/</g,"&lt;"),n=x=>x.toLocaleString("tr-TR");
$("sum").textContent=I.summary;
$("flow").innerHTML=I.flow.map((f,i)=>`<div class="step"><div class="n">${i+1}</div><h3>${E(f[0].replace(/^\d\.\s*/,""))}</h3><p>${E(f[1])}</p><small>${E(f[2])}</small></div>`).join("");
$("newl").innerHTML=I.new.map(x=>`<li>${E(x)}</li>`).join("");
const fu=D.tables.safety_funnel,fc=c=>fu.columns.indexOf(c),w=fu.rows.find(r=>r[fc("source")]=="weekly");
const st=[[D.cpa.filter(e=>e.thr=="H3_V245").length,"aday yakınlaşma (3 NM, 245 m)"],[n(w[fc("all_pairs")])+" → "+n(w[fc("ever_within_5nm")]),"uçak çifti, süzgeçlerden sonra"],["< 0,0001 m","|=| ile bağımsız PostGIS CPA farkı"],["196","elle etiketli uçuş; SQL kalkış duyarlılığı 0,85, iniş 0,91"]];
$("stats").innerHTML=st.map(c=>`<div class="stat"><b>${c[0]}</b><span>${E(c[1])}</span></div>`).join("");
$("notes").innerHTML="<table><tr><th>Not</th><th>Yapılan</th><th>Bölüm</th><th>Durum</th></tr>"+I.notes.map(r=>`<tr><td class="l">${E(r[0])}</td><td class="l">${E(r[1])}</td><td>${r[2]}</td><td class="st-${r[3]}">${r[3]}</td></tr>`).join("")+"</table>";
$("sqlx").innerHTML=I.sql.map(q=>`<h4>${E(q[0])} <small style="font-weight:400;color:#5f6368">(${q[1]})</small></h4><pre class="code">${E(q[2])}</pre>`).join("");
const VID={en:{src:"media/hava-trafik-analizi-en.mp4",poster:"media/poster-en.jpg",ch:[[0,"Intro"],[11,"Solution"],[29,"Running system"],[44,"CPA: candidate events"],[56,"CPA: zoom on one event"],[67,"CPA: |=| operator"],[83,"QGIS maps"],[111,"Self-join speed-up"],[120,"Validation"],[153,"Closing"]]},
 tr:{src:"media/hava-trafik-analizi.mp4",poster:"media/poster.jpg",ch:[[0,"Giriş"],[12,"Sistem"],[28,"Çalışan sistem"],[43,"158 aday yakınlaşma"],[66,"Örnek olay ve |=| operatörü"],[89,"QGIS, gürültü, ısı haritaları"],[111,"Kümeleme ve kayıt dışı kalma"],[126,"Self-join iyileştirmesi"],[132,"EUROCONTROL ve Python doğrulaması"],[149,"Elle doğrulama"]]}};
let CH=VID.en.ch;const V=$("main-video"),mm=t=>Math.floor(t/60)+":"+String(t%60).padStart(2,"0");
function setLang(l){CH=VID[l].ch;V.pause();V.poster=VID[l].poster;V.querySelector("source").src=VID[l].src;V.load();
 $("chapters").innerHTML=CH.map(c=>`<button type="button" data-t="${c[0]}" role="listitem"><time>${mm(c[0])}</time>${E(c[1])}</button>`).join("");
 [...$("chapters").children].forEach(b=>b.onclick=()=>{V.currentTime=+b.dataset.t;V.play()});
 document.querySelectorAll("#langs button").forEach(b=>{b.classList.toggle("on",b.dataset.l==l);b.setAttribute("aria-pressed",b.dataset.l==l)})}
document.querySelectorAll("#langs button").forEach(b=>b.onclick=()=>setLang(b.dataset.l));setLang("en");
V.addEventListener("timeupdate",()=>{let a=0;CH.forEach((c,i)=>{if(V.currentTime>=c[0])a=i});[...$("chapters").children].forEach((b,i)=>b.classList.toggle("on",i==a))});
const T=$("teaser"),rm=matchMedia("(prefers-reduced-motion: reduce)").matches;if(rm){T.controls=true}else{T.play().catch(()=>{T.controls=true})}
if($("copy"))$("copy").onclick=()=>{navigator.clipboard.writeText($("sharetxt").textContent).then(()=>{$("copy").textContent="Kopyalandı"},()=>{$("copy").textContent="Metni seçip kopyalayabilirsiniz"})};
})();
(function(){const h=location.hash.match(/^#tab(\d+)$/);show(h?Math.min(TB.length-1,+h[1]):0)})();
