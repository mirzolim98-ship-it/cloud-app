[21.12.2026 4:07] Mirzaolim Mamajonov: import os
import asyncio
import requests
from google import genai
import edge_tts
from flask import Flask, request, render_template_string
from moviepy.editor import VideoFileClip, AudioFileClip
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

app = Flask(name)

HTML = """
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Koinot Auto YouTube</title>
<style>
  body { font-family: sans-serif; max-width: 520px; margin: 50px auto; text-align: center; padding: 20px; }
  button { padding: 15px 30px; font-size: 18px; background: #ff0000; color: white; border: none; border-radius: 8px; cursor: pointer; }
  .box { margin-top: 25px; padding: 15px; background: #f4f4f4; border-radius: 8px; text-align: left; }
</style>
</head>
<body>
  <h2>🚀 Koinot va Ilm-fan Auto YouTube</h2>
  <p>Tugmani bosing — Gemini ssenariy yozadi, video yig'iladi va YouTube kanalingizga yuklanadi (1-2 daqiqa kuting).</p>
  <form method="post">
    <button type="submit">🎬 Video yaratish va YouTube'ga yuklash</button>
  </form>
  {% if status %}<div class="box">{{ status | safe }}</div>{% endif %}
</body>
</html>
"""

async def make_audio(text, filename):
    communicate = edge_tts.Communicate(text, "uz-UZ-SardorNeural")
    await communicate.save(filename)

def create_and_upload():
    client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
    prompt = (
        "Koinot, tabiat yoki ilm-fan haqida 1 ta hayratlanarli, kam ma'lum bo'lgan fakt asosida "
        "YouTube Shorts uchun 35-45 soniyalik o'zbek tilida ssenariy yoz. "
        "Javobni faqat quyidagi formatda ber:\n"
        "TITLE: [YouTube uchun qiziqarli sarlavha #shorts]\n"
        "QUERY: [Pixabay uchun 1-2 ta inglizcha kalit so'z, masalan: space galaxy yoki ocean nature]\n"
        "SCRIPT: [Faqat diktor o'qiydigan matn, hech qanday izohsiz]"
    )
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
    )
    res = response.text
    title, query, script = "Koinot Sirlari #shorts", "space galaxy", ""
    for line in res.splitlines():
        if line.startswith("TITLE:"):
            title = line.replace("TITLE:", "").strip()
        elif line.startswith("QUERY:"):
            query = line.replace("QUERY:", "").strip()
        elif line.startswith("SCRIPT:"):
            script = line.replace("SCRIPT:", "").strip()

    asyncio.run(make_audio(script, "voice.mp3"))

    pix_key = os.environ.get("PIXABAY_API_KEY")
    pix_url = "".join(["https://", "pixabay.com", "/api/videos/"])
    r = requests.get(pix_url, params={"key": pix_key, "q": query, "per_page": 3}).json()
    video_url = r["hits"][0]["videos"]["medium"]["url"]
    with open("bg.mp4", "wb") as f:
        f.write(requests.get(video_url).content)

    audio = AudioFileClip("voice.mp3")
    video = VideoFileClip("bg.mp4").without_audio()
    if video.duration < audio.duration:
        video = video.loop(duration=audio.duration)
    else:
        video = video.subclip(0, audio.duration)

    w, h = video.size
    target_w = int(h * 9 / 16)
    if w > target_w:
        video = video.crop(x_center=w/2, width=target_w)

    final = video.set_audio(audio)
    final.write_videofile("short.mp4", fps=24, codec="libx264", audio_codec="aac")
    video.close()
    audio.close()

    token_url = "".join(["https://", "oauth2.", "googleapis.com", "/token"])
    creds = Credentials(
        token=None,
        refresh_token=os.environ.get("YOUTUBE_REFRESH_TOKEN"),
        token_uri=token_url,
        client_id=os.environ.get("YOUTUBE_CLIENT_ID"),
        client_secret=os.environ.get("YOUTUBE_CLIENT_SECRET"),
    )
    youtube = build("youtube", "v3", credentials=creds)
[21.12.2026 4:07] Mirzaolim Mamajonov: body = {
        "snippet": {
            "title": title[:95],
            "description": f"{script}\n\n#shorts #koinot #ilmfan #faktlar",
            "categoryId": "28"
        },
        "status": {"privacyStatus": "public"}
    }
    media = MediaFileUpload("short.mp4", chunksize=-1, resumable=True)
    req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = req.execute()
    yt_link = "".join(["https://", "youtube.com", "/shorts/", resp["id"]])
    return f"<b>✅ Muvaffaqiyatli yuklandi!</b><br>Sarlavha: {title}<br>Havola: <a href='{yt_link}' target='_blank'>Videoni YouTube'da ko'rish</a>"

@app.route("/", methods=["GET", "POST"])
def index():
    status = ""
    if request.method == "POST":
        try:
            status = create_and_upload()
        except Exception as e:
            status = f"<b>❌ Xatolik:</b> {e}"
    return render_template_string(HTML, status=status)

if name == "main":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
