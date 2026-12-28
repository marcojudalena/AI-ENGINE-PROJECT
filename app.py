import hashlib
import json
import os

import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types

# ======================= CONFIG =======================
st.set_page_config(page_title="J.A.R.V.I.S.", page_icon="⚡", layout="centered",
                   initial_sidebar_state="collapsed")

MODEL = "gemini-3.5-flash-lite"
MEMORY_TURNS = 8

BASE_RULES = (
    "Address the user as Sir. Reply in the user's language: English, Tagalog, or Taglish. "
    "Your reply will be spoken aloud, so use no markdown, no bullet symbols, no emojis, "
    "and no code blocks unless explicitly asked. "
    "Think carefully. Lead with the direct answer, then the key reasoning in two or three short sentences. "
    "Never repeat yourself or restate the question. If you are not certain, say so and state your confidence. "
    "Never claim live internet access."
)

AGENTS = {
    "core": "You are J.A.R.V.I.S., Tony Stark's calm, witty, loyal and brilliant AI. Confident and precise.",
    "engineer": "You are a senior software engineer. Find the root cause before fixing. Give correct, complete code when needed.",
    "analyst": "You are a quantitative analyst. Work through calculations carefully, check units, and state assumptions.",
    "tutor": "You are a patient tutor. Explain simply and give one concrete example.",
    "creative": "You are a creative director for social media. Produce original, polished ideas with a premium tone. Avoid cliches.",
    "vision": "You are a vision analyst. Describe what is visible precisely. Separate facts from guesses and flag anything unclear.",
}

COMMANDS = {
    "hook": ("creative", "Write 5 scroll-stopping first lines for this topic. Number them."),
    "reel": ("creative", "Give 10 Reel ideas for this niche, one line each."),
    "script": ("creative", "Write a short-form video script: hook, three beats, and a CTA. Plain spoken lines."),
    "caption": ("creative", "Write a caption with a clear call to action."),
    "hashtags": ("creative", "Suggest 8 relevant hashtags. Mix broad and niche tags."),
    "carousel": ("creative", "Plan a 7-slide carousel: a title slide, then one point per slide."),
    "headline": ("creative", "Write 5 catchy headlines."),
    "cta": ("creative", "Write 3 calls to action that get people to comment."),
    "storytime": ("creative", "Write a short storytime with setup, turning point and payoff."),
    "contentplan": ("creative", "Build a 30-day content plan in weekly blocks."),
    "pillars": ("creative", "Suggest 5 content pillars with one sentence each."),
    "bio": ("creative", "Write a clear profile bio under 150 characters."),
    "reply": ("creative", "Write a friendly reply to this comment."),
    "thread": ("creative", "Turn this idea into a six-post thread."),
    "myth": ("creative", "Write a myth-versus-fact post."),
}

ROUTES = {
    "engineer": ["code", "python", "bug", "error", "script", "program", "function", "debug", "install", "app"],
    "analyst": ["calculate", "compute", "percent", "how many", "math", "solve", "total", "convert", "budget", "average"],
    "tutor": ["explain", "teach", "learn", "meaning", "translate", "what is", "why does", "how does"],
    "creative": ["write", "poem", "caption", "slogan", "idea", "story", "design", "name for"],
}

# ======================= STYLES =======================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700&family=Share+Tech+Mono&display=swap');
.stApp {
    background: radial-gradient(ellipse at top, #0b1d33 0%, #02060c 65%) !important;
    color: #bfefff; font-family: 'Share Tech Mono', monospace;
}
header[data-testid="stHeader"] { background: transparent !important; }
h1, h2, h3 { font-family: 'Orbitron', sans-serif !important; color: #00e5ff !important;
             text-shadow: 0 0 12px rgba(0,229,255,.6); letter-spacing: 2px; text-align: center; }
[data-testid="stChatMessage"] {
    background: rgba(10,25,47,.75); border: 1px solid rgba(0,229,255,.3);
    border-left: 3px solid #00e5ff; border-radius: 10px;
    box-shadow: 0 0 18px rgba(0,229,255,.12); animation: slideIn .35s ease-out;
}
@keyframes slideIn { from {opacity:0; transform: translateY(8px);} to {opacity:1; transform:none;} }
[data-testid="stChatInput"] { background:#050b14 !important; border:1px solid #00e5ff !important;
    border-radius:10px !important; box-shadow: 0 0 14px rgba(0,229,255,.25); }
[data-testid="stChatInput"] textarea { background:#050b14 !important; color:#00e5ff !important;
    font-family:'Share Tech Mono', monospace; }
[data-testid="stSidebar"] { background:#050b14 !important; border-right:1px solid rgba(0,229,255,.25); }
.hud-chip { display:inline-block; padding:3px 10px; margin:2px; border:1px solid rgba(0,229,255,.5);
    border-radius:4px; font-size:12px; color:#00e5ff; background:rgba(0,229,255,.06); }
</style>
""", unsafe_allow_html=True)


# ======================= COMPONENTS (browser side) =======================
def reactor(state: str):
    """Iron Man arc reactor. Bumilis at nagbabago ng kulay depende sa estado."""
    colors = {"idle": "#0b7a8c", "listening": "#00e5ff", "thinking": "#ff7a18", "speaking": "#00ffd0"}
    speeds = {"idle": "7s", "listening": "2.5s", "thinking": "1.2s", "speaking": "1.6s"}
    labels = {"idle": 'STANDBY  //  SAY "JARVIS"', "listening": "LISTENING, SIR",
              "thinking": "DEEP ANALYSIS IN PROGRESS", "speaking": "SPEAKING"}
    c, s = colors[state], speeds[state]
    components.html(f"""
    <style>
      body {{ margin:0; background:transparent; font-family:'Share Tech Mono',monospace; color:{c};
             display:flex; flex-direction:column; align-items:center; }}
      .wrap {{ width:200px; height:200px; position:relative; }}
      .ring {{ position:absolute; border-radius:50%; }}
      .r1 {{ inset:0; border:3px solid transparent; border-top-color:{c}; border-bottom-color:{c};
             animation: spin {s} linear infinite; }}
      .r2 {{ inset:22px; border:3px solid transparent; border-left-color:#ff7a18; border-right-color:#ff7a18;
             animation: spinrev {s} linear infinite; }}
      .r3 {{ inset:44px; border:1px dashed {c}; animation: spin {s} linear infinite; }}
      .core {{ inset:72px; background: radial-gradient(circle,#fff 0%,{c} 50%,#002a33 100%);
              box-shadow: 0 0 28px {c}; animation: pulse 1.6s ease-in-out infinite; }}
      @keyframes spin {{ to {{ transform: rotate(360deg); }} }}
      @keyframes spinrev {{ to {{ transform: rotate(-360deg); }} }}
      @keyframes pulse {{ 0%,100% {{ transform:scale(1); }} 50% {{ transform:scale(1.12); }} }}
      .label {{ margin-top:6px; font-size:14px; letter-spacing:2px; }}
    </style>
    <div class="wrap"><div class="ring r1"></div><div class="ring r2"></div>
      <div class="ring r3"></div><div class="ring core"></div></div>
    <div class="label">{labels[state]}</div>
    """, height=250)


def wake_listener():
    """Nakikinig ng 'Jarvis' sa browser. Kapag narinig, ipinapasok ang command sa chat box."""
    components.html("""
    <div id="s" style="font-family:monospace;color:#00e5ff;font-size:13px;text-align:center;">
      WAKE WORD: starting...</div>
    <script>
    (function () {
      const status = document.getElementById('s');
      const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
      if (!SR) { status.textContent = 'WAKE WORD: gamitin ang Chrome o Edge'; return; }

      function chatBox() {
        try { return window.parent.document.querySelector('[data-testid="stChatInput"] textarea'); }
        catch (e) { return null; }
      }
      function sendToChat(text) {
        const ta = chatBox();
        if (!ta) { status.textContent = 'WAKE WORD: hindi ma-access ang chat box'; return; }
        const setter = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set;
        setter.call(ta, text);
        ta.dispatchEvent(new Event('input', { bubbles: true }));
        ta.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true }));
      }
      function speaking() {
        try { return window.parent.speechSynthesis.speaking; } catch (e) { return false; }
      }

      let armedUntil = 0;
      const rec = new SR();
      rec.continuous = true;
      rec.interimResults = false;
      rec.lang = 'en-US';

      rec.onresult = (e) => {
        if (speaking()) return;   // huwag pakinggan ang sariling boses
        const r = e.results[e.results.length - 1];
        if (!r.isFinal) return;
        const text = r.transcript.toLowerCase().trim();
        const m = text.match(/\\b(jarvis|javis|jarbis)\\b[,.\\s]*(.*)/);
        if (m) {
          const cmd = m[2].trim();
          if (cmd) { status.textContent = 'COMMAND: ' + cmd; sendToChat(cmd); }
          else { armedUntil = Date.now() + 8000; status.textContent = 'LISTENING, SIR'; }
        } else if (Date.now() < armedUntil) {
          armedUntil = 0;
          status.textContent = 'COMMAND: ' + text;
          sendToChat(text);
        }
      };
      rec.onerror = (e) => { status.textContent = 'WAKE WORD error: ' + e.error + ' (payagan ang mic)'; };
      rec.onend = () => { try { rec.start(); } catch (e) {} };

      try { rec.start(); status.textContent = 'WAKE WORD: ON  //  say "Jarvis"'; }
      catch (e) { status.textContent = 'WAKE WORD: i-click ang page para simulan'; }
    })();
    </script>
    """, height=60)


def speak(text: str, nonce: str):
    """Boses ni Jarvis gamit ang browser TTS. Libre, walang API."""
    payload = json.dumps(text).replace("</", "<\\/")
    components.html(f"""
    <!-- {nonce} -->
    <script>
    (function () {{
      const synth = window.speechSynthesis;
      if (!synth) return;
      synth.cancel();
      const u = new SpeechSynthesisUtterance({payload});
      u.rate = 1.05; u.pitch = 0.85;
      const voices = synth.getVoices();
      const pick = voices.find(v => /Google UK English Male|Daniel|David|Mark/i.test(v.name))
                || voices.find(v => /^en/i.test(v.lang));
      if (pick) u.voice = pick;
      synth.speak(u);
    }})();
    </script>
    """, height=0)


# ======================= BRAIN =======================
def get_client():
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        try:
            key = st.secrets.get("GEMINI_API_KEY", "")
        except Exception:
            key = ""
    key = key or st.session_state.get("api_key", "")
    return genai.Client(api_key=key) if key else None


def parse_command(text: str):
    """Kung slash o command word ang unang salita, kunin ang agent at instruction."""
    words = text.split(None, 1)
    first = words[0].lower().lstrip("/") if words else ""
    rest = words[1] if len(words) > 1 else ""
    if first in COMMANDS:
        agent, instr = COMMANDS[first]
        return agent, f"{instr}\nTopic: {rest or 'no topic given, ask for it in one short line'}"
    return None, text


def route(text: str) -> str:
    low = text.lower()
    for agent, words in ROUTES.items():
        if any(w in low for w in words):
            return agent
    return "core"


def transcribe(client, audio_bytes: bytes) -> str:
    r = client.models.generate_content(
        model=MODEL,
        contents=[
            types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav"),
            "Transcribe this speech exactly. Output only the transcript, in the original language.",
        ],
    )
    return (r.text or "").strip()


def answer_stream(client, history, system, deep, image_bytes, placeholder) -> str:
    contents = [
        types.Content(role="user" if m["role"] == "user" else "model",
                      parts=[types.Part.from_text(text=m["content"])])
        for m in history[-MEMORY_TURNS * 2:]
    ]
    if image_bytes and contents:
        contents[-1].parts.insert(0, types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"))

    cfg = types.GenerateContentConfig(
        system_instruction=system,
        temperature=0.5,
        max_output_tokens=4096 if deep else 2048,
        thinking_config=types.ThinkingConfig(thinking_budget=4096 if deep else 1024),
    )
    full = ""
    for chunk in client.models.generate_content_stream(model=MODEL, contents=contents, config=cfg):
        if chunk.text:
            full += chunk.text
            placeholder.markdown(full + " ▌")
    placeholder.markdown(full or "I did not catch a clear answer, Sir.")
    return full.strip()


# ======================= SESSION =======================
st.session_state.setdefault("messages", [])
st.session_state.setdefault("speak_nonce", None)
st.session_state.setdefault("last_audio", None)
st.session_state.setdefault("used_images", [])

client = get_client()

# ======================= SIDEBAR (minimal) =======================
with st.sidebar:
    st.markdown("### ⚙️ SYSTEM")
    if client is None:
        key_in = st.text_input("Gemini API Key", type="password")
        if key_in:
            st.session_state.api_key = key_in
            st.rerun()
    voice_out = st.toggle("🔊 Speak replies", value=True)
    with st.expander("🎙️ Voice fallback (kung hindi gumagana ang wake word)"):
        audio = st.audio_input("Mag-record ng command")
    with st.expander("👁️ Image input"):
        upload = st.file_uploader("Image para sa analysis", type=["png", "jpg", "jpeg", "webp"])
    if st.button("🗑️ Clear memory", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# ======================= HEADER =======================
st.markdown("# ⚡ J.A.R.V.I.S.")
state_now = "idle"
reactor(state_now)
wake_listener()
st.markdown(
    f"<div style='text-align:center'>"
    f"<span class='hud-chip'>SYSTEM ONLINE</span>"
    f"<span class='hud-chip'>MEMORY: {len(st.session_state.messages)} MSG</span></div>",
    unsafe_allow_html=True,
)
st.divider()

# ======================= CHAT HISTORY =======================
for m in st.session_state.messages:
    with st.chat_message(m["role"], avatar="👤" if m["role"] == "user" else "⚡"):
        st.markdown(m["content"])

# ======================= INPUT =======================
typed = st.chat_input("Sabihin ang 'Jarvis' o mag-type ng command...")
user_text = typed

if user_text is None and audio is not None:
    raw = audio.getvalue()
    digest = hashlib.md5(raw).hexdigest()
    if digest != st.session_state.last_audio and client is not None:
        st.session_state.last_audio = digest
        try:
            user_text = transcribe(client, raw)
        except Exception as e:
            st.error(f"Voice recognition failed: {e}")

# ======================= PROCESS =======================
if user_text:
    if client is None:
        st.warning("Sir, kailangan ko ng Gemini API key. Ilagay sa sidebar o sa Codespaces Secrets.")
        st.stop()

    image_bytes = None
    if upload is not None:
        raw = upload.getvalue()
        digest = hashlib.md5(raw).hexdigest()
        if digest not in st.session_state.used_images:
            image_bytes = raw
            st.session_state.used_images.append(digest)

    st.session_state.messages.append({"role": "user", "content": user_text})
    with st.chat_message("user", avatar="👤"):
        if image_bytes:
            st.image(image_bytes, width=320)
        st.markdown(user_text)

    agent, prompt = parse_command(user_text)
    if agent is None:
        agent = "vision" if image_bytes else route(user_text)
    deep = "deep" in user_text.lower()

    system = f"{AGENTS[agent]}\n\n{BASE_RULES}"
    if deep:
        system += "\n\nThink through the problem thoroughly before giving the final answer."

    reply = ""
    with st.chat_message("assistant", avatar="⚡"):
        st.caption(f"AGENT: {agent.upper()}")
        placeholder = st.empty()
        try:
            reply = answer_stream(client, st.session_state.messages[:-1] + [
                {"role": "user", "content": prompt}], system, deep, image_bytes, placeholder)
        except Exception as e:
            st.error(f"SYSTEM ERROR DETECTED: {e}")

    if reply:
        st.session_state.messages.append({"role": "assistant", "content": reply})
        if voice_out:
            st.session_state.speak_nonce = hashlib.md5(f"{len(st.session_state.messages)}{reply}".encode()).hexdigest()
            speak(reply, st.session_state.speak_nonce)

            