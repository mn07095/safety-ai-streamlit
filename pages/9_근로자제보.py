"""근로자 제보 · QR (평가 뒤 현장 앱)

현장 코드를 만들면 QR이 생긴다. 근로자는 QR로 들어와 오늘 TBM의 조심할 것을 보고, 위험한 것을 이름 없이 제보한다.
제보는 여기서 보고 '조치로 넣기'를 누르면 조치 관리에 들어간다.
현장 코드로 함께 보는 내용(오늘 TBM·제보·확인 수)만 서버 메모리에 있고, 앱이 다시 시작되면 지워진다.
"""

import io
import uuid
from datetime import timedelta
from urllib.parse import urlsplit

import segno
import streamlit as st

import fieldapp as FA
import ui

st.set_page_config(page_title="근로자 제보 · QR", layout="centered")
FA.wait_until_ready()
data = FA.app()

st.html('<div class="ra-eyebrow">평가 뒤 현장 관리</div><h1 class="ra-h1">근로자 제보 · QR</h1>')
st.write("근로자는 QR을 찍어 오늘 조심할 것을 보고, 위험한 것을 이름 없이 알려줄 수 있어요. 로그인이나 앱 설치는 필요 없어요.")

if not data["siteCode"]:
    st.info("현장 코드를 만들면 QR이 생겨요. 근로자 화면에는 사업장 이름과 오늘 TBM의 조심할 것만 보여요. "
            "평가 기록·조치 목록은 보이지 않아요.")
    if st.button("현장 코드 만들기", type="primary", width="stretch"):
        FA.ensure_site()
        today = FA.today().isoformat()
        if today in data["tbm"]:
            FA.push_tbm(today, data["tbm"][today])
        st.rerun()
    st.stop()

code = FA.ensure_site()
parts = urlsplit(st.context.url or "")
base = f"{parts.scheme}://{parts.netloc}" if parts.netloc else ""
link = f"{base}/?w={code}"

ui.section("QR", f"현장 코드 {code}")
qr = segno.make(link, error="m")
buf = io.BytesIO()
qr.save(buf, kind="png", scale=10, border=2)
left, right = st.columns([1, 1.4], vertical_alignment="center")
left.image(buf.getvalue(), width=200)
with right:
    st.markdown(f"**휴대폰 카메라로 찍으면 근로자 화면이 열려요.**  \n<small>{link}</small>", unsafe_allow_html=True)
    st.download_button("QR 그림 받기 (인쇄용)", buf.getvalue(), file_name=f"현장QR_{code}.png", mime="image/png",
                       width="stretch", on_click="ignore")
    st.caption("휴게실·출입구에 붙여 두세요.")

today = FA.today().isoformat()
if today not in data["tbm"]:
    st.page_link("pages/8_TBM.py", label="오늘 TBM을 쓰면 근로자 화면에 조심할 것이 보여요", icon=":material/groups:")

ui.band()
reports = FA.my_reports()
new = [r for r in reports if r["status"] == "새것"]
ui.section("받은 제보", f"새 제보 {len(new)}개 · 전체 {len(reports)}개")
if not reports:
    st.caption("아직 받은 제보가 없어요.")

for r in reports:
    when = r["at"][5:16].replace("T", " ")
    label = ("🔵 " if r["status"] == "새것" else "") + f"{r['where'] or '위치 없음'} · {r['text'][:40]}  ·  {when}"
    with st.expander(label, expanded=r["status"] == "새것"):
        st.markdown(r["text"])
        if r.get("photo"):
            st.image(r["photo"], width=240)
        st.caption(f"상태: {r['status']}")
        if r["status"] == "새것":
            level = st.segmented_control("위험 정도", ["상", "중", "하"], default="중", key=f"lv_{r['id']}",
                                         format_func={"상": "높음", "중": "중간", "하": "낮음"}.get)
            measure = st.text_input("대책", key=f"ms_{r['id']}", placeholder="예: 바닥 기름 닦고 미끄럼 방지 매트 깔기")
            a, b = st.columns(2)
            if a.button("조치로 넣기", type="primary", width="stretch", key=f"to_{r['id']}"):
                due = FA.today() + timedelta(days=FA.DUE_DAYS.get(level or "중", 7))
                data["actions"].append({
                    "id": uuid.uuid4().hex[:10], "record": "", "no": None, "task": "근로자 제보", "type": "",
                    "hazard": f"{r['where']} {r['text']}".strip(), "measure": measure.strip(), "now": "",
                    "risk": level or "중", "owner": "", "due": due.isoformat(), "status": "todo", "note": "",
                    "photo": "", "aiCheck": None, "doneAt": "", "beforePhoto": r.get("photo", ""),
                })
                r["status"] = "조치로"
                st.session_state["_toast"] = "조치 목록에 넣었어요"
                st.rerun()
            if b.button("보관", width="stretch", key=f"ar_{r['id']}"):
                r["status"] = "보관"
                st.rerun()

st.html('<p class="ra-foot">제보·오늘 TBM·확인 수는 근로자와 함께 봐야 해서 서버 메모리에 잠깐 있어요. '
        '무료 서버라 앱이 다시 시작되면 지워지니, 중요한 제보는 바로 조치로 넣어 주세요. '
        '조치로 넣은 것은 이 브라우저의 조치 목록에 남아요.</p>')
