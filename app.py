"""CRM retention dashboard: data in -> rules + local AI -> approved messages out."""
import random
from datetime import date, timedelta
from urllib.parse import quote

import pandas as pd
import streamlit as st
from ollama import chat
from pydantic import BaseModel

MODEL = "qwen2.5:3b"
COLUMNS = ["id", "name", "last_order", "orders", "spend", "note"]
COMPLAINT_WORDS = ["late", "wrong", "refund", "damaged", "broken"]


class Message(BaseModel):
    message: str


def sample_data(n=100):
    random.seed(1)
    notes = ["", "", "", "Delivery was 6 days late", "Wrong part received",
             "Refund still pending", "Prices feel high", "Happy with service"]
    rows = []
    for i in range(1, n + 1):
        last = date.today() - timedelta(days=random.randint(1, 365))
        orders = random.randint(1, 12)
        rows.append([i, f"Customer{i}", str(last), orders,
                     orders * random.randint(500, 4000), random.choice(notes)])
    return pd.DataFrame(rows, columns=COLUMNS)


def segment(days, orders, spend):
    if days <= 90:
        return "Loyal" if orders >= 6 else "Active"
    if orders >= 6 or spend >= 15000:
        return "At risk (high value)"
    return "At risk" if days <= 180 else "Lost"


def choose_action(seg, note):
    if any(w in note.lower() for w in COMPLAINT_WORDS):
        return "service_call"
    return "offer" if seg == "At risk (high value)" else "reminder"


def write_message(name, note, action, shop):
    task = {
        "service_call": f"Apologise for this problem: {note}. Say our team will call. No discount.",
        "offer": "Say we miss them and offer 10% off the next order.",
        "reminder": "Politely invite them to order again. No discount.",
    }[action]
    res = chat(model=MODEL, format=Message.model_json_schema(), options={"temperature": 0},
               messages=[{"role": "user", "content":
                          f"Write a WhatsApp message of at most 2 sentences to {name}. {task} "
                          "No sign-off, no placeholders, do not invent facts."}])
    text = Message.model_validate_json(res.message.content).message.strip()
    bad = (not text or "[" in text or "high value" in text.lower()
           or "high-value" in text.lower() or ("10%" in text) != (action == "offer"))
    if bad:  # guardrail: use a safe template
        text = {
            "service_call": f"Hi {name}, we are sorry about your recent issue. Our team will call you.",
            "offer": f"Hi {name}, we miss you! Enjoy 10% off your next order.",
            "reminder": f"Hi {name}, it has been a while. We would love to serve you again.",
        }[action]
    return f"{text} - {shop}", "Template" if bad else "AI"


def whatsapp_link(phone, text):
    digits = "".join(ch for ch in str(phone).split(".")[0] if ch.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    return f"https://wa.me/{digits}?text={quote(text)}" if digits else None


st.set_page_config(page_title="CRM Retention Agent", layout="wide")
st.title("CRM Retention Agent")

st.header("1. Data in")
shop = st.sidebar.text_input("Shop name", "Demo Auto Parts")
test_phone = st.sidebar.text_input("Test phone number (optional)")
limit = st.sidebar.slider("Customers per run", 1, 20, 5)
st.download_button("Download CSV template", sample_data(5).assign(phone="").to_csv(index=False),
                   "template.csv")
file = st.file_uploader("Upload customer CSV (or leave empty to use sample data)", type="csv")
data = pd.read_csv(file, dtype={"phone": str}) if file else sample_data()

missing = [c for c in COLUMNS if c not in data.columns]
if missing:
    st.error(f"Missing columns: {', '.join(missing)}")
    st.stop()

data["note"] = data["note"].fillna("")
data["days"] = (pd.Timestamp.today().normalize() - pd.to_datetime(data["last_order"])).dt.days
data["segment"] = [segment(r.days, r.orders, r.spend) for r in data.itertuples()]

left, right = st.columns([1, 2])
left.metric("Customers", len(data))
left.metric("At risk", int(data["segment"].str.startswith("At risk").sum()))
right.bar_chart(data["segment"].value_counts())

st.header("2. AI at work")
if st.button("Run agent", type="primary"):
    risk = data[data["segment"].str.startswith("At risk")].nlargest(limit, "spend")
    results, bar = [], st.progress(0.0)
    try:
        for n, r in enumerate(risk.to_dict("records"), 1):
            action = choose_action(r["segment"], r["note"])
            text, source = write_message(r["name"], r["note"], action, shop)
            phone = r.get("phone")
            phone = test_phone if pd.isna(phone) or not phone else phone
            results.append({"approve": False, "name": r["name"], "segment": r["segment"],
                            "note": r["note"], "action": action, "message": text,
                            "written_by": source, "phone": phone})
            bar.progress(n / len(risk), text=f"Done {n} of {len(risk)}")
        st.session_state.results = pd.DataFrame(results)
    except Exception as e:
        st.error(f"Could not run the AI. Is Ollama open? Details: {e}")

st.header("3. Output")
if "results" in st.session_state and not st.session_state.results.empty:
    st.caption("Edit any message, then tick Approve.")
    edited = st.data_editor(st.session_state.results, hide_index=True, width="stretch",
                            disabled=["name", "segment", "note", "action", "written_by"])
    ok = edited[edited["approve"]]
    for r in ok.to_dict("records"):
        link = whatsapp_link(r["phone"], r["message"])
        if link:
            st.link_button(f"Send to {r['name']} on WhatsApp", link)
    st.download_button("Download approved list", ok.to_csv(index=False), "approved.csv",
                       disabled=ok.empty)
else:
    st.info("Press Run agent to see results.")
