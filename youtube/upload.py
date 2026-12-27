"""Uploads queued proof Shorts to YouTube, each scheduled to go public at its own time.
Runs in GitHub Actions. Needs repo secrets YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN."""
import json, os, sys
from datetime import datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SCHED = os.path.join(HERE, "schedule.json")
DONE = os.path.join(HERE, "uploaded.json")

need = ["YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"]
if not all(os.environ.get(k) for k in need):
    print("YouTube secrets are not set yet; nothing uploaded.")
    sys.exit(0)

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

creds = Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"], token_uri="https://oauth2.googleapis.com/token",
                    client_id=os.environ["YT_CLIENT_ID"], client_secret=os.environ["YT_CLIENT_SECRET"],
                    scopes=["https://www.googleapis.com/auth/youtube.upload"])
yt = build("youtube", "v3", credentials=creds, cache_discovery=False)

sched = json.load(open(SCHED, encoding="utf-8"))
done = json.load(open(DONE, encoding="utf-8")) if os.path.exists(DONE) else {}
now = datetime.now(timezone.utc)
failed = False
for item in sched:
    f = item["file"]
    if f in done:
        continue
    pub = datetime.fromisoformat(item["publish_at"])
    if pub <= now + timedelta(minutes=20):
        print(f"SKIP {f}: publish time {item['publish_at']} has passed or is too close")
        continue
    body = {
        "snippet": {"title": item["title"], "description": item["description"], "tags": item.get("tags", []), "categoryId": "27"},
        "status": {"privacyStatus": "private", "publishAt": pub.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "selfDeclaredMadeForKids": False},
    }
    path = os.path.join(HERE, "..", "videos", f)
    try:
        req = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(path, chunksize=-1, resumable=True))
        resp = None
        while resp is None:
            _, resp = req.next_chunk()
        st = resp.get("status", {})
        done[f] = {"video_id": resp["id"], "publish_at": item["publish_at"], "privacy": st.get("privacyStatus"), "uploaded_at": now.isoformat()}
        print(f"OK {f} -> https://youtu.be/{resp['id']} (goes public {item['publish_at']})")
        json.dump(done, open(DONE, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    except Exception as e:
        failed = True
        print(f"FAIL {f}: {e}")
sys.exit(1 if failed else 0)
