"""설정 · 백업 (평가 뒤 현장 앱)

사업장 이름, 기록이 어디에 있는지, 다른 기기로 옮기는 백업 파일, 처음부터 다시.
"""

import json

import streamlit as st

import fieldapp as FA
import reset
import ui

st.set_page_config(page_title="설정 · 백업", layout="centered")
FA.wait_until_ready()
data = FA.app()

st.html('<div class="ra-eyebrow">평가 뒤 현장 관리</div><h1 class="ra-h1">설정 · 백업</h1>')

name = st.text_input("사업장 이름", value=data.get("siteName", ""), max_chars=30,
                     placeholder="예: 3층 외벽 도장 현장", help="홈과 근로자 화면 위에 보여요. 회사 내부 정보는 적지 마세요.")
if name.strip() != data.get("siteName", ""):
    data["siteName"] = name.strip()

ui.band()
ui.section("기록은 어디에 있나요")
st.markdown(
    "- 평가 기록·조치·TBM 일지는 **이 브라우저 안에만** 저장돼요. 서버에 남지 않아서 다른 사람에게 보이지 않아요.\n"
    "- 다른 컴퓨터·휴대폰에서는 보이지 않아요. 옮기려면 아래 백업 파일을 쓰세요.\n"
    "- 근로자 QR 화면에는 사업장 이름과 오늘 TBM의 조심할 것만 보여요.\n"
    "- AI를 쓸 때만 사진·글이 AI(Gemini)로 보내져 결과를 받아요."
)

ui.band()
ui.section("백업")
backup = json.dumps({k: v for k, v in data.items() if k != "siteToken"}, ensure_ascii=False, default=str, indent=1)
st.download_button("백업 파일 받기", backup.encode("utf-8"), file_name=f"위험성평가_백업_{FA.today().isoformat()}.json",
                   mime="application/json", width="stretch", on_click="ignore", icon=":material/download:")
st.caption(f"평가 기록 {len(data['records'])}개 · 조치 {len(data['actions'])}개 · TBM {len(data['tbm'])}개가 들어가요.")
up = st.file_uploader("백업 파일 불러오기", type=["json"], help="지금 이 브라우저의 기록을 백업 파일 내용으로 바꿔요.")
if up and st.button("이 백업으로 바꾸기", width="stretch"):
    try:
        loaded = json.loads(up.getvalue().decode("utf-8"))
        fresh = FA.empty()
        fresh.update({k: v for k, v in loaded.items() if k in fresh and k not in ("siteCode", "siteToken")})
        st.session_state["_app"] = fresh
        st.session_state["_toast"] = "백업을 불러왔어요"
        st.rerun()
    except (ValueError, AttributeError):
        st.warning("백업 파일을 읽지 못했어요. 이 앱에서 받은 백업 파일인지 확인해 주세요.")

ui.band()
ui.section("처음부터 다시")
reset.body()
