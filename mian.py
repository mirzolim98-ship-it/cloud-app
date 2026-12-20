import os
from flask import Flask
import anthropic
app = Flask(__name__)
api_key = os.environ.get("CLAUDE_API_KEY")
client = anthropic.Anthropic(api_key=api_key)
@app.route("/")
def home():
    if not api_key:
        return "Xato: CLAUDE_API_KEY topilmadi!"
    return "Dastur va Claude API kaliti bulutda muvaffaqiyatli ishlamoqda!"
if __name__=="_main_":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)
