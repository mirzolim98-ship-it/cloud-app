import os
import asyncio
import subprocess
import threading
import requests
import imageio_ffmpeg
from google import genai
import edge_tts
from gtts import gTTS
from flask import Flask, request, render_template_string
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

app = Flask(__name__)
LAST_STATUS = "System ready! Click the red button to test."

HTML = """
<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Space Auto YouTube</title>
<style>
  body { font-family: sans-serif; max-width: 520px; margin: 50px auto; text-align: center; padding: 20px; }
  button { padding: 15px 30px; font-size: 18px; background: #ff0000; color: white; border: none; border-radius: 8px; cursor: pointer; }
  .box { margin-top: 25px; padding: 15px; background: #f4f4f4; border-radius: 8px; text-align: left; }
</style>
</head>
<body>
  <h2>🚀 Space & Science Auto YouTube</h2>
  <p>Automatic scheduler is enabled. You can also trigger a video manually below:</p>
  <form method="post">
    <button type="submit">🎬 Create & Upload Video Now</button>
  </form>
  <br>
  <a href="/"><button type="button" style="background:#333;">🔄 Check Status</button></a>
  <div class="box">{{ status | safe }}</div>
</body>
</html>
"""

async def _edge_audio(text, filename):
    communicate = edge_tts.Communicate(text, "en-US-AndrewNeural")
    await communicate.save(filename)

def make_audio(text, filename):
    try:
        asyncio.run(_edge_audio(text, filename))
    except Exception:
        tts = gTTS(text=text, lang="en", slow=False)
        tts.save(filename)

def background_task():
    global LAST_STATUS
    try:
        LAST_STATUS = "⏳ 1/4: Gemini is writing script, title & SEO tags..."
        client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
        prompt = (
            "Write a fascinating, viral 25-35 second YouTube Shorts voiceover script in English "
            "about a mind-blowing, lesser-known fact in space, astronomy, nature, or science. "
            "Start with a strong hook in the first 3 seconds. "
            "Reply strictly in this exact format:\n"
            "TITLE: [Catchy YouTube Shorts title with #shorts]\n"
            "QUERY: [1 simple English word for stock video search, e.g. space or galaxy or stars]\n"
            "TAGS: [10 comma-separated English SEO keywords]\n"
            "SCRIPT: [Only the spoken narration text, no stage directions or emojis]"
        )
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
        )
        res = response.text
        title, query, tags_str, script = "Mind-Blowing Space Fact #shorts", "space", "space,science,astronomy,shorts,facts", ""
        for line in res.splitlines():
            if line.startswith("TITLE:"):
                title = line.replace("TITLE:", "").strip()
            elif line.startswith("QUERY:"):
                query = line.replace("QUERY:", "").strip()
            elif line.startswith("TAGS:"):
                tags_str = line.replace("TAGS:", "").strip()
            elif line.startswith("SCRIPT:"):
                script = line.replace("SCRIPT:", "").strip()

        tags_list = [t.strip() for t in tags_str.split(",") if t.strip()][:15]

        LAST_STATUS = "⏳ 2/4: Generating voiceover & downloading video..."
        make_audio(script, "voice.mp3")

        pix_key = os.environ.get("PIXABAY_API_KEY", "").strip()
        pix_url = "".join(["https://", "pixabay.com", "/api/videos/"])
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        resp_pix = requests.get(pix_url, params={"key": pix_key, "q": query, "per_page": 3}, headers=headers, timeout=15)
        if resp_pix.status_code != 200 or not resp_pix.text.strip().startswith("{"):
            raise Exception(f"Pixabay error ({resp_pix.status_code}): {resp_pix.text[:120]}")
        r = resp_pix.json()
        if not r.get("hits"):
            r = requests.get(pix_url, params={"key": pix_key, "q": "space", "per_page": 3}, headers=headers, timeout=15).json()
        video_url = r["hits"][0]["videos"]["tiny"]["url"]
        with open("bg.mp4", "wb") as f:
            f.write(requests.get(video_url, headers=headers, timeout=30).content)

        LAST_STATUS = "⏳ 3/4: Rendering vertical Short video..."
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        cmd = [
            ffmpeg_exe, "-y", "-threads", "1", "-stream_loop", "-1", "-i", "bg.mp4",
            "-i", "voice.mp3", "-vf", "scale=-2:640,crop=ih*9/16:ih",
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "28",
            "-c:a", "aac", "-b:a", "96k", "-shortest", "short.mp4"
        ]
        subprocess.run(cmd, check=True)

        LAST_STATUS = "⏳ 4/4: Uploading to YouTube with SEO tags..."
        token_url = "".join(["https://", "oauth2.", "googleapis.com", "/token"])
        creds = Credentials(
            token=None,
            refresh_token=os.environ.get("YOUTUBE_REFRESH_TOKEN"),
            token_uri=token_url,
            client_id=os.environ.get("YOUTUBE_CLIENT_ID"),
            client_secret=os.environ.get("YOUTUBE_CLIENT_SECRET"),
        )
        youtube = build("youtube", "v3", credentials=creds)
        body = {
            "snippet": {
                "title": title[:95],
                "description": f"{script}\n\n#shorts #space #science #astronomy #facts",
                "tags": tags_list,
                "categoryId": "28"
            },
            "status": {"privacyStatus": "public"}
        }
        media = MediaFileUpload("short.mp4", chunksize=-1, resumable=True)
        req = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
        resp = req.execute()
        yt_link = "".join(["https://", "youtube.com", "/shorts/", resp["id"]])
        LAST_STATUS = f"<b>✅ Successfully uploaded!</b><br>Title: {title}<br>Tags: {', '.join(tags_list[:5])}...<br>Link: <a href='{yt_link}' target='_blank'>Watch on YouTube</a>"
    except Exception as e:
        LAST_STATUS = f"<b>❌ Error:</b> {e}"

@app.route("/", methods=["GET", "POST"])
def index():
    global LAST_STATUS
    if request.method == "POST":
        LAST_STATUS = "⏳ Process started..."
        threading.Thread(target=background_task).start()
    return render_template_string(HTML, status=LAST_STATUS)

@app.route("/auto", methods=["GET", "POST"])
def auto_trigger():
    global LAST_STATUS
    LAST_STATUS = "⏳ Auto-scheduled upload started..."
    threading.Thread(target=background_task).start()
    return "OK - Auto video started", 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
