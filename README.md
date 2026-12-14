# CRM Retention Agent

A free, local tool that finds at-risk customers and drafts WhatsApp messages for them.

**Flow:** customer CSV -> segmentation and action rules -> local AI writes the message -> human approves -> WhatsApp link

**Stack:** Python, Streamlit, Ollama (qwen2.5:3b)

## Run
1. Install Ollama, then `ollama pull qwen2.5:3b`
2. `pip install -r requirements.txt`
3. `streamlit run app.py`

## What I learned
My first version let the small AI model choose the action. It made mistakes (ignored a complaint, returned an empty message). I moved decisions into fixed rules, kept the AI for writing, and added checks and human approval.

## Limits
- Tested only on synthetic data.
- Complaints are found by simple keywords.
- Message checks catch only some errors, so review every message.
