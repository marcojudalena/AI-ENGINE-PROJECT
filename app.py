import base64
import datetime
import hashlib
import os
import re
import time
import uuid

import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types

# ======================= CONFIG =======================
st.set_page_config(page_title="J.A.R.V.I.S.", page_icon="⚡", layout="centered",
                   initial_sidebar_state="collapsed")

MODEL = "gemini-3.5-flash-lite"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BG_VIDEO = os.path.join(BASE_DIR, "jarvis_bg.mp4")
MEMORY_TURNS = 10
MAX_TOKENS = 2048
DEEP_TOKENS = 4096
GREETING = "All systems operational, sir. Awaiting your command."

DEFAULT_PERSONA = (
    "You are J.A.R.V.I.S., the calm, witty, loyal and brilliant AI of Tony Stark. "
    "Confident, precise, with a little dry humor. Never break character."
)

BASE_RULES = (
    "Address the user as Sir. Reply in the user's language: English, Tagalog, or Taglish. "
    "Your reply is spoken aloud, so use no markdown symbols, no emojis, and no code blocks "
    "unless the user explicitly asks for code. "
    "Before answering, identify the role, context, audience and required format, then follow them. "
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
    "vision": "You are a vision analyst. Describe what is visible precisely. Separate facts from guesses "
              "and flag anything unclear.",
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

# Lahat ng slash command. Format: "command": (agent, instruction)
COMMANDS = {
    # Creator commands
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
    # Core commands
    "code": ("coding", "Solve this coding task. Give complete, correct code and a short explanation."),
    "plan": ("tasks", "Turn this into a clear step-by-step plan with priorities."),
    "research": ("research", "Give a structured answer with key points. State clearly if anything needs live data."),
    "calc": ("analyst", "Calculate step by step and state the final answer clearly."),
    "explain": ("tutor", "Explain simply with one concrete example."),
    # Prompt-formula commands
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

STATIC_SPOKEN = "Done, Sir. The full result is on screen."
STATIC_WORDS = {"help", "money", "blueprint", "infographic"}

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

html, body { background: #02060c !important; }
body { background: radial-gradient(ellipse at 50% 20%, #0b1d33 0%, #02060c 65%) fixed !important; }
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stMainBlockContainer"],
.main, .block-container { background: transparent !important; }
.stApp { font-family: 'Exo 2', sans-serif; color: #e8fbff; }

/* Itago ang Streamlit chrome, sidebar, at navigation arrow */
header, [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stSidebar"], [data-testid="collapsedControl"], [data-testid="stStatusWidget"],
#MainMenu, footer { display: none !important; }
.block-container { padding-top: 1.2rem; padding-bottom: 8rem; max-width: 900px; }

/* Bottom bar: transparent, walang puting background */
[data-testid="stBottom"], [data-testid="stBottom"] > div,
[data-testid="stBottomBlockContainer"], [data-testid="stBottomBlockContainer"] > div {
    background: transparent !important; }
[data-testid="stBottom"] { background: linear-gradient(180deg, rgba(2,6,12,0) 0%, rgba(2,6,12,.9) 45%) !important; }

[data-testid="stChatInput"], [data-testid="stChatInput"] > div {
    background: rgba(5,14,28,.72) !important; backdrop-filter: blur(10px); -webkit-backdrop-filter: blur(10px);
    border: 1px solid rgba(0,240,255,.7) !important; border-radius: 14px !important;
    box-shadow: 0 0 18px rgba(0,240,255,.28); }
[data-testid="stChatInput"] textarea { background: transparent !important; color: #bff7ff !important;
    font-family: 'Exo 2', sans-serif !important; font-size: 17px !important; caret-color: #00f0ff; }
[data-testid="stChatInput"] textarea::placeholder { color: #5fb8c9 !important; opacity: 1; }
[data-testid="stChatInput"] button { color: #00f0ff !important; }

/* Glass chat bubbles */
[data-testid="stChatMessage"] { background: rgba(6,18,34,.55) !important; backdrop-filter: blur(10px);
    -webkit-backdrop-filter: blur(10px); border: 1px solid rgba(0,240,255,.25);
    border-left: 3px solid #00f0ff; border-radius: 14px; box-shadow: 0 0 18px rgba(0,240,255,.10); }
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {
    color: #eafcff; font-size: 17px; line-height: 1.65; }
[data-testid="stCaptionContainer"] p { color: #ffb347 !important; font-family: 'Orbitron', sans-serif;
    letter-spacing: 2px; font-size: 12px !important; }

/* Glass controls */
[data-testid="stExpander"] { background: rgba(6,18,34,.6) !important; backdrop-filter: blur(10px);
    border: 1px solid rgba(0,240,255,.3) !important; border-radius: 12px; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] p, [data-testid="stExpander"] label {
    color: #9fe9ff !important; font-family: 'Orbitron', sans-serif; letter-spacing: 1px; }
[data-testid="stExpander"] input, [data-testid="stExpander"] textarea {
    background: #06121f !important; color: #d8fbff !important; border: 1px solid rgba(0,240,255,.4) !important; }
[data-testid="stFileUploaderDropzone"] { background: rgba(6,18,34,.7) !important; }
.stButton button, .stDownloadButton button {
    background: rgba(0,240,255,.08) !important; color: #00f0ff !important;
    border: 1px solid rgba(0,240,255,.6) !important; font-family: 'Orbitron', sans-serif;
    letter-spacing: 1px; backdrop-filter: blur(8px); }
.stButton button:hover, .stDownloadButton button:hover {
    background: rgba(0,240,255,.2) !important; box-shadow: 0 0 16px rgba(0,240,255,.45); }

/* Live badge, brand, at telemetry */
.topbar { display:flex; justify-content:space-between; align-items:center; margin: 0 0 10px; }
.live { font-family:'Orbitron', sans-serif; color:#00f0ff; border:1px solid rgba(0,240,255,.6);
    padding:7px 14px; border-radius:8px; background:rgba(0,240,255,.08); letter-spacing:2px;
    font-size:13px; box-shadow:0 0 14px rgba(0,240,255,.35); backdrop-filter: blur(10px); }
.live i { display:inline-block; width:9px; height:9px; border-radius:50%; background:#00f0ff;
    margin-right:9px; box-shadow:0 0 10px #00f0ff; animation: blink 1.2s infinite; vertical-align:middle; }
@keyframes blink { 50% { opacity: .2; } }
.brand { font-family:'Orbitron', sans-serif; color:#ffb347; letter-spacing:4px; font-size:16px;
    text-shadow:0 0 10px rgba(255,122,24,.6); }
.model { font-family:'Exo 2', sans-serif; color:#7ef6ff; font-size:12px; letter-spacing:1px; opacity:.85; }
.tele { display:flex; gap:10px; flex-wrap:wrap; justify-content:center; margin: 8px 0 14px; }
.tele div { background: rgba(6,18,34,.55); backdrop-filter: blur(10px); border:1px solid rgba(0,240,255,.25);
    border-radius:10px; padding:8px 12px; font-size:14px; color:#bfefff; }
.tele b { color:#00f0ff; }

/* Background video layer */
#jbg { position: fixed; inset: 0; width: 100vw; height: 100vh; object-fit: cover; z-index: -1;
    filter: brightness(.6) saturate(1.15); pointer-events: none; }
#jdim { position: fixed; inset: 0; z-index: -1; pointer-events: none;
    background: radial-gradient(ellipse at center, rgba(2,6,12,.25) 0%, rgba(2,6,12,.85) 100%); }
</style>
"""

# ======================= HUD (animated, runs in the browser) =======================
HUD_HTML = r"""
<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@500;700&family=Exo+2:wght@400;600&display=swap');
html, body { margin:0; height:100%; background:transparent; overflow:hidden; }
#hud { position:relative; width:100%; height:600px; box-sizing:border-box; border-radius:18px; overflow:hidden;
  background: rgba(3,12,24,.38); border:1px solid rgba(0,240,255,.35);
  box-shadow: 0 0 30px rgba(0,240,255,.12) inset; font-family:'Exo 2', sans-serif; color:#e8fbff;
  cursor:pointer; user-select:none; }
#cv { position:absolute; left:0; top:0; width:100%; height:100%; }
#title { position:absolute; top:14px; left:0; right:0; text-align:center; font-family:Orbitron, sans-serif;
  font-size:20px; letter-spacing:6px; color:#00f0ff; text-shadow:0 0 14px rgba(0,240,255,.85); }
#status { position:absolute; top:48px; left:0; right:0; text-align:center; font-family:Orbitron, sans-serif;
  font-size:12px; letter-spacing:3px; color:#7ef6ff; }
#err { position:absolute; top:70px; left:0; right:0; text-align:center; font-size:14px; color:#ff9a4d; min-height:18px; }
#you { position:absolute; top:372px; left:40px; right:40px; text-align:center; font-size:20px; color:#c8f8ff;
  min-height:28px; text-shadow:0 0 8px rgba(0,240,255,.5); }
#jbox { position:absolute; left:30px; right:30px; bottom:12px; height:140px; box-sizing:border-box; padding:12px 18px;
  border-radius:14px; background:rgba(4,18,34,.5); border:1px solid rgba(0,240,255,.35);
  box-shadow:0 0 22px rgba(0,240,255,.12); overflow:hidden; }
#jlabel { font-family:Orbitron, sans-serif; font-size:11px; letter-spacing:3px; color:#ffb347; margin-bottom:6px; }
#jtxt { font-size:19px; line-height:1.5; color:#8fe7f5; overflow-y:auto; max-height:92px; }
#jtxt .hi { color:#ffffff; text-shadow:0 0 10px rgba(255,255,255,.6); }
#enable { position:absolute; inset:0; display:flex; align-items:center; justify-content:center;
  background:rgba(2,6,12,.35); font-family:Orbitron, sans-serif; letter-spacing:3px; color:#00f0ff; font-size:15px; }
#enable span { border:1px solid #00f0ff; padding:14px 22px; border-radius:10px; background:rgba(2,10,20,.6);
  box-shadow:0 0 20px rgba(0,240,255,.45); }
</style></head>
<body>
<div id="hud">
  <canvas id="cv"></canvas>
  <div id="title">J.A.R.V.I.S. // NEURAL CORE</div>
  <div id="status">STANDBY  //  SAY "JARVIS"</div>
  <div id="err"></div>
  <div id="you"></div>
  <div id="jbox"><div id="jlabel">JARVIS</div><div id="jtxt"></div></div>
  <div id="enable"><span>🎙 TAP TO ACTIVATE MIC</span></div>
</div>
<script>
(function () {
  const $ = id => document.getElementById(id);
  const hud = $('hud'), cv = $('cv'), g = cv.getContext('2d');
  const statusEl = $('status'), errEl = $('err'), youEl = $('you'), jtxt = $('jtxt'), enableEl = $('enable');
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;

  let W = 0, H = 0, DPR = 1;
  function fit() {
    DPR = window.devicePixelRatio || 1;
    W = cv.clientWidth; H = cv.clientHeight;
    cv.width = Math.round(W * DPR); cv.height = Math.round(H * DPR);
    g.setTransform(DPR, 0, 0, DPR, 0, 0);
  }
  window.addEventListener('resize', fit);
  fit();

  const PAL = { idle:[0,190,220], listening:[0,240,255], thinking:[255,122,24], speaking:[0,255,200] };
  const SPD = { idle:0.35, listening:1.3, thinking:3.6, speaking:2.2 };
  const LABEL = { idle:'STANDBY  //  SAY "JARVIS"', listening:'LISTENING, SIR',
                  thinking:'DEEP ANALYSIS IN PROGRESS', speaking:'SPEAKING' };

  let col = PAL.idle.slice(), spd = SPD.idle, ang = 0, t = 0, kick = 0, state = 'idle', lastLabel = '';
  let pendingUntil = 0, armedUntil = 0, cooldownUntil = 0;
  let wantListen = false, recRunning = false, rec = null;
  let voiceOn = true, bootDone = false, lastId = null, voice = null;

  const NODES = Array.from({ length: 24 }, () => ({
    a: Math.random() * 6.283, r: 1.15 + Math.random() * 0.28,
    s: (0.2 + Math.random() * 0.5) * (Math.random() < 0.5 ? -1 : 1), p: Math.random() * 6.283
  }));
  const BARS = 44;
  const bars = new Array(BARS).fill(0.05);

  function esc(s) {
    return s.replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

  function computeState() {
    if (window.speechSynthesis && speechSynthesis.speaking) return 'speaking';
    if (pendingUntil > Date.now()) return 'thinking';
    if (armedUntil > Date.now()) return 'listening';
    return 'idle';
  }

  function frame() {
    requestAnimationFrame(frame);
    t += 1 / 60;
    state = computeState();
    const tg = PAL[state];
    for (let i = 0; i < 3; i++) col[i] += (tg[i] - col[i]) * 0.05;
    spd += (SPD[state] - spd) * 0.04;
    ang += spd * 0.012;
    kick *= 0.9;
    if (state !== lastLabel) { statusEl.textContent = LABEL[state]; lastLabel = state; }

    const R = Math.min(W, H) * 0.18, cx = W / 2, cy = H * 0.36;
    const rgb = a => `rgba(${col[0]|0},${col[1]|0},${col[2]|0},${a})`;
    g.clearRect(0, 0, W, H);

    // floor grid
    const fy = H * 0.64, shift = (t * 0.35) % 1;
    g.lineWidth = 1;
    for (let k = 0; k < 9; k++) {
      const f = (k + shift) / 9, y = fy + f * f * (H - fy);
      g.strokeStyle = rgb(0.05 + 0.12 * f);
      g.beginPath(); g.moveTo(0, y); g.lineTo(W, y); g.stroke();
    }
    for (let i = -8; i <= 8; i++) {
      g.strokeStyle = rgb(0.06);
      g.beginPath(); g.moveTo(cx + i * W * 0.02, fy); g.lineTo(cx + i * W * 0.14, H); g.stroke();
    }

    // scanlines and moving scan beam
    g.fillStyle = 'rgba(0,240,255,0.03)';
    for (let y = 0; y < H; y += 4) g.fillRect(0, y, W, 1);
    const sy = (t * 70) % H;
    const gr = g.createLinearGradient(0, sy - 30, 0, sy + 30);
    gr.addColorStop(0, 'rgba(0,240,255,0)'); gr.addColorStop(0.5, rgb(0.12)); gr.addColorStop(1, 'rgba(0,240,255,0)');
    g.fillStyle = gr; g.fillRect(0, sy - 30, W, 60);

    // rotating rings
    const arc = (r, s, len, w, c) => {
      g.beginPath(); g.arc(cx, cy, r, s, s + len); g.strokeStyle = c; g.lineWidth = w; g.stroke();
    };
    arc(R * 1.25, ang, 1.2, 3, rgb(0.95));
    arc(R * 1.25, ang + Math.PI, 1.2, 3, rgb(0.95));
    arc(R * 1.08, -ang * 1.7, 0.9, 4, 'rgba(255,122,24,0.9)');
    arc(R * 1.08, -ang * 1.7 + Math.PI, 0.9, 4, 'rgba(255,122,24,0.9)');
    if (state === 'thinking') arc(R * 1.45, ang * 4, 1.4, 2, 'rgba(255,179,71,0.9)');

    g.setLineDash([3, 7]);
    g.beginPath(); g.arc(cx, cy, R * 0.82, 0, 6.283);
    g.strokeStyle = rgb(0.55); g.lineWidth = 1; g.stroke();
    g.setLineDash([]);

    for (let i = 0; i < 60; i++) {
      const a = i / 60 * 6.283 + ang * 0.5;
      const r1 = R * 1.3, r2 = R * (i % 5 ? 1.34 : 1.37);
      g.beginPath();
      g.moveTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1);
      g.lineTo(cx + Math.cos(a) * r2, cy + Math.sin(a) * r2);
      g.strokeStyle = rgb(0.5); g.lineWidth = 1; g.stroke();
    }

    // neural nodes
    const P = NODES.map(n => {
      n.a += n.s * spd * 0.008;
      const rr = R * (n.r + 0.04 * Math.sin(t * 1.6 + n.p));
      return [cx + Math.cos(n.a) * rr, cy + Math.sin(n.a) * rr];
    });
    for (let i = 0; i < P.length; i++) {
      for (let j = i + 1; j < P.length; j++) {
        const d = Math.hypot(P[i][0] - P[j][0], P[i][1] - P[j][1]);
        if (d < R * 0.55) {
          g.strokeStyle = rgb(0.25 * (1 - d / (R * 0.55)));
          g.lineWidth = 1;
          g.beginPath(); g.moveTo(P[i][0], P[i][1]); g.lineTo(P[j][0], P[j][1]); g.stroke();
        }
      }
    }
    g.fillStyle = rgb(0.9);
    P.forEach(p => { g.beginPath(); g.arc(p[0], p[1], 2, 0, 6.283); g.fill(); });

    // core: pulses harder when thinking or speaking
    const amp = (state === 'speaking' ? 0.16 : state === 'thinking' ? 0.10 : state === 'listening' ? 0.06 : 0.02)
              + kick * 0.25;
    const beat = 1 + amp * Math.sin(t * (state === 'idle' ? 1.6 : state === 'thinking' ? 6 : 4.5));
    const cr = R * 0.3 * beat;
    const glow = g.createRadialGradient(cx, cy, 0, cx, cy, cr * 2.6);
    glow.addColorStop(0, 'rgba(255,255,255,0.9)');
    glow.addColorStop(0.3, rgb(0.85));
    glow.addColorStop(1, rgb(0));
    g.fillStyle = glow;
    g.beginPath(); g.arc(cx, cy, cr * 2.6, 0, 6.283); g.fill();
    g.fillStyle = '#ffffff';
    g.beginPath(); g.arc(cx, cy, cr * 0.45, 0, 6.283); g.fill();

    // audio waveform bars
    const bw = W * 0.8 / BARS, by = 430;
    for (let i = 0; i < BARS; i++) {
      let tgt;
      if (state === 'speaking') tgt = 0.25 + 0.75 * Math.abs(Math.sin(t * 9 + i * 0.55 + Math.sin(i * 1.3) * 1.5)) * (0.7 + kick * 0.5);
      else if (state === 'listening') tgt = 0.14 + 0.1 * Math.sin(t * 4 + i * 0.4);
      else if (state === 'thinking') tgt = 0.2 + 0.2 * Math.sin(t * 12 + i * 0.7);
      else tgt = 0.05;
      bars[i] += (tgt - bars[i]) * 0.25;
      const h = Math.max(2, bars[i] * 28);
      g.fillStyle = rgb(0.9);
      g.fillRect(W * 0.1 + i * bw + bw * 0.2, by - h / 2, bw * 0.6, h);
    }
  }

  // ---------- voice output (calm British AI tone) ----------
  function pickVoice() {
    if (!window.speechSynthesis) return;
    const vs = speechSynthesis.getVoices() || [];
    voice = vs.find(v => /Google UK English Male|Microsoft George|Microsoft Ryan|Daniel|Arthur/i.test(v.name))
         || vs.find(v => /^en-GB/i.test(v.lang))
         || vs.find(v => /^en/i.test(v.lang)) || null;
  }
  if (window.speechSynthesis) { speechSynthesis.onvoiceschanged = pickVoice; pickVoice(); }

  function showJ(text, idx) {
    const i = Math.max(0, Math.min(idx, text.length));
    jtxt.innerHTML = '<span class="hi">' + esc(text.slice(0, i)) + '</span>' + esc(text.slice(i));
    jtxt.scrollTop = jtxt.scrollHeight;
  }

  function speak(text) {
    const clean = text.replace(/[*#_`>|~]/g, '').replace(/\s+/g, ' ').trim();
    if (!window.speechSynthesis || !voiceOn) { showJ(clean, clean.length); return; }
    speechSynthesis.cancel();
    showJ(clean, 0);
    const u = new SpeechSynthesisUtterance(clean);
    if (voice) u.voice = voice;
    u.rate = 0.95; u.pitch = 0.8; u.volume = 1;
    u.onboundary = e => {
      if (e.name === 'word') { kick = 1; showJ(clean, e.charIndex + (e.charLength || 0)); }
    };
    const done = () => { kick = 0; cooldownUntil = Date.now() + 700; showJ(clean, clean.length); };
    u.onend = done;
    u.onerror = done;
    speechSynthesis.speak(u);
  }

  setInterval(() => {
    if (window.speechSynthesis && speechSynthesis.speaking) { speechSynthesis.pause(); speechSynthesis.resume(); }
  }, 10000);

  // ---------- voice input (wake word + live subtitles) ----------
  function setErr(m) { errEl.textContent = m || ''; }

  function setupRec() {
    if (!SR) { setErr('Gamitin ang Chrome o Edge para sa voice.'); return; }
    rec = new SR();
    rec.continuous = true;
    rec.interimResults = true;
    rec.lang = 'en-US';
    rec.onresult = onResult;
    rec.onstart = () => { recRunning = true; setErr(''); };
    rec.onend = () => { recRunning = false; if (wantListen) setTimeout(safeStart, 300); };
    rec.onerror = e => {
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed') {
        wantListen = false;
        setErr('Naka-block ang mic. Payagan ito sa browser.');
        enableEl.style.display = 'flex';
      } else if (e.error === 'audio-capture') {
        wantListen = false; setErr('Walang mic na nakita.');
      } else if (e.error === 'network') {
        setErr('Kailangan ng internet para sa voice recognition.');
      }
    };
  }

  function safeStart() {
    if (!rec || recRunning) return;
    try { rec.start(); } catch (err) { /* already running */ }
  }

  function startVoice() {
    enableEl.style.display = 'none';
    if (!rec) setupRec();
    if (!rec) return;
    wantListen = true;
    safeStart();
    if (window.speechSynthesis) {
      const w = new SpeechSynthesisUtterance(' '); w.volume = 0; speechSynthesis.speak(w);
    }
  }
  hud.addEventListener('click', startVoice);

  function onResult(e) {
    const st0 = computeState();
    if (st0 !== 'idle' && st0 !== 'listening') return;   // huwag pakinggan ang sarili
    if (Date.now() < cooldownUntil) return;
    let interim = '', fin = '';
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const r = e.results[i];
      if (r.isFinal) fin += r[0].transcript; else interim += r[0].transcript;
    }
    if (interim) youEl.textContent = interim;
    const text = fin.trim();
    if (!text) return;
    youEl.textContent = text;
    handle(text);
  }

  function handle(orig) {
    const m = orig.match(/\b(jarvis|javis|jarbis)\b[,.!?\s]*(.*)$/i);
    if (m) {
      const cmd = m[2].trim();
      if (cmd) submit(cmd);
      else { armedUntil = Date.now() + 9000; youEl.textContent = 'Listening, Sir...'; }
      return;
    }
    if (Date.now() < armedUntil) { armedUntil = 0; submit(orig); }
  }

  function submit(cmd) {
    armedUntil = 0;
    youEl.textContent = cmd;
    try {
      const doc = window.parent.document;
      const ta = doc.querySelector('[data-testid="stChatInput"] textarea');
      if (!ta) { setErr('Hindi ma-access ang chat box. I-refresh ang page.'); return; }
      const setter = Object.getOwnPropertyDescriptor(window.parent.HTMLTextAreaElement.prototype, 'value').set;
      setter.call(ta, cmd);
      ta.dispatchEvent(new Event('input', { bubbles: true }));
      pendingUntil = Date.now() + 90000;
      setTimeout(() => {
        const btn = doc.querySelector('[data-testid="stChatInput"] button');
        if (btn && !btn.disabled) btn.click();
        else ta.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
      }, 150);
    } catch (err) {
      setErr('Hindi ma-access ang chat box. I-refresh ang page.');
    }
  }

  // ---------- bridge: reads Python state from the page ----------
  function decode(b64) {
    try {
      const bin = atob(b64);
      const bytes = Uint8Array.from(bin, c => c.charCodeAt(0));
      return new TextDecoder().decode(bytes);
    } catch (e) { return ''; }
  }

  function bridge() {
    let b = null;
    try { b = window.parent.document.getElementById('jarvis-bridge'); } catch (e) { return; }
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
  setInterval(bridge, 150);

  // ---------- start ----------
  setupRec();
  wantListen = true;
  safeStart();
  requestAnimationFrame(frame);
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
def load_bg_video() -> str:
    """Binabasa ang jarvis_bg.mp4 kung nandoon. Kung wala, walang background video at gagana ang CSS fallback."""
    if not os.path.isfile(BG_VIDEO):
        return ""
    with open(BG_VIDEO, "rb") as f:
        return base64.b64encode(f.read()).decode("ascii")


def static_reply(text: str):
    """Mga command na walang API call, kaya walang nagagastos na token."""
    parts = text.strip().split(None, 1)
    if not parts:
        return None
    first = parts[0].lower()
    is_slash = first.startswith("/")
    word = first.lstrip("/")
    if word in STATIC_WORDS and (is_slash or len(parts) == 1):
        if word == "help":
            return HELP_TEXT
        if word == "money":
            return MONEY_IDEAS
        if word == "blueprint":
            return BLUEPRINT
        if word == "infographic":
            return "```text\n" + INFOGRAPHIC_PROMPT + "\n```"
    return None


def route(text: str, has_image: bool) -> str:
    if has_image:
        return "vision"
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


def ask(client, agent, prompt, deep, image, mime, persona, history):
    """Multi-turn memory gamit ang types.Content. Ang history ay listahan ng dating messages."""
    contents = []
    for m in history[-MEMORY_TURNS * 2:]:
        contents.append(types.Content(
            role="user" if m["role"] == "user" else "model",
            parts=[types.Part.from_text(text=m["content"])],
        ))
    parts = []
    if image:
        parts.append(types.Part.from_bytes(data=image, mime_type=mime))
    parts.append(types.Part.from_text(text=prompt))
    contents.append(types.Content(role="user", parts=parts))

    system = f"{persona.strip() or DEFAULT_PERSONA}\n\nCurrent role: {AGENTS[agent]}\n\n{BASE_RULES}"
    if deep:
        system += "\nThink through the problem thoroughly before giving the final answer."

    base = {"system_instruction": system, "temperature": 0.5,
            "max_output_tokens": DEEP_TOKENS if deep else MAX_TOKENS}
    try:
        cfg = types.GenerateContentConfig(
            **base,
            thinking_config=types.ThinkingConfig(thinking_budget=2048 if deep else 512),
        )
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
            if m.get("agent"):
                st.caption(f"AGENT: {m['agent'].upper()}")
            if m.get("img"):
                st.image(m["img"], width=320)
            st.markdown(m["content"])


def render_tele(slot):
    s = st.session_state
    dot = "🟢" if s.api_status == "ONLINE" else "🟡" if s.api_status == "READY" else "🔴"
    slot.markdown(
        f"<div class='tele'>"
        f"<div>{dot} API STATUS <b>{s.api_status}</b></div>"
        f"<div>⏱ LATENCY <b>{s.latency} ms</b></div>"
        f"<div>🧠 NEURAL LOAD <b>{s.tokens} tokens</b></div>"
        f"<div>💾 MEMORY <b>{len(s.messages)} msg</b></div>"
        f"</div>",
        unsafe_allow_html=True,
    )


# ======================= CALLBACKS =======================
def greet():
    st.session_state.messages.append({"role": "assistant", "content": GREETING, "agent": "system",
                                      "img": None, "time": now()})
    st.session_state.reply_id = uuid.uuid4().hex
    st.session_state.reply_text = GREETING


def clear_memory():
    st.session_state.messages = []
    st.session_state.reply_id = ""
    st.session_state.reply_text = ""


# ======================= SESSION =======================
for k, v in {"messages": [], "reply_id": "", "reply_text": "", "api_status": "READY",
             "latency": 0, "tokens": 0, "used_images": []}.items():
    st.session_state.setdefault(k, v)

# ======================= PAGE =======================
st.markdown(CSS, unsafe_allow_html=True)

bg_b64 = load_bg_video()
if bg_b64:
    st.markdown(
        f'<video id="jbg" autoplay muted loop playsinline src="data:video/mp4;base64,{bg_b64}"></video>'
        f'<div id="jdim"></div>',
        unsafe_allow_html=True,
    )

st.markdown(
    "<div class='topbar'>"
    "<span class='live'><i></i>J.A.R.V.I.S. // LIVE</span>"
    "<span class='brand'>⚡ STARK OS</span>"
    f"<span class='model'>{MODEL}</span>"
    "</div>",
    unsafe_allow_html=True,
)

components.html(HUD_HTML, height=600)

tele_slot = st.empty()
bridge_slot = st.empty()
chat_box = st.container()

# ---------- system access at controls (nasa baba) ----------
with st.expander("⚙ SYSTEM ACCESS"):
    env_key = os.environ.get("GEMINI_API_KEY", "") or secret_key()
    if not env_key:
        st.text_input("Gemini API Key", type="password", key="api_key")
    api_key = env_key or st.session_state.get("api_key", "")

    st.text_area("Custom system instructions (JARVIS persona)", value=DEFAULT_PERSONA,
                 height=120, key="persona")
    st.toggle("🔊 Voice output", value=True, key="voice_on")
    upload = st.file_uploader("Image para sa analysis", type=["png", "jpg", "jpeg", "webp"],
                              key="img_upload")

b1, b2, b3 = st.columns(3)
with b1:
    st.button("🔊 Test Startup Greeting", on_click=greet, use_container_width=True)
with b2:
    st.button("🗑 Clear Memory", on_click=clear_memory, use_container_width=True)
with b3:
    dl_slot = st.empty()

# ---------- chat input (naka-pin sa ibaba ng page) ----------
user_text = st.chat_input("Sabihin ang 'Jarvis' o mag-type ng command...")

persona = st.session_state.get("persona", DEFAULT_PERSONA)
voice_on = st.session_state.get("voice_on", True)

if user_text:
    client = genai.Client(api_key=api_key) if api_key else None

    img_bytes, img_mime = None, "image/png"
    if upload is not None:
        raw = upload.getvalue()
        digest = hashlib.md5(raw).hexdigest()
        if digest not in st.session_state.used_images:
            st.session_state.used_images.append(digest)
            img_bytes, img_mime = raw, (upload.type or "image/png")

    history = list(st.session_state.messages)
    st.session_state.messages.append({"role": "user", "content": user_text,
                                      "img": img_bytes, "agent": None, "time": now()})

    bridge_slot.markdown(
        bridge_html(True, st.session_state.reply_id, st.session_state.reply_text, voice_on),
        unsafe_allow_html=True,
    )

    static_out = static_reply(user_text)
    if static_out is not None:
        reply, spoken, agent = static_out, STATIC_SPOKEN, "system"
    elif client is None:
        reply = ("Sir, I need your Gemini API key. Ilagay ito sa sidebar ng controls sa baba, "
                 "o sa Codespaces Secrets bilang GEMINI_API_KEY.")
        spoken, agent = reply, "conversation"
        st.session_state.api_status = "NO KEY"
    else:
        agent_pick, prompt = parse_command(user_text)
        agent = agent_pick or route(user_text, img_bytes is not None)
        if img_bytes is not None and agent_pick is None:
            agent = "vision"
        deep = bool(re.search(r"\bdeep\b", user_text, re.I))
        t0 = time.perf_counter()
        with st.spinner("Deep analysis in progress, Sir..." if deep else "Processing, Sir..."):
            try:
                reply, tokens = ask(client, agent, prompt, deep, img_bytes, img_mime,
                                    persona, history)
                st.session_state.api_status = "ONLINE"
            except Exception as e:
                reply = f"System error detected, Sir. {str(e)[:200]}"
                tokens = 0
                st.session_state.api_status = "ERROR"
        st.session_state.latency = int((time.perf_counter() - t0) * 1000)
        st.session_state.tokens = tokens
        spoken = reply

    st.session_state.messages.append({"role": "assistant", "content": reply,
                                      "agent": agent, "img": None, "time": now()})
    st.session_state.reply_id = uuid.uuid4().hex
    st.session_state.reply_text = spoken

# ---------- render (laging huli, para tama ang numbers at log) ----------
with chat_box:
    render_history(st.session_state.messages)

render_tele(tele_slot)

bridge_slot.markdown(
    bridge_html(False, st.session_state.reply_id, st.session_state.reply_text, voice_on),
    unsafe_allow_html=True,
)

log_text = "\n\n".join(f"[{m.get('time', '')}] {m['role'].upper()}: {m['content']}"
                       for m in st.session_state.messages) or "No conversation yet."
dl_slot.download_button("📥 Download Log (.txt)", data=log_text, file_name="jarvis_log.txt",
                        mime="text/plain", use_container_width=True, key="dl_log")