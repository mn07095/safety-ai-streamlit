"""3단계: 체크리스트 만들기 화면 (② AI)

1단계에서 저장한 st.session_state["사업장"]을 꺼내 AI 체크리스트를 만들고,
결과를 st.session_state["체크리스트"]에 담아 4단계 점검 화면(③ 화면)이 꺼내 쓰게 한다.
형식은 기능설계메모 v2의 데이터 약속을 따른다:
    [{"번호": 1, "항목": "...", "근거": "산업안전보건기준에 관한 규칙 제42조(추락의 방지)", "출처": "AI생성", "결과": "", "메모": ""}, ...]
근거는 설정/법령.json에 있는 조항에서만 고른다(맞는 조항이 없으면 빈칸).
"""

import copy

import streamlit as st

import ui

from ai import tasks as TK
from ai import other_laws as OL
from report import checklist_sheet as CS
from ai.checklist import generate_checklist
from ai.common import handle_ai_error, has_api_key
from ai.examples import load_example
from ai.limits import remaining_for_me
from ai.field_check import ensure_ids
from pages.checklist_editor import reset_editor_state, show_checklist_editor  # 항목 편집 (③ 화면)
from pages.rerun_confirm import confirm_rerun


def checklist_changed() -> bool:
    """사람이 손댄 게 있는지: 3단계 항목 편집(글·근거·추가·삭제) 또는 4단계 점검 결과·메모"""
    current = st.session_state.get("체크리스트")
    if not current:
        return False
    if any(row.get("결과") or row.get("메모") for row in current):
        return True  # 4단계에서 점검한 결과가 있음
    original = st.session_state.get("체크리스트_원본")
    if original is None:
        return False
    shape = lambda rows: [(row.get("항목"), row.get("근거", "")) for row in rows]
    return shape(current) != shape(original)


def use_example() -> None:
    """AI 없이 예시 사업장과 예시 체크리스트를 넣는다 (예시로 체험하기).
    체크리스트와 사업장이 서로 맞아야 해서 1단계 입력도 예시 사업장으로 바꾼다."""
    example = load_example()
    st.session_state["사업장"] = example["사업장"]
    st.session_state["청취"] = copy.deepcopy(example["청취"])  # 예시 면담 1건 (#53)
    st.session_state["체크리스트"] = example["체크리스트"]
    st.session_state["체크리스트_원본"] = copy.deepcopy(example["체크리스트"])  # 고쳤는지 비교용
    st.session_state["체크리스트_사업장"] = dict(st.session_state["사업장"])
    st.session_state["체크리스트_예시"] = True
    reset_editor_state()

st.set_page_config(page_title="3단계 체크리스트 만들기", layout="centered")
ui.step_header(3)  # 새 디자인: 6단계 진행 표시 + 단계 이름 (원래 제목·진행 막대 자리)
# 이 단계에서 하는 일 (모든 단계 같은 자리: 제목·진행 막대 바로 아래 한 줄, 11/22 결정)
st.write("AI가 우리 작업에 맞는 안전 체크리스트를 만들어요. 항목은 고치거나 더할 수 있고, 4단계에서 현장을 돌며 하나씩 확인해요.")

site = st.session_state.get("사업장")

# 1단계를 아직 안 했으면 먼저 하게 안내한다
if not site:
    st.info("먼저 1단계에서 사업장 정보를 입력해 주세요.")
    st.page_link("pages/1_사업장정보.py", label="1단계 사업장 정보로 가기", icon="➡️")
    if st.button("예시로 체험하기", help="가상의 제조업 사업장으로 미리 만든 체크리스트를 보여줘요."):
        use_example()
        st.rerun()
    st.stop()

# 입력한 사업장 정보를 한눈에 보여준다
st.markdown(
    f"- **업종**: {site['업종']}\n"
    f"- **근로자 수**: {site['근로자수']}명\n"
    f"- **주요 작업**: {', '.join(site['주요작업'])}"
)
st.page_link("pages/1_사업장정보.py", label="사업장 정보 고치기", icon="✏️")

# 사업장 정보가 바뀌면 예전 체크리스트는 맞지 않으므로 지운다
if st.session_state.get("체크리스트_사업장") != site:
    st.session_state.pop("체크리스트", None)
    reset_editor_state()

st.divider()
left_col, right_col = st.columns([3, 2])
run_ai = left_col.button("AI로 체크리스트 만들기", type="primary", width="stretch")
run_example = right_col.button(
    "예시로 체험하기",
    width="stretch",
    help="AI를 쓰지 않고, 미리 만든 제조업 예시 체크리스트를 보여줘요. 1단계 입력이 예시 사업장으로 바뀌어요.",
)
count_area = st.empty()  # 남은 횟수 안내 자리 (아래에서 채움)

# 고친 내용이나 4단계 점검 결과가 있으면 다시 만들기 전에 물어본다 (11/28 결정)
choice = confirm_rerun(
    "3단계", checklist_changed(), run_ai, run_example,
    "체크리스트를 새로 만들면 고친 항목과 4단계 점검 결과(적합·부적합·메모)가 사라져요. 다시 만들까요?",
)
run_ai, run_example = choice == "ai", choice == "example"

if run_example:
    use_example()
    st.rerun()
elif run_ai:
    if not has_api_key():
        st.warning("AI 열쇠(API 키)가 설정되어 있지 않아요. 관리자에게 알려 주세요.")
    else:
        try:
            with st.spinner("AI가 체크리스트를 만들고 있어요..."):
                checklist = generate_checklist(site["업종"], site["근로자수"], TK.task_lines(site), OL.suggest(site))
        except Exception as e:  # 위험 평가와 같은 방식으로 원인 기록 + 쉬운 안내
            st.info(handle_ai_error(e, task="체크리스트"))
        else:
            ensure_ids(checklist)  # 항목마다 안 보이는 고유번호 (5단계 연결용, #58)
            st.session_state["체크리스트"] = checklist
            st.session_state["체크리스트_원본"] = copy.deepcopy(checklist)  # 고쳤는지 비교용
            st.session_state["체크리스트_사업장"] = dict(site)
            st.session_state.pop("체크리스트_예시", None)
            reset_editor_state()

# 남은 횟수는 버튼을 처리한 뒤에 적는다 (먼저 적으면 방금 쓴 1번이 빠진 숫자가 보임)
count_area.caption(
    f"AI를 {remaining_for_me()}번 더 쓸 수 있어요 (무료 AI를 모두가 나눠 써서 한 사람당 하루 10번). "
    "AI 없이 보려면 \"예시로 체험하기\"를 눌러 주세요."
)

checklist = st.session_state.get("체크리스트")
if checklist is not None:  # 빈 목록([])은 편집에서 항목을 다 지운 경우라 그대로 보여준다
    st.subheader("점검 체크리스트")
    if st.session_state.get("체크리스트_예시"):
        st.info("예시 체크리스트예요. AI를 쓰지 않고 미리 만든 가상의 제조업 사업장 결과를 보여줘요. 내 사업장으로 하려면 1단계에서 다시 입력해 주세요.")
    filled = sum(1 for row in checklist if row.get("근거"))
    st.caption(
        f"항목 {len(checklist)}개 · 근거가 붙은 항목 {filled}개. "
        "근거는 2단계 법령 표에 있는 조항에서만 골라요. 앱 목록에 맞는 조항이 없으면 \"앱 목록에 없음\"으로 보여요. 법 근거가 없다는 뜻은 아니니, 2단계 안내의 국가법령정보센터에서 확인해 주세요."
    )
    # 항목 편집 (③ 화면): 스위치를 켜면 표 대신 고치기·지우기·추가 화면이 나온다
    if st.toggle("항목 편집하기", help="켜면 항목을 고치거나 지우고, 회사에서 쓰는 항목을 더 넣을 수 있어요."):
        show_checklist_editor(checklist, site["업종"])
    else:
        st.session_state.pop("편집_수정중", None)  # 스위치를 끄면 고치던 것과 되돌리기 안내는 정리
        st.session_state.pop("편집_지운항목", None)
        if checklist:
            st.table(
                [{"번호": row["번호"], "항목": row["항목"], "근거": row.get("근거") or "앱 목록에 없음"} for row in checklist],  # 법 근거가 없는 게 아니라 앱 법령 목록에 없는 것
                hide_index=True,
            )
            # 인쇄해서 현장에 들고 가는 빈 점검표 (12/1 결정 B)
            st.download_button(
                "🖨️ 빈 점검표 내려받기 (인쇄용 엑셀)",
                data=CS.build_checklist_file(checklist, site, blank=True),
                file_name="점검표_빈칸.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
                help="인쇄해서 현장에서 표시한 뒤, 4단계에서 결과를 골라 넣으면 돼요.",
            )
        else:
            st.info("항목이 없어요. \"항목 편집하기\"를 켜고 항목을 넣어 주세요.")
    st.success("체크리스트를 저장했어요! 이제 현장을 돌며 하나씩 확인해 볼까요?")
    # 다른 단계와 같은 파란 "다음" 버튼 (작은 링크는 잘 안 보여서 바꿈)
    if st.button("다음: 체크리스트 점검", type="primary", width="stretch"):
        st.switch_page("pages/4_체크리스트점검.py")

st.caption("AI 결과는 참고용 초안입니다. 최종 판단은 사업주와 안전 전문가가 확인해 주세요.")
