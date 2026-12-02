"""처음부터 다시: 모두 지우기 / 하던 평가만 지우기 (홈·왼쪽 메뉴·설정에서 같이 쓴다)"""

import streamlit as st

import fieldapp as FA


def _kept() -> str:
    data = FA.app()
    parts = [
        len(data["records"]) and f"평가 기록 {len(data['records'])}개",
        len(data["actions"]) and f"조치 {len(data['actions'])}개",
        len(data["tbm"]) and f"TBM 일지 {len(data['tbm'])}개",
    ]
    return ", ".join(p for p in parts if p)


def body() -> None:
    kept = _kept()
    st.write("평가를 마치면 그 결과로 평가 기록, 조치 목록, TBM 일지가 만들어져요. 둘 중에 골라 주세요. 지운 것은 되돌릴 수 없어요.")
    if st.button("모두 지우기 (처음 상태로)", type="primary", width="stretch", key="reset_all"):
        FA.wipe_all()
        st.session_state["_toast"] = "이 브라우저의 기록을 모두 지웠어요. 처음 상태예요"
        st.switch_page("pages/0_홈.py")
    st.caption(f"하던 평가{'와 ' + kept if kept else ''}까지 이 브라우저에서 전부 지워요.")
    if FA.in_progress():
        if st.button("하던 평가만 지우기", width="stretch", key="reset_assess"):
            FA.clear_assessment(keep_site=False)
            st.session_state["_toast"] = "하던 평가만 지웠어요"
            st.switch_page("pages/0_홈.py")
        st.caption(f"{kept}은 남겨요." if kept else "사업장 정보·청취·체크리스트·점검·판정을 지워요.")
    st.caption("근로자 QR 화면에 올라간 오늘 TBM·제보는 서버에 남아 있다가 앱이 다시 시작될 때 지워져요.")


@st.dialog("처음부터 다시 할까요?")
def dialog() -> None:
    body()
