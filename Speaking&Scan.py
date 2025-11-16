

import os, tempfile, sqlite3
from io import BytesIO
from pathlib import Path
from flask import Flask, request, jsonify, send_file
from openai import OpenAI
from dotenv import load_dotenv

# --- ENV / CLIENT ---
BASE_DIR = Path(__file__).parent
DOTENV_PATH = BASE_DIR / "key.env"
DB_PATH = BASE_DIR / "wines.db"

load_dotenv(dotenv_path=DOTENV_PATH)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Please add OPENAI_API_KEY to key.env (OPENAI_API_KEY=sk-...)")

client = OpenAI(api_key=OPENAI_API_KEY)
app = Flask(__name__)

# --- DB INIT ---
def db_connect():
    return sqlite3.connect(DB_PATH)

def db_init():
    first_time = not DB_PATH.exists()
    with db_connect() as con:
        cur = con.cursor()
        cur.execute("""
        CREATE TABLE IF NOT EXISTS wines (
            ean TEXT PRIMARY KEY,
            winery TEXT,
            cuvee TEXT,
            vintage TEXT,
            region TEXT,
            grapes TEXT,
            style TEXT,
            abv TEXT,
            sweetness TEXT,
            tasting TEXT,
            serving_temp TEXT,
            decant TEXT,
            food_pairings TEXT,
            retail_price TEXT,
            image_url TEXT
        )
        """)
        con.commit()
        if first_time:
            seeds = [
                ("9006201512345","Schlumberger","Brut Klassik","NV","Austria","Welschriesling, Chardonnay, Pinot Noir","Sparkling","12%","Brut","Citrus, green apple, brioche","6–8°C","No","Seafood, oysters, sushi","€14.90",""),
                ("8410036000013","Campo Viejo","Rioja Tempranillo","2020","Spain","Tempranillo","Red","13.5%","Dry","Red cherry, vanilla, gentle spice","16–18°C","Optional","Tapas, grilled meats, manchego","€8.90",""),
                ("3352370001234","Louis Jadot","Bourgogne Chardonnay","2022","France","Chardonnay","White","13%","Dry","Pear, citrus, light toast","10–12°C","No","Roast chicken, creamy pasta, mushrooms","€19.90","")
            ]
            cur.executemany("""INSERT OR IGNORE INTO wines
                (ean,winery,cuvee,vintage,region,grapes,style,abv,sweetness,tasting,serving_temp,decant,food_pairings,retail_price,image_url)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""", seeds)
            con.commit()

db_init()

def get_wine_by_ean(ean: str):
    with db_connect() as con:
        cur = con.cursor()
        cur.execute("SELECT * FROM wines WHERE ean=?", (ean,))
        row = cur.fetchone()
        if not row: return None
        cols = [d[0] for d in cur.description]
        return dict(zip(cols, row))

# --- Prompts ---
DEFAULT_PROMPT = "You are a helpful, concise assistant."
WINE_PROMPT = (
    "You are a wine expert. Keep replies short and practical.\n"
    "Offer 2–3 pairings with a one-line explanation."
)

def wine_brief_text(w: dict) -> str:
    """Compose a short spoken brief from DB fields (no API roundtrip needed)."""
    parts = []
    title = f"{w.get('winery','').strip()} {w.get('cuvee','').strip()}".strip()
    vintage = w.get("vintage","").strip()
    if vintage and vintage.lower() != "nv": title = f"{title} {vintage}"
    style = w.get("style","").strip()
    region = w.get("region","").strip()
    grapes = w.get("grapes","").strip()
    tasting = w.get("tasting","").strip()
    pair = w.get("food_pairings","").strip()
    abv = w.get("abv","").strip()
    temp = w.get("serving_temp","").strip()
    decant = w.get("decant","").strip()
    price = w.get("retail_price","").strip()

    parts.append(f"{title} — {style} from {region}.")
    if grapes: parts.append(f"Grapes: {grapes}.")
    if tasting: parts.append(f"Tasting: {tasting}.")
    meta_bits = []
    if abv: meta_bits.append(f"ABV {abv}")
    if temp: meta_bits.append(f"serve at {temp}")
    if decant and decant.lower() not in ("", "no", "n"): meta_bits.append("decant recommended")
    if meta_bits: parts.append(", ".join(meta_bits) + ".")
    if pair: parts.append(f"Pairs with: {pair}.")
    if price: parts.append(f"Typical price: {price}.")
    return " ".join(parts)

# --- MAIN UI (voice chat) ---
INDEX_HTML = r"""
<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>VinAI — Speaking Bot</title>
<style>
body{background:#0b0b0c;color:#e6e6e6;font-family:system-ui;margin:0}
a{color:#9ad1ff}
.wrap{max-width:1000px;margin:auto;padding:20px}
.row{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px}
select,button,label,input{padding:10px;border-radius:8px;border:1px solid #2c2c33;background:#141418;color:#e6e6e6}
button{cursor:pointer}
.card{background:#141418;border:1px solid #2a2a33;border-radius:12px;padding:16px;margin-top:10px}
#meter{height:10px;width:220px;background:#222;border-radius:6px;overflow:hidden}
#meter>i{display:block;height:100%;width:0;background:#2fb36c;transition:width .08s}
.msg{padding:8px 10px;margin-top:6px;border-radius:8px;line-height:1.4}
.u{background:#1f2a44}
.b{background:#1d2b22}
.meta{font-size:12px;opacity:.7}
.heard{background:#1e1e26;border:1px solid #2c2c33;padding:8px;border-radius:8px;margin-top:6px}

/* Overlay */
#introOverlay{position:fixed;inset:0;background:linear-gradient(135deg,#0b0b0c 0%,#13131a 100%);display:flex;align-items:center;justify-content:center;z-index:9999}
#startVinAI{padding:18px 36px;font-size:20px;border:none;border-radius:14px;background:#2a2a33;color:#fff;cursor:pointer;box-shadow:0 10px 30px rgba(0,0,0,.35)}
#subtitle{margin-top:10px;text-align:center;opacity:.8}
.header{display:flex;align-items:center;justify-content:space-between}
</style></head><body>
<div id="introOverlay">
  <div style="text-align:center">
    <div style="font-size:28px;margin-bottom:12px">🍷 VinAI</div>
    <button id="startVinAI">Start VinAI 🍷</button>
    <div id="subtitle">Click to enable audio and hear your personal greeting.</div>
  </div>
</div>

<div class="wrap">
  <div class="header">
    <h2>🎤 Speaking Bot</h2>
    <div><a href="/scan">📷 Scan a bottle</a></div>
  </div>

  <div class="row">
    <select id="domain">
      <option value="general">General</option>
      <option value="wine" selected>Wine Expert</option>
    </select>
    <select id="lang"><option value="en">English</option><option value="de">Deutsch</option></select>
    <select id="mic"></select>
    <div id="meter"><i></i></div>
  </div>
  <div class="row">
    <button id="enable">Enable voice</button>
    <button id="push">🎙️ Hold to talk</button>
  </div>

  <!-- Hidden audio element (no visible controls) -->
  <audio id="player" style="display:none;"></audio>

  <div class="card">
    <h3>Chat</h3>
    <div id="chat"></div>
  </div>

  <div class="card">
    <h3>What you said</h3>
    <div id="heardList"></div>
  </div>
</div>

<script>
const chat=document.getElementById('chat'), heard=document.getElementById('heardList');
const domain=document.getElementById('domain'), lang=document.getElementById('lang'), micSel=document.getElementById('mic');
const player=document.getElementById('player'), meter=document.querySelector('#meter>i');
const enable=document.getElementById('enable'), push=document.getElementById('push');
const overlay=document.getElementById('introOverlay'), startBtn=document.getElementById('startVinAI');

let audioCtx, stream, source, proc, analyser, raf;
let buffers=[];
const GREETING="Welcome to VinAI — your digital sommelier. How may I enrich your wine experience today?";

// Auto-listen / VAD controls
let autoMode=false, capturing=false, speechStarted=false, silenceMs=0, speechMs=0;
const VAD_START=0.02, VAD_STOP=0.012, VAD_MIN_MS=600, VAD_SILENCE_MS=900;

function msg(role,txt){
  const d=document.createElement('div'); d.className='msg '+(role==='bot'?'b':'u');
  d.innerHTML='<div class="meta">'+(role==='bot'?'Bot':'You')+'</div>'+txt;
  chat.appendChild(d); chat.scrollTop=chat.scrollHeight;
}
function heardMsg(t){ const d=document.createElement('div'); d.className='heard'; d.textContent=t||'(no speech detected)'; heard.prepend(d); }

async function listMics(){
  const devs=await navigator.mediaDevices.enumerateDevices();
  micSel.innerHTML='';
  devs.filter(d=>d.kind==='audioinput').forEach(d=>{
    const o=document.createElement('option'); o.value=d.deviceId; o.textContent=d.label||'Microphone'; micSel.appendChild(o);
  });
}
async function setMic(id){
  if(stream){ try{stream.getTracks().forEach(t=>t.stop());}catch(_){ } }
  if(!audioCtx) audioCtx=new(window.AudioContext||window.webkitAudioContext)();
  if(audioCtx.state==='suspended'){ try{ await audioCtx.resume(); }catch(_){ } }
  stream=await navigator.mediaDevices.getUserMedia({
    audio:{ deviceId: id?{exact:id}:undefined, channelCount:1, noiseSuppression:true, echoCancellation:true, autoGainControl:true }
  });
  source=audioCtx.createMediaStreamSource(stream);
  analyser=audioCtx.createAnalyser(); analyser.fftSize=512; source.connect(analyser);
  const data=new Uint8Array(analyser.frequencyBinCount);
  (function tick(){
    analyser.getByteTimeDomainData(data);
    let s=0; for(let i=0;i<data.length;i++){ const v=(data[i]-128)/128; s+=v*v; }
    const rms=Math.sqrt(s/data.length); meter.style.width=Math.min(100, rms*200)+'%';
    raf=requestAnimationFrame(tick);
  })();
}
async function ensure(){ if(!stream){ await setMic(micSel.value||undefined); } }

function float32ToWav(float32,rate=16000){
  const len=float32.length; const buf=new ArrayBuffer(44+len*2); const view=new DataView(buf);
  const w=(o,s)=>{for(let i=0;i<s.length;i++) view.setUint8(o+i, s.charCodeAt(i));};
  let p=0; w(p,'RIFF'); p+=4; view.setUint32(p,36+len*2,true); p+=4;
  w(p,'WAVE'); p+=4; w(p,'fmt '); p+=4; view.setUint32(p,16,true); p+=4;
  view.setUint16(p,1,true); p+=2; view.setUint16(p,1,true); p+=2;
  view.setUint32(p,rate,true); p+=4; view.setUint32(p,rate*2,true); p+=4;
  view.setUint16(p,2,true); p+=2; view.setUint16(p,16,true); p+=2;
  w(p,'data'); p+=4; view.setUint32(p,len*2,true); p+=4;
  const pcm=new Int16Array(buf,44);
  for(let i=0;i<len;i++){ let s=Math.max(-1,Math.min(1,float32[i])); pcm[i]= s<0 ? s*0x8000 : s*0x7fff; }
  return new Blob([buf],{type:'audio/wav'});
}
function mergeAndProcess(buffersIn){
  if(!buffersIn.length) return null;
  const merged=new Float32Array(buffersIn.reduce((a,b)=>a+b.length,0));
  let o=0; for(const b of buffersIn){ merged.set(b,o); o+=b.length; }
  let peak=0; for(let i=0;i<merged.length;i++){ const a=Math.abs(merged[i]); if(a>peak) peak=a; }
  let g = peak>0 ? (0.98/peak) : 1.0; if(g<1) g=1; if(g>12) g=12;
  const boost=new Float32Array(merged.length); for(let i=0;i<merged.length;i++) boost[i]=merged[i]*g;
  const sr=audioCtx.sampleRate||44100, dr=16000, ratio=sr/dr, len=Math.max(1,Math.round(boost.length/ratio));
  const out=new Float32Array(len);
  for(let i=0;i<len;i++){ const sp=i*ratio, i0=Math.floor(sp), i1=Math.min(i0+1,boost.length-1), t=sp-i0; out[i]=(1-t)*boost[i0]+t*boost[i1]; }
  const minSamples=Math.floor(0.3*dr);
  if(out.length<minSamples){ const ext=new Float32Array(minSamples); ext.set(out); return float32ToWav(ext,dr); }
  return float32ToWav(out,dr);
}
function stopCaptureAndBuild(){
  if(!capturing) return null;
  capturing=false;
  if(proc){ try{proc.disconnect(); source.disconnect(proc);}catch(_){ } proc=null; }
  return mergeAndProcess(buffers);
}

async function stt(blob){
  const fd=new FormData(); fd.append('audio',blob,'speech.wav'); fd.append('language', lang.value);
  const r=await fetch('/api/stt',{method:'POST',body:fd});
  const j=await r.json(); return (j.text||'').trim();
}
async function tts(text){
  const r=await fetch('/api/tts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});
  if(!r.ok) return;
  const b=await r.blob();
  return new Promise((resolve)=>{
    player.src=URL.createObjectURL(b);
    const onEnded=()=>{ player.removeEventListener('ended',onEnded); resolve(); };
    player.addEventListener('ended', onEnded);
    player.play().catch(()=>resolve());
  });
}

// --- Continuous ask(): re-arms auto-listen after every answer ---
async function ask(q){
  if (capturing) stopCaptureAndBuild();
  const r = await fetch('/api/chat',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({message:q,domain:domain.value})
  });
  const j = await r.json();
  const a = j.reply || '(no reply)';
  msg('bot', a);
  await tts(a);
  await new Promise(res => setTimeout(res, 200));
  msg('bot','I am listening…');
  await ensure();
  startCapture(true);
}

/* Manual capture (Hold to talk) */
push.onmousedown=async()=>{
  await ensure();
  startCapture(false);
  try{ player.muted=true; player.pause(); }catch(_){}
};
['mouseup','mouseleave','touchend'].forEach(ev=>{
  push.addEventListener(ev,async()=>{
    if(!capturing) return;
    const wav=stopCaptureAndBuild();
    try{ player.muted=false; }catch(_){}
    if(!wav) return;
    const t=await stt(wav); heardMsg(t);
    if(t){ msg('user',t); await ask(t); }
  });
});

/* Auto-listen (after greeting) with VAD */
function startCapture(isAuto){
  if(capturing) return;
  autoMode = !!isAuto;
  buffers=[]; speechStarted=false; silenceMs=0; speechMs=0;
  capturing=true;

  proc=audioCtx.createScriptProcessor(4096,1,1);
  proc.onaudioprocess=e=>{
    const chan=e.inputBuffer.getChannelData(0);
    buffers.push(new Float32Array(chan));

    let s=0; for(let i=0;i<chan.length;i++){ s += chan[i]*chan[i]; }
    const rms=Math.sqrt(s/chan.length);
    const ms = 1000*chan.length/(audioCtx.sampleRate||44100);

    if(rms>=VAD_START){ speechStarted=true; silenceMs=0; speechMs+=ms; }
    else if(speechStarted && rms<VAD_STOP){ silenceMs += ms; }

    if(autoMode && speechStarted && speechMs>=VAD_MIN_MS && silenceMs>=VAD_SILENCE_MS){
      autoMode=false;
      const wav=stopCaptureAndBuild();
      (async()=>{
        const t=await stt(wav); heardMsg(t);
        if(t){ msg('user',t); await ask(t); }
      })();
    }
  };
  source.connect(proc); proc.connect(audioCtx.destination);
}

/* Start overlay: greeting → auto-listen */
startBtn.onclick = async () => {
  try {
    try { await navigator.mediaDevices.getUserMedia({audio:true}); } catch(_){}
    await listMics();
    await setMic(micSel.value||undefined);

    msg('bot', GREETING);
    await tts(GREETING);

    overlay.style.display = 'none';
    msg('bot','I am listening… Ask your question.');
    startCapture(true);
  } catch(e){
    console.error(e);
  }
};

/* “Enable voice” just (re)initializes mic */
enable.onclick=async()=>{
  await navigator.mediaDevices.getUserMedia({audio:true});
  await listMics(); await setMic(micSel.value||undefined);
  msg('bot','Mic ready. Hold the 🎙️ button and speak. Make sure the green bar moves while talking.');
};

window.onload=async()=>{ 
  await listMics(); 
  msg('bot','Click “Start VinAI” to hear your greeting and enable audio. Or visit the camera scanner: /scan');
};
</script>
</body></html>
"""

# --- SCAN PAGE (camera barcode/QR with AUTO-SPEAK) ---
SCAN_HTML = r"""
<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>VinAI — Scan Bottle</title>
<style>
body{background:#0b0b0c;color:#e6e6e6;font-family:system-ui;margin:0}
.wrap{max-width:900px;margin:auto;padding:16px}
.card{background:#141418;border:1px solid #2a2a33;border-radius:12px;padding:16px;margin-top:12px}
.row{display:flex;gap:8px;flex-wrap:wrap}
button,input{padding:10px;border-radius:8px;border:1px solid #2c2c33;background:#141418;color:#e6e6e6}
h2{margin:8px 0}
small{opacity:.7}
.videoWrap{position:relative}
video{width:100%;border-radius:12px;border:1px solid #2a2a33;background:#000}
.overlay{position:absolute;inset:0;border:2px dashed #4aa3ff;border-radius:12px;pointer-events:none;box-shadow:0 0 0 9999px rgba(0,0,0,.35) inset}
.kv{display:grid;grid-template-columns:140px 1fr;gap:6px 12px}
.kv div{padding:4px 0;border-bottom:1px solid #242430}
a{color:#9ad1ff}
.bad{color:#ff9aa3}
.good{color:#9af0b0}
</style></head><body>
<div class="wrap">
  <div class="row" style="justify-content:space-between;align-items:center">
    <h2>📷 Scan a bottle</h2>
    <div><a href="/">← Back to VinAI</a></div>
  </div>
  <div class="card">
    <div class="videoWrap">
      <video id="cam" playsinline></video>
      <div class="overlay"></div>
    </div>
    <div class="row" style="margin-top:8px">
      <button id="start">Start Camera</button>
      <button id="stop">Stop</button>
      <input id="manual" placeholder="Enter EAN/UPC/QR" style="flex:1" />
      <button id="go">Lookup</button>
    </div>
    <small id="hint">Tip: Aim at the barcode or QR; move closer until it fills the guide.</small>
  </div>

  <div class="card" id="result" style="display:none">
    <h3 id="title"></h3>
    <div class="kv">
      <div>EAN</div><div id="r_ean"></div>
      <div>Region</div><div id="r_region"></div>
      <div>Grapes</div><div id="r_grapes"></div>
      <div>Style</div><div id="r_style"></div>
      <div>ABV</div><div id="r_abv"></div>
      <div>Sweetness</div><div id="r_sweetness"></div>
      <div>Tasting</div><div id="r_tasting"></div>
      <div>Serve</div><div id="r_temp"></div>
      <div>Decant</div><div id="r_decant"></div>
      <div>Food</div><div id="r_food"></div>
      <div>Price</div><div id="r_price"></div>
    </div>
  </div>

  <div class="card" id="status" style="display:none"></div>
</div>

<script>
const cam=document.getElementById('cam');
const startBtn=document.getElementById('start');
const stopBtn=document.getElementById('stop');
const manual=document.getElementById('manual');
const go=document.getElementById('go');
const statusBox=document.getElementById('status');
const result=document.getElementById('result');

const title=document.getElementById('title');
const r_ean=document.getElementById('r_ean');
const r_region=document.getElementById('r_region');
const r_grapes=document.getElementById('r_grapes');
const r_style=document.getElementById('r_style');
const r_abv=document.getElementById('r_abv');
const r_sweetness=document.getElementById('r_sweetness');
const r_tasting=document.getElementById('r_tasting');
const r_temp=document.getElementById('r_temp');
const r_decant=document.getElementById('r_decant');
const r_food=document.getElementById('r_food');
const r_price=document.getElementById('r_price');

let stream=null, scanning=false, lastCode="", lastSpokenCode="", speaking=false;

function showStatus(txt, ok=false){
  statusBox.style.display='block';
  statusBox.className='card';
  statusBox.innerHTML = ok ? `<span class="good">${txt}</span>` : `<span class="bad">${txt}</span>`;
}

function fill(data){
  const w = data.wine;
  const name = `${w.winery||''} ${w.cuvee||''} ${w.vintage && w.vintage.toLowerCase()!=='nv' ? w.vintage : ''}`.trim();
  title.textContent = name || 'Wine';
  r_ean.textContent = w.ean||'';
  r_region.textContent = w.region||'';
  r_grapes.textContent = w.grapes||'';
  r_style.textContent = w.style||'';
  r_abv.textContent = w.abv||'';
  r_sweetness.textContent = w.sweetness||'';
  r_tasting.textContent = w.tasting||'';
  r_temp.textContent = w.serving_temp||'';
  r_decant.textContent = w.decant||'';
  r_food.textContent = w.food_pairings||'';
  r_price.textContent = w.retail_price||'';
  result.style.display='block';
}

async function speak(text){
  if(!text) return;
  try{
    const r = await fetch('/api/tts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text})});
    if(!r.ok) return;
    const b = await r.blob();
    const audio = new Audio(URL.createObjectURL(b));
    speaking = true;
    await audio.play().catch(()=>{});
    audio.onended = ()=>{ speaking = false; };
  }catch(e){ speaking=false; }
}

async function lookup(code){
  if(!code) return;
  try{
    const r = await fetch('/api/lookup?code='+encodeURIComponent(code));
    const j = await r.json();
    if(j.found){
      fill(j);
      showStatus('Bottle recognized ✔', true);

      // AUTO-SPEAK once per new detection
      if (code !== lastSpokenCode && !speaking){
        lastSpokenCode = code;
        await speak(j.brief || "");
      }
    }else{
      showStatus('Not found. Try manual search or add to database.', false);
    }
  }catch(e){
    showStatus('Lookup error: '+e, false);
  }
}

async function startCam(){
  if(stream){ stopCam(); }
  try{
    stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment'}});
    cam.srcObject = stream;
    await cam.play();
    scanning=true;
    scanLoop();
    showStatus('Camera started. Aim at barcode/QR…', true);
  }catch(e){
    showStatus('Camera error: '+e, false);
  }
}
function stopCam(){
  scanning=false;
  if(stream){ stream.getTracks().forEach(t=>t.stop()); }
  stream=null;
}

async function scanLoop(){
  if(!scanning) return;
  if('BarcodeDetector' in window){
    try{
      const det = new BarcodeDetector({formats:['ean_13','upc_a','qr_code','code_128']});
      const codes = await det.detect(cam);
      if(codes.length){
        const value = codes[0].rawValue;
        if(value && value!==lastCode){
          lastCode = value;
          await lookup(value);
        }
      }
    }catch(e){ /* ignore frame errors */ }
  }else{
    showStatus('BarcodeDetector not supported. Use manual EAN/QR input.', false);
  }
  requestAnimationFrame(scanLoop);
}

startBtn.onclick = startCam;
stopBtn.onclick = stopCam;
go.onclick = ()=> lookup(manual.value.trim());
</script>
</body></html>
"""

# --- Routes ---
@app.get("/")
def index():
    return INDEX_HTML

@app.get("/scan")
def scan_page():
    return SCAN_HTML

@app.post("/api/chat")
def chat_api():
    d = request.get_json(force=True, silent=True) or {}
    q = (d.get("message") or "").strip()
    dom = (d.get("domain") or "general").strip().lower()
    if not q:
        return jsonify({"reply": "Please say something."})
    sys = WINE_PROMPT if dom == "wine" else DEFAULT_PROMPT
    r = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role":"system","content":sys},{"role":"user","content":q}]
    )
    return jsonify({"reply": r.choices[0].message.content})

@app.get("/api/lookup")
def api_lookup():
    code = (request.args.get("code") or "").strip()
    if not code:
        return jsonify({"found": False, "error":"no code"})
    w = get_wine_by_ean(code)
    if not w:
        return jsonify({"found": False})
    brief = wine_brief_text(w)
    return jsonify({"found": True, "wine": w, "brief": brief})

@app.post("/api/stt")
def stt_api():
    if "audio" not in request.files:
        return jsonify({"error":"no audio provided"}), 400
    f = request.files["audio"]
    lang = request.form.get("language","en")
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
        f.save(tmp.name)
        path = tmp.name
    size = os.path.getsize(path)
    print("STT file:", path, "size:", size)
    try:
        if size < 20000:
            return jsonify({"text": ""})
        with open(path, "rb") as fp:
            tr = client.audio.transcriptions.create(model="whisper-1", file=fp, language=lang)
        return jsonify({"text": tr.text})
    finally:
        try: os.remove(path)
        except Exception: pass

@app.post("/api/tts")
def tts_api():
    data = request.get_json(force=True, silent=True) or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"error":"no text"}), 400
    try:
        model = os.getenv("TTS_MODEL", "tts-1")
        voice = os.getenv("TTS_VOICE", "alloy")

        try:
            resp = client.audio.speech.create(model=model, voice=voice, input=text)
        except TypeError:
            resp = client.audio.speech.create(model=model, voice=voice, input=text, response_format="mp3")

        audio_bytes = getattr(resp, "content", None)
        if audio_bytes is None:
            audio_bytes = getattr(resp, "audio", None)
        if isinstance(audio_bytes, str):
            audio_bytes = audio_bytes.encode("latin1")
        if not audio_bytes:
            return jsonify({"error":"empty audio"}), 500

        return send_file(BytesIO(audio_bytes), mimetype="audio/mpeg", as_attachment=False, download_name="speech.mp3")
    except Exception as e:
        import traceback; traceback.print_exc()
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 3000)))
