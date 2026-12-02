"""시작 화면 (홈)

처음 온 사람: 원래 홈의 소개 글·6단계·알아두세요를 그대로 (모양만 새로).
평가를 하는 중이면: 몇 단계까지 했는지와 이어서 하기.
평가를 마친 뒤에는: 해야 할 조치, 오늘 TBM, 근로자 제보, 새 평가 시작.
"""

import copy
from datetime import date
from html import escape

import streamlit as st

import fieldapp as FA
import reset
import ui
from ai.examples import load_example

# 원래 홈의 글 (바꾸지 않음)
TITLE = "AI 사업장 위험성평가 도우미"
SUB = "안전 담당자가 없는 작은 사업장도 위험성평가 초안을 쉽게 만들 수 있어요."
BODY = ("업종과 작업을 적고 현장 사진을 올리면, AI가 위험요인을 찾아 판정하고 "
        "관련 법령과 개선 방법을 함께 알려줘요. 결과는 엑셀 보고서로 받을 수 있어요.")
DESCS = [
    "업종, 근로자 수, 주요 작업을 적어요.",
    "우리 작업에 해당하는 산업안전보건 법령을 쉽게 풀어 보여줘요.",
    "AI가 업종과 작업에 맞는 점검 항목을 만들어요. 직접 고칠 수 있어요.",
    "항목마다 적합 · 부적합 · 해당없음을 고르고 메모를 남겨요.",
    "작업 상황과 사진을 넣으면 높음(상) · 중간(중) · 낮음(하)으로 판정해요.",
    "결과를 위험성평가표 엑셀 파일로 받아요.",
]
NOTES = (
    "- AI 결과는 **참고용 초안**이에요. 최종 판단은 사업주와 안전 전문가가 확인해 주세요.\n"
    "- 얼굴이 나오거나 회사 내부 정보가 담긴 사진은 올리지 마세요.\n"
    "- 무료 AI를 쓰고 있어서 하루에 쓸 수 있는 횟수가 정해져 있어요."
)
SOURCE = "법령, 고용노동부 · 한국산업안전보건공단의 공개 자료를 바탕으로 만들었어요."

st.set_page_config(page_title="AI 사업장 위험성평가 도우미", layout="centered")
FA.wait_until_ready()
data = FA.app()
desk_grid = True  # 컴퓨터에서는 6단계를 3칸 × 2줄로 (휴대폰은 한 줄씩, CSS가 나눔)


def load_example_all() -> None:
    """예시로 둘러보기: 3·5단계의 '예시로 체험하기'와 같은 예시를 한 번에 넣고 5단계 결과로 간다 (AI 안 씀)"""
    FA.clear_assessment(keep_site=False)
    ex = load_example()
    s = st.session_state
    s["사업장"] = ex["사업장"]
    s["청취"] = copy.deepcopy(ex["청취"])
    s["체크리스트"] = ex["체크리스트"]
    s["체크리스트_원본"] = copy.deepcopy(ex["체크리스트"])
    s["체크리스트_사업장"] = dict(ex["사업장"])
    s["체크리스트_예시"] = True
    s["위험평가_원본"] = ex["위험평가"]
    s["위험평가"] = copy.deepcopy(ex["위험평가"])
    s["위험평가_사진"] = None
    s["위험평가_예시"] = ex["작업상황"]
    s["현장확인_답"] = {}
    s["위험평가_고친값"] = {}
    s["구역_다음번호"] = 1
    s["구역목록"] = [{"id": 1, "이름": "", "상황": ex["작업상황"], "평가함": True, "사진": [],
                     "개수": len(ex["위험평가"]["위험요인"])}]
    s.setdefault("평가구분", "최초")


def new_assessment_buttons(prefix: str) -> None:
    a, b = st.columns(2)
    if a.button("수시평가 시작", width="stretch", key=f"{prefix}_수시",
                help="새 작업·설비가 생겼거나 사고가 났을 때 (사업장 정보는 이어서 써요)"):
        FA.start_new("수시")
        st.switch_page("pages/1_사업장정보.py")
    if b.button("정기평가 시작", width="stretch", key=f"{prefix}_정기", help="1년마다 하는 정기평가"):
        FA.start_new("정기")
        st.switch_page("pages/1_사업장정보.py")


started = FA.in_progress()
records = data["records"]
todo = FA.open_actions()

# ---------------- 처음 온 사람 ----------------
if not started and not records:
    st.html(
        f'<div class="ra-eyebrow">{TITLE}</div><p class="ra-big">{SUB}</p><p class="ra-lead">{BODY}</p>'
    )
    st.write("")
    if st.button("시작하기", type="primary", width="stretch"):
        st.session_state["평가구분"] = "최초"
        st.switch_page("pages/1_사업장정보.py")
    if st.button("예시로 둘러보기", width="stretch", help="가상의 제조업 사업장 결과를 AI 없이 보여줘요"):
        load_example_all()
        st.switch_page("pages/5_현장위험평가.py")
    ui.band()
    ui.section("이렇게 진행돼요")
    ui.six_steps(DESCS, grid=desk_grid)
    ui.band()
    ui.section("알아두세요")
    st.markdown(NOTES)
    st.html(f'<p class="ra-foot">{SOURCE}</p>')
    st.stop()

# ---------------- 하는 중 / 마친 뒤 ----------------
if data.get("siteName"):
    st.html(f'<div class="ra-eyebrow">{escape(data["siteName"])}</div>')

if started:
    step = FA.current_step()
    kind = st.session_state.get("평가구분", "최초")
    rows = (st.session_state.get("위험평가") or {}).get("위험요인") or []
    if step == 6:
        fix = sum(1 for r in rows if r.get("판정") in ("상", "중"))
        head = f"위험요인 {len(rows)}개 중\n{fix}개는 고쳐야 해요"
        cta = "보고서 받고 평가 마치기"
    elif step == 4:
        cl = st.session_state["체크리스트"]
        done = sum(1 for c in cl if c.get("결과"))
        head = f"체크리스트 {len(cl)}개 중\n{done}개 점검했어요"
        cta = "이어서 점검하기"
    elif step == 5:
        head = "점검이 끝났어요\n5단계 현장 위험 평가를 해요"
        cta = "현장 위험 평가 하기"
    else:
        head = f"{step}단계 {ui.STEPS[step - 1][0]}부터\n이어서 해요"
        cta = f"{ui.STEPS[step - 1][0]} 하기"
    pct = round((step - 1) / 6 * 100)
    example = " · 예시" if st.session_state.get("위험평가_예시") or st.session_state.get("체크리스트_예시") else ""
    st.html(
        f'<div class="ra-eyebrow">{kind}평가 하는 중{example}</div><p class="ra-big">{head}</p>'
        f'<div class="ra-progress" role="progressbar" aria-valuenow="{pct}"><span style="width:{pct}%"></span></div>'
    )
    st.write("")
    if st.button(cta, type="primary", width="stretch"):
        st.switch_page(ui.STEPS[step - 1][1])
    if st.button("처음부터 다시", type="tertiary", width="stretch", key="home_reset"):
        reset.dialog()
else:
    last = records[0]
    d = date.fromisoformat(last["date"])
    head = f"고칠 것 {len(todo)}개가 남았어요" if todo else "지금은 할 일을 다 했어요"
    st.html(
        f'<div class="ra-eyebrow">최근 {last["kind"]}평가 {d.month}월 {d.day}일 마침</div><p class="ra-big">{head}</p>'
    )
    st.write("")
    if todo:
        if st.button("조치 보러 가기", type="primary", width="stretch"):
            st.switch_page("pages/7_조치.py")
    new_assessment_buttons("home")
    if st.button("처음부터 다시", type="tertiary", width="stretch", key="home_reset2"):
        reset.dialog()

if todo:
    ui.band()
    ui.section("해야 할 조치", f"{len(todo)}개")
    ui.rows([
        {"t": a["measure"] or a["hazard"], "s": f"{a['owner'] or '담당 미정'} · {FA.due_text(a['due'])}",
         "r": ui.risk(a["risk"])}
        for a in todo[:3]
    ])
    st.page_link("pages/7_조치.py", label="조치 전체 보기", icon=":material/chevron_right:")

if records or data["tbm"]:
    ui.band()
    ui.section("현장")
    today = FA.today().isoformat()
    new_reports = sum(1 for r in FA.my_reports() if r["status"] == "새것")
    ui.rows([
        {"t": "오늘 TBM 일지", "r": "썼어요" if today in data["tbm"] else "아직 안 썼어요"},
        {"t": "근로자 제보", "r": f"새 제보 {new_reports}" if new_reports else ("QR 만들기 전" if not data["siteCode"] else "")},
        {"t": "보고서·기록", "r": f"다음 정기평가 {FA.next_regular()}" if records else ""},
    ])
    a, b, c = st.columns(3)
    a.page_link("pages/8_TBM.py", label="TBM 쓰기", icon=":material/groups:")
    b.page_link("pages/9_근로자제보.py", label="제보 보기", icon=":material/campaign:")
    c.page_link("pages/10_평가기록.py", label="기록 보기", icon=":material/folder_open:")
    if started:
        st.caption("지금 평가를 마치면 그 결과가 기록과 조치에 더해져요.")

if started:
    ui.band()
    ui.section("이렇게 진행돼요", f"{FA.current_step()}/6")
    ui.six_steps(DESCS, current=FA.current_step(), grid=desk_grid)
