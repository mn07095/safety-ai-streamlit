"""평가 기록 · 보고서 (평가 뒤 현장 앱)

마친 평가를 모아 보고, 보관용 엑셀(6단계와 같은 보고서)을 언제든 다시 받는다.
위험성평가 기록은 3년 보관해야 한다 (산업안전보건법 시행규칙 제37조의4). 이 브라우저 기록만 믿지 말고 엑셀로 받아 보관한다.
"""

from datetime import date

import streamlit as st

import fieldapp as FA
import ui
from report.excel import build_report

st.set_page_config(page_title="평가 기록 · 보고서", layout="centered")
FA.wait_until_ready()
data = FA.app()
records = data["records"]

st.html('<div class="ra-eyebrow">평가 뒤 현장 관리</div><h1 class="ra-h1">평가 기록 · 보고서</h1>')
st.write("마친 위험성평가를 모아 봐요. 보관용 엑셀은 언제든 다시 받을 수 있어요.")

if not records:
    st.info("아직 마친 평가가 없어요. 6단계에서 '평가 마치고 조치 목록 만들기'를 누르면 여기에 남아요.")
    st.stop()

last = date.fromisoformat(records[0]["date"])
st.html(
    '<div class="ra-stat">'
    f'<div><span class="v">{len(records)}</span><span class="l">마친 평가</span></div>'
    f'<div><span class="v">{last.month}/{last.day}</span><span class="l">최근 평가</span></div>'
    f'<div><span class="v">{FA.next_regular()}</span><span class="l">다음 정기평가</span></div></div>'
)
st.caption("위험성평가 기록은 3년 동안 보관해야 해요. 이 기록은 이 브라우저에만 있으니, 엑셀로 받아 회사 컴퓨터에도 보관해 주세요.")


def report_maker(rec: dict):
    def make() -> bytes:
        photos = [FA.photo_bytes(p) for p in rec.get("photos") or []]
        return build_report({"위험요인": rec["rows"]}, rec.get("site"), date.fromisoformat(rec["date"]),
                            interviews=rec.get("interviews"), checklist=rec.get("checklist"),
                            photos=[p for p in photos if p] or None)
    return make


for i, rec in enumerate(records):
    rows = rec.get("rows") or []
    counts = {lv: sum(1 for r in rows if r.get("판정") == lv) for lv in ("상", "중", "하")}
    d = date.fromisoformat(rec["date"])
    site = rec.get("site") or {}
    title = (f"**{d.year}.{d.month}.{d.day}** {rec['kind']}평가" + (" · 예시" if rec.get("example") else "")
             + f"  ·  위험요인 {len(rows)}개 (:red[높음 {counts['상']}] · :orange[중간 {counts['중']}] · 낮음 {counts['하']})")
    with st.expander(title, expanded=i == 0):
        st.caption(f"{site.get('업종', '업종 없음')} · 근로자 {site.get('근로자수', '-')}명 · "
                   f"작업: {', '.join(site.get('주요작업', [])) or '-'}")
        ui.rows([
            {"t": r.get("내용", ""), "s": f"{r.get('작업', '')} · {r.get('재해유형', '')}", "r": ui.risk(r.get("판정", ""))}
            for r in rows[:8]
        ])
        if len(rows) > 8:
            st.caption(f"…그 밖에 {len(rows) - 8}개는 엑셀에서 볼 수 있어요.")
        acts = [a for a in data["actions"] if a.get("record") == rec["id"]]
        if acts:
            fixed = sum(1 for a in acts if a.get("status") == "done")
            st.caption(f"이 평가의 조치 {len(acts)}개 중 {fixed}개 고침")
        st.download_button(
            "보관용 엑셀 받기", report_maker(rec), file_name=f"위험성평가보고서_{rec['date']}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            type="primary", width="stretch", key=f"rec_xlsx_{rec['id']}", on_click="ignore",
            icon=":material/download:",
        )

ui.band()
ui.section("다시 평가하기")
st.caption("새 작업·설비가 생기거나 사고가 나면 수시평가, 1년마다 정기평가를 해요. 사업장 정보는 이어서 써요.")
a, b = st.columns(2)
if a.button("수시평가 시작", width="stretch"):
    FA.start_new("수시")
    st.switch_page("pages/1_사업장정보.py")
if b.button("정기평가 시작", width="stretch"):
    FA.start_new("정기")
    st.switch_page("pages/1_사업장정보.py")
