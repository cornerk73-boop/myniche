import os, json, time, requests, feedparser
from urllib.parse import quote
from PIL import Image, ImageDraw, ImageFont

WP = "https://totala2z.com"
AUTH = (os.environ.get("WP_USER", "").strip(), os.environ.get("WP_APP_PASSWORD", "").strip())
QUERIES = ["AI skills jobs", "tech hiring", "remote work technology",
           "career advice technology", "new AI tools work"]

# 1. Google News headlines from the last 7 days
news = []
for q in QUERIES:
    url = f"https://news.google.com/rss/search?q={quote(q + ' when:7d')}&hl=en-US&gl=US&ceid=US:en"
    news += [f"{e.title} | {e.link}" for e in feedparser.parse(url).entries[:12]]
if not news:
    raise SystemExit("No news found")

# 2. Write 10 posts
prompt = """You write for a tech and careers blog. From these headlines, pick 10 DIFFERENT useful topics
and write one post for each, 350-450 words (never over 500), in plain, friendly English with
practical steps. You only see headlines, so do not invent facts, numbers, quotes or personal
experiences. End each post with its source links.
Reply with only JSON: [{"title": "...", "excerpt": "...", "html": "..."}]

""" + "\n".join(news)
for model in ["gemini-3.8-flash"] * 3 + ["gemini-3.6-flash"] * 3:
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        timeout=600, headers={"x-goog-api-key": os.environ["AI_API_KEY"]},
        json={"contents": [{"parts": [{"text": prompt}]}],
              "generationConfig": {"responseMimeType": "application/json"}})
    if r.status_code not in (429, 500, 503, 504):
        break
    print(model, "busy:", r.status_code, "- retrying in 60 seconds")
    time.sleep(60)
r.raise_for_status()
text = "".join(p.get("text", "") for p in r.json()["candidates"][0]["content"]["parts"])
posts = json.loads(text[text.find("["):text.rfind("]") + 1])[:10]

def cover(title, path):
    img = Image.new("RGB", (1200, 630), "#14213d")
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=62)
    lines, line = [], ""
    for word in title.split():
        if d.textlength(f"{line} {word}", font=font) > 1040:
            lines.append(line); line = word
        else:
            line = f"{line} {word}".strip()
    for i, t in enumerate(lines + [line]):
        d.text((80, 160 + i * 85), t, font=font, fill="white")
    d.rectangle((80, 100, 280, 112), fill="#fca311")
    img.save(path)

# 3. Save every post and image as files (always works)
os.makedirs("out", exist_ok=True)
for n, post in enumerate(posts, 1):
    cover(post["title"], f"out/post-{n:02}.png")
    with open(f"out/post-{n:02}.html", "w", encoding="utf-8") as f:
        f.write(f'<meta charset="utf-8"><h1>{post["title"]}</h1>\n{post["html"]}')
print("Saved", len(posts), "posts")

# 4. Also try WordPress drafts; skip if the site blocks us
def wp(path, **kwargs):
    r = requests.post(f"{WP}/?rest_route=/wp/v2/{path}", auth=AUTH, timeout=60,
                      allow_redirects=False, **kwargs)
    data = r.json()
    if not r.ok:
        raise ValueError(f"{r.status_code} {data.get('code')}")
    return data

try:
    for n, post in enumerate(posts, 1):
        with open(f"out/post-{n:02}.png", "rb") as f:
            media = wp("media", data=f.read(), headers={"Content-Type": "image/png",
                       "Content-Disposition": f"attachment; filename=post-{n:02}.png"})
        wp("posts", json={"title": post["title"], "content": post["html"],
           "excerpt": post["excerpt"], "status": "draft", "featured_media": media["id"]})
        print("Draft created:", post["title"])
except Exception as e:
    print("WordPress upload skipped (download the files instead):", type(e).__name__, str(e)[:100])
