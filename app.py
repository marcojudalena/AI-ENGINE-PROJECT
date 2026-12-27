import streamlit as st
from google import genai
from google.genai import types

st.set_page_config(page_title="Pinoy AI Engine", page_icon="🤖", layout="centered")

st.title("🤖 Pinoy AI Engine")
st.caption("Ang iyong sariling AI assistant na pinapagana ng Gemini.")

with st.sidebar:
    st.header("⚙️ Settings")
    api_key = st.text_input("Ilagay ang Gemini API Key:", type="password")
    system_role = st.text_area(
        "Ano ang papel ng AI mo?",
        value="Ikaw ay isang masigla at matalinong Pinoy AI assistant. Sumagot ka nang malinaw, natural, at nakakatulong sa Tagalog o Taglish."
    )

if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

if prompt := st.chat_input("Mag-type ng tanong o topic dito..."):
    if not api_key:
        st.warning("⚠️ Pakilagay muna ang iyong Gemini API Key sa kaliwang sidebar.")
        st.stop()

    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        try:
            client = genai.Client(api_key=api_key)
            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_role
                )
            )
            reply = response.text
            st.markdown(reply)
            st.session_state.messages.append({"role": "assistant", "content": reply})
        except Exception as e:
            st.error(f"May error: {e}")
