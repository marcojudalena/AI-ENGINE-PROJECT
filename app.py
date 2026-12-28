import base64
import datetime
import os
import re
import sqlite3
import time
import uuid
from contextlib import closing
from html import escape

import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import types

st.set_page_config(page_title="J.A.R.V.I.S.", page_icon="⚡", layout="wide",
                   initial_sidebar_state="collapsed")

# ======================= CONFIG =======================
MODEL_CHAIN = ["gemini-2.5-flash", "gemini-2.5-flash-lite"]   # unang susubukan ang una
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "jarvis_memory.db")
SESSION_ID = "main"
MEMORY_TURNS = 8                 # ilang huling palitan ang ipapadala sa model (mas mabilis)
MAX_TOKENS = 1024                # mas maikling sagot = mas mabilis
DEEP_TOKENS = 3072
REQUEST_TIMEOUT_MS = 45000       # 45 segundo, saka susubukan ulit
RETRIES_PER_MODEL = 2
GREETING = "All systems operational, sir. Awaiting your command."
STATIC_SPOKEN = "Done, Sir. The full result is on screen."
STATIC_WORDS = {"help", "money", "blueprint", "infographic"}
SENSITIVE_RE = re.compile(r"AIza[0-9A-Za-z_\-]{20,}|sk-[0-9A-Za-z_\-]{20,}|password|passwd|api[ _-]?key|secret",
                          re.I)
BUSY_HINTS = ("503", "429", "unavailable", "resource_exhausted", "overloaded", "high demand", "deadline")

PERSONA = (
    "You are J.A.R.V.I.S., the calm, witty, loyal and brilliant AI of Tony Stark. "
    "Speak with a calm British tone. Confident, precise, with a little dry humor. Never break character."
)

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
    "**Special:** `/help` `/money` `/blueprint` `/infographic` `/memory`\n\n"
    "**Memory:** `remember <bagay>` para mag-save. `forget memories` para burahin ang lahat ng alaala.\n\n"
    "**All commands:** " + "  ".join(f"`/{k}`" for k in COMMANDS) + "\n\n"
    "Sabihin ang *Jarvis* bago ang command para sa boses. Halimbawa: *Jarvis, hook para sa coffee shop ko*. "
    "Isama ang salitang *deep* para mas malalim ang pag-iisip."
)

WELCOME = "Systems online, Sir. Say 'Jarvis' followed by your command, or type /help to see all commands."

# ======================= DATABASE (SQLite memory) =======================
def db():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(db()) as conn, conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            agent TEXT,
            created TEXT NOT NULL)""")
        conn.execute("""CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            created TEXT NOT NULL)""")


def load_messages() -> list:
    with closing(db()) as conn:
        rows = conn.execute("SELECT role, content, agent, created FROM conversations "
                            "WHERE session = ? ORDER BY id", (SESSION_ID,)).fetchall()
    return [{"role": r["role"], "content": r["content"], "agent": r["agent"], "time": r["created"]}
            for r in rows]


def save_message(role: str, content: str, agent, when: str) -> None:
    with closing(db()) as conn, conn:
        conn.execute("INSERT INTO conversations (session, role, content, agent, created) VALUES (?, ?, ?, ?, ?)",
                     (SESSION_ID, role, content, agent, when))


def clear_conversation() -> None:
    with closing(db()) as conn, conn:
        conn.execute("DELETE FROM conversations WHERE session = ?", (SESSION_ID,))


def add_memory(text: str) -> None:
    with closing(db()) as conn, conn:
        conn.execute("INSERT INTO memories (content, created) VALUES (?, ?)", (text, now_date()))


def list_memories() -> list:
    with closing(db()) as conn:
        return [dict(r) for r in conn.execute("SELECT id, content, created FROM memories ORDER BY id").fetchall()]


def delete_memories() -> None:
    with closing(db()) as conn, conn:
        conn.execute("DELETE FROM memories")


init_db()

# ======================= STYLES =======================
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap');
:root { color-scheme: dark; }
html, body { background: #060b14 !important; }
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stMainBlockContainer"],
.main { background: transparent !important; }
.stApp { font-family: 'Inter', system-ui, sans-serif; color: #e6f7ff; }

header, [data-testid="stHeader"], [data-testid="stToolbar"], [data-testid="stDecoration"],
[data-testid="stSidebar"], [data-testid="collapsedControl"], [data-testid="stStatusWidget"],
#MainMenu, footer { display: none !important; }

.block-container { position: relative; z-index: 2; padding: 18px 28px 130px 96px !important; max-width: 1480px !important; }

body::before { content: ""; position: fixed; inset: 0; pointer-events: none; z-index: 0;
  background: radial-gradient(ellipse at 60% 0%, rgba(0,240,255,.08), transparent 50%),
              radial-gradient(ellipse at 95% 100%, rgba(217,70,239,.05), transparent 45%); }

/* ---------- LEFT ICON RAIL ---------- */
.rail { position: fixed; left: 0; top: 0; bottom: 0; width: 72px; z-index: 50; background: #070d18;
  border-right: 1px solid rgba(0,240,255,.10); display: flex; flex-direction: column; align-items: center;
  padding-top: 16px; gap: 14px; }
.ico { width: 40px; height: 40px; border-radius: 10px; display: flex; align-items: center; justify-content: center;
  color: #5d7a8c; }
.ico.on { background: rgba(0,240,255,.12); color: #00f0ff; box-shadow: 0 0 18px rgba(0,240,255,.45); }
.ico svg { width: 19px; height: 19px; fill: none; stroke: currentColor; stroke-width: 1.8; }

/* ---------- LOGO ---------- */
.logo { width: 44px; height: 44px; border-radius: 12px; border: 1px solid rgba(0,240,255,.45);
  display: flex; align-items: center; justify-content: center; background: rgba(0,240,255,.07);
  box-shadow: 0 0 18px rgba(0,240,255,.35); animation: lpulse 3s ease-in-out infinite; }
.logo svg { width: 22px; height: 22px; fill: none; stroke: #00f0ff; stroke-width: 1.4;
  filter: drop-shadow(0 0 4px #00f0ff); }
@keyframes lpulse { 50% { box-shadow: 0 0 26px rgba(0,240,255,.6); } }
.rail .logo + .ico { margin-top: 60px; }

/* ---------- TOP BAR ---------- */
.top { display: flex; justify-content: space-between; align-items: center; gap: 12px;
  padding-bottom: 14px; border-bottom: 1px solid rgba(0,240,255,.10); }
.crumb { font-size: 13px; letter-spacing: 2px; color: #00f0ff; font-family: 'JetBrains Mono', monospace; }
.crumb2 { font-size: 12px; color: #6f8799; margin-top: 3px; }
.top-r { display: flex; gap: 10px; align-items: center; }
.badge { display: inline-flex; align-items: center; gap: 8px; font-family: 'JetBrains Mono', monospace;
  font-size: 11px; letter-spacing: 1.5px; color: #8fe7f5; border: 1px solid rgba(0,240,255,.25);
  border-radius: 10px; padding: 8px 12px; background: rgba(8,20,36,.7); }
.badge i { width: 7px; height: 7px; border-radius: 50%; background: #34f5c5; box-shadow: 0 0 8px #34f5c5; }

/* ---------- HERO ---------- */
.hero { margin-top: 26px; }
.eyebrow { font-family: 'JetBrains Mono', monospace; font-size: 11px; letter-spacing: 3px; color: #00f0ff; }
h1 { font-size: 44px; font-weight: 700; color: #f4fdff; margin: 8px 0 6px; letter-spacing: -.5px; }
h1 span { background: linear-gradient(90deg, #34f5c5, #00f0ff 45%, #d946ef); -webkit-background-clip: text;
  background-clip: text; color: transparent; }
.hero p { color: #7f94a6; font-size: 15px; margin: 0; }

/* ---------- LAYOUT ---------- */
.grid { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 16px; margin-top: 22px; }
.main, .side { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
.card { background: rgba(11,18,32,.84); border: 1px solid rgba(0,240,255,.2); border-radius: 16px;
  padding: 18px; backdrop-filter: blur(12px); -webkit-backdrop-filter: blur(12px);
  box-shadow: 0 0 30px rgba(0,240,255,.06); }

/* ---------- BRAIN CARD ---------- */
.brain-card { padding: 0; overflow: hidden; }
.cv-head { display: flex; justify-content: space-between; align-items: flex-start; padding: 18px 18px 0; }
.cv-title { font-family: 'JetBrains Mono', monospace; font-size: 12px; letter-spacing: 2px; color: #00f0ff; }
.cv-title i { display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: #00f0ff;
  margin-right: 8px; box-shadow: 0 0 8px #00f0ff; }
.cv-sub { font-size: 13px; color: #6f8799; margin-top: 4px; }
.chip { display: none; font-family: 'JetBrains Mono', monospace; font-size: 11px; letter-spacing: 2px;
  padding: 7px 10px; border: 1px solid rgba(0,240,255,.4); border-radius: 8px; color: #34f5c5; }
.ci { display: inline-block; }
body.jstate-listening .ci, body.jstate-thinking .ci, body.jstate-speaking .ci { display: none; }
body.jstate-listening .cl, body.jstate-thinking .ct, body.jstate-speaking .cs { display: inline-block; }
.ct { color: #ffb347 !important; border-color: rgba(255,122,24,.5) !important; }

.brain-wrap { position: relative; height: 400px; display: flex; align-items: center; justify-content: center; }
.brain-wrap::before { content: ""; position: absolute; width: 420px; height: 420px; border-radius: 50%;
  background: radial-gradient(circle, rgba(0,240,255,.20), transparent 65%); }
.brain { position: relative; width: 520px; max-width: 92%; height: auto; overflow: visible;
  filter: drop-shadow(0 0 6px rgba(0,240,255,.6)); animation: float 6s ease-in-out infinite; }
@keyframes float { 50% { transform: translateY(-6px); } }
.outline { animation: op 4s ease-in-out infinite; }
@keyframes op { 50% { opacity: .55; } }
.n { fill: #00f0ff; transform-box: fill-box; transform-origin: center; animation: pn 2.4s ease-in-out infinite; }
@keyframes pn { 50% { transform: scale(1.9); opacity: .35; } }
.scan { animation: scan 3.2s linear infinite; }
@keyframes scan { 0% { transform: translateY(40px); opacity: 0; } 10% { opacity: 1; }
  90% { opacity: 1; } 100% { transform: translateY(230px); opacity: 0; } }
body.jstate-listening .scan { animation-duration: 2s; }
body.jstate-thinking .scan { animation-duration: 1s; }
body.jstate-speaking .scan { animation-duration: 1.6s; }
body.jstate-thinking .n { animation-duration: .6s; }
body.jstate-speaking .n { animation-duration: 1s; }
body.jstate-thinking .brain { animation-duration: 2s; }
body.jstate-listening .brain { animation-duration: 4s; }
body.jstate-speaking .brain { animation-duration: 3s; }

.cv-foot { display: flex; align-items: center; gap: 22px; border-top: 1px solid rgba(0,240,255,.12);
  padding: 14px 18px; background: rgba(5,9,18,.6); }
.fl { font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: 2px; color: #6f8799; }
.fv { font-size: 20px; font-weight: 600; color: #f4fdff; margin-top: 4px; }
.fv small { font-size: 11px; color: #34f5c5; letter-spacing: 1px; margin-left: 6px; }
.fdiv { width: 1px; height: 42px; background: rgba(0,240,255,.12); }
.eqm { display: flex; align-items: flex-end; gap: 3px; height: 26px; margin-top: 6px; }
.eqm span { width: 3px; height: var(--h); border-radius: 2px; background: #00e5ff; transform-origin: bottom;
  animation: tb var(--d) ease-in-out infinite alternate; }
body.jstate-thinking .eqm span { background: #ff9a4d; animation-duration: .3s !important; }
body.jstate-speaking .eqm span { background: #d946ef; animation-duration: .18s !important; }
body.jstate-listening .eqm span { animation-duration: .6s !important; }
@keyframes tb { from { transform: scaleY(.35); } to { transform: scaleY(1); } }

/* ---------- BENTO ---------- */
.bento { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
.bcard { padding: 16px; }
.bhead { display: flex; justify-content: space-between; align-items: flex-start; }
.bic { width: 36px; height: 36px; border-radius: 10px; display: flex; align-items: center; justify-content: center;
  background: rgba(0,240,255,.08); color: #00f0ff; }
.bic svg { width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 1.8; }
.pill { font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: 1.5px; color: #34f5c5; }
.pill::before { content: "● "; }
.btitle { font-weight: 600; font-size: 13px; letter-spacing: 1.5px; color: #f1fbff; margin-top: 14px; }
.bsub { font-size: 13px; color: #7f94a6; margin-top: 3px; }
.prog { height: 4px; border-radius: 4px; background: rgba(255,255,255,.07); margin-top: 14px; overflow: hidden; }
.prog i { display: block; height: 100%; border-radius: 4px; background: linear-gradient(90deg, #00f0ff, #22d3ee); }
.prog i.m { background: linear-gradient(90deg, #d946ef, #00f0ff); }
.pmeta { display: flex; justify-content: space-between; font-family: 'JetBrains Mono', monospace;
  font-size: 10px; letter-spacing: 1px; color: #6f8799; margin-top: 6px; }

/* ---------- SIGNAL STREAM ---------- */
.stream { padding: 16px 18px; }
.stt { font-family: 'JetBrains Mono', monospace; font-size: 12px; letter-spacing: 2px; color: #e6f7ff; }
.sts { font-size: 12px; color: #6f8799; margin-top: 3px; }
.sitem { display: flex; gap: 12px; padding: 10px 0; border-top: 1px solid rgba(0,240,255,.08); }
.sdot { width: 8px; height: 8px; border-radius: 50%; background: #00f0ff; margin-top: 6px;
  box-shadow: 0 0 10px #00f0ff; flex: none; }
.stitle { font-size: 14px; font-weight: 600; color: #f1fbff; }
.stitle span { font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #6f8799; margin-left: 10px; }
.sbody { font-size: 13px; color: #9fb3c4; margin-top: 3px; line-height: 1.5; }

/* ---------- RIGHT TELEMETRY ---------- */
.ptitle { display: flex; justify-content: space-between; align-items: center; font-family: 'JetBrains Mono', monospace;
  font-size: 12px; letter-spacing: 2px; color: #e6f7ff; }
.gwrap { position: relative; width: 200px; height: 200px; margin: 10px auto 0; }
.gwrap svg { width: 200px; height: 200px; transform: rotate(-90deg); }
.gval { position: absolute; inset: 0; display: flex; flex-direction: column; align-items: center;
  justify-content: center; }
.gval b { font-size: 42px; font-weight: 700; color: #f4fdff; }
.gval b small { font-size: 18px; color: #00f0ff; }
.gval span { font-family: 'JetBrains Mono', monospace; font-size: 10px; letter-spacing: 2px; color: #6f8799; }
.sb { margin-top: 12px; }
.sbr { display: flex; justify-content: space-between; font-size: 12px; color: #9fb3c4; }
.track { height: 5px; border-radius: 5px; background: rgba(255,255,255,.07); margin-top: 6px; overflow: hidden; }
.track i { display: block; height: 100%; border-radius: 5px; background: linear-gradient(90deg, #00f0ff, #d946ef); }
.tbars { display: flex; align-items: flex-end; gap: 4px; height: 110px; margin-top: 16px; }
.tbars span { flex: 1; height: var(--h); border-radius: 3px 3px 0 0; background: #00f0ff;
  box-shadow: 0 0 8px rgba(0,240,255,.4); transform-origin: bottom; animation: tb var(--d) ease-in-out infinite alternate; }
.tbars span.p { background: #c026d3; box-shadow: 0 0 8px rgba(217,70,239,.45); }
.tlab { display: flex; justify-content: space-between; font-family: 'JetBrains Mono', monospace;
  font-size: 10px; color: #6f8799; margin-top: 8px; }
.tag { font-family: 'JetBrains Mono', monospace; font-size: 9px; letter-spacing: 1.5px; color: #8fe7f5;
  border: 1px solid rgba(0,240,255,.25); border-radius: 6px; padding: 3px 6px; }
.agentrow { display: flex; align-items: center; gap: 12px; margin-top: 12px; }
.av { width: 40px; height: 40px; border-radius: 50%; background: linear-gradient(135deg, #00f0ff, #d946ef);
  box-shadow: 0 0 14px rgba(217,70,239,.35); flex: none; }
.an { font-weight: 600; font-size: 14px; color: #f1fbff; }
.as { font-size: 12px; color: #7f94a6; margin-top: 2px; }
.secbox { display: flex; gap: 12px; align-items: center; border: 1px solid rgba(0,240,255,.2);
  border-radius: 12px; padding: 12px; margin-top: 12px; background: rgba(5,9,18,.6); }
.secbox .sic { width: 36px; height: 36px; border-radius: 10px; background: rgba(52,245,197,.1);
  display: flex; align-items: center; justify-content: center; color: #34f5c5; flex: none; }
.secbox .sic svg { width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 1.8; }
.secbox b { font-size: 13px; color: #f1fbff; }
.secbox p { font-size: 12px; color: #7f94a6; margin: 3px 0 0; }

/* ---------- CHAT (glass) ---------- */
[data-testid="stChatMessage"] { background: rgba(11,18,32,.75) !important; backdrop-filter: blur(14px);
  -webkit-backdrop-filter: blur(14px); border: 1px solid rgba(0,240,255,.2);
  border-left: 3px solid #00f0ff; border-radius: 14px; }
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li {
  color: #eafcff; font-size: 16px; line-height: 1.65; }
[data-testid="stCaptionContainer"] p { color: #ffb347 !important; font-family: 'JetBrains Mono', monospace;
  letter-spacing: 1.5px; font-size: 11px !important; }
[data-testid="stBottom"], [data-testid="stBottom"] > div,
[data-testid="stBottomBlockContainer"], [data-testid="stBottomBlockContainer"] > div { background: transparent !important; }
[data-testid="stBottom"] { background: linear-gradient(180deg, rgba(6,11,20,0), rgba(6,11,20,.96) 45%) !important; }
[data-testid="stBottomBlockContainer"] { padding-left: 96px !important; max-width: 1480px !important; }
[data-testid="stChatInput"] { background: rgba(11,18,32,.85) !important; border: 1px solid rgba(0,240,255,.5) !important;
  border-radius: 14px !important; box-shadow: 0 0 18px rgba(0,240,255,.15) !important; }
[data-testid="stChatInput"] div { background-color: transparent !important; }
[data-testid="stChatInput"] textarea { background: transparent !important; color: #d6fbff !important;
  font-family: 'Inter', sans-serif !important; font-size: 16px !important; caret-color: #00f0ff; }
[data-testid="stChatInput"] textarea::placeholder { color: #5d7a8c !important; opacity: 1; }
[data-testid="stChatInput"] button { color: #00f0ff !important; }

/* ---------- API KEY: MALIIT NA ARROW SA TAAS NG NAV ---------- */
[data-testid="stExpander"] { position: fixed !important; left: 14px !important; top: 72px !important;
  width: 44px !important; z-index: 9999 !important; background: transparent !important;
  border: none !important; box-shadow: none !important; }
[data-testid="stExpander"] summary { width: 44px; height: 22px; padding: 0 !important; min-height: 0 !important;
  display: flex; align-items: center; justify-content: center; list-style: none; }
[data-testid="stExpander"] summary svg { display: none !important; }
[data-testid="stExpander"] summary p { font-size: 13px !important; color: rgba(120,150,170,.28) !important;
  margin: 0 !important; line-height: 1 !important; }
[data-testid="stExpander"] summary:hover p { color: rgba(120,150,170,.75) !important; }
[data-testid="stExpanderDetails"] { position: fixed !important; left: 84px !important; top: 72px !important;
  width: 300px !important; background: rgba(11,18,32,.96) !important; backdrop-filter: blur(10px);
  border: 1px solid rgba(0,240,255,.22) !important; border-radius: 12px; padding: 12px; }
[data-testid="stExpanderDetails"] label, [data-testid="stExpanderDetails"] p {
  color: #9fe9ff !important; font-size: 13px !important; }
[data-testid="stExpanderDetails"] input { background: #06121f !important; color: #d8fbff !important;
  border: 1px solid rgba(0,240,255,.35) !important; }
[data-testid="stExpanderDetails"] button { background: rgba(0,240,255,.08) !important; color: #00f0ff !important;
  border: 1px solid rgba(0,240,255,.5) !important; font-size: 12px !important; }

@media (max-width: 1100px) {
  .grid { grid-template-columns: 1fr; }
  .bento { grid-template-columns: 1fr; }
  .block-container { padding-left: 84px !important; }
}
</style>
"""

RAIL_HTML = """
<div class="rail">
  <div class="logo">
    <svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="2.2"/><ellipse cx="12" cy="12" rx="9" ry="4"/><ellipse cx="12" cy="12" rx="9" ry="4" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="9" ry="4" transform="rotate(-60 12 12)"/></svg>
  </div>
  <div class="ico on"><svg viewBox="0 0 24 24"><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg></div>
  <div class="ico"><svg viewBox="0 0 24 24"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/></svg></div>
  <div class="ico"><svg viewBox="0 0 24 24"><path d="M3 12h4l3-8 4 16 3-8h4"/></svg></div>
</div>
"""

BRAIN_NODES = [(140, 120), (120, 170), (170, 150), (260, 120), (280, 170),
               (230, 150), (200, 90), (200, 200), (150, 240), (250, 240)]
NODE_SVG = "".join(
    f'<circle class="n" cx="{x}" cy="{y}" r="3.6" style="animation-delay:{i * 0.25:.2f}s"/>'
    for i, (x, y) in enumerate(BRAIN_NODES)
)

BRAIN_SVG = (
    '<svg class="brain" viewBox="0 0 400 300" aria-hidden="true">'
    '<defs><linearGradient id="bgl" x1="0" y1="0" x2="1" y2="1">'
    '<stop offset="0" stop-color="#00f0ff"/><stop offset="1" stop-color="#d946ef"/></linearGradient></defs>'
    '<g class="outline" fill="none" stroke="url(#bgl)" stroke-width="1.6">'
    '<path d="M200 58 C150 28 84 48 74 108 C44 126 52 186 82 198 C76 250 132 282 200 266"/>'
    '<path d="M200 58 C250 28 316 48 326 108 C356 126 348 186 318 198 C324 250 268 282 200 266"/>'
    '<path d="M120 110 C140 130 150 150 140 180"/><path d="M280 110 C260 130 250 150 260 180"/>'
    '<path d="M110 160 C140 150 160 170 190 160"/><path d="M290 160 C260 150 240 170 210 160"/>'
    '<path d="M130 230 C160 215 180 240 200 226"/><path d="M270 230 C240 215 220 240 200 226"/>'
    '</g>'
    '<g fill="none" stroke="rgba(217,70,239,.55)" stroke-width="1.2" stroke-dasharray="6 6">'
    '<path d="M90 150 L150 150 L180 120"/><path d="M310 150 L250 150 L220 120"/>'
    '<path d="M140 240 L170 200 L200 200"/><path d="M260 240 L230 200 L200 200"/>'
    '</g>'
    '<path d="M200 58 L200 266" fill="none" stroke="rgba(0,240,255,.35)" stroke-dasharray="4 6"/>'
    f'<g class="nodes">{NODE_SVG}</g>'
    '<rect class="scan" x="60" y="40" width="280" height="2" fill="#00f0ff"/>'
    '</svg>'
)

# ======================= VOICE + BRIDGE (browser side) =======================
VOICE_HTML = r"""
<!DOCTYPE html>
<html><head><meta charset="utf-8">
<style>
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500&family=Inter:wght@400;600&display=swap');
html, body { margin:0; background:transparent; overflow:hidden; font-family:'Inter', sans-serif; }
#mic { display:block; margin:0 auto; padding:9px 20px; border-radius:10px; border:1px solid #00f0ff;
  background:rgba(6,14,26,.7); color:#00f0ff; font-family:'JetBrains Mono', monospace; letter-spacing:2px; font-size:12px;
  cursor:pointer; box-shadow:0 0 18px rgba(0,240,255,.3); }
#mic:hover { background:rgba(0,240,255,.14); }
#msg { text-align:center; color:#7ef6ff; font-size:13px; min-height:18px; margin-top:6px; }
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


def now_date() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def secret_key() -> str:
    try:
        return str(st.secrets["GEMINI_API_KEY"])
    except Exception:
        return ""


def md(html: str) -> None:
    """Nililinis ang HTML para hindi ito maituring na code block ng Streamlit."""
    st.markdown("\n".join(line.strip() for line in html.strip().splitlines()), unsafe_allow_html=True)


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


def memory_reply(text: str):
    """Mga memory command. Returns (reply, spoken) o None kung hindi memory command."""
    low = text.strip().lower()
    if low in ("/memory", "memory", "show memory"):
        items = list_memories()
        if not items:
            msg = "Wala pa akong long-term memory, Sir. Sabihin ang 'remember' at ang bagay na dapat kong tandaan."
            return msg, "Wala pa akong long-term memory, Sir."
        lines = "\n".join(f"- {m['content']}  ({m['created']})" for m in items)
        return f"**Long-term memory ({len(items)}):**\n{lines}", f"May {len(items)} na alaala, Sir."
    if low in ("forget memories", "/forget", "clear long-term memory"):
        delete_memories()
        return "Nabura na ang lahat ng long-term memory, Sir.", "Nabura na ang lahat ng alaala, Sir."
    if low.startswith("remember "):
        note = text.strip()[9:].strip()
        if not note:
            return "Ano ang dapat kong tandaan, Sir?", "Ano ang dapat kong tandaan, Sir?"
        if SENSITIVE_RE.search(note):
            msg = ("Hindi ko sine-save ang mga password, API key, o sensitibong credential, Sir. "
                   "Ilagay ang mga ito sa Codespaces Secrets.")
            return msg, msg
        add_memory(note)
        return f"Noted, Sir. Tandaan ko na: {note}", "Noted, Sir. Naka-save na sa alaala."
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


def long_term_block() -> str:
    items = list_memories()
    if not items:
        return ""
    facts = "\n".join(f"- {m['content']}" for m in items[-20:])
    return f"\n\nLong-term notes about Sir (use only if relevant):\n{facts}"


def _is_busy(err: Exception) -> bool:
    text = str(err).lower()
    return any(h in text for h in BUSY_HINTS)


def ask(client, agent, prompt, deep, history):
    """Retry na may backoff at fallback sa ibang model. Returns (reply, tokens, model_used)."""
    contents = []
    for m in history[-MEMORY_TURNS * 2:]:
        contents.append(types.Content(
            role="user" if m["role"] == "user" else "model",
            parts=[types.Part.from_text(text=m["content"])],
        ))
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=prompt)]))

    system = f"{PERSONA}\n\nCurrent role: {AGENTS[agent]}\n\n{BASE_RULES}{long_term_block()}"
    if deep:
        system += "\nThink through the problem thoroughly before giving the final answer."

    base = {"system_instruction": system, "temperature": 0.5,
            "max_output_tokens": DEEP_TOKENS if deep else MAX_TOKENS,
            "http_options": types.HttpOptions(timeout=REQUEST_TIMEOUT_MS)}
    last_error = None

    for model in MODEL_CHAIN:
        for attempt in range(RETRIES_PER_MODEL):
            try:
                try:
                    cfg = types.GenerateContentConfig(
                        **base, thinking_config=types.ThinkingConfig(thinking_budget=1024 if deep else 0))
                    res = client.models.generate_content(model=model, contents=contents, config=cfg)
                except Exception as e:
                    # Kung hindi suportado ang thinking config sa model, ulitin nang wala ito
                    if "thinking" not in str(e).lower():
                        raise
                    res = client.models.generate_content(model=model, contents=contents,
                                                         config=types.GenerateContentConfig(**base))
                reply = (res.text or "").strip() or "I did not catch a clear answer, Sir. Please repeat the command."
                usage = getattr(res, "usage_metadata", None)
                tokens = getattr(usage, "total_token_count", 0) or 0
                return reply, tokens, model
            except Exception as e:
                last_error = e
                if not _is_busy(e):
                    raise  # maling key, maling model, atbp.: huwag na ulitin
                time.sleep(min(8, 1.5 * (2 ** attempt)))  # 1.5s, 3s, 6s...

    raise RuntimeError(f"Busy pa ang lahat ng model, Sir. Subukan ulit sa isang minuto. ({str(last_error)[:150]})")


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


def dashboard_html() -> str:
    s = st.session_state
    online = s.api_status == "ONLINE"
    health = {"ONLINE": 98, "READY": 100, "NO KEY": 40, "ERROR": 45}.get(s.api_status, 98)
    circ = 2 * 3.14159 * 84
    offset = round(circ * (1 - health / 100), 1)
    lat_pct = max(5, 100 - min(s.latency, 5000) // 50)
    ctx_pct = min(100, int(len(s.messages) / max(1, MEMORY_TURNS * 2) * 100))
    sig_pct = 99 if online else 50
    load = min(99, s.tokens // 25) if s.tokens else 0
    status_cls = {"ONLINE": "ok", "ERROR": "bad", "NO KEY": "bad"}.get(s.api_status, "warn")
    utc = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%M:%S UTC")
    mem_count = len(list_memories())

    tele = "".join(
        f'<span class="{"p" if i % 2 else "c"}" style="--h:{20 + (i * 37) % 80}px;'
        f'--d:{0.5 + (i % 5) * 0.12:.2f}s"></span>'
        for i in range(24)
    )
    eq = "".join(
        f'<span style="--h:{10 + (i * 29) % 26}px;--d:{0.4 + (i % 6) * 0.1:.2f}s"></span>'
        for i in range(18)
    )

    items = ""
    for m in reversed(s.messages[-3:]):
        who = "SIR" if m["role"] == "user" else "JARVIS"
        body = escape(m["content"][:110]) + ("…" if len(m["content"]) > 110 else "")
        items += (f'<div class="sitem"><div class="sdot"></div><div><div class="stitle">{who}'
                  f'<span>{escape(m.get("time") or "")}</span></div><div class="sbody">{body}</div></div></div>')
    if not items:
        items = ('<div class="sitem"><div class="sdot"></div><div class="sbody">'
                 'Walang aktibidad pa, Sir. Sabihin ang "Jarvis" o mag-type sa ibaba.</div></div>')

    return f"""
    <div class="top">
      <div>
        <div class="crumb">JARVIS / NEURAL INTERFACE</div>
        <div class="crumb2">Personal command center · Stark OS</div>
      </div>
      <div class="top-r">
        <span class="badge"><i></i>SYSTEM ONLINE</span>
        <span class="badge">LOCAL SIMULATION &nbsp;|&nbsp; {utc}</span>
      </div>
    </div>
    <div class="hero">
      <div class="eyebrow">SYSTEM OVERVIEW · DEMO</div>
      <h1>Welcome back, <span>Operator.</span></h1>
      <p>Your neural command deck is ready. Say "Jarvis" with your command, or type below.</p>
    </div>
    <div class="grid">
      <div class="main">
        <div class="card brain-card">
          <div class="cv-head">
            <div>
              <div class="cv-title"><i></i>CORE VISUALIZER / 8D</div>
              <div class="cv-sub">Neural network · activity view</div>
            </div>
            <span class="chip ci">STANDBY</span>
            <span class="chip cl">LISTENING</span>
            <span class="chip ct">PROCESSING</span>
            <span class="chip cs">SPEAKING</span>
          </div>
          <div class="brain-wrap">{BRAIN_SVG}</div>
          <div class="cv-foot">
            <div>
              <div class="fl">NEURAL LOAD</div>
              <div class="fv">{load}%<small>{"OPTIMAL" if online else "STANDBY"}</small></div>
            </div>
            <div class="fdiv"></div>
            <div>
              <div class="fl">SIGNAL FLOW</div>
              <div class="eqm">{eq}</div>
            </div>
          </div>
        </div>
        <div class="bento">
          <div class="card bcard">
            <div class="bhead">
              <div class="bic"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/></svg></div>
              <span class="pill">ACTIVE</span>
            </div>
            <div class="btitle">NEURAL SYNC</div>
            <div class="bsub">Aufgaben koordinieren</div>
            <div class="prog"><i style="width:{sig_pct}%"></i></div>
            <div class="pmeta"><span>CAPACITY</span><span>{sig_pct}%</span></div>
          </div>
          <div class="card bcard">
            <div class="bhead">
              <div class="bic"><svg viewBox="0 0 24 24"><ellipse cx="12" cy="12" rx="9" ry="5"/><circle cx="12" cy="12" r="2.5"/></svg></div>
              <span class="pill">ACTIVE</span>
            </div>
            <div class="btitle">CONTEXT MEMORY</div>
            <div class="bsub">{len(s.messages)} mensahe · {mem_count} alaala</div>
            <div class="prog"><i class="m" style="width:{ctx_pct}%"></i></div>
            <div class="pmeta"><span>CAPACITY</span><span>{ctx_pct}%</span></div>
          </div>
          <div class="card bcard">
            <div class="bhead">
              <div class="bic"><svg viewBox="0 0 24 24"><path d="M4 10v4M8 7v10M12 4v16M16 8v8M20 10v4"/></svg></div>
              <span class="pill">{escape(s.api_status)}</span>
            </div>
            <div class="btitle">VOICE ENGINE</div>
            <div class="bsub">Sprachinterface</div>
            <div class="prog"><i style="width:{lat_pct}%"></i></div>
            <div class="pmeta"><span>LATENCY</span><span>{s.latency} ms</span></div>
          </div>
        </div>
        <div class="card stream">
          <div class="stt">SIGNAL STREAM</div>
          <div class="sts">Huling 3 na palitan · naka-save sa SQLite</div>
          {items}
        </div>
      </div>
      <div class="side">
        <div class="card">
          <div class="ptitle"><span>SYSTEM HEALTH</span></div>
          <div class="gwrap">
            <svg viewBox="0 0 200 200">
              <defs><linearGradient id="hg" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0" stop-color="#00f0ff"/><stop offset="1" stop-color="#d946ef"/></linearGradient></defs>
              <circle cx="100" cy="100" r="84" fill="none" stroke="rgba(0,240,255,.1)" stroke-width="12"/>
              <circle cx="100" cy="100" r="84" fill="none" stroke="url(#hg)" stroke-width="12" stroke-linecap="round"
                stroke-dasharray="{circ:.1f}" stroke-dashoffset="{offset}"/>
            </svg>
            <div class="gval"><b>{health}<small>%</small></b><span>EFFICIENCY</span></div>
          </div>
          <div class="sb"><div class="sbr"><span>Response latency</span><span>{s.latency} ms</span></div>
            <div class="track"><i style="width:{lat_pct}%"></i></div></div>
          <div class="sb"><div class="sbr"><span>Context window</span><span>{ctx_pct}%</span></div>
            <div class="track"><i style="width:{ctx_pct}%"></i></div></div>
          <div class="sb"><div class="sbr"><span>Signal quality</span><span>{sig_pct}%</span></div>
            <div class="track"><i style="width:{sig_pct}%"></i></div></div>
        </div>
        <div class="card">
          <div class="ptitle"><span>LIVE TELEMETRY</span><span class="tag">SIMULATED</span></div>
          <div class="tbars">{tele}</div>
          <div class="tlab"><span>-20S</span><span>-10S</span><span>NOW</span></div>
        </div>
        <div class="card">
          <div class="ptitle"><span>ACTIVE AGENT</span></div>
          <div class="agentrow">
            <div class="av"></div>
            <div>
              <div class="an">{escape(s.agent.upper())}</div>
              <div class="as">Model: <span style="color:#34f5c5">{escape(s.get("model_used", "-"))}</span></div>
            </div>
          </div>
        </div>
        <div class="card">
          <div class="ptitle"><span>SECURITY STATUS</span></div>
          <div class="secbox">
            <div class="sic"><svg viewBox="0 0 24 24"><path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/></svg></div>
            <div>
              <b>Lokal na Modo</b>
              <p>Walang panlabas na aksyon. Ang API key ay nasa arrow sa itaas ng navigation.</p>
            </div>
          </div>
        </div>
      </div>
    </div>
    """


def build_log() -> str:
    if not st.session_state.messages:
        return "No conversation yet."
    return "\n\n".join(f"[{m.get('time') or ''}] {m['role'].upper()}: {m['content']}"
                       for m in st.session_state.messages)


def clear_memory():
    """Binubura ang usapan sa screen at sa database. Hindi binubura ang long-term memory."""
    clear_conversation()
    st.session_state.messages = []
    st.session_state.reply_id = ""
    st.session_state.reply_text = ""
    st.session_state.api_status = "READY"
    st.session_state.agent = "standby"


# ======================= SESSION =======================
for k, v in {"reply_id": "", "reply_text": "", "api_status": "READY",
             "latency": 0, "tokens": 0, "agent": "standby", "model_used": "-"}.items():
    st.session_state.setdefault(k, v)

if "messages" not in st.session_state:
    st.session_state.messages = load_messages()

env_key = os.environ.get("GEMINI_API_KEY", "") or secret_key()
api_key = env_key or st.session_state.get("api_key", "")
voice_on = st.session_state.get("voice_on", True)

# ======================= PAGE =======================
st.markdown(CSS, unsafe_allow_html=True)
md(RAIL_HTML)

components.html(VOICE_HTML, height=64)
log_slot = st.container()
bridge_slot = st.empty()

user_text = st.chat_input("Sabihin ang 'Jarvis' o mag-type ng command...")

if user_text:
    t_now = now()
    st.session_state.messages.append({"role": "user", "content": user_text, "agent": None, "time": t_now})
    save_message("user", user_text, None, t_now)
    bridge_slot.markdown(bridge_html(True, st.session_state.reply_id, st.session_state.reply_text, voice_on),
                         unsafe_allow_html=True)

    mem_out = memory_reply(user_text)
    static_out = None if mem_out else static_reply(user_text)
    client = genai.Client(api_key=api_key) if api_key else None

    if mem_out is not None:
        reply, spoken, agent = mem_out[0], mem_out[1], "memory"
    elif static_out is not None:
        reply, spoken, agent = static_out, STATIC_SPOKEN, "system"
    elif client is None:
        reply = ("Sir, kailangan ko ng Gemini API key. I-click ang maliit na arrow sa itaas ng navigation "
                 "at ilagay ito, o i-save sa Codespaces Secrets bilang GEMINI_API_KEY.")
        spoken, agent = reply, "conversation"
        st.session_state.api_status = "NO KEY"
    else:
        agent_pick, prompt = parse_command(user_text)
        agent = agent_pick or route(user_text)
        deep = bool(re.search(r"\bdeep\b", user_text, re.I))
        t0 = time.perf_counter()
        try:
            reply, tokens, used = ask(client, agent, prompt, deep, st.session_state.messages[:-1])
            st.session_state.api_status = "ONLINE"
            st.session_state.model_used = used
        except Exception as e:
            reply = f"System error detected, Sir. {str(e)[:200]}"
            tokens = 0
            st.session_state.api_status = "ERROR"
        st.session_state.latency = int((time.perf_counter() - t0) * 1000)
        st.session_state.tokens = tokens
        spoken = reply

    st.session_state.agent = agent
    t_reply = now()
    st.session_state.messages.append({"role": "assistant", "content": reply, "agent": agent, "time": t_reply})
    save_message("assistant", reply, agent, t_reply)
    st.session_state.reply_id = uuid.uuid4().hex
    st.session_state.reply_text = spoken

# ======================= RENDER =======================
md(dashboard_html())

with log_slot:
    render_history(st.session_state.messages)

bridge_slot.markdown(bridge_html(False, st.session_state.reply_id, st.session_state.reply_text, voice_on),
                     unsafe_allow_html=True)

# ======================= ARROW: API KEY, VOICE, MEMORY, LOG =======================
with st.expander("›"):
    if not env_key:
        st.text_input("Gemini API Key", type="password", key="api_key")
    else:
        st.caption("API key naka-save na sa system.")
    st.toggle("🔊 Voice output", value=True, key="voice_on")
    c1, c2 = st.columns(2)
    with c1:
        st.button("🗑 Clear Chat", on_click=clear_memory, use_container_width=True)
    with c2:
        st.download_button("📥 Download Log", data=build_log(), file_name="jarvis_log.txt",
                           mime="text/plain", use_container_width=True, key="dl_log")