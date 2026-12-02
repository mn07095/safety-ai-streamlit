"""2단계: 관련 법령 안내 화면 (② AI·배포)

1단계에서 저장한 st.session_state["사업장"]의 업종·주요 작업으로
설정/법령.json(① PM 법령 표)에서 관련 조항을 보여준다. AI는 쓰지 않는다.
화면 순서 (12/1): ① 산업안전보건법(위험성평가의 기본 법, 앱의 근거) → ② 이런 법령도 있어요(작업에 따라 함께 볼 법,
ai/other_laws.py) → ③ 다른 법령 찾아보기(법제처 Open API 검색)
"""

import streamlit as st

import fieldai as AI
import ui

from ai.common import logger
from ai import law_api
from ai import other_laws as OL
from ai.laws import _keywords, unmatched_tasks, article_label, duty_notice, laws_for, load_laws

st.set_page_config(page_title="2단계 관련 법령", layout="centered")
ui.step_header(2)  # 새 디자인: 6단계 진행 표시 + 단계 이름 (원래 제목·진행 막대 자리)
# 이 단계에서 하는 일 (모든 단계 같은 자리: 제목·진행 막대 바로 아래 한 줄, 11/22 결정)
st.write("우리 사업장에 적용되는 법령과 위험성평가 의무를 확인해요. 여기 나온 조항이 3단계 체크리스트와 5단계 판정의 근거가 돼요.")

site = st.session_state.get("사업장")
if not site:
    st.info("먼저 1단계에서 사업장 정보를 입력해 주세요.")
    st.page_link("pages/1_사업장정보.py", label="1단계 사업장 정보로 가기", icon="➡️")
    st.stop()

try:
    data = load_laws()
except (OSError, ValueError, KeyError, TypeError) as e:
    logger.error(f"법령 설정 읽기 실패 | 오류종류={type(e).__name__} | message={e}")
    st.info("법령 자료를 읽지 못했어요. 관리자에게 알려 주세요. (관리자: 설정/법령.json을 확인해 주세요)")
    st.stop()

# 근로자 수에 따른 위험성평가 의무·과태료 안내 (#52)
st.info("\n\n".join(duty_notice(site.get("근로자수"), site.get("업종"))), icon="📌")

st.caption(f"입력한 주요 작업: {', '.join(site['주요작업'])}")
st.page_link("pages/1_사업장정보.py", label="사업장 정보 고치기", icon="✏️")


def law_table(rows: list[dict], with_task: bool):
    """조항 목록을 표로 보여준다. 원문 링크는 누르면 국가법령정보센터로 열린다."""
    table = []
    for r in rows:
        line = {}
        if with_task:
            line["관련"] = "⭐" if r.get("관련") else ""
            line["주요 작업"] = r.get("주요작업", "")
        line["조항"] = article_label(r)
        line["확인할 것" if with_task else "내용"] = r.get("사진판단포인트") or r.get("내용", "")
        line["원문"] = r.get("원문링크", "")
        table.append(line)
    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_config={"원문": st.column_config.LinkColumn("원문", display_text="원문 보기")},
    )


rows = laws_for(site["업종"], site["주요작업"], data)
st.subheader("① 산업안전보건법 · 위험성평가의 기본 법")
# 왜 산업안전보건법이 먼저 나오는지 (12/1, 따로 상자를 두면 위 의무 안내와 겹쳐서 한 줄로)
st.caption(
    "위험성평가는 산업안전보건법 제36조에 따른 의무라서, 체크리스트와 위험성 판정의 근거는 산업안전보건법과 "
    f"그 아래 규칙에서 가져와요. 아래는 {site['업종']}에서 주요 작업과 관련해 지켜야 할 조항이에요. "
    "작업에 따라 함께 볼 다른 법은 ②에서 알려 드려요."
)
# 목록에 없는 작업은 맞는 조항이 없다고 먼저 알린다 (#93)
missing = unmatched_tasks(site["업종"], site["주요작업"], data) if rows else []
if missing:
    st.info(
        f"입력한 작업 중 **{', '.join(missing)}**에 맞는 조항은 아직 목록에 없어요. "
        "지금은 건설업·제조업·시설관리(조경)의 대표 작업 조항만 들어 있어요. "
        + ("아래 **③ 🔎 다른 법령 찾아보기**에서 검색해 보세요."
           if law_api.has_key()
           else "[국가법령정보센터](https://www.law.go.kr)에서 작업 이름으로 검색해 확인해 주세요."),
        icon="ℹ️",
    )
if rows:
    if any(r["관련"] for r in rows):
        st.caption("⭐ 표시는 입력한 주요 작업과 낱말이 겹치는 조항이에요.")
    law_table(rows, with_task=True)

    # ---- 새로 더함: AI가 우리 작업(하는 일·설비·물질)에 맞는 조항을 위 목록 안에서만 고른다 ----
    sign = repr(site.get("작업상세") or site["주요작업"])
    picked = st.session_state.get("법령_AI추천")
    if picked and picked.get("sign") == sign:
        st.markdown(f"**AI가 고른 우리 작업 조항 {len(picked['picks'])}개** · 위 목록 안에서만 골라요")
        ui.rows([{"t": p["label"], "s": f"{p['task']} · {p['why']}"} for p in picked["picks"]]
                or [{"t": "딱 맞는 조항을 고르지 못했어요. 위 ⭐ 표시를 참고해 주세요."}])
    elif st.button("AI로 우리 작업에 맞는 조항 고르기", icon=":material/auto_awesome:",
                   help="1단계에 적은 하는 일·설비·물질까지 보고 위 표에서 해당하는 조항만 골라요. 조문을 새로 만들지 않아요."):
        try:
            with st.spinner("조항을 고르는 중이에요…"):
                st.session_state["법령_AI추천"] = {"sign": sign, "picks": AI.pick_laws(site)}
            st.rerun()
        except AI.AiProblem as e:
            st.warning(str(e))
else:
    st.info(f"'{site['업종']}'의 법령 자료는 아직 준비 중이에요. 아래 공통 법령을 참고해 주세요.")

with st.expander("모든 업종에 공통으로 해당하는 산업안전보건 법령", expanded=not rows):
    law_table(data["공통"], with_task=False)


# ---------------- ② 이런 법령도 있어요 (12/1) ----------------
@st.cache_data(ttl=60 * 60 * 24, show_spinner=False)
def cached_search(query: str, by_text: bool) -> dict:
    return law_api.search_laws(query, by_text=by_text)


st.subheader("② 이런 법령도 있어요")
others = OL.suggest(site)
if others:
    st.caption(
        "1단계에서 고르고 적은 작업을 보고, 산업안전보건법 말고도 함께 확인하면 좋은 법을 골랐어요. "
        "3단계 체크리스트와 5단계 위험성평가표의 근거 칸에는 이 법들이 **법 이름까지만** 들어가요 "
        "(조항 번호는 원문에서 확인). 우리 사업장에 해당하는지 원문을 보고 확인해 주세요."
    )
    search = (lambda q: cached_search(q, False)) if law_api.has_key() else None
    with st.spinner("법령을 확인하는 중이에요…"):
        others = OL.resolve(others, search)
    for law in others:
        detail = " · ".join(x for x in (law["소관부처"], f"시행 {law['시행일자']}" if law["시행일자"] else "") if x)
        st.markdown(
            f"- **[{law['이름']}]({law['링크']})** — {law['이유']}  \n"
            f"  <small>'{law['낱말']}' 때문에 알려 드려요" + (f" · {detail}" if detail else "") + "</small>",
            unsafe_allow_html=True,
        )
else:
    st.caption("입력한 작업으로는 따로 알려 드릴 법이 없어요. 필요하면 아래에서 직접 찾아보세요.")

# ---------------- ③ 다른 법령 찾아보기 (법제처 Open API, 12/1) ----------------
if law_api.has_key():
    st.subheader("③ 🔎 다른 법령 찾아보기")
    st.caption(
        "위 표에 없는 작업이면 낱말로 법령을 찾아보세요. 국가법령정보센터의 현행 법령 전체에서 찾아요. "
        "예: 연구실, 화약, 위험물, 가스, 식품"
    )
    # 목록에 없는 작업의 낱말을 미리 넣어 둔다 (예: "연구실 실험" → 연구실)
    hint = next(iter(sorted(_keywords(missing))), "") if missing else ""
    search_col, how_col = st.columns([3, 2])
    query = search_col.text_input("검색어", value=hint, placeholder="예: 연구실", key="법령검색어")
    how = how_col.radio("어디에서 찾을까요?", ["법령 이름", "법령 내용"], horizontal=True, key="법령검색범위",
                        help="법령 내용으로 찾으면 그 낱말이 조문에 들어 있는 법령까지 넓게 나와요.")
    if query.strip():
        try:
            with st.spinner("법령을 찾는 중이에요…"):
                found = cached_search(query.strip(), how == "법령 내용")
        except law_api.LawApiError as e:
            st.warning(f"{e} [국가법령정보센터](https://www.law.go.kr)에서 직접 찾아볼 수 있어요.")
        else:
            if not found["법령"]:
                st.info(f"'{query.strip()}'이(가) 들어간 법령을 찾지 못했어요. 다른 낱말로 찾아보거나 '법령 내용'으로 바꿔 보세요.")
            else:
                more = f" (전체 {found['전체']}개 중 앞의 {len(found['법령'])}개)" if found["전체"] > len(found["법령"]) else ""
                st.caption(f"'{query.strip()}' 검색 결과 {len(found['법령'])}개{more}. 이름을 누르면 원문이 열려요.")
                for law in found["법령"]:
                    detail = " · ".join(x for x in (law["종류"], law["소관부처"], f"시행 {law['시행일자']}" if law["시행일자"] else "") if x)
                    st.markdown(f"- [{law['이름']}]({law['링크']})" + (f"  \n  <small>{detail}</small>" if detail else ""),
                                unsafe_allow_html=True)
                st.caption("검색 결과는 참고용이에요. 우리 작업에 해당하는지는 원문을 보고 확인해 주세요.")

st.caption(
    f"법령 자료 확인일: {data.get('법령확인일', '-')} · 최신 조문은 원문 링크에서 꼭 확인해 주세요."
)

st.divider()
if st.button("다음: 체크리스트 만들기", type="primary", width="stretch"):
    st.switch_page("pages/3_체크리스트만들기.py")
st.caption("이 안내는 참고용입니다. 법적 판단은 전문가의 확인이 필요합니다.")
