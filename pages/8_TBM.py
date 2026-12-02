"""TBM 일지 (작업 전 안전 회의) — 평가 뒤 현장 앱

오늘 작업과 조심할 것을 적는다. 조심할 것은 남은 조치(위험성평가 결과)에서 골라 넣을 수 있다.
현장 코드(QR)를 만들었으면 근로자가 휴대폰으로 오늘 조심할 것을 보고 '확인했어요'를 누를 수 있다.
외국인 근로자를 위해 AI가 번역해 줄 수 있다 (번역은 참고용).
"""

from datetime import date

import streamlit as st

import fieldai as AI
import fieldapp as FA
import ui

st.set_page_config(page_title="TBM 일지", layout="centered")
FA.wait_until_ready()
data = FA.app()

st.html('<div class="ra-eyebrow">평가 뒤 현장 관리</div><h1 class="ra-h1">TBM 일지</h1>')
st.write("작업 전 5~10분 동안 오늘 작업과 조심할 것을 함께 확인해요. 위험성평가 결과를 근로자에게 알리는 기록이 돼요.")

day = st.date_input("날짜", value=FA.today(), format="YYYY-MM-DD", key="tbm_day", max_value=FA.today())
key = day.isoformat()
saved = data["tbm"].get(key, {})

work = st.text_area("오늘 작업", value=saved.get("work", ""), key=f"tbm_work_{key}", height=80,
                    placeholder="예: 2번 라인 금형 교체, 오후 하역 3대", max_chars=300)

# 조심할 것: 남은 조치에서 고르기 + 직접 적기
todo = FA.open_actions()
suggest = [f"{a['hazard']} → {a['measure']}" if a.get("measure") else a["hazard"] for a in todo][:12]
picked = st.multiselect(
    "오늘 조심할 것 (남은 조치에서 고르기)", suggest,
    default=[x for x in saved.get("cautions", []) if x in suggest], key=f"tbm_pick_{key}",
    placeholder="위험성평가에서 고쳐야 한다고 나온 것" if suggest else "남은 조치가 없어요",
)
typed = st.text_area(
    "직접 적기 (한 줄에 하나)", key=f"tbm_typed_{key}", height=90, max_chars=600,
    value="\n".join(x for x in saved.get("cautions", []) if x not in suggest),
    placeholder="예: 지게차 후진할 때 뒤에 서지 않기",
)
cautions = picked + [line.strip() for line in typed.splitlines() if line.strip()]

workers = st.number_input("참석 인원 (명)", min_value=0, max_value=999, value=int(saved.get("count", 0)),
                          key=f"tbm_count_{key}", help="이름은 적지 않아요. 서명은 종이 참여 명단에 받아요.")
langs = st.multiselect("외국인 근로자 언어", list(AI.LANGS), default=saved.get("languages", []),
                       format_func=lambda c: AI.LANGS[c], key=f"tbm_langs_{key}",
                       help="고르면 근로자 화면에서 그 언어로 볼 수 있어요. AI 번역이라 참고용이에요.")

# 번역은 '저장'을 누르는 다음 실행까지 남아 있어야 하므로 세션에 날짜별로 보관한다
fresh_key = f"tbm_translations_{key}"
translations = {**saved.get("translations", {}), **st.session_state.get(fresh_key, {})}
if langs and cautions:
    stale = [c for c in langs if translations.get(c, {}).get("src") != cautions]
    if stale and st.button(f"AI로 번역하기 ({', '.join(AI.LANGS[c] for c in stale)})", icon=":material/translate:"):
        try:
            with st.spinner("번역하는 중이에요…"):
                for c in stale:
                    translations[c] = {"src": cautions, "texts": AI.translate(cautions, c)}
                    st.session_state.setdefault(fresh_key, {})[c] = translations[c]
        except AI.AiProblem as e:
            st.warning(str(e))
    for c in langs:
        t = translations.get(c)
        if t and t.get("src") == cautions:
            with st.expander(f"{AI.LANGS[c]} 번역 보기"):
                st.markdown("\n".join(f"- {x}" for x in t["texts"]))

if st.button("저장", type="primary", width="stretch", key=f"tbm_save_{key}"):
    if not work.strip() and not cautions:
        st.warning("오늘 작업이나 조심할 것을 하나 이상 적어 주세요.")
    else:
        tbm = {"work": work.strip(), "cautions": cautions, "count": int(workers), "languages": langs,
               "translations": {c: v for c, v in translations.items() if c in langs and v.get("src") == cautions},
               "savedAt": FA.now_text()}
        data["tbm"][key] = tbm
        FA.push_tbm(key, tbm)
        st.session_state["_toast"] = "TBM 일지를 저장했어요" + (" · 근로자 화면에도 보여요" if data["siteCode"] else "")
        st.rerun()

if data["siteCode"]:
    st.caption(f"근로자 화면(QR)에서 오늘 '확인했어요'를 누른 사람: {FA.my_attend(key)}명")
else:
    st.page_link("pages/9_근로자제보.py", label="근로자가 휴대폰으로 보게 QR 만들기", icon=":material/qr_code_2:")

past = sorted((k for k in data["tbm"] if k != key), reverse=True)[:10]
if past:
    ui.band()
    ui.section("지난 TBM", f"{len(data['tbm'])}개")
    items = []
    for k in past:
        t = data["tbm"][k]
        d = date.fromisoformat(k)
        items.append({"t": t.get("work") or "작업 적지 않음", "s": " · ".join(t.get("cautions", [])[:2]) or "조심할 것 없음",
                      "r": f"{d.month}/{d.day} · {t.get('count', 0)}명"})
    ui.rows(items)
    st.caption("지난 날짜를 고르면 그날 일지를 보고 고칠 수 있어요.")
