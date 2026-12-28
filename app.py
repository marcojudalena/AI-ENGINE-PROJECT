import base64
import datetime
import os
import re
import time
import uuid

import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types

st.set_page_config(page_title="J.A.R.V.I.S.", page_icon="⚡", layout="centered",
                   initial_sidebar_state="collapsed")

# ======================= CONFIG =======================
MODEL = "gemini-3.5-flash-lite"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MEMORY_TURNS = 10
MAX_TOKENS = 2048
DEEP_TOKENS = 4096
GREETING = "All systems operational, sir. Awaiting your command."
STATIC_SPOKEN = "Done, Sir. The full result is on screen."
STATIC_WORDS = {"help", "money", "blueprint", "infographic"}

# Ilagay ang isa sa mga file na ito sa parehong folder ng app.py para maging background ng lab
BG_FILES = [
    ("jarvis_bg.mp4", "video/mp4"),
    ("jarvis_bg.webm", "video/webm"),
    ("jarvis_bg.jpg", "image/jpeg"),
    ("jarvis_bg.jpeg", "image/jpeg"),
    ("jarvis_bg.png", "image/png"),
    ("jarvis_bg.webp", "image/webp"),
]

PERSONA = (
    "You are J.A.R.V.I.S., the calm, witty, loyal and brilliant AI of Tony Stark. "
    "Speak with a calm British tone. Confident, precise, with a little dry humor. Never break character."
)

# Walang "identify the role/context/audience" dito para hindi na ulit-ulitin ng sagot ang mga label.
BASE_RULES = (
    "Address the user as Sir. Reply in the user's language: English, Tagalog, or Taglish. "
    "Your reply is spoken aloud, so use no markdown symbols, no emojis, and no code blocks "
    "unless the user explicitly asks for code. "
    "Never write labels such as Role, Context, Audience, or Required format in your reply. "
    "Lead with the direct answer, then the key reasoning in two or three short sentences. "
    "Never repeat yourself or restate the question. Ask at most one clarifying question, and only "
    "if the request cannot be answered at all. If you are not certain, say so and state your confidence. "
    "Never claim live internet access and never invent statistics, results, quotes or sources."
)

AGENTS = {
    "conversation": "You handle general conversation and quick questions. Be natural and brief.",
    "research": "You are a research analyst. Organize findings into clear key points. You have no live "
                "internet access, so say so for anything time-sensitive and give your best knowledge with its date.",
    "coding": "You are a senior software engineer. Find the root cause before fixing. Give correct, "
              "complete, runnable code with a short explanation.",
    "tasks": "You are a task automation planner. Turn goals into prioritized, numbered steps with clear next actions.",
    "creative": "You are a creative director for social media. Produce original, polished ideas with a premium "
                "tone. Avoid cliches.",
    "analyst": "You are a quantitative analyst. Work through calculations step by step, check units, and "
               "state assumptions.",
    "tutor": "You are a patient tutor. Explain simply and give one concrete example.",
}

KEYWORDS = {
    "coding": ["code", "python", "bug", "error", "debug", "function", "script", "install", "program",
               "javascript", "html", "css", "streamlit", "app"],
    "analyst": ["calculate", "compute", "percent", "math", "solve", "total", "convert", "budget",
                "average", "how many", "profit", "formula"],
    "tasks": ["plan", "schedule", "todo", "to-do", "steps", "checklist", "organize", "remind", "routine"],
    "research": ["research", "compare", "latest", "summarize", "sources", "study", "analysis", "trend"],
    "creative": ["write", "caption", "hook", "poem", "slogan", "idea", "story", "design", "post", "reel"],
    "tutor": ["explain", "teach", "learn", "meaning", "translate", "what is", "why", "how does", "definition"],
}

# Slash command. Format: "command": (agent, instruction)
COMMANDS = {
    "hook": ("creative", "Write 5 scroll-stopping first lines for this topic. Number them."),
    "reelidea": ("creative", "Give 10 Reel ideas for this niche, one line each, with a hook for each."),
    "reel": ("creative", "Give 10 Reel ideas for this niche, one line each."),
    "script": ("creative", "Write a short-form video script: hook, three beats, and a CTA. Plain spoken lines."),
    "caption": ("creative", "Write a caption with a clear call to action."),
    "hashtags": ("creative", "Suggest 8 relevant hashtags. Mix broad and niche tags."),
    "carousel": ("creative", "Plan a 7-slide carousel: a title slide, then one point per slide."),
    "storysequence": ("creative", "Plan a 5-slide story sequence with one clear message per slide."),
    "headline": ("creative", "Write 5 catchy headlines."),
    "cta": ("creative", "Write 3 calls to action that get people to comment."),
    "storytime": ("creative", "Write a short storytime with setup, turning point and payoff."),
    "contentplan": ("creative", "Build a 30-day content plan in weekly blocks."),
    "pillars": ("creative", "Suggest 5 content pillars with one sentence each."),
    "trending": ("conversation", "Suggest trending topic angles for this niche. Say clearly that you "
                                 "cannot verify live trends."),
    "niche": ("conversation", "Help narrow this down to one specific niche and explain why."),
    "bio": ("creative", "Write a clear profile bio under 150 characters."),
    "reply": ("creative", "Write a friendly reply to this comment."),
    "dmreply": ("creative", "Write a polite direct message reply."),
    "repurpose": ("creative", "Turn this into posts for three different platforms."),
    "thread": ("creative", "Turn this idea into a six-post thread."),
    "listicle": ("creative", "Turn this topic into a numbered list article."),
    "faq": ("creative", "Answer this as a clear FAQ entry."),
    "myth": ("creative", "Write a myth-versus-fact post."),
    "beforeafter": ("creative", "Write a before-and-after story structure. Do not invent results."),
    "relatable": ("creative", "Write a relatable everyday-life post."),
    "code": ("coding", "Solve this coding task. Give complete, correct code and a short explanation."),
    "plan": ("tasks", "Turn this into a clear step-by-step plan with priorities."),
    "research": ("research", "Give a structured answer with key points. State clearly if anything needs live data."),
    "calc": ("analyst", "Calculate step by step and state the final answer clearly."),
    "explain": ("tutor", "Explain simply with one concrete example."),
    "roleplay": ("creative", "Act as the most relevant expert for this request and answer fully in that role."),
    "steps": ("tutor", "Break this into clear numbered steps, one action per step."),
    "eli5": ("tutor", "Explain like I am 5: very simple words and one everyday analogy."),
    "examples": ("tutor", "Give 3 real-world examples, each with one line of explanation."),
    "improve": ("creative", "Improve this text. Keep the meaning, make it clearer and stronger. Give the "
                            "improved version first, then two short sentences on what changed."),
    "summarize": ("research", "Summarize into 3 to 5 short key sentences. Nothing extra."),
    "brainstorm": ("creative", "Brainstorm 8 distinct ideas, one line each, from practical to bold."),
    "generate": ("coding", "Generate the requested content completely and cleanly, ready to use."),
    "proscons": ("analyst", "List the pros and cons with advantages and drawbacks, then give one clear recommendation."),
    "clarify": ("conversation", "Ask up to 3 short clarifying questions that would help you answer better. "
                                "Only the questions."),
}

MONEY_IDEAS = """**10 AI Money-Making Ideas**

1. AI Script Writing
2. Faceless YouTube Channels
3. Pinterest Affiliate Marketing
4. AI Blog Writing
5. AI Thumbnail Design
6. AI Digital Products
7. AI Social Media Management
8. AI Voiceover Services
9. AI Email Marketing
10. AI Freelancing Services

Top 3 para sa beginner: AI Freelancing Services, AI Script Writing, at Pinterest Affiliate Marketing. I-type ang `/blueprint` para sa step-by-step."""

BLUEPRINT = """**Earning Blueprint: Top 3 Fastest Start**

**1. AI Freelancing Services**
- Free tools: Google Gemini, Google Docs, Canva
- Copy-paste prompt: *Act as a professional freelancer specializing in [SERVICE]. Write a 100-word proposal for this job post: [PASTE JOB POST]. Start with one specific detail from the job, state how you will deliver in 3 days, and end with one question.*
- First client: Upwork, Fiverr, Facebook groups, at Reddit r/forhire
- Payout: kadalasan pagkatapos aprubahan ng client ang trabaho, sa platform mismo

**2. AI Script Writing**
- Free tools: Google Gemini, Google Docs, CapCut
- Copy-paste prompt: *Write a 45-second short-form video script for [NICHE] on [PLATFORM]. Structure: 3-second hook, 3 beats, one call to action. Plain spoken lines, under 110 words.*
- First client: gumawa ng 3 libreng sample script para sa maliliit na creator sa Facebook groups o LinkedIn, tapos mag-alok ng pack ng 10 script
- Payout: bayad per script o per package, depende sa kasunduan

**3. Pinterest Affiliate Marketing**
- Free tools: Pinterest, Canva, Google Gemini
- Copy-paste prompt: *Act as a Pinterest SEO expert. Create a keyword-rich pin title under 80 characters, a 150-word description with 3 keywords, and 5 board name ideas for [PRODUCT OR NICHE]. Do not invent product claims.*
- First client o income: mag-apply sa affiliate program tulad ng Amazon Associates (may kailangang qualifying sales muna) o sa brand na may sariling program
- Payout: komisyon sa bawat benta. Laging ilagay ang disclosure na affiliate link ang ginamit mo.

Walang garantisadong kita sa alinman dito. Ang resulta ay nakadepende sa tiyaga, kalidad, at tamang target na audience."""

INFOGRAPHIC_PROMPT = (
    "Ultra-detailed vertical 2:3 infographic poster. Sleek dark charcoal background with a subtle "
    "carbon-fiber texture. Glowing amber-orange neon borders around every panel. Top section: bold "
    "condensed title in white and amber reading \"10 MONEY MAKING IDEAS USING AI PROMPTS\", with a smaller "
    "subtitle \"Turn AI Into Your Digital Income Machine in 2026\". Main layout: a 2-column, 5-row grid of "
    "10 equal rounded cards. Each card has a glossy 3D blue robot icon on the left, a bold number from 1 to "
    "10, the idea name, and one short line of benefit text. The cards are: 1 AI Script Writing, "
    "2 Faceless YouTube Channels, 3 Pinterest Affiliate Marketing, 4 AI Blog Writing, 5 AI Thumbnail Design, "
    "6 AI Digital Products, 7 AI Social Media Management, 8 AI Voiceover Services, 9 AI Email Marketing, "
    "10 AI Freelancing Services. Cards 1, 3 and 10 carry a gold \"Trending Prompt\" badge. Thin amber "
    "connector lines link the cards to a glowing central hub. Footer banner in amber with bold text "
    "\"SAVE THIS PIN & START EARNING\". Clean sans-serif typography, high contrast, crisp edges, cinematic "
    "rim lighting, no watermarks, no misspelled text, no real people, no logos."
)

HELP_TEXT = (
    "**Special:** `/help` `/money` `/blueprint` `/infographic`\n\n"
    "**All commands:** " + "  ".join(f"`/{k}`" for k in COMMANDS) + "\n\n"
    "Sabihin ang *Jarvis* bago ang command para sa boses. Halimbawa: *Jarvis, hook para sa coffee shop ko*. "
    "Isama ang salitang *deep* para mas malalim ang pag-iisip."
)

WELCOME = "Systems online, Sir. Say 'Jarvis' followed by your command, or type /help to see all commands."

# ======================= STYLES =======================
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700&family=Exo+2:wght@400;500;600&display=swap');
:root { color-scheme: dark; }
html, body { background: #02050a !important; }
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stMainBlockContainer"],
.main, .block-container { background: transparent !important; }
.stApp { font-family: 'Exo 2', sans-serif; color: #e8fbff; }

header, [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stSidebar"], [data-testid="collapsedControl"], [data-testid="stStatusWidget"],
#MainMenu, footer { display: none !important; }

.block-container { position: relative; z-index: 2; max-width: 980px; padding-top: 0.5rem; padding-bottom: 7rem; }

[data-testid="stBottom"], [data-testid="stBottom"] > div,
[data-testid="stBottomBlockContainer"], [data-testid="stBottomBlockContainer"] > div {
  background: transparent !important; }
[data-testid="stBottom"] { background: linear-gradient(180deg, rgba(2,5,10,0), rgba(2,5,10,.9) 50%) !important; }

/* ================= BUONG BACKGROUND NG LAB ================= */
#jscene { position: fixed; inset: 0; z-index: 0; pointer-events: none; overflow: hidden;
  background: radial-gradient(ellipse 70% 60% at 50% 36%, #1f4d72 0%, #0c2237 34%, #050d18 68%, #02050a 100%); }
#jscene .dome { position: absolute; left: 50%; top: -90px; width: min(1000px, 130vw); height: 330px;
  transform: translateX(-50%); border-radius: 0 0 50% 50%;
  background: linear-gradient(180deg, #223245 0%, #0c141f 100%);
  border-bottom: 2px solid rgba(60,200,255,.45); box-shadow: 0 20px 90px rgba(0,200,255,.18); }
#jscene .dome::after { content: ""; position: absolute; left: 50%; bottom: -18px; width: 260px; height: 36px;
  transform: translateX(-50%); border-radius: 50%; background: rgba(120,230,255,.55); filter: blur(10px); }
#jscene .floor { position: absolute; left: -15%; right: -15%; bottom: -170px; height: 420px; border-radius: 50%;
  background: radial-gradient(ellipse at center, #1a3247 0%, #0b1826 55%, transparent 72%);
  border-top: 2px solid rgba(0,200,255,.35); }
#jscene .pipe { position: absolute; bottom: 70px; width: 20px; height: 180px; border-radius: 14px;
  background: linear-gradient(90deg, #0a2534, #47dcff 50%, #0a2534); box-shadow: 0 0 26px #00d8ff; }
#jscene .pipe.p1 { left: 24%; transform: rotate(-16deg); }
#jscene .pipe.p2 { left: 31%; transform: rotate(-6deg); height: 130px; }
#jscene .pipe.p3 { right: 24%; transform: rotate(16deg); }
#jscene .pipe.p4 { right: 31%; transform: rotate(6deg); height: 130px; }
#jscene .gp { position: absolute; border-radius: 8px; border: 1px solid rgba(120,220,255,.5);
  background: linear-gradient(135deg, rgba(120,220,255,.22), rgba(20,70,100,.14));
  backdrop-filter: blur(6px); -webkit-backdrop-filter: blur(6px);
  box-shadow: 0 0 22px rgba(0,200,255,.28);
  background-image: repeating-linear-gradient(transparent 0 16px, rgba(120,220,255,.22) 16px 17px); }
#jscene .gp1 { left: 4%; top: 12%; width: 17%; height: 22%; transform: perspective(700px) rotateY(18deg); }
#jscene .gp2 { left: 9%; top: 40%; width: 14%; height: 18%; transform: perspective(700px) rotateY(12deg); }
#jscene .gp3 { right: 4%; top: 10%; width: 20%; height: 26%; transform: perspective(700px) rotateY(-18deg); }
#jscene .gp4 { right: 9%; top: 42%; width: 15%; height: 18%; transform: perspective(700px) rotateY(-12deg); }
#jscene .shade { position: absolute; inset: 0;
  background: radial-gradient(ellipse at 50% 30%, rgba(2,5,10,0) 0%, rgba(2,5,10,.55) 70%, rgba(2,5,10,.9) 100%); }
#jscene.has-bg .dome, #jscene.has-bg .pipe, #jscene.has-bg .gp, #jscene.has-bg .floor { display: none; }
#jbg { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; opacity: .85; }

/* ================= STAGE (sphere, orbits, badge, wave) ================= */
.stage { position: relative; height: 440px; margin: 0 -10px; }
.stage .topbar { position: absolute; top: 0; left: 0; right: 0; display: flex; justify-content: space-between;
  align-items: center; z-index: 5; }
.live { font-family: 'Orbitron', sans-serif; color: #e8f6ff; border: 1px solid rgba(0,240,255,.6);
  padding: 8px 14px; border-radius: 8px; background: rgba(4,14,26,.55); letter-spacing: 2px; font-size: 13px;
  box-shadow: 0 0 16px rgba(0,240,255,.35); backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px); }
.live i { display: inline-block; width: 8px; height: 8px; border-radius: 50%; background: #ff3b3b;
  margin-right: 9px; box-shadow: 0 0 10px #ff3b3b; animation: blink 1.2s infinite; vertical-align: middle; }
.live em { font-style: normal; color: #ff4d4d; }
@keyframes blink { 50% { opacity: .2; } }
.brand { font-family: 'Orbitron', sans-serif; color: #ffb347; letter-spacing: 4px; font-size: 13px;
  text-shadow: 0 0 10px rgba(255,122,24,.6); }

.stage { --c: #00e5ff; --s: 9s; --p: 2.6s; }
body.jstate-listening .stage { --s: 4s; --p: 1.5s; }
body.jstate-thinking .stage  { --s: 1.4s; --p: .6s; --c: #ff7a18; }
body.jstate-speaking .stage  { --s: 2.2s; --p: .9s; --c: #7dffd8; }

.stage .ow { position: absolute; left: 50%; top: 200px; width: 0; height: 0; }
.stage .ow.a { animation: spin var(--s) linear infinite; }
.stage .ow.b { animation: spinrev calc(var(--s) * 1.6) linear infinite; }
.stage .ow.c { animation: spin calc(var(--s) * 2.4) linear infinite; }
.stage .orb { position: absolute; border-radius: 50%; border: 1.5px solid rgba(140,230,255,.6);
  box-shadow: 0 0 12px rgba(0,229,255,.35); }
.stage .o1 { width: 330px; height: 330px; left: -165px; top: -165px; transform: rotateX(72deg); }
.stage .o2 { width: 400px; height: 400px; left: -200px; top: -200px; transform: rotateX(68deg) rotateY(30deg);
  border-color: rgba(255,160,70,.6); border-style: dashed; }
.stage .o3 { width: 460px; height: 460px; left: -230px; top: -230px; transform: rotateY(72deg) rotateX(18deg);
  border-color: rgba(120,220,255,.35); }

.stage .core { position: absolute; left: 50%; top: 200px; width: 230px; height: 230px; margin: -115px 0 0 -115px;
  border-radius: 50%;
  background: radial-gradient(circle at 44% 40%, #ffffff 0%, #d4faff 12%, var(--c) 40%, #0c5f88 72%, transparent 74%);
  box-shadow: 0 0 60px var(--c), 0 0 140px rgba(0,200,255,.35);
  animation: pulse var(--p) ease-in-out infinite; }
.stage .ring-glow { position: absolute; left: 50%; top: 200px; width: 520px; height: 520px; margin: -260px 0 0 -260px;
  border-radius: 50%; background: radial-gradient(circle, rgba(0,229,255,.18) 0%, transparent 62%); }

.stage .lbls { position: absolute; bottom: 70px; left: 0; right: 0; text-align: center; }
.lbl { display: none; font-family: 'Orbitron', sans-serif; font-size: 13px; letter-spacing: 4px; color: #9ff4ff;
  text-shadow: 0 0 10px rgba(0,229,255,.6); }
.lbl-idle { display: block; }
body.jstate-listening .lbl-idle, body.jstate-thinking .lbl-idle, body.jstate-speaking .lbl-idle { display: none; }
body.jstate-listening .lbl-listening, body.jstate-thinking .lbl-thinking,
body.jstate-speaking .lbl-speaking { display: block; }
body.jstate-thinking .lbl-thinking { color: #ffb347; }

.wave { position: absolute; bottom: 0; left: 0; right: 0; display: flex; justify-content: center;
  align-items: flex-end; gap: 5px; height: 56px; }
.wave span { width: 5px; height: 6px; border-radius: 3px; opacity: .35;
  background: linear-gradient(#7dffd8, #00e5ff); animation: wv .9s ease-in-out infinite alternate paused; }
body.jstate-listening .wave span { animation-play-state: running; opacity: .7; animation-duration: 1.6s; }
body.jstate-thinking .wave span { animation-play-state: running; opacity: .6; animation-duration: .5s;
  background: linear-gradient(#ffb347, #ff7a18); }
body.jstate-speaking .wave span { animation-play-state: running; opacity: 1; animation-duration: .45s; }
@keyframes wv { from { height: 6px; } to { height: var(--h, 40px); } }
@keyframes spin { to { transform: rotate(360deg); } }
@keyframes spinrev { to { transform: rotate(-360deg); } }
@keyframes pulse { 0%,100% { transform: scale(1); } 50% { transform: scale(1.1); } }

/* ================= CHAT (glass) ================= */
[data-testid="stChatMessage"] { background: rgba(5,14,26,.62) !important; backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px); border: 1px solid rgba(0,240,255,.25);
  border-left: 3px solid #00f0ff; border-radius: 14px; box-shadow: 0 0 18px rgba(0,240,255,.10); }
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {
  color: #eafcff; font-size: 17px; line-height: 1.65; }
[data-testid="stCaptionContainer"] p { color: #ffb347 !important; font-family: 'Orbitron', sans-serif;
  letter-spacing: 2px; font-size: 12px !important; }

[data-testid="stChatInput"] { background: rgba(5,14,28,.78) !important; border: 1px solid rgba(0,240,255,.7) !important;
  border-radius: 14px !important; backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
  box-shadow: 0 0 18px rgba(0,240,255,.25) !important; }
[data-testid="stChatInput"] div { background-color: transparent !important; }
[data-testid="stChatInput"] textarea { background: transparent !important; color: #d6fbff !important;
  font-family: 'Exo 2', sans-serif !important; font-size: 17px !important; caret-color: #00f0ff; }
[data-testid="stChatInput"] textarea::placeholder { color: #5fb8c9 !important; opacity: 1; }
[data-testid="stChatInput"] button { color: #00f0ff !important; }

/* ================= ISANG FADED ARROW, KALIWANG IBABA ================= */
[data-testid="stExpander"] { position: fixed !important; left: 10px !important; bottom: 8px !important;
  width: 300px !important; z-index: 9999 !important; background: transparent !important;
  border: none !important; box-shadow: none !important; }
[data-testid="stExpander"] summary { width: fit-content; padding: 0 4px !important; min-height: 0 !important; }
[data-testid="stExpander"] summary svg { display: none !important; }
[data-testid="stExpander"] summary p { font-size: 14px !important; color: rgba(120,160,175,.35) !important;
  margin: 0 !important; line-height: 1 !important; }
[data-testid="stExpander"] summary:hover p { color: rgba(120,160,175,.8) !important; }
[data-testid="stExpanderDetails"] { background: rgba(6,18,34,.88) !important; backdrop-filter: blur(10px);
  border: 1px solid rgba(0,240,255,.25) !important; border-radius: 12px; padding: 12px; }
[data-testid="stExpanderDetails"] label, [data-testid="stExpanderDetails"] p {
  color: #9fe9ff !important; font-size: 13px !important; }
[data-testid="stExpanderDetails"] input {
  background: #06121f !important; color: #d8fbff !important; border: 1px solid rgba(0,240,255,.4) !important; }
[data-testid="stExpanderDetails"] button { background: rgba(0,240,255,.08) !important; color: #00f0ff !important;
  border: 1px solid rgba(0,240,255,.6) !important; font-size: 12px !important; }
</style>
"""

# ======================= VOICE + BRIDGE (browser side) =======================
VOICE_HTML = r"""
<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700&family=Exo+2:wght@400;600&display=swap');
html, body { margin:0; background:transparent; overflow:hidden; font-family:'Exo 2', sans-serif; }
#mic { display:block; margin:0 auto; padding:9px 20px; border-radius:12px; border:1px solid #00f0ff;
  background:rgba(2,12,22,.6); color:#00f0ff; font-family:Orbitron, monospace; letter-spacing:3px; font-size:12px;
  cursor:pointer; box-shadow:0 0 18px rgba(0,240,255,.35); }
#mic:hover { background:rgba(0,240,255,.15); }
#msg { text-align:center; color:#7ef6ff; font-size:14px; min-height:18px; margin-top:6px; }
</style></head>
<body>
<button id="mic">🎙  TAP TO ACTIVATE MIC</button>
<div id="msg"></div>
<script>
(function () {
  const P = window.parent, D = P.document;
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const btn = document.getElementById('mic'), msg = document.getElementById('msg');
  const CLS = ['jstate-idle', 'jstate-listening', 'jstate-thinking', 'jstate-speaking'];
  let rec = null, recRunning = false, wantListen = false;
  let armedUntil = 0, pendingUntil = 0, cooldownUntil = 0;
  let voice = null, bootDone = false, lastId = null, voiceOn = true;

  function pickVoice() {
    if (!window.speechSynthesis) return;
    const vs = speechSynthesis.getVoices() || [];
    voice = vs.find(v => /Google UK English Male|Microsoft George|Microsoft Ryan|Daniel|Arthur/i.test(v.name))
         || vs.find(v => /^en-GB/i.test(v.lang))
         || vs.find(v => /^en/i.test(v.lang)) || null;
  }
  if (window.speechSynthesis) { speechSynthesis.onvoiceschanged = pickVoice; pickVoice(); }

  function computeState() {
    if (window.speechSynthesis && speechSynthesis.speaking) return 'speaking';
    if (pendingUntil > Date.now()) return 'thinking';
    if (armedUntil > Date.now()) return 'listening';
    return 'idle';
  }

  function decode(b64) {
    try {
      const bin = atob(b64);
      return new TextDecoder().decode(Uint8Array.from(bin, c => c.charCodeAt(0)));
    } catch (e) { return ''; }
  }

  function readBridge() {
    const b = D.getElementById('jarvis-bridge');
    if (!b) return;
    voiceOn = b.dataset.voice === '1';
    if (b.dataset.thinking === '1') pendingUntil = Math.max(pendingUntil, Date.now() + 90000);
    const id = b.dataset.id || '';
    if (!bootDone) { bootDone = true; lastId = id; return; }
    if (id && id !== lastId) {
      lastId = id;
      pendingUntil = 0;
      const text = decode(b.dataset.text || '');
      if (text) speak(text);
    }
  }

  function tick() {
    const s = computeState();
    if (!D.body.classList.contains('jstate-' + s)) {
      D.body.classList.remove(...CLS);
      D.body.classList.add('jstate-' + s);
    }
    readBridge();
  }
  setInterval(tick, 120);

  function speak(text) {
    const clean = text.replace(/[*#_`>|~]/g, '').replace(/\s+/g, ' ').trim();
    if (!clean || !window.speechSynthesis || !voiceOn) return;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(clean);
    if (voice) u.voice = voice;
    u.lang = voice ? voice.lang : 'en-GB';
    u.rate = 0.95; u.pitch = 0.8; u.volume = 1;
    const done = () => { cooldownUntil = Date.now() + 700; };
    u.onend = done; u.onerror = done;
    speechSynthesis.speak(u);
  }
  setInterval(() => {
    if (window.speechSynthesis && speechSynthesis.speaking) { speechSynthesis.pause(); speechSynthesis.resume(); }
  }, 10000);

  function setup() {
    if (!SR) { msg.textContent = 'Gamitin ang Chrome o Edge para sa boses.'; return false; }
    rec = new SR();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = 'en-US';
    rec.onresult = onResult;
    rec.onstart = () => { recRunning = true; msg.textContent = ''; };
    rec.onend = () => { recRunning = false; if (wantListen) setTimeout(start, 300); };
    rec.onerror = e => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
        wantListen = false; msg.textContent = 'Naka-block ang mic. Payagan ito sa browser.';
      } else if (e.error === 'audio-capture') {
        wantListen = false; msg.textContent = 'Walang mic na nakita.';
      } else if (e.error === 'network') {
        msg.textContent = 'Kailangan ng internet para sa boses.';
      }
    };
    return true;
  }

  function start() {
    if (!rec || recRunning) return;
    try { rec.start(); } catch (e) { /* already running */ }
  }

  btn.addEventListener('click', () => {
    if (!rec && !setup()) return;
    wantListen = !wantListen;
    if (wantListen) {
      start();
      btn.textContent = '🎙  MIC ON';
      try { const w = new SpeechSynthesisUtterance(' '); w.volume = 0; speechSynthesis.speak(w); } catch (e) {}
    } else {
      try { rec.stop(); } catch (e) {}
      btn.textContent = '🎙  TAP TO ACTIVATE MIC';
    }
  });

  function onResult(e) {
    if (computeState() === 'speaking' || Date.now() < cooldownUntil) return;
    let fin = '', interim = '';
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i];
      if (r.isFinal) fin += r[0].transcript; else interim += r[0].transcript;
    }
    msg.textContent = (fin || interim).trim();
    const text = fin.trim();
    if (!text) return;
    handle(text.toLowerCase());
  }

  function handle(text) {
    const m = text.match(/\b(jarvis|javis|jarbis)\b[,.!?\s]*(.*)$/);
    if (m) {
      const cmd = m[2].trim();
      if (cmd) submit(cmd);
      else { armedUntil = Date.now() + 9000; msg.textContent = 'Listening, Sir...'; }
      return;
    }
    if (armedUntil > Date.now()) { armedUntil = 0; submit(text); }
  }

  function submit(cmd) {
    armedUntil = 0;
    msg.textContent = cmd;
    const ta = D.querySelector('[data-testid="stChatInput"] textarea');
    if (!ta) { msg.textContent = 'Hindi ma-access ang chat box. I-refresh ang page.'; return; }
    const setter = Object.getOwnPropertyDescriptor(P.HTMLTextAreaElement.prototype, 'value').set;
    setter.call(ta, cmd);
    ta.dispatchEvent(new Event('input', { bubbles: true }));
    pendingUntil = Date.now() + 90000;
    setTimeout(() => {
      const b = D.querySelector('[data-testid="stChatInput"] button');
      if (b && !b.disabled) b.click();
      else ta.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
    }, 150);
  }
})();
</script>
</body></html>
"""


# ======================= HELPERS =======================
def now() -> str:
    return datetime.datetime.now().strftime("%H:%M:%S")


def secret_key() -> str:
    try:
        return str(st.secrets["GEMINI_API_KEY"])
    except Exception:
        return ""


@st.cache_data(show_spinner=False)
def load_bg():
    """Hahanapin ang unang background file sa folder. Kung wala, gagamitin ang CSS na lab."""
    for name, mime in BG_FILES:
        path = os.path.join(BASE_DIR, name)
        if os.path.isfile(path):
            with open(path, "rb") as f:
                return mime, base64.b64encode(f.read()).decode("ascii")
    return "", ""


def static_reply(text: str):
    """Mga command na walang API call, kaya walang nagagastos na token."""
    parts = text.strip().split(None, 1)
    if not parts:
        return None
    first = parts[0].lower()
    word = first.lstrip("/")
    if word in STATIC_WORDS and (first.startswith("/") or len(parts) == 1):
        if word == "help":
            return HELP_TEXT
        if word == "money":
            return MONEY_IDEAS
        if word == "blueprint":
            return BLUEPRINT
        if word == "infographic":
            return "```text\n" + INFOGRAPHIC_PROMPT + "\n```"
    return None


def route(text: str) -> str:
    low = text.lower()
    scores = {}
    for agent, words in KEYWORDS.items():
        scores[agent] = sum(1 for w in words if re.search(r"\b" + re.escape(w) + r"\b", low))
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "conversation"


def parse_command(text: str):
    parts = text.strip().split(None, 1)
    first = parts[0].lower().lstrip("/") if parts else ""
    rest = parts[1] if len(parts) > 1 else ""
    if first in COMMANDS:
        agent, instr = COMMANDS[first]
        topic = rest or "no topic given, ask for it in one short line"
        return agent, f"{instr}\nTopic: {topic}"
    return None, text.strip()


def bridge_html(thinking: bool, reply_id: str, reply_text: str, voice_on: bool) -> str:
    b64 = base64.b64encode(reply_text.encode("utf-8")).decode("ascii")
    return (f'<div id="jarvis-bridge" style="display:none" data-thinking="{int(thinking)}" '
            f'data-id="{reply_id}" data-text="{b64}" data-voice="{int(voice_on)}"></div>')


def ask(client, agent, prompt, deep, history):
    """Multi-turn memory gamit ang types.Content."""
    contents = []
    for m in history[-MEMORY_TURNS * 2:]:
        contents.append(types.Content(
            role="user" if m["role"] == "user" else "model",
            parts=[types.Part.from_text(text=m["content"])],
        ))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=prompt)]))

    system = f"{PERSONA}\n\nCurrent role: {AGENTS[agent]}\n\n{BASE_RULES}"
    if deep:
        system += "\nThink through the problem thoroughly before giving the final answer."

    base = {"system_instruction": system, "temperature": 0.5,
            "max_output_tokens": DEEP_TOKENS if deep else MAX_TOKENS}
    try:
        cfg = types.GenerateContentConfig(
            **base, thinking_config=types.ThinkingConfig(thinking_budget=2048 if deep else 512))
        res = client.models.generate_content(model=MODEL, contents=contents, config=cfg)
    except Exception as e:
        if "thinking" not in str(e).lower():
            raise
        res = client.models.generate_content(model=MODEL, contents=contents,
                                             config=types.GenerateContentConfig(**base))

    reply = (res.text or "").strip() or "I did not catch a clear answer, Sir. Please repeat the command."
    usage = getattr(res, "usage_metadata", None)
    tokens = getattr(usage, "total_token_count", 0) or 0
    return reply, tokens


def render_history(messages):
    if not messages:
        with st.chat_message("assistant", avatar="⚡"):
            st.markdown(WELCOME)
        return
    for m in messages:
        with st.chat_message(m["role"], avatar="👤" if m["role"] == "user" else "⚡"):
            if m.get("agent") and m["role"] == "assistant":
                st.caption(f"AGENT: {m['agent'].upper()}")
            st.markdown(m["content"])


def build_log() -> str:
    if not st.session_state.messages:
        return "No conversation yet."
    return "\n\n".join(f"[{m.get('time', '')}] {m['role'].upper()}: {m['content']}"
                       for m in st.session_state.messages)


# ======================= SESSION =======================
for k, v in {"messages": [], "reply_id": "", "reply_text": "", "api_status": "READY",
             "latency": 0, "tokens": 0}.items():
    st.session_state.setdefault(k, v)

env_key = os.environ.get("GEMINI_API_KEY", "") or secret_key()
api_key = env_key or st.session_state.get("api_key", "")

# ======================= SCENE (background ng lab) =======================
st.markdown(CSS, unsafe_allow_html=True)

mime, bg_b64 = load_bg()
if mime.startswith("video"):
    media = f'<video id="jbg" autoplay muted loop playsinline src="data:{mime};base64,{bg_b64}"></video>'
elif mime.startswith("image"):
    media = f'<img id="jbg" alt="" src="data:{mime};base64,{bg_b64}">'
else:
    media = ""
scene_cls = "has-bg" if media else ""

SCENE_HTML = (
    f'<div id="jscene" class="{scene_cls}">'
    + media +
    '<div class="floor"></div>'
    '<div class="dome"></div>'
    '<div class="pipe p1"></div><div class="pipe p2"></div>'
    '<div class="pipe p3"></div><div class="pipe p4"></div>'
    '<div class="gp gp1"></div><div class="gp gp2"></div>'
    '<div class="gp gp3"></div><div class="gp gp4"></div>'
    '<div class="shade"></div>'
    '</div>'
)
st.markdown(SCENE_HTML, unsafe_allow_html=True)

# ======================= STAGE (sphere + badge + waveform) =======================
WAVE_BARS = "".join(
    f'<span style="--h:{18 + (i * 37) % 30}px;animation-delay:{(i * 0.07) % 0.9:.2f}s"></span>'
    for i in range(36)
)
STAGE_HTML = (
    '<div class="stage">'
    '<div class="topbar">'
    '<span class="live"><i></i>J.A.R.V.I.S. <em>// LIVE</em></span>'
    '<span class="brand">⚡ STARK OS</span>'
    '</div>'
    '<div class="ring-glow"></div>'
    '<div class="ow a"><div class="orb o1"></div></div>'
    '<div class="ow b"><div class="orb o2"></div></div>'
    '<div class="ow c"><div class="orb o3"></div></div>'
    '<div class="core"></div>'
    '<div class="lbls">'
    '<div class="lbl lbl-idle">STANDBY  //  SAY "JARVIS"</div>'
    '<div class="lbl lbl-listening">LISTENING, SIR</div>'
    '<div class="lbl lbl-thinking">DEEP ANALYSIS IN PROGRESS</div>'
    '<div class="lbl lbl-speaking">SPEAKING</div>'
    '</div>'
    f'<div class="wave">{WAVE_BARS}</div>'
    '</div>'
)
st.markdown(STAGE_HTML, unsafe_allow_html=True)

components.html(VOICE_HTML, height=64)

log_slot = st.container()
bridge_slot = st.empty()

# ======================= INPUT =======================
user_text = st.chat_input("Sabihin ang 'Jarvis' o mag-type ng command...")

if user_text:
    client = genai.Client(api_key=api_key) if api_key else None

    st.session_state.messages.append({"role": "user", "content": user_text, "agent": None, "time": now()})
    bridge_slot.markdown(
        bridge_html(True, st.session_state.reply_id, st.session_state.reply_text, True),
        unsafe_allow_html=True,
    )

    static_out = static_reply(user_text)
    if static_out is not None:
        reply, spoken, agent = static_out, STATIC_SPOKEN, "system"
    elif client is None:
        reply = ("Sir, kailangan ko ng Gemini API key. I-click ang maliit na arrow sa kaliwang ibaba "
                 "at ilagay ito, o i-save sa Codespaces Secrets bilang GEMINI_API_KEY.")
        spoken, agent = reply, "conversation"
        st.session_state.api_status = "NO KEY"
    else:
        agent_pick, prompt = parse_command(user_text)
        agent = agent_pick or route(user_text)
        deep = bool(re.search(r"\bdeep\b", user_text, re.I))
        t0 = time.perf_counter()
        try:
            reply, tokens = ask(client, agent, prompt, deep, st.session_state.messages[:-1])
            st.session_state.api_status = "ONLINE"
        except Exception as e:
            reply = f"System error detected, Sir. {str(e)[:200]}"
            tokens = 0
            st.session_state.api_status = "ERROR"
        st.session_state.latency = int((time.perf_counter() - t0) * 1000)
        st.session_state.tokens = tokens
        spoken = reply

    st.session_state.messages.append({"role": "assistant", "content": reply,
                                      "agent": agent, "time": now()})
    st.session_state.reply_id = uuid.uuid4().hex
    st.session_state.reply_text = spoken

# ======================= RENDER =======================
with log_slot:
    render_history(st.session_state.messages)

bridge_slot.markdown(
    bridge_html(False, st.session_state.reply_id, st.session_state.reply_text, True),
    unsafe_allow_html=True,
)

# ======================= ARROW: API KEY AT DOWNLOAD LOG LANG =======================
with st.expander("›"):
    if not env_key:
        st.text_input("Gemini API Key", type="password", key="api_key")
    else:
        st.caption("API key naka-save na sa system.")
    st.download_button("📥 Download Log (.txt)", data=build_log(), file_name="jarvis_log.txt",
                       mime="text/plain", key="dl_log")