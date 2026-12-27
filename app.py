import datetime
import json
import math
import os
import queue
import random
import re
import sys
import threading
import time
import tkinter as tk
import urllib.request
from io import BytesIO

import pyttsx3
import sounddevice as sd
from PIL import ImageGrab
from vosk import KaldiRecognizer, Model
from google import genai
from google.genai import types

# ======================= CONFIG =======================
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "PASTE_YOUR_GEMINI_KEY_HERE")
MODEL = "gemini-2.5-flash"
LOCAL_LLM_URL = "http://localhost:1234/v1/chat/completions"   # LM Studio
LOCAL_LLM_MODEL = "local-model"
VAULT_PATH = r"C:\jarvis\vault"                               # Obsidian vault
VOSK_PATH = r"C:\jarvis\models\vosk-model-small-en-us-0.15"
SAMPLE_RATE = 16000
WAKE_WORDS = ("jarvis", "javis", "jarbis")
COMMAND_WINDOW = 8          # segundo na naghihintay ng command pagkatapos tawagin si Jarvis
MEMORY_TURNS = 8
SPEECH_RATE = 175
SCREEN_WORDS = ("analyze this screen", "analyze screen", "screenshot", "look at this", "tingnan")

BASE_RULES = (
    "Address the user as Sir. Reply in the user's language: English, Tagalog, or Taglish. "
    "Your reply will be spoken aloud, so use no markdown, no bullet symbols, no emojis, "
    "and no code blocks unless explicitly asked. "
    "Think carefully before answering. Lead with the direct answer, then the key reasoning "
    "in two or three short sentences. Never repeat yourself or restate the question. "
    "If you are not certain, say so and state your confidence. "
    "Never claim live internet access unless search results were provided."
)

AGENTS = {
    "core": "You are J.A.R.V.I.S., Tony Stark's calm, witty, loyal and brilliant AI. Confident and precise.",
    "engineer": "You are a senior software engineer. Find the root cause before fixing. Give correct, complete code when needed.",
    "analyst": "You are a quantitative analyst. Work through calculations carefully, check units, and state assumptions.",
    "tutor": "You are a patient tutor. Explain simply and give one concrete example.",
    "creative": "You are a creative director for social media. Produce original, polished ideas with a premium tone. Avoid clichés.",
    "vision": "You are a vision analyst. Describe what is visible precisely. Separate facts from guesses and flag anything unclear.",
}

# Slash commands (galing sa "AI Commands for Creators"). Sabihin: "Jarvis, hook ..."
COMMANDS = {
    "hook":         ("creative", "Write 5 scroll-stopping first lines for this topic. Number them."),
    "reel":         ("creative", "Give 10 Reel ideas for this niche, one line each."),
    "script":       ("creative", "Write a short-form video script: hook, three beats, and a CTA. Plain spoken lines."),
    "caption":      ("creative", "Write a caption with a clear call to action."),
    "hashtags":     ("creative", "Suggest 8 relevant hashtags. Mix broad and niche tags."),
    "carousel":     ("creative", "Plan a 7-slide carousel: a title slide, then one point per slide."),
    "storysequence":("creative", "Plan a 5-slide story sequence with one clear message per slide."),
    "headline":     ("creative", "Write 5 catchy headlines."),
    "cta":          ("creative", "Write 3 calls to action that get people to comment."),
    "storytime":    ("creative", "Write a short storytime with setup, turning point and payoff."),
    "contentplan":  ("creative", "Build a 30-day content plan in weekly blocks."),
    "pillars":      ("creative", "Suggest 5 content pillars with one sentence each."),
    "trending":     ("core", "Suggest trending topic angles for this niche. Say clearly that you cannot verify live trends without a search."),
    "niche":        ("core", "Help narrow this down to one specific niche and explain why."),
    "bio":          ("creative", "Write a clear profile bio under 150 characters."),
    "reply":        ("creative", "Write a friendly reply to this comment."),
    "dmreply":      ("creative", "Write a polite direct message reply."),
    "repurpose":    ("creative", "Turn this into posts for three different platforms."),
    "thread":       ("creative", "Turn this idea into a six-post thread."),
    "listicle":     ("creative", "Turn this topic into a numbered list article."),
    "faq":          ("creative", "Answer this as a clear FAQ entry."),
    "myth":         ("creative", "Write a myth-versus-fact post."),
    "beforeafter":  ("creative", "Write a before-and-after story structure. Do not invent results."),
    "relatable":    ("creative", "Write a relatable everyday-life post."),
}

ROUTES = {
    "engineer": ["code", "python", "bug", "error", "script", "program", "function", "debug", "install", "app"],
    "analyst": ["calculate", "compute", "percent", "how many", "math", "solve", "total", "convert", "budget", "average"],
    "tutor": ["explain", "teach", "learn", "meaning", "translate", "what is", "why does", "how does"],
    "creative": ["write", "poem", "caption", "slogan", "idea", "story", "design", "name for"],
}

STATE_COLORS = {"idle": "#0b7a8c", "listening": "#00e5ff", "thinking": "#ff7a18", "speaking": "#00ffd0"}
STATE_SPEED = {"idle": 0.6, "listening": 2.5, "thinking": 6.0, "speaking": 2.0}
STATE_TEXT = {
    "idle": 'STANDBY  //  SAY "JARVIS"',
    "listening": "LISTENING, SIR",
    "thinking": "DEEP ANALYSIS IN PROGRESS",
    "speaking": "SPEAKING",
}


# ======================= VAULT (OBSIDIAN MEMORY) =======================
def _jarvis_dir() -> str:
    path = os.path.join(VAULT_PATH, "Jarvis")
    os.makedirs(path, exist_ok=True)
    return path


def vault_log(question: str, answer: str) -> None:
    today = datetime.date.today().isoformat()
    stamp = datetime.datetime.now().strftime("%H:%M")
    with open(os.path.join(_jarvis_dir(), f"{today}.md"), "a", encoding="utf-8") as f:
        f.write(f"\n### {stamp}\n**Sir:** {question}\n\n**Jarvis:** {answer}\n")


def vault_remember(note: str) -> None:
    with open(os.path.join(_jarvis_dir(), "Memory.md"), "a", encoding="utf-8") as f:
        f.write(f"- {datetime.date.today().isoformat()}: {note}\n")


def vault_recall(max_chars: int = 1500) -> str:
    """Basahin ang permanent memory at ang huling bahagi ng pinakabagong daily note."""
    parts = []
    mem = os.path.join(_jarvis_dir(), "Memory.md")
    if os.path.isfile(mem):
        with open(mem, encoding="utf-8") as f:
            parts.append(f.read()[-max_chars:])
    return "\n".join(parts).strip()


# ======================= HELPERS =======================
def route(text: str) -> str:
    for agent, words in ROUTES.items():
        if any(w in text for w in words):
            return agent
    return "core"


def grab_screen() -> bytes:
    img = ImageGrab.grab().convert("RGB")
    img.thumbnail((1280, 1280))
    buf = BytesIO()
    img.save(buf, format="JPEG", quality=80)
    return buf.getvalue()


def clean_for_speech(text: str) -> str:
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"[*#_`>|]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def ask_local(system: str, text: str) -> str:
    """Private mode: LM Studio sa sariling makina. Walang internet, walang bayad."""
    body = {
        "model": LOCAL_LLM_MODEL,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
        "temperature": 0.5,
    }
    req = urllib.request.Request(
        LOCAL_LLM_URL, data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.load(r)
    return data["choices"][0]["message"]["content"].strip()


# ======================= APP =======================
class Jarvis(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("J.A.R.V.I.S. // STARK OS")
        self.geometry("1000x780")
        self.configure(bg="#02060c")

        self.canvas = tk.Canvas(self, bg="#02060c", highlightthickness=0, height=340)
        self.canvas.pack(fill="x")

        self.status = tk.Label(self, text="", fg=STATE_COLORS["idle"], bg="#02060c",
                               font=("Consolas", 14, "bold"))
        self.status.pack(pady=4)

        self.log = tk.Text(self, bg="#04101c", fg="#bfefff", font=("Consolas", 11), wrap="word",
                           bd=0, padx=14, pady=10, state="disabled", relief="flat")
        self.log.pack(fill="both", expand=True, padx=20, pady=(0, 8))
        self.log.tag_config("you", foreground="#ffb347")
        self.log.tag_config("jarvis", foreground="#00e5ff")

        self.entry = tk.Entry(self, bg="#04101c", fg="#00e5ff", insertbackground="#00e5ff",
                              font=("Consolas", 12), relief="flat")
        self.entry.pack(fill="x", padx=20, pady=(0, 16), ipady=6)
        self.entry.bind("<Return>", self._typed)

        if not os.path.isdir(VOSK_PATH):
            sys.exit(f"Hindi mahanap ang Vosk model sa: {VOSK_PATH}")
        self.vosk = Model(VOSK_PATH)

        self.client = None
        if GEMINI_API_KEY and "PASTE_YOUR" not in GEMINI_API_KEY:
            self.client = genai.Client(api_key=GEMINI_API_KEY)

        self.ui_q: queue.Queue = queue.Queue()
        self.audio_q: queue.Queue = queue.Queue()
        self.cmd_q: queue.Queue = queue.Queue()
        self.muted = threading.Event()
        self.awake_until = 0.0
        self.state = "idle"
        self.angle = 0.0
        self.tick_count = 0
        self.memory: list = []                 # short chat memory (worker thread lang ang gumagamit)
        self.recall = vault_recall()           # long-term memory mula sa Obsidian vault

    # ---------- thread-safe UI messaging ----------
    def ui(self, kind, payload):
        self.ui_q.put((kind, payload))

    def start(self):
        threading.Thread(target=self._listen, daemon=True).start()
        threading.Thread(target=self._worker, daemon=True).start()
        self.ui("log", ("JARVIS", "Systems online, Sir. Say 'Jarvis' followed by your command."))
        self.after(33, self._tick)

    # ---------- listening (offline wake word) ----------
    def _listen(self):
        rec = KaldiRecognizer(self.vosk, SAMPLE_RATE)

        def callback(indata, frames, tinfo, status):
            self.audio_q.put(bytes(indata))

        need_reset = False
        with sd.RawInputStream(samplerate=SAMPLE_RATE, blocksize=4000, dtype="int16",
                               channels=1, callback=callback):
            while True:
                data = self.audio_q.get()
                if self.muted.is_set():          # huwag pakinggan ang sariling boses
                    need_reset = True
                    continue
                if need_reset:
                    rec.Reset()
                    need_reset = False
                if rec.AcceptWaveform(data):
                    self._on_speech(json.loads(rec.Result()).get("text", ""))
                else:
                    partial = json.loads(rec.PartialResult()).get("partial", "")
                    if self._after_wake(partial) is not None and self.state == "idle":
                        self.awake_until = time.time() + COMMAND_WINDOW
                        self.ui("state", "listening")

    def _after_wake(self, text: str):
        for w in WAKE_WORDS:
            i = text.find(w)
            if i != -1:
                return text[i + len(w):].strip(" ,.")
        return None

    def _on_speech(self, text: str):
        t = text.lower().strip()
        if not t:
            return
        rest = self._after_wake(t)
        if rest is not None:
            if rest:
                self._submit(rest)
            else:
                self.awake_until = time.time() + COMMAND_WINDOW
                self.ui("state", "listening")
        elif time.time() < self.awake_until:
            self._submit(t)

    def _typed(self, _event=None):
        text = self.entry.get().strip()
        if text:
            self.entry.delete(0, "end")
            self._submit(text)

    def _submit(self, text: str):
        self.awake_until = 0.0
        self.ui("state", "thinking")
        self.cmd_q.put(text)

    # ---------- brain + voice worker ----------
    def _worker(self):
        while True:
            cmd = self.cmd_q.get()
            self.ui("log", ("YOU", cmd))
            try:
                answer = self._think(cmd)
            except Exception as e:
                answer = f"System error detected, Sir. {str(e)[:160]}"
            self.ui("log", ("JARVIS", answer))
            self.ui("state", "speaking")
            self.muted.set()
            self._speak(answer)
            time.sleep(0.5)
            self.muted.clear()
            self.ui("state", "idle")

    def _think(self, text: str) -> str:
        low = text.lower().strip()

        # 1) Permanent memory: "remember ..."
        if low.startswith("remember "):
            note = text[9:].strip()
            vault_remember(note)
            self.recall = vault_recall()
            return "Noted, Sir. I have saved that to your vault."

        # 2) Private mode: "private ..." o "offline ..."
        private = False
        for p in ("private ", "offline "):
            if low.startswith(p):
                private = True
                text = text[len(p):]
                low = text.lower().strip()
                break

        if self.client is None and not private:
            return ("Sir, I need your Gemini API key first. Set the GEMINI_API_KEY environment "
                    "variable or put it in the code.")

        # 3) Slash command: "hook ...", "carousel ...", atbp.
        words = text.split(None, 1)
        first = words[0].lower().lstrip("/") if words else ""
        rest = words[1] if len(words) > 1 else ""
        image = grab_screen() if any(w in low for w in SCREEN_WORDS) else None

        if first in COMMANDS:
            agent, instr = COMMANDS[first]
            prompt = f"{instr}\nTopic: {rest or 'no topic given, ask for it in one short line'}"
        else:
            agent = "vision" if image else route(low)
            prompt = text

        deep = "deep" in low
        system = f"{AGENTS[agent]}\n\n{BASE_RULES}"
        if self.recall:
            system += f"\n\nSir's notes from his Obsidian vault:\n{self.recall}"

        if private:
            answer = ask_local(system, prompt)
        else:
            answer = self._ask_gemini(system, prompt, image, deep)

        vault_log(text, answer)
        return answer

    def _ask_gemini(self, system, prompt, image, deep) -> str:
        parts = []
        if image:
            parts.append(types.Part.from_bytes(data=image, mime_type="image/jpeg"))
        parts.append(types.Part.from_text(text=prompt))
        contents = self.memory[-MEMORY_TURNS * 2:] + [types.Content(role="user", parts=parts)]

        cfg = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.5,
            max_output_tokens=4096 if deep else 2048,
            thinking_config=types.ThinkingConfig(thinking_budget=4096 if deep else 1024),
        )
        r = self.client.models.generate_content(model=MODEL, contents=contents, config=cfg)
        answer = (r.text or "").strip() or "I did not catch a clear answer, Sir. Please repeat the command."

        self.memory.append(types.Content(role="user", parts=[types.Part.from_text(text=prompt)]))
        self.memory.append(types.Content(role="model", parts=[types.Part.from_text(text=answer)]))
        self.memory = self.memory[-MEMORY_TURNS * 2:]
        return answer

    def _speak(self, text: str):
        try:
            engine = pyttsx3.init()
            engine.setProperty("rate", SPEECH_RATE)
            engine.setProperty("volume", 1.0)
            for v in engine.getProperty("voices"):
                if any(k in v.name.lower() for k in ("david", "mark", "male")):
                    engine.setProperty("voice", v.id)
                    break
            engine.say(clean_for_speech(text))
            engine.runAndWait()
            engine.stop()
        except Exception:
            pass  # kung walang TTS engine, tuloy pa rin ang display

    # ---------- HUD rendering (main thread only) ----------
    def _apply_state(self, state: str):
        self.state = state
        self.status.config(text=STATE_TEXT[state], fg=STATE_COLORS[state])

    def _tick(self):
        try:
            while True:
                kind, payload = self.ui_q.get_nowait()
                if kind == "state":
                    self._apply_state(payload)
                else:
                    who, text = payload
                    self.log.config(state="normal")
                    self.log.insert("end", f"{who}: ", who.lower())
                    self.log.insert("end", text + "\n\n")
                    self.log.see("end")
                    self.log.config(state="disabled")
        except queue.Empty:
            pass

        if self.state == "listening" and time.time() > self.awake_until:
            self._apply_state("idle")

        self._draw()
        self.after(33, self._tick)

    def _draw(self):
        c = self.canvas
        c.delete("all")
        w = c.winfo_width() or 1000
        h = c.winfo_height() or 340
        cx, cy = w // 2, h // 2
        color = STATE_COLORS[self.state]

        self.tick_count += 1
        self.angle = (self.angle + STATE_SPEED[self.state] * 4) % 360
        amp = 12 if self.state in ("speaking", "listening") else 3
        core_r = 26 + amp * (0.5 + 0.5 * math.sin(self.tick_count * 0.2))

        c.create_text(16, 16, anchor="nw", text="J.A.R.V.I.S.  //  STARK OS",
                      fill="#00e5ff", font=("Consolas", 12, "bold"))

        for r, width, start, extent, col in [
            (150, 3, self.angle, 110, color),
            (150, 3, self.angle + 180, 110, color),
            (118, 4, -self.angle * 1.6, 70, "#ff7a18"),
            (118, 4, -self.angle * 1.6 + 180, 70, "#ff7a18"),
            (90, 2, self.angle * 2, 200, color),
        ]:
            c.create_arc(cx - r, cy - r, cx + r, cy + r, start=start, extent=extent,
                         style="arc", outline=col, width=width)
        c.create_oval(cx - 70, cy - 70, cx + 70, cy + 70, outline=color, dash=(3, 6))
        c.create_oval(cx - core_r * 2, cy - core_r * 2, cx + core_r * 2, cy + core_r * 2,
                      outline=color, width=1)
        c.create_oval(cx - core_r, cy - core_r, cx + core_r, cy + core_r, fill=color, outline="")

        if self.state == "speaking":
            bars = 48
            bw = w / bars
            for i in range(bars):
                bh = 6 + random.random() * 22
                x = i * bw + bw / 2
                c.create_line(x, h - 6, x, h - 6 - bh, fill="#00ffd0", width=max(2, int(bw * 0.5)))


if __name__ == "__main__":
    app = Jarvis()
    app.start()
    app.mainloop()