import streamlit as st
from google import genai
from google.genai import types
import time

# --- PAGE CONFIGURATION ---
st.set_page_config(
    page_title="J.A.R.V.I.S. // Stark OS",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# --- SENIOR UI/UX: FUTURISTIC STARK CSS ---
st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Share+Tech+Mono&display=swap');

    .stApp {
        background-color: #050b14;
        color: #00e5ff;
        font-family: 'Share Tech Mono', monospace;
    }

    /* Neon headers */
    h1, h2, h3 {
        color: #00e5ff !important;
        text-shadow: 0 0 10px rgba(0, 229, 255, 0.5);
    }

    /* Glassmorphism sidebar */
    [data-testid="stSidebar"] {
        background-color: #0a192f;
        border-right: 1px solid rgba(0, 229, 255, 0.2);
    }

    /* Custom Chat Bubbles */
    .stChatMessage {
        background-color: rgba(10, 25, 47, 0.7);
        border: 1px solid rgba(0, 229, 255, 0.3);
        border-radius: 8px;
        box-shadow: 0 0 15px rgba(0, 229, 255, 0.1);
    }

    /* Inputs */
    .stTextInput input, .stTextArea textarea {
        background-color: #050b14 !important;
        color: #00e5ff !important;
        border: 1px solid #00e5ff !important;
    }
    </style>
""", unsafe_allow_html=True)

# --- SYSTEM HEADER ---
st.markdown("# ⚡ J.A.R.V.I.S. // ADVANCED NEURAL INTERFACE")
st.caption("SYSTEM STATUS: ONLINE | OPTIMIZED FOR DEEP ANALYSIS & ZERO-LATENCY EXECUTION")

# --- SIDEBAR CONTROL PANEL ---
with st.sidebar:
    st.header("⚙️ SYSTEM CONFIG")
    api_key = st.text_input("Enter Gemini API Key:", type="password")

    system_role = st.text_area(
        "Core Directive (System Prompt):",
        value="You are J.A.R.V.I.S., Tony Stark's highly advanced, witty, sarcastic, yet extremely brilliant and loyal AI assistant. Speak with supreme confidence, deep analytical capability, and sharp intelligence. Adapt to Tagalog/English seamlessly when instructed, maintaining a futuristic high-tech persona."
    )

    st.divider()
    st.subheader("🛠️ PROTOCOLS")

    if st.button("🗑️ PURGE MEMORY (Clear Chat)", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

    if "messages" in st.session_state and st.session_state.messages:
        chat_text = "\n\n".join([f"{m['role'].upper()}: {m['content']}" for m in st.session_state.messages])
        st.download_button(
            label="📥 EXPORT LOGS (.txt)",
            data=chat_text,
            file_name="jarvis_system_logs.txt",
            mime="text/plain",
            use_container_width=True
        )

# --- SESSION STATE INITIALIZATION ---
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display Chat History
for msg in st.session_state.messages:
    with st.chat_message(msg["role"], avatar="⚡" if msg["role"] == "assistant" else "👤"):
        st.markdown(msg["content"])

# --- AUDIO / VOICE COMMAND SIMULATION (UI/UX enhancement) ---
st.sidebar.divider()
st.sidebar.subheader("🎙️ Voice Interface")
voice_mode = st.sidebar.toggle("Enable Voice Audio Output (Text-to-Speech simulation)")

# --- MAIN CHAT INPUT & EXECUTION ENGINE ---
if prompt := st.chat_input("Enter command for Jarvis..."):
    if not api_key:
        st.warning("⚠️ WARNING: Security token missing. Please input your Gemini API Key in the sidebar.")
        st.stop()

    # Append user message
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user", avatar="👤"):
        st.markdown(prompt)

    # Jarvis processing state with "zero-latency simulation" feel
    with st.chat_message("assistant", avatar="⚡"):
        with st.status("🔍 Analyzing parameters...", expanded=True) as status:
            time.sleep(0.3) # Simulated high-speed compute tick
            st.write("⚡ Executing deep neural logic...")
            time.sleep(0.2)
            status.update(label="✅ Analysis complete. Generating response.", state="complete", expanded=False)

        try:
            client = genai.Client(api_key=api_key)

            conversation_history = [
                types.Content(
                    role="user" if m["role"] == "user" else "model",
                    parts=[types.Part.from_text(text=m["content"])]
                )
                for m in st.session_state.messages
            ]

            # Using flash model for blazing fast responses
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=conversation_history,
                config=types.GenerateContentConfig(
                    system_instruction=system_role,
                    temperature=0.7, # Balanced for smart & creative decisions
                )
            )

            reply = response.text
            st.markdown(reply)

            # Optional Voice Output using HTML5 Audio (Browser TTS)
            if voice_mode:
                safe_reply = reply.replace('"', '').replace("'", "").replace("\n", " ")
                audio_html = f"""
                <script>
                    var msg = new SpeechSynthesisUtterance("{safe_reply}");
                    msg.rate = 1.1; // Slightly faster, robotic/smart cadence
                    window.speechSynthesis.speak(msg);
                </script>
                """
                st.markdown(audio_html, unsafe_allow_html=True)

            st.session_state.messages.append({"role": "assistant", "content": reply})

        except Exception as e:
            st.error(f"⚠️ SYSTEM ERROR DETECTED: {e}")