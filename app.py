"""앱의 시작 파일: 왼쪽 메뉴를 만든다.

- 위험성평가 6단계 화면(pages/1~6)은 원래 내용 그대로이고, 모양만 ui.py에서 바꾼다.
- 평가를 마친 뒤 현장에서 쓰는 화면(조치·TBM·근로자 제보·기록)을 "평가 뒤 현장 관리"에 더했다.
- 근로자가 QR로 들어오면(주소 끝 ?w=현장코드) 메뉴 없이 근로자 화면만 보여준다.
"""

import streamlit as st

import fieldapp as FA
import reset
import ui

st.set_page_config(page_title="AI 사업장 위험성평가 도우미", layout="centered", initial_sidebar_state="auto")
ui.inject()

HOME = st.Page("pages/0_홈.py", title="홈", icon=":material/home:", url_path="home", default=True)
STEP_PAGES = [
    st.Page("pages/1_사업장정보.py", title="1 사업장 정보", url_path="info"),
    st.Page("pages/2_관련법령.py", title="2 관련 법령", url_path="law"),
    st.Page("pages/3_체크리스트만들기.py", title="3 체크리스트 만들기", url_path="checklist"),
    st.Page("pages/4_체크리스트점검.py", title="4 체크리스트 점검", url_path="check"),
    st.Page("pages/5_현장위험평가.py", title="5 현장 위험 평가", url_path="risk"),
    st.Page("pages/6_보고서다운로드.py", title="6 보고서 다운로드", url_path="report"),
]
ACTIONS = st.Page("pages/7_조치.py", title="조치 관리", icon=":material/build:", url_path="actions")
TBM = st.Page("pages/8_TBM.py", title="TBM 일지", icon=":material/groups:", url_path="tbm")
INBOX = st.Page("pages/9_근로자제보.py", title="근로자 제보 · QR", icon=":material/campaign:", url_path="inbox")
RECORDS = st.Page("pages/10_평가기록.py", title="평가 기록 · 보고서", icon=":material/folder_open:", url_path="records")
SETTINGS = st.Page("pages/11_설정.py", title="설정 · 백업", icon=":material/settings:", url_path="settings")
WORKER = st.Page("pages/12_근로자화면.py", title="근로자 화면", url_path="worker")

# 근로자 QR 화면: 메뉴·기록 없이 이 화면만
if st.query_params.get("w"):
    st.html("<style>[data-testid='stSidebar'],[data-testid='stSidebarCollapsedControl'],[data-testid='stExpandSidebarButton']{display:none!important}</style>")
    st.navigation([WORKER], position="hidden").run()
    st.stop()

FA.sync()  # 이 브라우저에 넣어 둔 기록 읽기·쓰기
if st.session_state.get("_toast"):
    st.toast(st.session_state.pop("_toast"))

nav = st.navigation({
    "": [HOME],
    "위험성평가 6단계": STEP_PAGES,
    "평가 뒤 현장 관리": [ACTIONS, TBM, INBOX, RECORDS, SETTINGS],
})

with st.sidebar:
    st.html('<div style="font-size:13px;color:#6B7684;margin:2px 0 4px">AI 사업장 위험성평가 도우미</div>')
    if st.button("처음부터 다시", icon=":material/restart_alt:", type="tertiary", key="side_reset"):
        reset.dialog()

# 휴대폰 아래 메뉴 (컴퓨터에서는 숨김). 지금 화면의 칸은 key 끝에 _on을 붙여 파랗게 보이게 한다.
step_now = STEP_PAGES[FA.current_step() - 1]
current = nav.url_path
with st.container(key="ra_tabbar", horizontal=True):
    for i, (col, (page, label, icon)) in enumerate(zip(
        st.columns(5),
        [(HOME, "홈", ":material/home:"), (step_now, "평가", ":material/assignment:"),
         (ACTIONS, "조치", ":material/build:"), (TBM, "TBM", ":material/groups:"),
         (RECORDS, "기록", ":material/folder_open:")],
    )):
        on = page.url_path == current or (label == "평가" and current in [p.url_path for p in STEP_PAGES])
        with col.container(key=f"ra_tab{i}{'_on' if on else ''}"):
            st.page_link(page, label=label, icon=icon)

nav.run()
