#!/usr/bin/env python3
"""Local review interface for the take-off / landing classification (card by card, keyboard driven).

    env -u PYTHONPATH .venv/bin/python src/analysis/label_ui.py        # then open http://127.0.0.1:8765

Cards come from label_cards.py. Each card shows one flight near LTFM or LTFJ (plan view coloured by height above
field elevation, height and vertical-rate profiles) with the SQL rule's decision as a suggestion.
  Right arrow  suggestion is correct          D / A / N / G  set the label directly
  Left arrow   suggestion is wrong, then      Up arrow       unsure (card is excluded from the scores)
  /?card=44    jumps to card 44; a new decision replaces the old one (undo and re-label keep a backup)
               press D / A / N / G            Z              undo the last decision
Labels: D take-off at this airport, A landing at this airport, N no take-off or landing here
(overflight, circuit without touch-down, data gap), G go-around, touch-and-go or other.
About 25 % of the cards are "blind" (suggestion hidden): their labels measure how much the suggestion
influences the reviewer. Decisions are appended to results/r2/manual/labels.jsonl (resumes where you stopped).
Only the loopback interface is used; nothing leaves the machine.
"""
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DIR = ROOT / "results/r2/manual"
CARDS = DIR / "cards.json"
LABELS = DIR / "labels.jsonl"
PORT = int(os.environ.get("LABEL_PORT", "8765"))

PAGE = r"""<!doctype html><html lang="tr"><meta charset="utf-8"><title>Kalkış / iniş doğrulaması</title>
<style>
:root{--ink:#1d2b2c;--mut:#6d7c7d;--or:#e67e22;--bl:#1f4e79;--ok:#2e8b57;--bad:#c0392b}
*{box-sizing:border-box}body{margin:0;font:15px/1.4 system-ui,Segoe UI,Roboto,sans-serif;color:var(--ink);background:#f6f7f7}
header{display:flex;gap:18px;align-items:center;padding:10px 18px;background:#1d2b2c;color:#fff}
header b{font-size:17px}#bar{flex:1;height:8px;background:#3b4b4c;border-radius:4px;overflow:hidden}
#bar i{display:block;height:100%;background:var(--or);width:0}
main{display:grid;grid-template-columns:600px 1fr;gap:14px;padding:14px 18px}
.card{background:#fff;border:1px solid #dde3e3;border-radius:8px;padding:10px}
canvas{display:block;width:100%;background:#fff}
#sug{font-size:22px;font-weight:700;padding:10px 14px;border-radius:8px;margin-bottom:10px;border:2px solid var(--bl);color:var(--bl);background:#eef4fa}
#sug.blind{border-color:var(--or);color:var(--or);background:#fff6ee}#sug.wrong{border-color:var(--bad);color:var(--bad);background:#fdf0ee}
#info{color:var(--mut);margin:0 0 8px}
.btns{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}
button{font:inherit;padding:8px 12px;border:1px solid #b9c4c4;border-radius:6px;background:#fff;cursor:pointer}
button:hover{background:#eef2f2}button b{display:inline-block;min-width:18px;color:var(--or)}
#flash{position:fixed;right:18px;bottom:18px;padding:8px 14px;border-radius:6px;color:#fff;background:var(--ok);opacity:0;transition:opacity .25s}
#end{display:none;padding:40px;text-align:center;font-size:20px}
small{color:var(--mut)}
</style>
<header><b>Kalkış / iniş doğrulaması</b><span id="cnt"></span><div id="bar"><i></i></div><span id="who"></span></header>
<div id="end"></div>
<main id="main">
 <div class="card"><canvas id="plan" width="1100" height="1100"></canvas></div>
 <div>
  <div id="sug"></div><p id="info"></p>
  <div class="card"><canvas id="agl" width="1200" height="420"></canvas></div>
  <div class="card" style="margin-top:10px"><canvas id="vr" width="1200" height="300"></canvas></div>
  <div class="btns">
   <button onclick="act('ok')"><b>→</b> Öneri doğru</button>
   <button onclick="act('bad')"><b>←</b> Öneri yanlış</button>
   <button onclick="setl('D')"><b>D</b> Kalkış</button>
   <button onclick="setl('A')"><b>A</b> İniş</button>
   <button onclick="setl('N')"><b>N</b> Bu havalimanında hareket yok</button>
   <button onclick="setl('G')"><b>G</b> Pas geçme / diğer</button>
   <button onclick="act('unsure')"><b>↑</b> Emin değilim</button>
   <button onclick="undo()"><b>Z</b> Geri al</button>
  </div>
  <p><small>Renk: alan kotundan yükseklik (mavi 0 m, sarı 1.500 m, kırmızı ≥ 3.000 m). Kare: yerde bildirildi. S: ilk, E: son nokta. Halkalar 5 ve 10 km.</small></p>
 </div>
</main><div id="flash"></div>
<script>
const NAME={D:'KALKIŞ',A:'İNİŞ',N:'HAREKET YOK',G:'PAS GEÇME / DİĞER','ARR':'İNİŞ','DEP':'KALKIŞ','NONE':'HAREKET YOK','ARR+DEP':'İNİŞ + KALKIŞ'};
const SQL2L={ARR:'A',DEP:'D',NONE:'N'};
let cards=[],done=new Map(),order=[],pos=0,waitingWrong=false,t0=0,forced=new URLSearchParams(location.search).get('card');
async function boot(){cards=await (await fetch('/api/cards')).json();
 for(const l of await (await fetch('/api/labels')).json())done.set(l.id,l);
 order=cards.map(c=>c.id);next(true);}
function cur(){return cards.find(c=>c.id===order[pos]);}
function next(first){pos=forced?order.indexOf(+forced):order.findIndex(id=>!done.has(id));
 document.getElementById('cnt').textContent=done.size+' / '+cards.length;
 document.querySelector('#bar i').style.width=(100*done.size/cards.length)+'%';
 if(pos<0){document.getElementById('main').style.display='none';
  const e=document.getElementById('end');e.style.display='block';e.innerHTML='Tüm kartlar tamamlandı ('+done.size+').<br><small>Sonuçlar results/r2/manual/labels.jsonl dosyasında. Z ile son kararı geri alabilirsin.</small>';return;}
 document.getElementById('main').style.display='grid';document.getElementById('end').style.display='none';
 waitingWrong=false;t0=performance.now();render(cur());}
function colour(a){if(a==null)return'#999';const k=Math.max(0,Math.min(1,a/3000));
 const h=k<.5?240-(240-55)*(k/.5):55-55*((k-.5)/.5);return`hsl(${h} 85% 45%)`;}
function render(c){
 const sug=document.getElementById('sug');sug.className='';
 if(c.blind){sug.classList.add('blind');sug.textContent='Öneri gizli: etiketi kendin seç (D / A / N / G)';}
 else sug.textContent='SQL önerisi: '+(NAME[c.sql]||c.sql)+' · '+c.ident;
 const agl=c.agl.filter(v=>v!=null);
 document.getElementById('info').innerHTML=`<b>${c.ident}</b> · ${c.anon} · ${c.source==='weekly'?'27.06.2022':'2026 canlı'} · ${c.clock0}–${c.clock1} (yerel) · ${Math.round(c.duration_s/60*10)/10} dk · alan kotundan ${Math.min(...agl)} … ${Math.max(...agl)} m`;
 document.getElementById('who').textContent='kart '+c.id;
 plan(c);prof('agl',c,c.agl,'Alan kotundan yükseklik (m)',true);prof('vr',c,c.vr,'Dikey hız (m/s)',false);}
function plan(c){const cv=document.getElementById('plan'),g=cv.getContext('2d'),W=cv.width;g.clearRect(0,0,W,W);
 const ext=Math.max(12,Math.ceil(Math.max(...c.x.map(Math.abs),...c.y.map(Math.abs))+1)),s=W/(2*ext),X=v=>W/2+v*s,Y=v=>W/2-v*s;
 g.strokeStyle='#e3e8e8';g.lineWidth=1;g.font='22px sans-serif';g.fillStyle='#8a9a9b';
 for(let k=-Math.floor(ext/5)*5;k<=ext;k+=5){g.beginPath();g.moveTo(X(k),0);g.lineTo(X(k),W);g.moveTo(0,Y(k));g.lineTo(W,Y(k));g.stroke();if(k)g.fillText(k+' km',X(k)+4,W-8);}
 for(const r of[5,10]){g.beginPath();g.arc(W/2,W/2,r*s,0,7);g.strokeStyle=r===10?'#b0bcbc':'#cdd6d6';g.setLineDash(r===10?[]:[8,6]);g.lineWidth=2;g.stroke();g.setLineDash([]);}
 g.strokeStyle='#1d2b2c';g.lineWidth=3;g.beginPath();g.moveTo(W/2-14,W/2);g.lineTo(W/2+14,W/2);g.moveTo(W/2,W/2-14);g.lineTo(W/2,W/2+14);g.stroke();
 g.fillStyle='#1d2b2c';g.font='bold 24px sans-serif';g.fillText(c.ident,W/2+18,W/2-12);g.fillText('K ↑',W-70,36);
 const n=c.x.length;g.lineWidth=5;g.lineCap='round';
 for(let i=1;i<n;i++){const gap=c.t[i]-c.t[i-1]>60;g.strokeStyle=colour(c.agl[i]);g.setLineDash(gap?[3,12]:[]);
  g.beginPath();g.moveTo(X(c.x[i-1]),Y(c.y[i-1]));g.lineTo(X(c.x[i]),Y(c.y[i]));g.stroke();}
 g.setLineDash([]);
 for(let i=0;i<n;i++){g.fillStyle=colour(c.agl[i]);if(c.gnd[i]){g.fillRect(X(c.x[i])-6,Y(c.y[i])-6,12,12);}else{g.beginPath();g.arc(X(c.x[i]),Y(c.y[i]),4,0,7);g.fill();}}
 for(let i=Math.max(2,Math.floor(n/8));i<n;i+=Math.max(3,Math.floor(n/8))){const dx=X(c.x[i])-X(c.x[i-1]),dy=Y(c.y[i])-Y(c.y[i-1]),a=Math.atan2(dy,dx),px=X(c.x[i]),py=Y(c.y[i]);
  g.fillStyle='#1d2b2c';g.beginPath();g.moveTo(px+14*Math.cos(a),py+14*Math.sin(a));g.lineTo(px+Math.cos(a+2.5)*12,py+Math.sin(a+2.5)*12);g.lineTo(px+Math.cos(a-2.5)*12,py+Math.sin(a-2.5)*12);g.fill();}
 for(const [i,t] of[[0,'S '+c.clock0],[n-1,'E '+c.clock1]]){g.fillStyle='#1d2b2c';g.font='bold 24px sans-serif';g.fillText(t,X(c.x[i])+12,Y(c.y[i])-12);}
}
function prof(id,c,v,title,agl){const cv=document.getElementById(id),g=cv.getContext('2d'),W=cv.width,H=cv.height,m={l:90,r:20,t:40,b:46};
 g.clearRect(0,0,W,H);const pts=c.t.map((t,i)=>[t,v[i]]).filter(p=>p[1]!=null);
 const lo=Math.min(0,...pts.map(p=>p[1])),hi=Math.max(agl?200:1,...pts.map(p=>p[1]));
 const tx=t=>m.l+(W-m.l-m.r)*t/Math.max(1,c.t[c.t.length-1]),ty=y=>H-m.b-(H-m.t-m.b)*(y-lo)/(hi-lo);
 g.font='22px sans-serif';g.fillStyle='#1d2b2c';g.fillText(title,m.l,26);g.strokeStyle='#e3e8e8';g.lineWidth=1;g.fillStyle='#6d7c7d';
 const step=agl?(hi-lo>2500?500:hi-lo>1000?250:100):(hi-lo>10?5:2);
 for(let y=Math.ceil(lo/step)*step;y<=hi;y+=step){g.beginPath();g.moveTo(m.l,ty(y));g.lineTo(W-m.r,ty(y));g.stroke();g.fillText(y,8,ty(y)+7);}
 const T=c.t[c.t.length-1],ts=T>1200?300:T>600?120:60;
 for(let t=0;t<=T;t+=ts){g.fillText(Math.round(t/60*10)/10+' dk',tx(t)-18,H-14);}
 g.strokeStyle='#1d2b2c';g.lineWidth=2;g.beginPath();g.moveTo(m.l,ty(0));g.lineTo(W-m.r,ty(0));g.stroke();
 g.lineWidth=3;g.strokeStyle='#1f4e79';g.beginPath();let on=false,pt=null;
 for(const [t,y] of pts){if(pt&&t-pt>60){on=false;}if(!on){g.moveTo(tx(t),ty(y));on=true;}else g.lineTo(tx(t),ty(y));pt=t;}g.stroke();
 g.fillStyle='#1f4e79';for(const [t,y] of pts){g.beginPath();g.arc(tx(t),ty(y),3.5,0,7);g.fill();}
 for(let i=0;i<c.t.length;i++)if(c.gnd[i]&&v[i]!=null){g.fillStyle='#e67e22';g.fillRect(tx(c.t[i])-5,ty(v[i])-5,10,10);}
}
let busy=false;
async function save(label,decision){if(busy)return;busy=true;const c=cur();
 const rec={id:c.id,label,decision,suggestion:c.sql,blind:c.blind,ms:Math.round(performance.now()-t0),ts:new Date().toISOString()};
 await fetch('/api/label',{method:'POST',body:JSON.stringify(rec)});done.set(c.id,rec);busy=false;flash(label?NAME[label]:'emin değilim');
 if(forced){forced=null;history.replaceState(null,'','/');}next();}
function setl(l){const c=cur();if(!c)return;const sg=SQL2L[c.sql];save(l,c.blind?'blind':(l===sg?'agree':'disagree'));}
function act(a){const c=cur();if(!c)return;
 if(a==='ok'){if(c.blind||!SQL2L[c.sql]){flash('önce etiketi seç (D / A / N / G)');return;}save(SQL2L[c.sql],'agree');}
 else if(a==='bad'){if(c.blind){flash('kör kart: etiketi seç');return;}waitingWrong=true;const s=document.getElementById('sug');s.className='wrong';s.textContent='Doğru etiketi seç: D kalkış · A iniş · N hareket yok · G pas geçme/diğer';}
 else if(a==='unsure')save(null,'unsure');}
async function undo(){if(!done.size)return;await fetch('/api/undo',{method:'POST'});
 const ls=await (await fetch('/api/labels')).json();done.clear();for(const l of ls)done.set(l.id,l);flash('geri alındı');next();}
function flash(t){const f=document.getElementById('flash');f.textContent=t;f.style.opacity=1;setTimeout(()=>f.style.opacity=0,900);}
addEventListener('keydown',e=>{if(e.metaKey||e.ctrlKey||e.altKey)return;const k=e.key.toLowerCase();
 if(e.key==='ArrowRight'){act('ok');e.preventDefault();}else if(e.key==='ArrowLeft'){act('bad');e.preventDefault();}
 else if(e.key==='ArrowUp'){act('unsure');e.preventDefault();}else if('dang'.includes(k)&&k.length===1)setl(k.toUpperCase());
 else if(k==='z')undo();});
boot();
</script></html>"""


def backup():
    """Copy of the labels file before any rewrite (undo, re-label): labels_yedek_<time>.jsonl."""
    if LABELS.exists() and LABELS.stat().st_size:
        (DIR / f"labels_yedek_{time.strftime('%H%M%S')}.jsonl").write_bytes(LABELS.read_bytes())


def read_labels():
    if not LABELS.exists():
        return []
    return [json.loads(x) for x in LABELS.read_text().splitlines() if x.strip()]


class H(BaseHTTPRequestHandler):
    def _send(self, body, ctype="application/json"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(200)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path.split("?")[0] == "/":
            self._send(PAGE, "text/html")
        elif self.path == "/api/cards":
            self._send(CARDS.read_bytes())
        elif self.path == "/api/labels":
            self._send(json.dumps(read_labels()))
        else:
            self.send_error(404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode() if n else ""
        if self.path == "/api/label":
            rec = json.loads(body)
            ls = read_labels()
            if any(x["id"] == rec["id"] for x in ls):        # re-label of an earlier card
                backup()
                LABELS.write_text("".join(json.dumps(rec if x["id"] == rec["id"] else x, ensure_ascii=False) + "\n" for x in ls))
            else:
                with open(LABELS, "a") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            self._send("{}")
        elif self.path == "/api/undo":
            backup()
            ls = read_labels()[:-1]
            LABELS.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in ls))
            self._send("{}")
        else:
            self.send_error(404)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    if not CARDS.exists():
        sys.exit("cards.json yok: önce src/analysis/label_cards.py çalıştırılmalı")
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"Arayüz: http://127.0.0.1:{PORT}   (durdurmak için Ctrl+C); etiketler: {LABELS}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
