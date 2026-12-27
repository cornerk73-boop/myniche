import os, json, time, requests, feedparser
from urllib.parse import quote
from PIL import Image, ImageDraw, ImageFont

QUERIES = ["AI skills jobs", "tech hiring", "remote work technology"]
WP = "https://totala2z.com"
AUTH = (os.environ["WP_USER"], os.environ["WP_APP_PASSWORD"])

# 1. Google News headlines from the last 7 days
news = []
for q in QUERIES:
    url = f"https://news.google.com/rss/search?q={quote(q + ' when:7d')}&hl=en-US&gl=US&ceid=US:en"
    news += [f"{e.title} | {e.link}" for e in feedparser.parse(url).entries[:10]]
if not news:
    raise SystemExit("No news found")

# 2. Write the draft
prompt = """You write for a tech and careers blog. Pick the most useful topic from these headlines.
Write 600-800 words in plain, friendly English with practical steps. You only see headlines,
so do not invent facts, numbers, quotes or personal experiences. List the source links used.
Reply with only JSON: {"title": "...", "excerpt": "...", "html": "..."}

""" + "\n".join(news)
# Retry when Gemini is busy, then try a second model
for model in ["gemini-3.8-flash"] * 3 + ["gemini-3.6-flash"] * 3:
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        timeout=300, headers={"x-goog-api-key": os.environ["AI_API_KEY"]},
        json={"contents": [{"parts": [{"text": prompt}]}],
              "generationConfig": {"responseMimeType": "application/json"}})
    if r.status_code not in (429, 500, 503, 504):
        break
    print(model, "busy:", r.status_code, "- retrying in 60 seconds")
    time.sleep(60)
r.raise_for_status()
text = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
post = json.loads(text[text.find("{"):text.rfind("}") + 1])

# 3. Make a title image
img = Image.new("RGB", (1200, 630), "#14213d")
d = ImageDraw.Draw(img)
font = ImageFont.load_default(size=62)
lines, line = [], ""
for word in post["title"].split():
    if d.textlength(f"{line} {word}", font=font) > 1040:
        lines.append(line); line = word
    else:
        line = f"{line} {word}".strip()
for i, t in enumerate(lines + [line]):
    d.text((80, 160 + i * 85), t, font=font, fill="white")
d.rectangle((80, 100, 280, 112), fill="#fca311")
img.save("cover.png")

# 4. Save to WordPress as a DRAFT for review
def wp(path, **kwargs):
    r = requests.post(f"{WP}/?rest_route=/wp/v2/{path}", auth=AUTH, timeout=60,
                      allow_redirects=False, **kwargs)
    try:
        data = r.json()
        if r.ok and "id" in data:
            return data
    except ValueError:
        pass
    print("WordPress status:", r.status_code)
    print("Redirects to:", r.headers.get("Location"))
    print("Reply:", r.text[:400])
    raise SystemExit("WordPress did not accept the request")

with open("cover.png", "rb") as f:
    media = wp("media", data=f.read(),
               headers={"Content-Disposition": "attachment; filename=cover.png",
                        "Content-Type": "image/png"})
draft = wp("posts", json={"title": post["title"], "content": post["html"],
           "excerpt": post["excerpt"], "status": "draft", "featured_media": media["id"]})
print("Draft created:", draft["link"])
