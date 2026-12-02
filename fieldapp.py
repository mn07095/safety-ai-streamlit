"""평가 뒤 현장 앱의 기록 (새로 만든 부분)

- 평가 기록·조치·TBM 일지는 이 브라우저 안(localStorage)에 보관한다. 서버에는 남지 않아서 다른 사람에게 보이지 않는다.
  Streamlit은 새로고침하면 화면 기억(session_state)이 지워지므로, 브라우저에 따로 넣어 두고 다시 읽는다.
- 근로자 QR 화면(오늘 TBM 보기·확인·제보)은 여러 사람이 함께 봐야 해서 서버 메모리에 둔다.
  현장 코드를 만든 사람만 쓰며, 앱이 다시 시작되면 지워진다 (무료 서버라 저장소가 없음).
"""

import base64
import copy
import hashlib
import io
import json
import secrets
import threading
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import streamlit as st

KST = ZoneInfo("Asia/Seoul")
STORE_KEY = "ra.streamlit.v1"

# 평가 화면들이 쓰는 기억 칸 (하던 평가만 지울 때 이것들을 지운다)
ASSESS_KEYS_PREFIX = ("사업장", "청취", "체크리스트", "위험평가", "현장확인", "구역", "작업", "업종", "5단계", "3단계", "4단계",
                      "법령", "점검", "AI추천", "편집", "2단계")


def today() -> date:
    return datetime.now(KST).date()


def now_text() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def empty() -> dict:
    return {"siteName": "", "records": [], "actions": [], "tbm": {}, "siteCode": "", "siteToken": "", "lastKind": ""}


# ---------------- 브라우저 저장 다리 ----------------
_JS = """
export default function(component) {
  const { data, setStateValue } = component;
  const K = '%s';
  if (!data) return;
  try {
    if (data.clear) { localStorage.removeItem(K); }
    if (data.save !== null && data.save !== undefined) { localStorage.setItem(K, data.save); }
    if (data.need) { setStateValue('loaded', localStorage.getItem(K) || '{}'); }
  } catch (e) {
    if (data.need) setStateValue('loaded', '{}');
  }
}
""" % STORE_KEY

_bridge = st.components.v2.component("ra_local_store", js=_JS)


def app() -> dict:
    """이 브라우저의 현장 기록 (읽고 바로 고쳐 쓰면 다음 실행 때 브라우저에 저장된다)"""
    if "_app" not in st.session_state:
        st.session_state["_app"] = empty()
    return st.session_state["_app"]


def ready() -> bool:
    return bool(st.session_state.get("_app_loaded"))


def sync() -> None:
    """app.py가 매번 부른다: 처음엔 브라우저에서 읽고, 그 뒤로는 바뀐 것을 브라우저에 쓴다."""
    loaded = ready()
    payload = None
    clear = bool(st.session_state.pop("_app_clear", False))
    if loaded:
        text = json.dumps(app(), ensure_ascii=False, default=str)
        if text != st.session_state.get("_app_saved"):
            payload = text
            st.session_state["_app_saved"] = text
    with st.container(key="ra_bridge"):
        result = _bridge(data={"need": not loaded, "save": payload, "clear": clear}, key="ra_ls",
                         on_loaded_change=lambda: None)
    if not loaded:
        raw = getattr(result, "loaded", None)
        if raw is not None:
            try:
                saved = json.loads(raw or "{}")
            except ValueError:
                saved = {}
            data = empty()
            if isinstance(saved, dict):
                data.update({k: v for k, v in saved.items() if k in data})
            st.session_state["_app"] = data
            st.session_state["_app_loaded"] = True
            st.session_state["_app_saved"] = json.dumps(data, ensure_ascii=False, default=str)
            # 여기서 다시 실행하지 않는다: 메뉴(st.navigation)를 부르기 전에 다시 실행하면 'Page not found'가 뜬다.
            # 이번 실행에서 바로 아래 화면들이 불러온 기록을 쓴다.


def wait_until_ready() -> None:
    """브라우저 기록을 읽기 전이면 잠깐 기다리는 표시 (첫 화면에서 한 번)"""
    if not ready():
        st.caption("기록을 불러오는 중이에요…")
        st.stop()


# ---------------- 평가 단계 ----------------
def in_progress() -> bool:
    s = st.session_state
    return bool(s.get("사업장") or s.get("체크리스트") or s.get("위험평가_원본"))


def current_step() -> int:
    """하던 평가가 몇 단계까지 왔는지 (다음에 할 단계)"""
    s = st.session_state
    if s.get("위험평가") and s["위험평가"].get("위험요인"):
        return 6
    if s.get("체크리스트"):
        done = sum(1 for c in s["체크리스트"] if c.get("결과"))
        return 5 if done and done >= len(s["체크리스트"]) else 4
    if s.get("사업장"):
        return 3 if s.get("2단계_봄") else 2
    return 1


def clear_assessment(keep_site: bool = True) -> None:
    """하던 평가(1~6단계 기억)만 지운다. 평가 기록·조치·TBM은 남긴다."""
    site = st.session_state.get("사업장") if keep_site else None
    for k in list(st.session_state.keys()):
        if isinstance(k, str) and k.startswith(ASSESS_KEYS_PREFIX):
            del st.session_state[k]
    if site:
        st.session_state["사업장"] = site


def wipe_all() -> None:
    """처음 상태로: 하던 평가 + 이 브라우저의 기록 전부"""
    clear_assessment(keep_site=False)
    st.session_state.pop("평가구분", None)
    st.session_state["_app"] = empty()
    st.session_state["_app_clear"] = True
    st.session_state.pop("_app_saved", None)


def start_new(kind: str) -> None:
    """새 평가(수시·정기): 마친 기록은 남기고, 사업장 정보는 이어 쓰게 둔다"""
    clear_assessment(keep_site=True)
    st.session_state["평가구분"] = kind
    recs = app()["records"]
    if not st.session_state.get("사업장") and recs and recs[0].get("site"):
        st.session_state["사업장"] = copy.deepcopy(recs[0]["site"])


# ---------------- 평가 마치기 → 기록·조치 ----------------
def small_photo(data: bytes, side: int = 480, quality: int = 62) -> str:
    """사진을 작게 줄여 글자(data URL)로. 촬영 위치 같은 정보는 이때 빠진다."""
    from PIL import Image, ImageOps

    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        img.thumbnail((side, side))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=quality)
        return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
    except Exception:
        return ""


def photo_bytes(data_url: str) -> bytes | None:
    if not data_url or "," not in data_url:
        return None
    try:
        return base64.b64decode(data_url.split(",", 1)[1])
    except ValueError:
        return None


DUE_DAYS = {"상": 0, "중": 7}


def finish_assessment() -> dict:
    """6단계까지 마친 평가를 기록으로 남기고, 높음·중간은 조치 목록에 넣는다."""
    s = st.session_state
    rows = copy.deepcopy((s.get("위험평가") or {}).get("위험요인") or [])
    photos = [small_photo(p) for p in (s.get("위험평가_사진") or [])]
    day = today()
    kind = s.get("평가구분", "최초")
    data = app()
    rec_id = uuid.uuid4().hex[:10]
    record = {
        "id": rec_id, "date": day.isoformat(), "kind": kind, "example": bool(s.get("위험평가_예시")),
        "site": copy.deepcopy(s.get("사업장")), "rows": rows,
        "checklist": copy.deepcopy(s.get("체크리스트")), "interviews": copy.deepcopy(s.get("청취")),
        "photos": photos, "savedAt": now_text(),
    }
    data["records"].insert(0, json.loads(json.dumps(record, ensure_ascii=False, default=str)))
    for r in rows:
        if r.get("판정") not in DUE_DAYS:
            continue
        due = day + timedelta(days=DUE_DAYS[r["판정"]])
        data["actions"].append({
            "id": uuid.uuid4().hex[:10], "record": rec_id, "no": r.get("번호"), "task": r.get("작업", ""),
            "type": r.get("재해유형", ""), "hazard": r.get("내용", ""), "measure": r.get("개선가이드", ""),
            "now": r.get("잠정 조치", ""), "risk": r["판정"], "owner": "", "due": due.isoformat(),
            "status": "todo", "note": "", "photo": "", "aiCheck": None, "doneAt": "",
            "beforePhoto": photos[r["번호"] - 1] if isinstance(r.get("번호"), int) and 0 < r["번호"] <= len(photos) else "",
        })
    data["lastKind"] = kind
    return record


def open_actions() -> list[dict]:
    acts = [a for a in app()["actions"] if a.get("status") != "done"]
    order = {"상": 0, "중": 1, "하": 2}
    return sorted(acts, key=lambda a: (a.get("due") or "9999", order.get(a.get("risk"), 3)))


def due_text(due: str) -> str:
    if not due:
        return "기한 없음"
    d = date.fromisoformat(due)
    gap = (d - today()).days
    if gap < 0:
        return f"{-gap}일 지남"
    if gap == 0:
        return "오늘까지"
    if gap == 1:
        return "내일까지"
    return f"{d.month}월 {d.day}일까지"


def next_regular() -> str:
    recs = app()["records"]
    if not recs:
        return ""
    d = date.fromisoformat(recs[0]["date"])
    return f"{d.year + 1}년 {d.month}월"


# ---------------- 근로자 화면 (서버 메모리, 함께 봄) ----------------
@st.cache_resource
def _shared() -> dict:
    return {"lock": threading.Lock(), "sites": {}}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def ensure_site() -> str:
    """현장 코드 만들기 (이미 있고 서버에도 살아 있으면 그대로)"""
    data = app()
    sh = _shared()
    with sh["lock"]:
        code = data.get("siteCode")
        if code and code in sh["sites"] and sh["sites"][code]["tokenHash"] == _hash(data.get("siteToken", "")):
            return code
        if code and data.get("siteToken") and code not in sh["sites"]:
            # 앱이 다시 시작되어 서버 메모리가 비었으면 같은 코드로 다시 연다
            sh["sites"][code] = {"tokenHash": _hash(data["siteToken"]), "name": data.get("siteName", ""),
                                 "tbm": {}, "reports": [], "attend": {}}
            return code
        while True:
            code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
            if code not in sh["sites"]:
                break
        token = secrets.token_hex(16)
        sh["sites"][code] = {"tokenHash": _hash(token), "name": data.get("siteName", ""), "tbm": {}, "reports": [], "attend": {}}
    data["siteCode"], data["siteToken"] = code, token
    return code


def _my_site() -> dict | None:
    data = app()
    code = data.get("siteCode")
    sh = _shared()
    site = sh["sites"].get(code) if code else None
    if site and site["tokenHash"] == _hash(data.get("siteToken", "")):
        return site
    return None


def push_tbm(day: str, tbm: dict) -> None:
    """관리자가 쓴 오늘 TBM을 근로자 화면에 보이게"""
    if not app().get("siteCode"):
        return
    ensure_site()
    site = _my_site()
    if site is None:
        return
    with _shared()["lock"]:
        site["tbm"][day] = copy.deepcopy(tbm)
        site["name"] = app().get("siteName", "")


def my_reports() -> list[dict]:
    site = _my_site()
    return site["reports"] if site else []


def my_attend(day: str) -> int:
    site = _my_site()
    return int(site["attend"].get(day, 0)) if site else 0


def public_site(code: str) -> dict | None:
    return _shared()["sites"].get((code or "").strip().upper())


def worker_attend(code: str, day: str) -> None:
    site = public_site(code)
    if site:
        with _shared()["lock"]:
            site["attend"][day] = site["attend"].get(day, 0) + 1


def worker_report(code: str, text: str, where: str, photo: str) -> bool:
    site = public_site(code)
    if not site:
        return False
    with _shared()["lock"]:
        site["reports"].insert(0, {"id": uuid.uuid4().hex[:10], "at": now_text(), "text": text[:500],
                                   "where": where[:60], "photo": photo, "status": "새것"})
        del site["reports"][100:]
    return True
