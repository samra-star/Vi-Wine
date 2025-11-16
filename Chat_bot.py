# app.py — super simple Flask + OpenAI chatbot (single file)
# ---------------------------------------------------------
# Quick start:
#   1) Python 3.10+
#   2) pip install -r requirements.txt   (or: pip install flask openai python-dotenv)
#   3) Create a .env file with:  OPENAI_API_KEY=sk-...yourkey...
#   4) python app.py   → open http://localhost:3000
#
# Optional: set SYSTEM_PROMPT in .env or use the built-in "wine" domain from the mini UI dropdown.

# Chat_bot.py
import os
from pathlib import Path
from flask import Flask, request, jsonify
from openai import OpenAI
from dotenv import load_dotenv

# -------- load env and init client --------
DOTENV_PATH = Path(__file__).with_name("key.env")   # ensure the file is named: key.env
load_dotenv(dotenv_path=DOTENV_PATH)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if not OPENAI_API_KEY:
    raise RuntimeError(f"OPENAI_API_KEY not found in {DOTENV_PATH.resolve()}")

client = OpenAI(api_key=OPENAI_API_KEY)

app = Flask(__name__)

# Default system behavior; you can override via .env (SYSTEM_PROMPT="...")
DEFAULT_SYSTEM_PROMPT = os.getenv(
    "SYSTEM_PROMPT",
    "You are a helpful, concise assistant. Answer clearly and politely.",
)

WINE_PROMPT = (
    "You are a wine expert. Keep replies short and practical.\n"
    "For pairings, offer 2–3 options with one-line why.\n"
    "If asked price/availability, say it varies by region/vintage and suggest local checks."
)

# --- Web UI (very small, inline HTML/JS) ---
INDEX_HTML = """
<!doctype html>
<html lang="en"><head><meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>Python Auto-Answer Chatbot</title>
<style>
  :root { font-family: system-ui, Arial, sans-serif; }
  body { margin:0; background:#0b0b0c; color:#e6e6e6; }
  .wrap { max-width:760px; margin:0 auto; padding:24px; }
  .card { background:#141418; border:1px solid #24242a; border-radius:14px; padding:16px; }
  .row { display:flex; gap:8px; margin:8px 0; }
  select, input, button { padding:12px; border-radius:10px; border:1px solid #2c2c33; background:#0f0f13; color:#e6e6e6; }
  input { flex:1; }
  button { cursor:pointer; }
  .messages { display:grid; gap:10px; margin-top:12px; }
  .msg { padding:10px 12px; border-radius:10px; white-space:pre-wrap; line-height:1.45 }
  .u { background:#1f2a44; border:1px solid #2a3a5c; }
  .b { background:#1d2b22; border:1px solid #2a3c2f; }
  .meta { font-size:12px; opacity:.7; margin-bottom:4px; }
</style></head>
<body><div class="wrap">
  <h1>Python Auto-Answer Chatbot</h1>
  <div class="card">
    <div class="row">
      <select id="domain"><option value="general">General</option><option value="wine">Wine expert</option></select>
      <input id="q" placeholder="Ask something…" />
      <button id="send">Send</button>
    </div>
    <div id="msgs" class="messages"></div>
  </div>
</div>
<script>
const q = document.getElementById('q');
const send = document.getElementById('send');
const msgs = document.getElementById('msgs');
const domain = document.getElementById('domain');

function add(role, text){
  const d = document.createElement('div');
  d.className = 'msg ' + (role==='user'?'u':'b');
  const who = role==='user'?'You':'Bot';
  d.innerHTML = `<div class="meta">${who}</div>${escape(text)}`;
  msgs.appendChild(d); msgs.scrollTop = msgs.scrollHeight;
}
function escape(s){return s.replace(/[&<>"]/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
async function go(){
  const text = q.value.trim(); if(!text) return; q.value=''; add('user', text); send.disabled=true;
  try{
    const r = await fetch('/api/chat', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({message:text, domain:domain.value})});
    const j = await r.json(); add('bot', j.reply || '(no reply)');
  }catch(e){ add('bot', 'Error: '+(e.message||'failed')); }
  finally{ send.disabled=false; q.focus(); }
}
send.addEventListener('click', go);
q.addEventListener('keydown', e=>{ if(e.key==='Enter') go(); });
</script>
</body></html>
"""

@app.get("/")
def index():
    return INDEX_HTML

@app.post("/api/chat")
def chat():
    data = request.get_json(force=True, silent=True) or {}
    user_msg = (data.get("message") or "").strip()
    domain = (data.get("domain") or "general").strip().lower()

    if not user_msg:
        return jsonify({"reply": "Please type a question."})

    system_prompt = WINE_PROMPT if domain == "wine" else DEFAULT_SYSTEM_PROMPT

    try:
        resp = client.chat.completions.create(
            model="gpt-4o-mini",  # fast & affordable; change if you prefer
            temperature=0.2,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
        )
        reply = resp.choices[0].message.content
        return jsonify({"reply": reply})
    except Exception as e:
        return jsonify({"reply": f"Error: {e}"}), 500

if __name__ == "__main__":
    port = int(os.getenv("PORT", 3000))
    app.run(host="0.0.0.0", port=port, debug=False)


"""
# requirements.txt (optional convenience)
# --------------------------------------
# Flask>=3.0
# openai>=1.40
# python-dotenv>=1.0
"""
