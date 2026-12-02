"""근로자 화면 (QR로 들어옴, 주소 끝 ?w=현장코드)

로그인 없이 오늘 TBM의 조심할 것을 보고 '확인했어요'를 누르고, 위험한 것을 이름 없이 제보한다.
평가 기록·조치 목록은 보이지 않는다.
"""

from html import escape

import streamlit as st

import fieldai as AI
import fieldapp as FA
import ui

st.set_page_config(page_title="오늘 안전", layout="centered")
code = (st.query_params.get("w") or "").strip().upper()
site = FA.public_site(code)

if not site:
    st.html('<h1 class="ra-h1">현장을 찾지 못했어요</h1>')
    st.write("QR을 다시 찍어 주세요. 계속 안 되면 관리자에게 알려 주세요.")
    st.stop()

day = FA.today()
tbm = site["tbm"].get(day.isoformat()) or {}
st.html(f'<div class="ra-eyebrow">{escape(site.get("name") or "우리 현장")} · {day.month}월 {day.day}일</div>'
        '<h1 class="ra-h1">오늘 조심할 것</h1>')

cautions = tbm.get("cautions") or []
if not cautions:
    st.info("오늘 TBM이 아직 올라오지 않았어요. 작업 전 회의에서 관리자에게 들어 주세요.")
else:
    langs = ["ko"] + [c for c in tbm.get("languages", []) if c in (tbm.get("translations") or {})]
    lang = st.segmented_control("언어", langs, default="ko", format_func=lambda c: "한국어" if c == "ko" else AI.LANGS[c],
                                label_visibility="collapsed", key="w_lang") or "ko"
    texts = cautions if lang == "ko" else tbm["translations"][lang]["texts"]
    if tbm.get("work"):
        st.caption(f"오늘 작업: {tbm['work']}")
    ui.rows([{"t": f"{i}. {t}"} for i, t in enumerate(texts, start=1)])
    if st.session_state.get("w_done") == day.isoformat():
        st.success("확인했어요. 오늘도 안전하게 일해요.")
    elif st.button("확인했어요", type="primary", width="stretch"):
        FA.worker_attend(code, day.isoformat())
        st.session_state["w_done"] = day.isoformat()
        st.rerun()

ui.band()
ui.section("위험한 것 알리기")
st.caption("이름은 적지 않아요. 얼굴이 나오지 않게 찍어 주세요.")
with st.form("w_report", clear_on_submit=True, border=False):
    where = st.text_input("어디서", placeholder="예: 2번 라인 앞 통로", max_chars=60)
    text = st.text_area("무엇이 위험한가요", placeholder="예: 바닥에 기름이 흘러 미끄러워요", max_chars=500)
    photo = st.file_uploader("사진 (선택)", type=["jpg", "jpeg", "png", "webp"])
    sent = st.form_submit_button("알리기", type="primary", width="stretch")
if sent:
    if not text.strip():
        st.warning("무엇이 위험한지 적어 주세요.")
    elif FA.worker_report(code, text.strip(), where.strip(), FA.small_photo(photo.getvalue(), 720, 72) if photo else ""):
        st.success("알려 주셔서 고마워요. 관리자가 확인하고 조치할게요.")
