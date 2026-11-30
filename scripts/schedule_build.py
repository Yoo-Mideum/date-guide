"""수강생 캘린더 → schedule/data.json
- 공개 칸: 일정 종류만 (연락처·금액·공과금 일정은 아예 안 들어감)
- 잠긴 칸: 일정 제목(수강생 이름 포함)을 SCHEDULE_PASS 비밀번호로 AES-GCM 암호화 → 비밀번호를 아는 사람만 페이지에서 풀어 봄
사용: ICS_URL=... SCHEDULE_PASS=... python scripts/schedule_build.py
      SCHEDULE_PASS=... python scripts/schedule_build.py --json events.json  (Google Calendar API 응답)
"""
import json, re, sys, os, datetime as dt

KST = dt.timezone(dt.timedelta(hours=9))
DROP = re.compile(r"납부|납입|결제|월세|관리비|세금|부가세|보험|은행|카드|이체|\d{1,3}(,\d{3})+원")

def label(t):
    t = (t or "").strip()
    if not t: return ("hold", "비워둔 시간")
    if DROP.search(t): return None
    if "예약 가능" in t or t.startswith("[미정]"): return ("free", "빈 시간 · 예약 가능")
    if "휴식" in t or t == "휴시": return ("rest", "휴식")
    if "과외" in t: return ("class", "1:1 과외 (수강생)" + (" · 방문" if "[방문]" in t else ""))
    if "1:1 컨설팅" in t: return ("class", "1:1 컨설팅 (수강생)")
    if "상담" in t:
        how = next((w for w in ("전화", "채팅", "방문") if f"[{w}]" in t), "")
        return ("talk", "상담" + (f" ({how})" if how else ""))
    if "일십백천" in t or "코칭" in t: return ("coach", "일십백천 코칭")
    if "ONECREW" in t: return ("meet", "ONECREW 미팅")
    if "컨설팅" in t: return ("coach", "컨설팅")
    if "강의" in t: return ("work", "강의 준비")
    if "미팅" in t or "대표님" in t or "피디" in t or "님" in t: return ("meet", "미팅")
    return ("etc", "개인 일정")

PHONE = re.compile(r"01[016789][- ]?\d{3,4}[- ]?\d{4}")

def detail(title):
    t = PHONE.sub("", (title or "")).strip()
    return re.sub(r"\s+", " ", t)

def seal(items):
    pw = os.environ.get("SCHEDULE_PASS")
    names = {str(i): x.pop("_d") for i, x in enumerate(items) if x.get("_d")}
    for x in items: x.pop("_d", None)
    if not pw or not names: return None
    import base64
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives import hashes
    salt, iv = os.urandom(16), os.urandom(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=200000).derive(pw.encode())
    ct = AESGCM(key).encrypt(iv, json.dumps(names, ensure_ascii=False).encode(), None)
    b = lambda v: base64.b64encode(v).decode()
    return {"salt": b(salt), "iv": b(iv), "ct": b(ct), "it": 200000, "_plain": names}

def out(items):
    items = [x for x in items if x]
    items.sort(key=lambda x: x["s"])
    enc = seal(items)
    path = os.path.join(os.path.dirname(__file__), "..", "schedule", "data.json")
    plain = enc.pop("_plain") if enc else None
    sig = __import__("hashlib").sha256(json.dumps([items, plain], ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]
    try:
        if json.load(open(path)).get("sig") == sig: print("변경 없음"); return
    except Exception: pass
    data = {"updated": dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "sig": sig, "events": items}
    if enc: data["enc"] = enc
    json.dump(data, open(path, "w"), ensure_ascii=False, indent=0)
    print(len(items), "events")

def mk(title, s, e, allday=False):
    l = label(title)
    if not l: return None
    d = detail(title) if l[0] in ("class", "coach", "meet", "talk", "work", "etc") else ""
    return {"s": s, "e": e, "k": l[0], "t": l[1], **({"a": 1} if allday else {}), **({"_d": d} if d and d != l[1] else {})}

def from_api(path):
    d = json.load(open(path)); r = []
    for ev in d["events"]:
        if ev.get("status") == "cancelled": continue
        s, e = ev["start"], ev["end"]
        if "dateTime" in s: r.append(mk(ev.get("summary"), s["dateTime"][:16], e["dateTime"][:16]))
        else: r.append(mk(ev.get("summary"), s["date"] + "T00:00", e["date"] + "T00:00", True))
    out(r)

def from_ics(url):
    import urllib.request, icalendar, recurring_ical_events
    cal = icalendar.Calendar.from_ical(urllib.request.urlopen(url).read())
    today = dt.datetime.now(KST).date()
    a, b = today - dt.timedelta(days=today.weekday() + 7), today + dt.timedelta(days=21)
    r = []
    for ev in recurring_ical_events.of(cal).between(a, b):
        s, e = ev["DTSTART"].dt, ev["DTEND"].dt
        if isinstance(s, dt.datetime):
            s, e = s.astimezone(KST), e.astimezone(KST)
            r.append(mk(str(ev.get("SUMMARY", "")), s.strftime("%Y-%m-%dT%H:%M"), e.strftime("%Y-%m-%dT%H:%M")))
        else:
            r.append(mk(str(ev.get("SUMMARY", "")), s.isoformat() + "T00:00", e.isoformat() + "T00:00", True))
    out(r)

if __name__ == "__main__":
    if "--json" in sys.argv: from_api(sys.argv[sys.argv.index("--json") + 1])
    elif os.environ.get("ICS_URL"): from_ics(os.environ["ICS_URL"])
    else: print("ICS_URL 없음 — 건너뜀")
