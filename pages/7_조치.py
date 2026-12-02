"""조치 관리 (평가 뒤 현장 앱)

평가를 마치면 높음(상)·중간(중) 위험요인이 여기 들어온다 (기한: 상 = 평가한 날, 중 = 7일 뒤, 보고서의 감소대책 실행계획과 같음).
담당·기한을 정하고, 고친 뒤 사진을 올려 '고쳤어요'로 마친다. AI는 고친 사진에 대책이 보이는지 '제안'만 한다.
"""

from datetime import date

import streamlit as st

import fieldai as AI
import fieldapp as FA
import ui

st.set_page_config(page_title="조치 관리", layout="centered")
FA.wait_until_ready()
data = FA.app()
NAMES = {"상": "높음", "중": "중간", "하": "낮음"}
COLOR = {"상": "red", "중": "orange", "하": "gray"}

st.html('<div class="ra-eyebrow">평가 뒤 현장 관리</div><h1 class="ra-h1">조치 관리</h1>')
st.write("위험성평가에서 고쳐야 한다고 나온 것들이에요. 담당과 기한을 정하고, 고친 뒤 사진을 남기면 다음 평가 때 근거가 돼요.")

todo = FA.open_actions()
done = [a for a in data["actions"] if a.get("status") == "done"]
over = sum(1 for a in todo if a.get("due") and date.fromisoformat(a["due"]) < FA.today())

if not data["actions"]:
    st.info("아직 조치할 것이 없어요. 위험성평가 6단계에서 '평가 마치고 조치 목록 만들기'를 누르면 여기에 들어와요.")
    st.page_link("pages/0_홈.py", label="홈으로", icon=":material/home:")
    st.stop()

st.html(
    '<div class="ra-stat">'
    f'<div><span class="v">{len(todo)}</span><span class="l">남은 조치</span></div>'
    f'<div><span class="v" style="color:{"#D92D20" if over else "inherit"}">{over}</span><span class="l">기한 지남</span></div>'
    f'<div><span class="v">{len(done)}</span><span class="l">고쳤어요</span></div></div>'
)
view = st.segmented_control("보기", [f"할 일 {len(todo)}", f"마친 것 {len(done)}"], default=f"할 일 {len(todo)}",
                            label_visibility="collapsed", key="조치_보기") or f"할 일 {len(todo)}"
show = todo if view.startswith("할 일") else sorted(done, key=lambda a: a.get("doneAt", ""), reverse=True)

if not show:
    st.caption("마친 조치가 아직 없어요." if view.startswith("마친") else "남은 조치가 없어요. 모두 고쳤어요.")

for a in show:
    level = a.get("risk", "중")
    due = FA.due_text(a.get("due", "")) if a.get("status") != "done" else f"{a.get('doneAt', '')[:10]} 고침"
    late = a.get("status") != "done" and a.get("due") and date.fromisoformat(a["due"]) < FA.today()
    title = f":{COLOR.get(level, 'gray')}[**{NAMES.get(level, level)}**]  {a['measure'] or a['hazard']}  ·  " + (f":red[{due}]" if late else due)
    with st.expander(title):
        ui.rows([
            {"t": a["hazard"], "s": f"{a['task']} · {a['type']}" if a.get("task") else a.get("type", "")},
        ])
        st.markdown(f"**정한 대책**  \n{a['measure'] or '-'}")
        if a.get("now"):
            st.caption(f"고치기 전까지 할 일: {a['now']}")
        if a.get("beforePhoto"):
            st.image(a["beforePhoto"], caption="평가 때 사진", width=220)

        if a.get("status") == "done":
            st.success(f"{a.get('doneAt', '')[:10]}에 고쳤어요" + (f" · {a['note']}" if a.get("note") else ""))
            if a.get("photo"):
                st.image(a["photo"], caption="고친 뒤 사진", width=220)
            if a.get("aiCheck"):
                st.caption(f"AI 확인: {a['aiCheck']['fixed']} · {a['aiCheck']['sentence']}")
            if st.button("다시 할 일로", key=f"undo_{a['id']}", type="tertiary"):
                a.update(status="todo", doneAt="")
                st.rerun()
            continue

        left, right = st.columns(2)
        a["owner"] = left.text_input("담당", value=a.get("owner", ""), key=f"owner_{a['id']}",
                                     placeholder="예: 생산팀 반장 (이름 대신 역할)", max_chars=30)
        picked = right.date_input("기한", value=date.fromisoformat(a["due"]) if a.get("due") else None,
                                  key=f"due_{a['id']}", format="YYYY-MM-DD")
        a["due"] = picked.isoformat() if picked else ""

        st.markdown("**고쳤으면 사진을 남겨 주세요**")
        st.caption("얼굴이 나오지 않게 찍어 주세요. 사진은 작게 줄여 이 브라우저에만 보관해요.")
        up = st.file_uploader("고친 뒤 사진", type=["jpg", "jpeg", "png", "webp"], key=f"after_{a['id']}",
                              label_visibility="collapsed")
        if up:
            st.image(up, width=220)
            if st.button("AI로 사진 확인", key=f"ai_{a['id']}", icon=":material/auto_awesome:",
                         help="정한 대책이 사진에 보이는지 AI가 봐요. 고쳤는지는 사람이 정해요."):
                try:
                    with st.spinner("사진을 보는 중이에요…"):
                        a["aiCheck"] = AI.fix_check(up.getvalue(), a["hazard"], a["measure"],
                                                    FA.photo_bytes(a.get("beforePhoto", "")))
                except AI.AiProblem as e:
                    st.warning(str(e))
            if a.get("aiCheck"):
                tone = {"고쳐짐": st.success, "덜 고쳐짐": st.warning}.get(a["aiCheck"]["fixed"], st.info)
                tone(f"AI 확인: **{a['aiCheck']['fixed']}** · {a['aiCheck']['sentence']}  \n맞는지 사진을 보고 직접 정해 주세요.")
        a["note"] = st.text_input("메모", value=a.get("note", ""), key=f"note_{a['id']}",
                                  placeholder="예: 통로에 노란 선과 펜스를 설치함", max_chars=200)
        if st.button("고쳤어요", type="primary", width="stretch", key=f"done_{a['id']}"):
            a.update(status="done", doneAt=FA.now_text(), photo=FA.small_photo(up.getvalue()) if up else a.get("photo", ""))
            st.session_state["_toast"] = "조치를 마쳤어요"
            st.rerun()

st.html('<p class="ra-foot">기한은 보고서의 감소대책 실행계획과 같아요(높음 = 평가한 날, 중간 = 7일 뒤). '
        '바꾼 담당·기한은 이 브라우저의 조치 목록에만 남아요. 이미 받은 엑셀은 바뀌지 않아요.</p>')
