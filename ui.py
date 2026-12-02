"""화면 모양 (새 디자인)

글·기능은 각 단계 화면(pages/)에 그대로 두고, 모양만 여기서 바꾼다.
- inject(): 사이트 전체 글꼴·색·버튼·입력 칸 모양 (app.py가 한 번 부른다)
- step_header(n): 각 단계 맨 위의 "6단계 진행 표시 + 단계 이름"
- 작은 그림 조각: section(), rows(), notice()
"""

from html import escape

import streamlit as st

STEPS = [
    ("사업장 정보", "pages/1_사업장정보.py"),
    ("관련 법령", "pages/2_관련법령.py"),
    ("체크리스트 만들기", "pages/3_체크리스트만들기.py"),
    ("체크리스트 점검", "pages/4_체크리스트점검.py"),
    ("현장 위험 평가", "pages/5_현장위험평가.py"),
    ("보고서 다운로드", "pages/6_보고서다운로드.py"),
]

BLUE = "#2B63D9"

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400;500;700&display=swap');
:root {
  --ra-blue: #2B63D9; --ra-blue-dark: #1E4DB0; --ra-blue-soft: #EDF2FD;
  --ra-text: #191F28; --ra-text-2: #4E5968; --ra-text-3: #6B7684; --ra-text-4: #8B95A1;
  --ra-line: #E5E8EB; --ra-line-2: #D1D6DB; --ra-fill: #F2F4F6; --ra-bg-desk: #F7F8FA;
  --ra-high: #D92D20; --ra-high-soft: #FEF1F0; --ra-mid: #B54708; --ra-mid-soft: #FFF6ED;
}
html, body, .stApp, .stApp button, .stApp input, .stApp textarea, .stApp select,
[data-testid="stMarkdownContainer"], [data-testid="stSidebar"] {
  font-family: 'Noto Sans KR', 'Apple SD Gothic Neo', system-ui, sans-serif !important;
  letter-spacing: -0.01em; word-break: keep-all;
}
.stApp { color: var(--ra-text); }

/* 위쪽 Streamlit 기본 줄·메뉴 숨김 (왼쪽 메뉴 여는 단추는 남김) */
[data-testid="stDecoration"], [data-testid="stAppDeployButton"], [data-testid="stMainMenu"],
[data-testid="stStatusWidget"], [data-testid="stToolbarActions"], [data-testid="stToolbarActionButton"], [data-testid="stBaseButton-header"], footer { display: none !important; }
header[data-testid="stHeader"] { background: transparent; height: 3rem; }

/* 본문 폭 */
[data-testid="stMainBlockContainer"] { max-width: 760px; padding: 3.2rem 1.25rem 7rem; }
@media (min-width: 1024px) {
  .stApp { background: var(--ra-bg-desk); }
  [data-testid="stMain"] [data-testid="stMainBlockContainer"] {
    background: #fff; max-width: 860px; margin: 28px auto 40px; padding: 36px 48px 56px;
    border-radius: 20px; box-shadow: 0 0 0 1px var(--ra-line);
  }
}

/* 글 */
[data-testid="stMarkdownContainer"] p, [data-testid="stMarkdownContainer"] li { font-size: 15px; line-height: 1.65; color: var(--ra-text-2); }
[data-testid="stMarkdownContainer"] strong { color: var(--ra-text); }
.stMarkdownColoredText strong { color: inherit !important; }
.stApp [data-testid="stMetricValue"] div { font-size: 26px !important; font-weight: 700; color: var(--ra-text); }
.stApp h1 { font-size: 26px !important; font-weight: 700 !important; letter-spacing: -0.02em; color: var(--ra-text); line-height: 1.4 !important; }
.stApp h2 { font-size: 21px !important; font-weight: 700 !important; letter-spacing: -0.02em; }
.stApp h3 { font-size: 18px !important; font-weight: 700 !important; letter-spacing: -0.01em; padding-top: 1.2rem !important; }
.stApp h4 { font-size: 16px !important; font-weight: 700 !important; }
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: var(--ra-text-3) !important; font-size: 13px !important; line-height: 1.55; }
[data-testid="stMarkdownContainer"] a { color: var(--ra-blue); text-decoration: none; }
hr { border-color: var(--ra-line) !important; margin: 1.6rem 0 !important; }
[data-testid="stHeadingWithActionElements"] a[href^="#"] { display: none !important; }

/* 단추 */
.stApp button[kind], .stApp [data-testid="stDownloadButton"] button {
  border-radius: 12px; min-height: 48px; font-weight: 700; font-size: 15px; box-shadow: none !important;
  transition: background .15s, transform .05s;
}
.stApp button[kind]:active { transform: scale(.985); }
.stApp button[kind="primary"], .stApp button[kind="primaryFormSubmit"],
.stApp [data-testid="stDownloadButton"] button[kind="primary"] {
  background: var(--ra-blue); border: 0; color: #fff; min-height: 54px; font-size: 16px;
}
.stApp button[kind="primary"]:hover, .stApp button[kind="primaryFormSubmit"]:hover { background: var(--ra-blue-dark); color: #fff; }
.stApp button[kind="secondary"], .stApp button[kind="secondaryFormSubmit"],
.stApp [data-testid="stDownloadButton"] button[kind="secondary"] {
  background: var(--ra-fill); border: 0; color: var(--ra-text);
}
.stApp button[kind="secondary"]:hover, .stApp button[kind="secondaryFormSubmit"]:hover { background: #E8EBED; color: var(--ra-text); }
.stApp button[kind="tertiary"] { min-height: 40px; color: var(--ra-text-3); font-weight: 500; }
.stApp button[kind="tertiary"]:hover { color: var(--ra-text); }
.stApp button:disabled { opacity: .45; }

.stApp button [data-testid="stMarkdownContainer"] p { color: inherit !important; font-size: inherit !important; font-weight: inherit; line-height: 1.4; }

/* 입력 칸 */
.stApp [data-baseweb="input"], .stApp [data-baseweb="textarea"], .stApp [data-baseweb="select"] > div,
.stApp [data-testid="stNumberInputContainer"], .stApp [data-testid="stDateInput"] [data-baseweb="input"] {
  background: var(--ra-fill) !important; border: 1px solid transparent !important; border-radius: 12px !important;
}
.stApp [data-baseweb="input"] input, .stApp [data-baseweb="textarea"] textarea, .stApp [data-baseweb="base-input"] {
  background: transparent !important; font-size: 15px !important;
}
.stApp [data-baseweb="input"]:focus-within, .stApp [data-baseweb="textarea"]:focus-within,
.stApp [data-baseweb="select"] > div:focus-within, .stApp [data-testid="stNumberInputContainer"]:focus-within {
  border-color: var(--ra-blue) !important; background: #fff !important;
}
.stApp [data-testid="stNumberInputContainer"] [data-baseweb="input"] { border: 0 !important; }
.stApp [data-testid="stNumberInput"] button { background: transparent; border: 0; }
.stApp [data-testid="stWidgetLabel"] p { font-size: 14px !important; font-weight: 700 !important; color: var(--ra-text-2) !important; }
.stApp input::placeholder, .stApp textarea::placeholder { color: var(--ra-text-4) !important; }

/* 고르기 단추 (작업 고르기 등) */
.stApp [data-testid="stButtonGroup"] button {
  border-radius: 10px !important; min-height: 40px; border: 1px solid var(--ra-line-2) !important; background: #fff !important;
  color: var(--ra-text-2) !important; font-weight: 500 !important; font-size: 14px !important;
}
.stApp [data-testid="stButtonGroup"] button[kind$="Active"] {
  border-color: var(--ra-blue) !important; background: var(--ra-blue-soft) !important; color: var(--ra-blue) !important; font-weight: 700 !important;
}
.stApp [data-baseweb="radio"] div:first-child { border-color: var(--ra-line-2); }

/* 테두리 상자 → 얇은 선만 */
.stApp [data-testid="stVerticalBlock"][style*="border"], .stApp div[data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"].st-emotion-cache-border {
  border-radius: 16px;
}
.stApp [data-testid="stForm"] { border: 1px solid var(--ra-line) !important; border-radius: 16px !important; padding: 20px !important; }

/* 안내 상자: 납작하게 */
.stApp [data-testid="stAlertContainer"] { border-radius: 12px; padding: 14px 16px; border: 0; }
.stApp [data-testid="stAlertContainer"] p { font-size: 14px; line-height: 1.6; color: inherit; }
.stApp [data-testid="stAlertContentInfo"], .stApp [data-testid="stAlertContentInfo"] p { color: #1E3A8A; }
.stApp [data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) [data-testid="stAlertContainer"] { background: var(--ra-blue-soft); }
.stApp [data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) [data-testid="stAlertContainer"] { background: var(--ra-mid-soft); }
.stApp [data-testid="stAlertContentWarning"], .stApp [data-testid="stAlertContentWarning"] p { color: #7A3E06; }

/* 펼치기 */
.stApp [data-testid="stExpander"] details { border: 1px solid var(--ra-line); border-radius: 14px; }
.stApp [data-testid="stExpander"] summary { padding: 14px 16px; }
.stApp [data-testid="stExpander"] summary p { font-size: 15px; font-weight: 700; color: var(--ra-text); }

/* 숫자 칸 (6단계 한눈에 보기) */
.stApp [data-testid="stMetric"] { border-top: 2px solid var(--ra-text); padding-top: 10px; }
.stApp [data-testid="stMetricLabel"] p { font-size: 14px !important; color: var(--ra-text-2) !important; font-weight: 700 !important; }
.stApp [data-testid="stMetricValue"] { font-size: 26px !important; font-weight: 700; }

/* 표 */
.stApp [data-testid="stDataFrame"] { border: 1px solid var(--ra-line); border-radius: 12px; overflow: hidden; }

/* 링크 줄 (st.page_link) */
.stApp [data-testid="stPageLink"] a { border-radius: 10px; padding: 6px 8px; }
.stApp [data-testid="stPageLink"] a p { color: var(--ra-blue) !important; font-weight: 700; font-size: 14px; }

/* 진행 막대 */
.stApp [data-testid="stProgress"] > div > div > div > div { background: var(--ra-blue); }

/* 왼쪽 메뉴 */
[data-testid="stSidebar"] { background: #fff !important; border-right: 1px solid var(--ra-line); }
[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] { border-radius: 10px; padding: 6px 12px; margin: 1px 0; }
[data-testid="stSidebar"] [data-testid="stSidebarNavLink"] span { font-size: 15px; color: var(--ra-text-2); }
[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] { background: var(--ra-blue-soft); }
[data-testid="stSidebar"] [data-testid="stSidebarNavLink"][aria-current="page"] span { color: var(--ra-blue); font-weight: 700; }
[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] { font-size: 12px; font-weight: 700; color: var(--ra-text-4); letter-spacing: 0; margin-top: 14px; }
[data-testid="stSidebarHeader"] { padding-bottom: 0; }

/* ---------- 새로 만든 조각 ---------- */
.ra-rows, .ra-six, .ra-steps { padding-left: 0 !important; margin-left: 0 !important; }
.ra-rows li, .ra-six li, .ra-steps li { margin: 0 !important; }
.ra-kicker { font-size: 14px; font-weight: 700; color: var(--ra-blue); margin: 0 0 4px; }
.ra-steps { list-style: none; margin: 0 0 18px; padding: 0; display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 6px; }
.ra-steps li { min-width: 0; }
.ra-steps .bar { height: 4px; border-radius: 2px; background: var(--ra-line); }
.ra-steps .done .bar { background: #9DB8EE; }
.ra-steps .cur .bar { background: var(--ra-blue); }
.ra-steps .lb { display: block; margin-top: 8px; font-size: 12px; line-height: 1.35; color: var(--ra-text-4); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ra-steps .lb b { font-weight: 700; margin-right: 3px; }
.ra-steps .done .lb { color: var(--ra-text-3); }
.ra-steps .cur .lb { color: var(--ra-blue); font-weight: 700; }
.ra-steptop { display: flex; justify-content: space-between; align-items: baseline; font-size: 13px; color: var(--ra-text-3); margin-bottom: 10px; }
.ra-steptop .k { color: var(--ra-blue); font-weight: 700; }
.ra-h1 { margin: 6px 0 6px; font-size: 26px; font-weight: 700; letter-spacing: -0.02em; line-height: 1.4; color: var(--ra-text); }
@media (max-width: 640px) {
  .ra-steps .lb { display: none; }
  .ra-steps .cur .lb { display: none; }
  .ra-h1 { font-size: 23px; }
  .stApp h1 { font-size: 23px !important; }
}

.ra-hero h1 { margin: 0; }
.ra-eyebrow { font-size: 14px; font-weight: 700; color: var(--ra-blue); margin-bottom: 8px; }
.ra-big { font-size: 26px; font-weight: 700; line-height: 1.42; letter-spacing: -0.02em; color: var(--ra-text); margin: 0; white-space: pre-line; }
.ra-lead { font-size: 15px; line-height: 1.65; color: var(--ra-text-2); margin: 10px 0 0; }
.ra-sec { display: flex; justify-content: space-between; align-items: baseline; margin: 6px 0 4px; }
.ra-sec h2 { font-size: 18px !important; margin: 0; padding: 0 !important; }
.ra-sec .r { font-size: 13px; color: var(--ra-text-3); }
.ra-band { height: 10px; background: var(--ra-fill); margin: 26px -1.25rem 18px; }
@media (min-width: 1024px) { .ra-band { margin: 30px -48px 22px; } }

.ra-six { list-style: none; margin: 0; padding: 0; }
.ra-six li { display: flex; gap: 14px; padding: 13px 0; position: relative; }
.ra-six li + li::before { content: ''; position: absolute; left: 13px; top: -13px; height: 26px; width: 2px; background: var(--ra-line); }
.ra-six .no { flex: none; width: 28px; height: 28px; border-radius: 50%; background: var(--ra-fill); color: var(--ra-text-2); font-size: 14px; font-weight: 700; display: flex; align-items: center; justify-content: center; position: relative; z-index: 1; }
.ra-six .nm { display: block; font-size: 16px; font-weight: 700; color: var(--ra-text); line-height: 1.4; }
.ra-six .ds { display: block; font-size: 14px; color: var(--ra-text-3); line-height: 1.55; margin-top: 2px; }
.ra-six .done .no { background: var(--ra-blue-soft); color: var(--ra-blue); }
.ra-six .cur .no { background: var(--ra-blue); color: #fff; }
.ra-six .cur .nm { color: var(--ra-blue); }
@media (min-width: 1024px) {
  .ra-six.grid { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); border: 1px solid var(--ra-line); border-radius: 16px; overflow: hidden; }
  .ra-six.grid li { flex-direction: column; gap: 10px; padding: 18px 20px 20px; border-top: 1px solid var(--ra-line); }
  .ra-six.grid li:nth-child(-n+3) { border-top: 0; }
  .ra-six.grid li:not(:nth-child(3n)) { border-right: 1px solid var(--ra-line); }
  .ra-six.grid li + li::before { display: none; }
}

.ra-rows { margin: 0; padding: 0; list-style: none; }
.ra-rows li { display: flex; align-items: center; gap: 12px; padding: 13px 0; border-top: 1px solid var(--ra-line); }
.ra-rows li:first-child { border-top: 0; }
.ra-rows .m { flex: 1; min-width: 0; }
.ra-rows .t { display: block; font-size: 15px; font-weight: 500; color: var(--ra-text); line-height: 1.45; }
.ra-rows .s { display: block; font-size: 13px; color: var(--ra-text-3); margin-top: 2px; line-height: 1.45; }
.ra-rows .r { flex: none; font-size: 13px; color: var(--ra-text-3); text-align: right; }
.ra-risk { font-weight: 700; font-size: 13px; white-space: nowrap; }
.ra-risk.상 { color: var(--ra-high); } .ra-risk.중 { color: var(--ra-mid); } .ra-risk.하 { color: var(--ra-text-3); font-weight: 500; }
.ra-risk::before { content: ''; display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 6px; vertical-align: 1px; background: currentColor; }
.ra-over { color: var(--ra-high); font-weight: 700; }
.ra-foot { font-size: 12px; color: var(--ra-text-4); line-height: 1.6; margin-top: 28px; }
.ra-progress { height: 6px; background: var(--ra-fill); border-radius: 3px; overflow: hidden; margin-top: 16px; }
.ra-progress span { display: block; height: 100%; background: var(--ra-blue); border-radius: 3px; }
.ra-stat { display: flex; gap: 0; border-top: 2px solid var(--ra-text); margin-top: 4px; }
.ra-stat div { flex: 1; padding: 12px 0 4px; }
.ra-stat .v { display: block; font-size: 24px; font-weight: 700; color: var(--ra-text); }
.ra-stat .l { display: block; font-size: 13px; color: var(--ra-text-3); margin-top: 2px; }
.ra-tag { display: inline-block; font-size: 12px; font-weight: 700; color: var(--ra-blue); margin-right: 6px; }

.st-key-ra_bridge { position: absolute !important; width: 0; height: 0; overflow: hidden; }

/* 사이드바 여는 >> 버튼을 '메뉴' 버튼으로 */
[data-testid="stExpandSidebarButton"] {
  width: auto !important; height: 36px !important; min-height: 36px !important; margin-top: 6px !important;
  padding: 0 12px 0 10px !important; gap: 7px;
  display: inline-flex !important; align-items: center; border-radius: 8px !important;
  background: var(--ra-fill) !important; color: var(--ra-text) !important;
}
[data-testid="stExpandSidebarButton"] [data-testid="stIconMaterial"] {
  font-size: 0 !important; width: 16px !important; height: 12px !important; color: var(--ra-text) !important;
  background:
    linear-gradient(currentColor, currentColor) top / 100% 2px no-repeat,
    linear-gradient(currentColor, currentColor) center / 100% 2px no-repeat,
    linear-gradient(currentColor, currentColor) bottom / 100% 2px no-repeat;
}
[data-testid="stExpandSidebarButton"]::after { content: "메뉴"; font-size: 14px; font-weight: 600; line-height: 1; color: var(--ra-text); }
/* 메뉴 안 << 버튼은 '× 닫기'로 */
[data-testid="stSidebarCollapseButton"] button {
  width: auto !important; height: 36px !important; min-height: 36px !important; margin-top: 6px !important;
  padding: 0 10px !important; gap: 4px; display: inline-flex !important; align-items: center;
  border-radius: 8px !important; color: var(--ra-text-2) !important;
}
[data-testid="stSidebarCollapseButton"] button > span { display: none !important; }
[data-testid="stSidebarCollapseButton"] button::before { content: "×"; font-size: 22px; line-height: 1; font-weight: 400; }
[data-testid="stSidebarCollapseButton"] button::after { content: "닫기"; font-size: 14px; font-weight: 600; line-height: 1; }

/* 휴대폰 아래 메뉴: Streamlit 무료 배포가 맨 아래에 'Hosted with Streamlit' 막대(약 44px)를 덮어 그려서,
   메뉴 단추는 그 막대 바로 위에 놓는다 (메뉴 판은 화면 끝까지 흰색) */
.st-key-ra_tabbar { display: none !important; }
@media (max-width: 640px) {
  .st-key-ra_tabbar {
    display: flex !important; position: fixed; left: 0; right: 0; bottom: 0; z-index: 99; background: #fff;
    border-top: 1px solid var(--ra-line); gap: 0 !important;
    padding: 2px 6px calc(46px + env(safe-area-inset-bottom)) !important;
  }
  [data-testid="stMain"] [data-testid="stMainBlockContainer"] { padding-bottom: 140px !important; }
  header[data-testid="stHeader"] { background: rgba(255,255,255,.94); }
  .st-key-ra_tabbar [data-testid="stHorizontalBlock"] { gap: 0 !important; flex-wrap: nowrap !important; width: 100%; }
  .st-key-ra_tabbar [data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 0 !important; width: auto !important; }
  .st-key-ra_tabbar [data-testid="stColumn"] [data-testid="stVerticalBlock"] { align-items: stretch !important; }
  .st-key-ra_tabbar [data-testid="stElementContainer"], .st-key-ra_tabbar [data-testid="stPageLink"], .st-key-ra_tabbar [data-testid="stPageLink"] > div { width: 100% !important; }
  .st-key-ra_tabbar [data-testid="stPageLink"] a {
    display: flex !important; width: 100% !important; flex-direction: column; align-items: center; justify-content: center;
    gap: 2px; padding: 4px 0; min-height: 52px; margin: 0; background: transparent !important; border-radius: 0;
  }
  .st-key-ra_tabbar [data-testid="stPageLink"] a p { font-size: 11px !important; color: var(--ra-text-3) !important; font-weight: 500; line-height: 1.2; margin: 0; }
  .st-key-ra_tabbar [data-testid="stPageLink"] a span[data-testid="stIconMaterial"] { color: var(--ra-text-4) !important; font-size: 24px !important; margin: 0 !important; }
  .st-key-ra_tabbar [class*="_on"] [data-testid="stPageLink"] a p,
  .st-key-ra_tabbar [class*="_on"] [data-testid="stPageLink"] a span[data-testid="stIconMaterial"] { color: var(--ra-blue) !important; font-weight: 700; }
}
}
"""


def inject() -> None:
    st.html(f"<style>{CSS}</style>")


def step_header(n: int) -> None:
    """각 단계 맨 위: 평가 구분 · n/6단계, 6칸 진행 표시, 단계 이름 (원래의 '제목 + 진행 막대' 자리)"""
    kind = st.session_state.get("평가구분", "최초")
    if n == 2:
        st.session_state["2단계_봄"] = True  # 홈의 "이어서 하기"가 3단계로 가게
    items = []
    for i, (name, _) in enumerate(STEPS, start=1):
        cls = "cur" if i == n else "done" if i < n else ""
        items.append(f'<li class="{cls}"><div class="bar"></div><span class="lb"><b>{i}</b>{escape(name)}</span></li>')
    st.html(
        f'<div class="ra-steptop"><span class="k">{escape(kind)}평가</span><span>{n} / 6단계</span></div>'
        f'<ol class="ra-steps" aria-label="6단계 중 {n}단계">{"".join(items)}</ol>'
        f'<h1 class="ra-h1">{escape(STEPS[n - 1][0])}</h1>'
    )


def risk(level: str) -> str:
    names = {"상": "높음", "중": "중간", "하": "낮음"}
    return f'<span class="ra-risk {escape(level)}">{names.get(level, escape(level))}</span>'


def section(title: str, right: str = "") -> None:
    st.html(f'<div class="ra-sec"><h2>{escape(title)}</h2><span class="r">{escape(right)}</span></div>')


def band() -> None:
    st.html('<div class="ra-band"></div>')


def rows(items: list[dict]) -> None:
    """[{t, s, r(html)}] → 선으로 나뉜 목록"""
    out = []
    for it in items:
        out.append(
            f'<li><span class="m"><span class="t">{escape(str(it.get("t", "")))}</span>'
            + (f'<span class="s">{escape(str(it["s"]))}</span>' if it.get("s") else "")
            + "</span>"
            + (f'<span class="r">{it["r"]}</span>' if it.get("r") else "")
            + "</li>"
        )
    st.html(f'<ul class="ra-rows">{"".join(out)}</ul>')


def six_steps(descs: list[str], current: int = 0, grid: bool = False) -> None:
    items = []
    for i, ((name, _), desc) in enumerate(zip(STEPS, descs), start=1):
        cls = "cur" if i == current else "done" if current and i < current else ""
        mark = "✓" if cls == "done" else str(i)
        items.append(
            f'<li class="{cls}"><span class="no">{mark}</span>'
            f'<span><span class="nm">{escape(name)}</span><span class="ds">{escape(desc)}</span></span></li>'
        )
    st.html(f'<ol class="ra-six{" grid" if grid else ""}">{"".join(items)}</ol>')
