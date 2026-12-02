"""1단계: 사업장 정보 입력 화면 (③ 화면)

여기서 받은 정보는 st.session_state["사업장"]에 담아 다음 단계 화면들이 꺼내 쓴다.
형식은 기능설계메모 v2의 데이터 약속을 따른다:
    {"업종": "건설업", "근로자수": 10, "주요작업": ["비계 위 외벽 보수", "자재 운반"],
     "작업상세": [{"작업", "하는 일", "설비·장비", "물질", "직접"}]}   (12/1 추가, ai/tasks.py)
"""

import streamlit as st

import ui

from ai import interview as IV
from ai import tasks as TK
from ai.checklist import list_industries
from ai.common import logger

st.set_page_config(page_title="1단계 사업장 정보", layout="centered")
ui.step_header(1)  # 새 디자인: 6단계 진행 표시 + 단계 이름 (원래 제목·진행 막대 자리)
st.write("사업장에 대해 알려 주세요. 이 정보로 관련 법령과 체크리스트를 찾아요.")

# 이미 입력한 적이 있으면 그 값을 다시 보여준다 (다른 단계에 갔다 와도 지워지지 않게)
saved = st.session_state.get("사업장", {})

# ---------------- 업종 ----------------
try:
    industries = list_industries()  # ① PM 설정 파일(설정/재해유형.json)에서 읽기만 한다
except (OSError, ValueError, KeyError, TypeError, AttributeError) as settings_error:
    logger.error(f"업종 설정 읽기 실패 | 오류종류={type(settings_error).__name__} | message={settings_error}")
    st.info("업종 목록을 읽지 못했어요. 관리자에게 알려 주세요. (관리자: 설정/재해유형.json을 확인해 주세요)")
    st.stop()

# 저장 전에 다른 단계에 갔다 와도 고른 업종이 남게 한다 (업종이 바뀌면 작업 버튼 목록도 바뀌므로)
if st.session_state.get("업종_입력_기준") != saved:
    st.session_state["업종_입력"] = saved.get("업종")
    st.session_state["업종_입력_기준"] = saved
saved_industry = st.session_state.get("업종_입력")
industry = st.selectbox(
    "업종",
    industries,
    index=industries.index(saved_industry) if saved_industry in industries else 0,
)
st.session_state["업종_입력"] = industry

# ---------------- 근로자 수 ----------------
workers = st.number_input(
    "근로자 수 (명)",
    min_value=1,
    max_value=100000,
    value=int(saved.get("근로자수", 10)),
    step=1,
)

# ---------------- 주요 작업: 고르기 + 자세히 적기 (12/1 결정, ② AI·배포) ----------------
st.markdown("**어떤 작업을 평가할까요?**")
options = TK.load_options()  # 설정/업종별작업.json (업종별 자주 하는 작업)
preset = TK.option_names(options, industry)

# 다른 단계에 갔다 와도 적던 내용이 남게 따로 담아 둔다.
# 다른 화면(예시로 체험하기 등)이 사업장 정보를 바꿨으면 그걸 다시 읽는다.
if st.session_state.get("작업_입력_기준") != saved or "작업_입력" not in st.session_state:
    st.session_state["작업_입력"] = TK.rows_from_site(saved)
    st.session_state["작업_입력_기준"] = saved
    st.session_state["작업버튼_번호"] = st.session_state.get("작업버튼_번호", 0) + 1
rows = st.session_state["작업_입력"]

if preset:
    picked = st.pills(
        f"① {industry}에서 자주 하는 작업 — 눌러서 고르세요 (여러 개 가능)",
        preset,
        selection_mode="multi",
        default=[r[TK.NAME] for r in rows if r[TK.NAME] in preset],
        key=f"작업버튼_{industry}_{st.session_state['작업버튼_번호']}",
    )
    rows = TK.merge_selection(rows, picked or [], preset)
else:
    st.caption("이 업종은 아직 버튼 목록이 없어요. 아래에 직접 적어 주세요.")

with st.form("작업_직접추가", clear_on_submit=True, border=False):
    left, right = st.columns([4, 1], vertical_alignment="bottom")
    typed = left.text_input("목록에 없는 작업 직접 적기", placeholder="예: 원료 혼합기 투입")
    if right.form_submit_button("+ 추가", width="stretch") and typed.strip():
        if len(rows) >= TK.MAX_TASKS:
            st.warning(f"작업은 {TK.MAX_TASKS}개까지 넣을 수 있어요.")
        else:
            rows = TK.clean_rows([*rows, TK.new_row(typed, custom=True)])

if rows:
    st.markdown("② 고른 작업을 자세히 적어 주세요")
    st.caption("자세히 적을수록 AI가 위험을 더 정확히 찾아요. 이름·회사 내부 문서 번호는 적지 마세요.")
    for i, row in enumerate(rows):
        hints = TK.hints_for(options, industry, row[TK.NAME])
        with st.container(border=True):
            head, button = st.columns([5, 1], vertical_alignment="center")
            head.markdown(f"**{row[TK.NAME]}**" + (" · 직접 적음" if row["직접"] else ""))
            if row["직접"] and button.button("지우기", key=f"작업_지우기_{row[TK.NAME]}"):
                rows = [r for r in rows if r[TK.NAME] != row[TK.NAME]]
                st.session_state["작업_입력"] = rows
                st.rerun()
            row["하는 일"] = st.text_input(
                TK.LABELS["하는 일"], value=row["하는 일"], placeholder=hints["하는 일"],
                key=f"작업_하는일_{row[TK.NAME]}",
            )
            a, b = st.columns(2)
            row["설비·장비"] = a.text_input(
                TK.LABELS["설비·장비"], value=row["설비·장비"], placeholder=hints["설비·장비"],
                key=f"작업_설비_{row[TK.NAME]}",
            )
            row["물질"] = b.text_input(
                TK.LABELS["물질"], value=row["물질"], placeholder=hints["물질"],
                key=f"작업_물질_{row[TK.NAME]}",
            )
    empty = TK.missing_detail(rows)
    if empty:
        st.warning(f"'{', '.join(empty)}'의 할 일이 비어 있어요. 자세히 적을수록 AI가 위험을 더 정확히 찾아요.", icon="💡")
st.session_state["작업_입력"] = rows
st.caption("하나 이상 골라야 다음으로 넘어갈 수 있어요.")

# ---------------- 근로자 청취 (선택, #53 / ② AI·배포가 11/29에 넣음) ----------------
st.divider()
st.markdown("**근로자 청취 (선택)**")
st.caption(
    "근로자와 면담한 내용을 적어 주세요. 다칠 뻔한 일(아차사고)은 5단계 위험성평가에 꼭 들어가요. "
    "서명은 종이 면담 기록지에만 받아요."
)
st.warning("이름·병명·치료 내용은 입력하지 마세요.", icon="⚠️")
records = st.session_state.setdefault("청취", [])

# 하나씩 적고 "청취 추가"를 누르면 아래 목록에 쌓인다 (표 칸 편집은 휴대폰·처음 쓰는 사람에게 어려워서 입력 칸으로)
with st.form("청취_입력", clear_on_submit=True, border=True):
    left, right = st.columns(2)
    job = left.text_input("직군", placeholder="예: 하역 담당 (이름 대신)")
    day = right.date_input("면담일", value=None, format="YYYY-MM-DD")
    story = st.text_area("경험담", placeholder="언제·어디서·무엇을·어떻게·왜 (예: 하역장 입구에서 지게차가 갑자기 후진해 부딪힐 뻔함)")
    worker_note = st.text_input("근로자 의견", placeholder="예: 보행 통로를 따로 표시해 주면 좋겠음")
    rater_note = st.text_input("평가자 의견", placeholder="예: 통로 분리와 유도자 배치 검토")
    near_miss = st.radio("다칠 뻔한 일(아차사고)인가요?", [IV.YES, IV.NO], index=1, horizontal=True)
    added = st.form_submit_button("+ 청취 추가", width="stretch")
if added:
    new_record = {"기록번호": "", "직군": job, "면담일": day, "경험담": story,
                  "근로자 의견": worker_note, "평가자 의견": rater_note, "아차사고": near_miss}
    cleaned = IV.clean([*records, new_record])
    if len(cleaned) == len(records):
        st.warning("직군, 경험담, 의견 중 하나 이상 적어 주세요.")
    else:
        st.session_state["청취"] = records = cleaned

for i, r in enumerate(records):
    with st.container(border=True):
        text_col, button_col = st.columns([5, 1])
        mark = " · ⚠️ 아차사고" if r["아차사고"] == IV.YES else ""
        text_col.markdown(f"**{r['기록번호']}** · {r['직군'] or '직군 없음'} · {r['면담일'] or '면담일 없음'}{mark}")
        details = [f"경험담: {r['경험담']}" if r["경험담"] else "",
                   f"근로자 의견: {r['근로자 의견']}" if r["근로자 의견"] else "",
                   f"평가자 의견: {r['평가자 의견']}" if r["평가자 의견"] else ""]
        text_col.caption("  \n".join(d for d in details if d))
        if button_col.button("지우기", key=f"청취_지우기_{r['기록번호']}"):
            st.session_state["청취"] = [x for x in records if x["기록번호"] != r["기록번호"]]
            st.rerun()
if records:
    near = sum(1 for r in records if r["아차사고"] == IV.YES)
    st.caption(f"청취 {len(records)}건 (아차사고 {near}건). 다른 단계에 갔다 와도 남아 있어요.")
else:
    st.caption("면담 기록이 없으면 비워 두고 넘어가도 돼요.")

# ---------------- 저장하고 다음으로 ----------------
st.divider()
if st.button("다음: 관련 법령 보기", type="primary", width="stretch"):
    detail_rows = TK.clean_rows(st.session_state["작업_입력"])
    if not detail_rows:
        st.warning("작업을 하나 이상 골라 주세요.")
    else:
        new_site = {
            "업종": industry,
            "근로자수": int(workers),
            "주요작업": [r[TK.NAME] for r in detail_rows],
            "작업상세": detail_rows,
        }
        st.session_state["사업장"] = new_site
        st.session_state["작업_입력_기준"] = new_site
        st.session_state["업종_입력_기준"] = new_site
        # 저장하면 바로 2단계 법령 화면으로 넘어간다 (② AI)
        st.switch_page("pages/2_관련법령.py")

st.caption("AI 결과는 참고용 초안입니다. 최종 판단은 사업주와 안전 전문가가 확인해 주세요.")
