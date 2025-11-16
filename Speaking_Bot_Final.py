# Speaking_Bot_Final.py
# ---------------------------------------------------------------
# Local voice chatbot (Firefox/Chrome): mic picker, VU meter, STT, TTS
# Requires: pip install flask openai python-dotenv
# key.env in same folder:
#   OPENAI_API_KEY=sk-...
#   TTS_MODEL=tts-1
#   TTS_VOICE=alloy
# ---------------------------------------------------------------

import os, tempfile
from io import BytesIO
from pathlib import Path
from flask import Flask, request, jsonify, send_file
from openai import OpenAI
from dotenv import load_dotenv

# --- ENV / CLIENT ---
DOTENV_PATH = Path(__file__).with_name("key.env")
load_dotenv(dotenv_path=DOTENV_PATH)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError("Please add OPENAI_API_KEY to key.env (OPENAI_API_KEY=sk-...)")

client = OpenAI(api_key=OPENAI_API_KEY)
app = Flask(__name__)

# --- Prompts ---
DEFAULT_PROMPT = "You are a helpful, concise assistant."
WINE_PROMPT = (
    "You are a wine expert. Keep replies short and practical.\n"
    "Offer 2–3 pairings with a one-line explanation."
)

# --- UI ---
INDEX_HTML = r"""
<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"/><meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>VinAI — Speaking Bot</title>
<style>
body{background:#0b0b0c;color:#e6e6e6;font-family:system-ui;margin:0}
.wrap{max-width:1000px;margin:auto;padding:20px}
.row{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:8px}
select,button,label{padding:10px;border-radius:8px;border:1px solid #2c2c33;background:#141418;color:#e6e6e6}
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
</style></head><body>
<div id="introOverlay">
  <div style="text-align:center">
    <div style="font-size:28px;margin-bottom:12px">🍷 VinAI</div>
    <button id="startVinAI">Start VinAI 🍷</button>
    <div id="subtitle">Click to enable audio and hear your personal greeting.</div>
  </div>
</div>

<div class="wrap">
  <h2>🎤 Speaking Bot</h2>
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
// VAD thresholds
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
  // Auto gain
  let peak=0; for(let i=0;i<merged.length;i++){ const a=Math.abs(merged[i]); if(a>peak) peak=a; }
  let g = peak>0 ? (0.98/peak) : 1.0; if(g<1) g=1; if(g>12) g=12;
  const boost=new Float32Array(merged.length); for(let i=0;i<merged.length;i++) boost[i]=merged[i]*g;
  // Resample -> 16k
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
// TTS that resolves when playback ends (so we can re-arm listening)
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
  // stop any capture just in case
  if (capturing) stopCaptureAndBuild();

  const r = await fetch('/api/chat',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({message:q,domain:domain.value})
  });
  const j = await r.json();
  const a = j.reply || '(no reply)';
  msg('bot', a);

  // speak the answer and wait until playback ends
  await tts(a);

  // small guard so we don't capture the audio tail
  await new Promise(res => setTimeout(res, 200));

  // re-arm auto listen for the next question
  msg('bot','I am listening…');
  await ensure();
  startCapture(true);
}

/* --------- Manual capture (Hold to talk) --------- */
push.onmousedown=async()=>{
  await ensure();
  startCapture(false); // manual mode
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

/* --------- Auto-listen (after greeting) with VAD --------- */
function startCapture(isAuto){
  if(capturing) return;
  autoMode = !!isAuto;
  buffers=[]; speechStarted=false; silenceMs=0; speechMs=0;
  capturing=true;

  proc=audioCtx.createScriptProcessor(4096,1,1);
  proc.onaudioprocess=e=>{
    const chan=e.inputBuffer.getChannelData(0);
    buffers.push(new Float32Array(chan));

    // VAD stats
    let s=0; for(let i=0;i<chan.length;i++){ s += chan[i]*chan[i]; }
    const rms=Math.sqrt(s/chan.length);
    const ms = 1000*chan.length/(audioCtx.sampleRate||44100);

    if(rms>=VAD_START){ speechStarted=true; silenceMs=0; speechMs+=ms; }
    else if(speechStarted && rms<VAD_STOP){ silenceMs += ms; }

    // Auto stop: enough speech + trailing silence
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
    startCapture(true); // auto mode with VAD
  } catch(e){
    console.error(e);
  }
};

/* Secondary: “Enable voice” just (re)initializes mic */
enable.onclick=async()=>{
  await navigator.mediaDevices.getUserMedia({audio:true});
  await listMics(); await setMic(micSel.value||undefined);
  msg('bot','Mic ready. Hold the 🎙️ button and speak. Make sure the green bar moves while talking.');
};

window.onload=async()=>{ 
  await listMics(); 
  msg('bot','Click “Start VinAI” to hear your greeting and enable audio.');
};
</script>
</body></html>
"""

# --- Routes ---
@app.get("/")
def index():
    return INDEX_HTML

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
