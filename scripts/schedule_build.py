"""수강생 캘린더 → schedule/data.json (이름·연락처·금액 없이 종류만)
사용: ICS_URL=... python scripts/schedule_build.py         (구글 캘린더 비밀 iCal 주소)
      python scripts/schedule_build.py --json events.json  (Google Calendar API 응답)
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

def out(items):
    items = [x for x in items if x]
    items.sort(key=lambda x: x["s"])
    path = os.path.join(os.path.dirname(__file__), "..", "schedule", "data.json")
    try:
        if json.load(open(path))["events"] == items: print("변경 없음"); return
    except Exception: pass
    data = {"updated": dt.datetime.now(KST).strftime("%Y-%m-%d %H:%M"), "events": items}
    json.dump(data, open(path, "w"), ensure_ascii=False, indent=0)
    print(len(items), "events")

def mk(title, s, e, allday=False):
    l = label(title)
    if not l: return None
    return {"s": s, "e": e, "k": l[0], "t": l[1], **({"a": 1} if allday else {})}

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
