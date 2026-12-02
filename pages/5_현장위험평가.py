import copy
import html
import io
import json
import os
import re
from pathlib import Path

import pandas as pd
import streamlit as st

import ui
from google.genai import types
from PIL import Image, ImageOps

# 모델·키·오류 안내·기록은 위험 평가와 체크리스트가 함께 쓰는 ai/common.py에 있다
from ai.common import (
    PROJECT_ROOT,
    MODEL_NAME,
    FriendlyError,
    call_ai_json,
    handle_ai_error,
    has_api_key,
    logger,
)
# 판정 기준(3단계 판단법)과 근거 후보(설정/법령.json)
from ai import tasks as TK
from ai import judgment as J
from ai.laws import basis_candidates, candidates_text, pick_basis
from ai.examples import load_example
from ai.limits import remaining_for_me
from ai import field_check as FC
from ai import interview as IV
from ai import zones as ZN
from ai import other_laws as OL
from pages.rerun_confirm import confirm_rerun

# AI 지시문 파일 (이슈 #15: ai/프롬프트/에 저장)
RISK_PROMPT_PATH = PROJECT_ROOT / "ai" / "프롬프트" / "위험평가_v3.md"  # v1·v2는 비교용으로 남김 (v3: #58)
# 정확도 측정 도구가 이전 지시문과 비교할 때만 바꿔 쓴다 (tools/정확도측정.py --prompt). 배포 앱에서는 쓰지 않음
if os.getenv("RISK_PROMPT_FILE"):
    RISK_PROMPT_PATH = PROJECT_ROOT / "ai" / "프롬프트" / os.environ["RISK_PROMPT_FILE"]

# 결과 약속: 위험요인 하나마다 이 순서로 칸을 둔다 (11/18 결정 메모 4절, 11/20 보고서 양식 v3)
# 판정·AI 원안 위험성·개선 후 위험성은 상/중/하 중 하나
RESULT_FIELDS = [
    "번호", "작업", "찾은 경로", "재해유형", "내용", "근거",
    "현재 안전조치", "안전조치 상태", "다치면", "판정", "판단 이유", "허용 여부", "AI 원안 위험성",
    "관련체크리스트", "개선가이드", "대책 유형", "잠정 조치", "개선 후 안전조치 상태", "개선 후 위험성",
    # #58: 4단계 체크리스트 연결(화면에 안 보이는 고유번호)과 현장 확인
    "관련체크리스트_id", "확인 필요", "확인 질문", "확인 위치", "현장 확인 답",
    "청취 기록번호",  # #53: 1단계 근로자 청취와 연결 (엑셀 '평가표 반영 번호')
    "구역", "사진번호",  # 12/1: 구역별 이어서 평가하기, 위험이 보이는 사진(1부터, 0은 사진 없음) → 보고서 개선 전 사진
]
# 화면 표에 보여줄 칸과 화면 이름
DISPLAY_FIELDS = [("번호", "번호"), ("어디서", "어디서"), ("재해유형", "재해유형"), ("내용", "유해·위험요인"),
                  ("판정", "위험성"), ("판단 이유", "판단 이유"), ("개선가이드", "감소대책")]

# ---------------- 재해유형 (PM 설정 파일에서 읽기만 한다) ----------------

ACCIDENT_TYPES_PATH = PROJECT_ROOT / "설정" / "재해유형.json"
OTHER_TYPE = "기타"  # 목록에 맞는 것이 없을 때 쓰는 이름


def load_accident_types(path: Path = ACCIDENT_TYPES_PATH) -> dict:
    """설정/재해유형.json에서 재해유형 이름·뜻·헷갈리는유형과 구분원칙을 읽는다. 파일은 고치지 않는다."""
    with open(path, encoding="utf-8-sig") as f:
        data = json.load(f)
    type_list = [t for t in data["재해유형"] if str(t.get("이름", "")).strip()]
    names = [str(t["이름"]).strip() for t in type_list]
    if OTHER_TYPE not in names:  # 파일에 '기타'가 빠져 있어도 항상 고를 수 있게 한다
        names.append(OTHER_TYPE)
        type_list.append({"이름": OTHER_TYPE, "뜻": "위 목록에 맞는 것이 없을 때만 사용"})
    principles = [str(p) for p in data.get("구분원칙", [])]
    return {"names": names, "types": type_list, "principles": principles}


def build_system_instruction(config: dict) -> str:
    """AI 기본 지시문. 재해유형 목록과 구분원칙은 설정 파일 내용을 그대로 넣는다.
    AI는 상·중·하를 직접 고르지 않고, 안전조치 상태와 다치면을 고른다 (판정은 프로그램이 표로 정함)."""
    principle_lines = "\n".join(f"- {p}" for p in config["principles"])
    type_lines = []
    for t in config["types"]:
        line = f"- {str(t['이름']).strip()}: {t.get('뜻', '')}"
        confusing = str(t.get("헷갈리는유형", "")).strip()
        if confusing and confusing != "없음":
            line += f" (헷갈리는 유형: {confusing})"
        type_lines.append(line)
    type_lines = "\n".join(type_lines)
    states = " / ".join(J.SAFETY_STATES)
    severities = " / ".join(J.SEVERITIES)
    measure_types = " → ".join(J.MEASURE_TYPES)

    template = RISK_PROMPT_PATH.read_text(encoding="utf-8")
    template = re.sub(r"<!--.*?-->\s*", "", template, flags=re.S)  # 맨 위 설명 주석은 빼고 보낸다
    return template.format(
        OTHER_TYPE=OTHER_TYPE,
        states=states,
        severities=severities,
        measure_types=measure_types,
        principle_lines=principle_lines,
        type_lines=type_lines,
    ).strip()


MAX_PHOTOS = ZN.PER_CALL  # AI 한 번에 보내는 사진 수. 더 올리면 4장씩 나눠 여러 번 부른다 (12/1)
MAX_UPLOAD = ZN.MAX_UPLOAD  # 한 번에 올릴 수 있는 사진 수
MAX_PHOTO_SIDE = 1280  # 사진 긴 변을 이 크기로 줄여서 보냄 (빠르고, AI 사용량도 줄어듦)


def shrink_photo(data: bytes) -> tuple[bytes, str]:
    """휴대폰 사진을 바로 세우고(회전 정보 반영), 크기를 줄여 JPG로 바꾼다.
    사진 속 촬영 위치(GPS) 같은 정보도 이때 빠진다. 읽을 수 없는 사진이면 원본을 그대로 돌려준다."""
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data)))
        img = img.convert("RGB")
        img.thumbnail((MAX_PHOTO_SIDE, MAX_PHOTO_SIDE))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=85)
        return out.getvalue(), "image/jpeg"
    except Exception:
        return data, "image/jpeg"


def build_request_text(
    work_text: str, site: dict | None, candidates: list[dict], photo_count: int, checklist: list | None = None,
    interviews: list | None = None,
) -> str:
    """AI에게 보낼 글: 작업 상황, (있으면) 1단계 사업장 정보·근로자 청취, (있으면) 4단계 점검 결과, 근거 후보"""
    parts = []
    if photo_count:
        note = "" if photo_count == 1 else f" {photo_count}장 (같은 현장을 여러 방향에서 찍은 사진, 겹치는 위험요인은 한 번만 적기)"
        parts.append(f"[주요 근거: 위 사진{note}]\n[보조 설명: 작업 상황]\n{work_text}")
    else:
        parts.append(f"[작업 상황]\n{work_text}")
    if site:
        tasks = "\n".join(f"- {t}" for t in TK.task_lines(site))  # 1단계에서 자세히 적은 내용까지 (12/1)
        parts.append(f"[사업장 정보]\n- 업종: {site.get('업종', '')}\n[주요 작업]\n{tasks}")
    if interviews:
        parts.append("[근로자 청취] (기록번호 (직군) [아차사고] 내용)\n" + IV.for_ai(interviews))
    if checklist:
        parts.append("[4단계 점검 결과] (번호. [결과] 체크리스트 항목)\n" + FC.checklist_for_ai(checklist))
    parts.append("[근거 후보] (번호. [업종/공통] 조항 - 확인할 것)\n" + candidates_text(candidates))
    return "\n\n".join(parts)


def build_response_schema(type_names: list[str]) -> dict:
    """AI가 돌려줄 모양. 정해진 값만 쓰는 칸은 목록에서만 고르게 막아 둔다.
    번호·판정·허용 여부·근거 문구·찾은 경로는 프로그램이 채운다."""
    text = {"type": "string"}
    return {
        "type": "object",
        "properties": {
            "risks": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "task": {**text, "description": "작업"},
                        "accident_type": {"type": "string", "enum": type_names, "description": "재해유형"},
                        "content": {**text, "description": "내용(유해·위험요인)"},
                        "current_measures": {**text, "description": "현재 안전조치"},
                        "safety_state": {"type": "string", "enum": J.SAFETY_STATES, "description": "안전조치 상태"},
                        "severity": {"type": "string", "enum": J.SEVERITIES, "description": "다치면"},
                        "reason": {**text, "description": "판단 이유"},
                        "guide": {**text, "description": "개선가이드(감소대책)"},
                        "measure_type": {"type": "string", "enum": J.MEASURE_TYPES, "description": "대책 유형"},
                        "interim": {**text, "description": "잠정 조치"},
                        "after_state": {"type": "string", "enum": J.SAFETY_STATES, "description": "개선 후 안전조치 상태"},
                        "basis_no": {"type": "integer", "description": "[근거 후보] 번호, 없으면 0"},
                        "checklist_nos": {
                            "type": "array", "items": {"type": "integer"},
                            "description": "관련 [4단계 점검 결과] 번호들, 없으면 빈 목록",
                        },
                        "need_check": {"type": "boolean", "description": "확인 필요 (사망·중상 위험인데 안전조치를 확인할 수 없음)"},
                        "check_question": {**text, "description": "현장 확인 질문, 확인 필요가 아니면 빈칸"},
                        "check_where": {**text, "description": "확인 위치, 확인 필요가 아니면 빈칸"},
                        "interview_no": {**text, "description": "이 위험을 알려 준 [근로자 청취] 기록번호, 없으면 빈칸"},
                        "photo_no": {"type": "integer", "description": "이 위험이 가장 잘 보이는 사진 번호(1부터), 사진에 안 보이면 0"},
                    },
                    "required": [
                        "task", "accident_type", "content", "current_measures", "safety_state", "severity",
                        "reason", "guide", "measure_type", "interim", "after_state", "basis_no",
                        "checklist_nos", "need_check", "check_question", "check_where", "interview_no",
                        "photo_no",
                    ],
                },
            }
        },
        "required": ["risks"],
    }


# 설정 파일을 읽는다. 읽지 못하면 화면에서 안내하고 분석을 막는다.
try:
    ACCIDENT_CONFIG = load_accident_types()
    ACCIDENT_CONFIG_ERROR = None
except (OSError, ValueError, KeyError, TypeError, AttributeError) as config_error:
    ACCIDENT_CONFIG = None
    ACCIDENT_CONFIG_ERROR = config_error


@st.cache_data(show_spinner=False, max_entries=100)
def analyze(
    request_text: str,
    images: tuple,
    model_name: str,
    system_instruction: str,
    response_schema: dict,
) -> list[dict]:
    """같은 글·사진·모델·지시문으로 다시 누르면 AI를 다시 부르지 않고 저장해 둔 결과를 쓴다.
    (PM이 재해유형·법령 파일을 바꾸면 지시문이나 요청 글이 달라지므로 새로 부른다)
    오류가 나면 저장하지 않으므로, 다음에 누를 때 다시 시도한다."""
    # 사진 여러 장과 글을 AI 한 번 호출로 함께 보낸다 (사진 수만큼 호출하지 않음)
    contents = [types.Part.from_bytes(data=data, mime_type=mime) for data, mime in images]
    contents.append(request_text)

    data = call_ai_json(contents, system_instruction, response_schema, model_name, task="위험평가")
    try:
        risks = data["risks"]
    except (KeyError, TypeError):
        raise FriendlyError("AI가 결과를 표 모양으로 정리하지 못했어요. 한 번 더 눌러 주세요.")
    return risks


def _pick(value, allowed: list[str], default: str) -> str:
    """정해진 값 중 하나만. 아니면 default (조심하는 쪽 값)."""
    value = str(value or "").strip()
    return value if value in allowed else default


def apply_judgment(row: dict) -> dict:
    """안전조치 상태·다치면으로 판정, 허용 여부, 개선 후 위험성을 다시 계산한다. (사람이 고쳤을 때도 이걸 쓴다)"""
    level = J.judge(row["안전조치 상태"], row["다치면"])
    row["판정"] = level
    row["허용 여부"] = J.allowance_for(level)
    row["개선 후 위험성"] = J.judge(row["개선 후 안전조치 상태"], row["다치면"])
    return row


def build_result(
    ai_risks: list[dict], photo_name: str | None, allowed_types: list[str], candidates: list[dict],
    checklist: list | None = None, interviews: list | None = None,
    zone: str = "", photo_offset: int = 0, photo_count: int = 0,
) -> dict:
    """AI 결과를 팀이 약속한 모양으로 정리한다. (판정은 AI가 고른 값 그대로, 4단계 결과는 화면에서 적용: FC.resolve)
    zone: 구역 이름(작업 앞에 [구역]), photo_offset/photo_count: 이번에 보낸 사진이 전체에서 몇 번째부터 몇 장인지"""
    found_by = "사진" if photo_name else "순회점검"
    record_nos = {r["기록번호"] for r in interviews or []}
    items = []
    for risk in ai_risks:
        accident_type = str(risk.get("accident_type", "")).strip()
        row = {
            "작업": ZN.tag_zone(str(risk.get("task", "")), zone),
            "찾은 경로": found_by,
            # 목록에 없는 이름이 오면 '기타'로 바꾼다
            "재해유형": accident_type if accident_type in allowed_types else OTHER_TYPE,
            "내용": str(risk.get("content", "")).strip(),
            "근거": pick_basis(candidates, risk.get("basis_no")),
            "현재 안전조치": str(risk.get("current_measures", "")).strip(),
            # 모르는 값은 조심하는 쪽으로: 안전조치 없음, 다치면 사망·장애
            "안전조치 상태": _pick(risk.get("safety_state"), J.SAFETY_STATES, "없음"),
            "다치면": _pick(risk.get("severity"), J.SEVERITIES, "사망·장애"),
            "판단 이유": str(risk.get("reason", "")).strip(),
            "관련체크리스트": [],  # 나중에 체크리스트 번호와 연결한다
            "개선가이드": str(risk.get("guide", "")).strip(),
            "대책 유형": _pick(risk.get("measure_type"), J.MEASURE_TYPES, J.MEASURE_TYPES[0]),
            "잠정 조치": str(risk.get("interim", "")).strip(),
            "개선 후 안전조치 상태": _pick(risk.get("after_state"), J.SAFETY_STATES, "잘 되어 있음"),
            "관련체크리스트_id": FC.ids_for_numbers(checklist, risk.get("checklist_nos")),
            "구역": (zone or "").strip(),
            "사진번호": ZN.photo_number(risk.get("photo_no"), photo_offset, photo_count),
        }
        # 근로자 청취에서 나온 위험이면 찾은 경로를 "청취·아차사고"로 (#53)
        interview_no = str(risk.get("interview_no") or "").strip()
        row["청취 기록번호"] = interview_no if interview_no in record_nos else ""
        if row["청취 기록번호"]:
            row["찾은 경로"] = IV.FOUND_BY
        # 현장 확인 목록 대상: AI가 확인 필요라고 했고, 안전조치 없음 + 사망·중상일 때만 (#58)
        row["확인 필요"] = FC.needs_check(row["안전조치 상태"], row["다치면"], risk.get("need_check"))
        row["확인 질문"] = str(risk.get("check_question") or "").strip() if row["확인 필요"] else ""
        row["확인 위치"] = str(risk.get("check_where") or "").strip() if row["확인 필요"] else ""
        if row["확인 필요"] and not row["확인 질문"]:
            row["확인 질문"] = f"이 위험을 막는 안전조치가 현장에 있나요? ({row['현재 안전조치'] or '확인되지 않음'})"
        row["현장 확인 답"] = ""
        apply_judgment(row)
        row["AI 원안 위험성"] = row["판정"]  # 사람이 고치기 전 값 (엑셀 "수정 여부"에 씀)
        items.append(row)
    # 아차사고는 반드시 평가에 넣는다 (지침 제10조): AI가 빠뜨린 것은 프로그램이 한 줄 넣고 '확인 필요'로 (#53)
    for row in IV.near_miss_rows(items, interviews or []):
        row["관련체크리스트"] = []
        row["구역"], row["사진번호"] = "", 0
        apply_judgment(row)
        row["AI 원안 위험성"] = row["판정"]
        items.append(row)
    # 위험한 것부터 정렬한다 (상 → 중 → 하)
    items.sort(key=lambda r: J.LEVELS.index(r["판정"]))

    numbered = []
    for number, item in enumerate(items, start=1):
        item["번호"] = number
        numbered.append({field: item.get(field) for field in RESULT_FIELDS})
    return {
        "사진파일": photo_name,  # 사진이 없으면 None (JSON으로는 null)
        "위험요인": numbered,
    }


def apply_edits(original_rows: list[dict], edited: pd.DataFrame) -> list[dict]:
    """화면에서 고친 안전조치 상태·다치면·개선 후 상태를 원본에 덮어쓰고 판정을 다시 계산한다.
    AI 원안 위험성은 그대로 둔다."""
    rows = copy.deepcopy(original_rows)
    by_number = {int(r["번호"]): r for r in edited.to_dict("records")}
    for row in rows:
        change = by_number.get(row["번호"])
        if change:
            row["안전조치 상태"] = _pick(change.get("안전조치 상태"), J.SAFETY_STATES, row["안전조치 상태"])
            row["다치면"] = _pick(change.get("다치면"), J.SEVERITIES, row["다치면"])
            row["개선 후 안전조치 상태"] = _pick(
                change.get("개선 후 안전조치 상태"), J.SAFETY_STATES, row["개선 후 안전조치 상태"]
            )
            # 사람이 고친 이유를 적으면 판단 이유 뒤에 붙인다 (#59, 엑셀 양식은 그대로)
            reason = change.get("고친 이유")
            reason = "" if reason is None or (isinstance(reason, float) and pd.isna(reason)) else str(reason).strip()
            if reason:
                row["판단 이유"] = f"{row['판단 이유']} (고친 이유: {reason})"
            row["판단 이유 고침"] = bool(reason)
        apply_judgment(row)
    return rows


# ---------------- 화면 꾸미기 ----------------


PAGE_STYLE = """
<style>
/* 한국어 낱말이 중간에서 끊기지 않게 한다 (예: '위험성평 / 가') */
h1, h2, h3, .risk-table { word-break: keep-all; overflow-wrap: anywhere; }
.risk-table { width: 100%; border-collapse: collapse; font-size: 0.95rem; }
.risk-table th, .risk-table td {
    border: 1px solid rgba(128, 128, 128, 0.35);
    padding: 0.5rem 0.6rem;
    text-align: left;
    vertical-align: top;
}
.risk-table th { background: rgba(128, 128, 128, 0.12); font-weight: 600; }
.risk-table .nowrap { white-space: nowrap; }
.risk-table .center { text-align: center; }
.risk-table .sub { font-size: 0.8rem; opacity: 0.7; margin-top: 0.2rem; white-space: normal; }
.risk-table .sub.warn { color: #f59e0b; opacity: 1; }
.risk-table td.where { width: 96px; }
.risk-table img.thumb { width: 84px; border-radius: 4px; display: block; }
.judgment-badge {
    display: inline-block;
    padding: 0.1rem 0.6rem;
    border-radius: 999px;
    color: #ffffff;
    font-weight: 700;
    white-space: nowrap;
}
/* 휴대폰처럼 좁은 화면: 표 대신 카드처럼 한 줄씩 쌓아서 보여준다 */
@media (max-width: 640px) {
    .risk-table thead { display: none; }
    .risk-table, .risk-table tbody, .risk-table tr, .risk-table td { display: block; width: 100%; }
    .risk-table tr {
        border: 1px solid rgba(128, 128, 128, 0.35);
        border-radius: 0.5rem;
        margin-bottom: 0.75rem;
        padding: 0.25rem 0;
    }
    .risk-table td, .risk-table td.center { border: none; padding: 0.3rem 0.75rem; text-align: left; }
    .risk-table td::before {
        content: attr(data-label);
        display: block;
        font-size: 0.8rem;
        opacity: 0.65;
    }
    /* 번호와 판정은 짧으니 이름표와 값을 한 줄에 붙여 보여준다 */
    .risk-table td.compact { display: inline-block; width: auto; }
    .risk-table td.compact::before { display: inline; margin-right: 0.4rem; }
}
</style>
"""


@st.cache_data(show_spinner=False, max_entries=200)
def thumb_src(data: bytes) -> str:
    """표에 넣을 작은 사진 (data 주소)"""
    import base64

    img = Image.open(io.BytesIO(data)).convert("RGB")
    img.thumbnail((180, 180))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=75)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def where_cell(row: dict, photos: list | None) -> str:
    """이 위험이 어디서 나왔는지: 사진(작은 사진 + 번호) / 근로자 청취 / 작업 상황 글, 그리고 작업·구역 (12/1)"""
    parts = []
    number = int(row.get("사진번호") or 0)
    if photos and 1 <= number <= len(photos):
        try:
            parts.append(f"<img class='thumb' src='{thumb_src(photos[number - 1])}' alt='사진 {number}'>")
        except Exception:  # 사진을 못 읽으면 번호만
            pass
        parts.append(f"<div class='sub'>📷 사진 {number}</div>")
    elif row.get("청취 기록번호"):
        parts.append(f"<div class='sub'>🗣️ 근로자 청취 {html.escape(row['청취 기록번호'])}</div>")
    else:
        parts.append("<div class='sub'>📝 작업 상황 글</div>")
    if row.get("작업"):
        parts.append(f"<div class='sub'>{html.escape(row['작업'])}</div>")
    return "".join(parts)


def render_result_table(rows: list[dict], photos: list | None = None) -> str:
    """화면용 칸만 골라 표 HTML을 만든다. AI가 쓴 글은 안전하게 바꿔서 넣는다.
    photos: 5단계에 올린 사진들 (어디서 칸에 위험이 보이는 사진을 작게 보여 줌)"""
    header = "".join(f"<th class='nowrap'>{html.escape(label)}</th>" for _, label in DISPLAY_FIELDS)
    body = []
    for row in rows:
        cells = []
        for field, label_text in DISPLAY_FIELDS:
            label = html.escape(label_text)
            if field == "판정":
                level = row["판정"]
                color = J.COLORS.get(level, "#555555")
                value = f"<span class='judgment-badge' style='background:{color}'>{html.escape(J.display_name(level))}</span>"
                value += f"<div class='sub'>{html.escape(row['허용 여부'])}</div>"
                if level != row.get("AI 원안 위험성"):
                    value += f"<div class='sub'>수정함 (AI: {html.escape(J.display_name(row['AI 원안 위험성']))})</div>"
                if row.get("확인 필요"):
                    value += "<div class='sub warn'>확인 필요</div>"
                cells.append(f"<td class='nowrap center compact' data-label='{label}'>{value}</td>")
            elif field == "번호":
                cells.append(f"<td class='nowrap center compact' data-label='{label}'>{html.escape(str(row[field]))}</td>")
            elif field == "어디서":
                cells.append(f"<td class='where' data-label='{label}'>{where_cell(row, photos)}</td>")
            elif field == "판단 이유":
                value = html.escape(str(row[field]))
                if row["판정"] != row.get("AI 원안 위험성") and not row.get("판단 이유 고침"):
                    value += "<div class='sub warn'>※ AI가 쓴 이유예요. 아래 '고친 이유'에 적어 주세요.</div>"
                value += f"<div class='sub'>안전조치 {html.escape(row['안전조치 상태'])} · 다치면 {html.escape(row['다치면'])}</div>"
                if row.get("근거"):
                    value += f"<div class='sub'>근거: {html.escape(row['근거'])}</div>"
                cells.append(f"<td data-label='{label}'>{value}</td>")
            elif field == "개선가이드":
                value = html.escape(str(row[field]))
                if row["판정"] != "하" and row.get("잠정 조치"):
                    value += f"<div class='sub'>개선 전까지: {html.escape(row['잠정 조치'])}</div>"
                cells.append(f"<td data-label='{label}'>{value}</td>")
            else:
                cells.append(f"<td data-label='{label}'>{html.escape(str(row[field]))}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    return (
        "<table class='risk-table'><thead><tr>" + header + "</tr></thead><tbody>"
        + "".join(body)
        + "</tbody></table>"
    )


# ---------------- 화면 ----------------

st.html(PAGE_STYLE)
ui.step_header(5)  # 새 디자인: 6단계 진행 표시 + 단계 이름 (원래 제목·진행 막대 자리)
# 이 단계에서 하는 일 (모든 단계 같은 자리: 제목·진행 막대 바로 아래 한 줄, 11/22 결정)
st.write("사진이나 글로 현장의 위험을 찾아 높음(상)·중간(중)·낮음(하)으로 판정하고 대책을 정해요. 판정이 현장과 다르면 직접 고칠 수 있어요.")

if ACCIDENT_CONFIG_ERROR is not None:
    # 재해유형 설정 파일을 읽지 못하면 분석하지 않는다 (원인은 서버 기록에만 남긴다)
    logger.error(f"재해유형 설정 파일 읽기 실패 | 파일={ACCIDENT_TYPES_PATH.name} | 오류종류={type(ACCIDENT_CONFIG_ERROR).__name__} | message={ACCIDENT_CONFIG_ERROR}")
    st.info("재해유형 설정 파일을 읽지 못해서 지금은 분석할 수 없어요. 관리자에게 알려 주세요. (관리자: 설정/재해유형.json을 확인해 주세요)")
    st.stop()

site = st.session_state.get("사업장")  # 1단계를 했으면 업종·주요 작업을 같이 보낸다
checklist = st.session_state.get("체크리스트")  # 3·4단계를 했으면 점검 결과를 같이 보낸다 (#58)
FC.ensure_ids(checklist)  # 3단계 편집에서 더한 항목에도 고유번호를 붙인다


def field_answers() -> dict:
    """'현장에서 확인해 주세요' 답 {위험요인 번호: 있음/없음/모름}. 다른 단계에 갔다 와도 남게 따로 둔다."""
    return st.session_state.setdefault("현장확인_답", {})


def base_rows() -> list[dict]:
    """AI 결과에 지금의 4단계 점검 결과와 현장 확인 답을 적용한 것 ('판정 고치기' 전)"""
    original = st.session_state.get("위험평가_원본")
    if not original:
        return []
    return FC.resolve(original["위험요인"], st.session_state.get("체크리스트"), field_answers())


# ---------------- 구역 카드 (12/1: 구역마다 이름·작업 상황·사진, 버튼은 하나) ----------------
# 구역이 하나면 예전과 같다(카드 하나에 작업 상황과 사진). 결과가 나온 뒤 구역을 더 넣고 같은 버튼을 누르면
# 새로 넣은 구역만 평가해서 표 뒤에 더한다 (이미 평가한 줄 번호는 그대로 → 현장 확인 답·판정 고친 값 유지)


def new_zone() -> dict:
    n = st.session_state.get("구역_다음번호", 0) + 1
    st.session_state["구역_다음번호"] = n
    return {"id": n, "이름": "", "상황": "", "평가함": False, "사진": [], "개수": 0}


def zones() -> list[dict]:
    if not st.session_state.get("구역목록"):
        st.session_state["구역목록"] = [new_zone()]
    return st.session_state["구역목록"]


st.caption("💡 지금 하고 있는 안전조치도 같이 적어 주세요. 확인되지 않는 안전조치는 '없음'으로 보고 판정해요.")
st.warning("얼굴이 나오거나 회사 내부 정보가 담긴 사진은 올리지 마세요.")
# 올리기 칸의 글자(Drag and drop, Browse files, 200MB)는 Streamlit이 영어로만 보여줘서 한국어로 먼저 알려 준다 (#23)
st.caption(
    "📷 사진 칸의 **Browse files**(파일 고르기)를 누르거나 사진을 끌어다 놓으세요. "
    f"jpg·png 사진 구역마다 최대 {MAX_UPLOAD}장, 한 장에 200MB까지예요. 휴대폰은 누르면 바로 찍을 수 있어요. "
    "넓은 현장은 **+ 구역 추가**로 구역마다 나눠 넣으면 한 표에 모여요."
)

has_result = bool(st.session_state.get("위험평가_원본"))
uploads: dict[int, list] = {}  # 구역 id → 이번에 올린 사진 파일들
zone_list = zones()
for i, z in enumerate(zone_list, start=1):
    with st.container(border=True):
        head, side = st.columns([4, 1], vertical_alignment="center")
        title = f"**구역 {i}**" + (f" · {z['이름']}" if z["이름"] and z["평가함"] else "")
        if z["평가함"]:
            head.markdown(title)
            side.markdown(":green[✅ 평가함]")
            st.caption(f"작업 상황: {z['상황'] or '-'} · 사진 {len(z['사진'])}장 · 위험요인 {z['개수']}개")
            if z["사진"]:
                st.image(z["사진"], width=80)
        else:
            head.markdown(title + (" · :blue[새로 넣음]" if has_result else ""))
            if len(zone_list) > 1 and side.button("지우기", key=f"구역_지우기_{z['id']}"):
                st.session_state["구역목록"] = [x for x in zone_list if x["id"] != z["id"]]
                st.rerun()
            z["이름"] = st.text_input(
                "구역 이름 (선택)", value=z["이름"], key=f"구역이름_{z['id']}",
                placeholder="예: 하역장, 2층 포장실 (구역이 하나면 비워 두세요)",
                help="적으면 결과의 작업 이름 앞에 [구역]이 붙어 보고서에서도 어느 구역인지 보여요.",
            ).strip()
            z["상황"] = st.text_area(
                "작업 상황 (필수)", value=z["상황"], key=f"구역상황_{z['id']}",
                placeholder=(
                    "예: 지게차로 원료 포대를 하역하고, 컨베이어에서 포장 작업을 합니다. "
                    "후방 경보음은 있지만 보행 통로 표시는 없고, 컨베이어 덮개는 설치되어 있습니다."
                ),
                help="지금 하고 있는 안전조치(덮개, 난간, 유도자, 보호구 등)도 같이 적어 주세요. "
                "확인할 수 없는 안전조치는 '없음'으로 보고 판정해서, 적지 않으면 위험성이 높게 나와요.",
            )
            files = list(st.file_uploader(
                f"사진 (선택, 최대 {MAX_UPLOAD}장)", type=["jpg", "jpeg", "png"], accept_multiple_files=True,
                key=f"구역사진_{z['id']}",
                help="휴대폰에서는 누르면 '사진 찍기'를 골라 바로 찍어 올릴 수 있어요. 같은 현장을 여러 방향에서 찍으면 더 정확해요.",
            ) or [])
            if len(files) > MAX_UPLOAD:
                st.warning(f"사진은 {MAX_UPLOAD}장까지만 봐요. 앞의 {MAX_UPLOAD}장만 쓸게요.")
                files = files[:MAX_UPLOAD]
            uploads[z["id"]] = files
if st.button("+ 구역 추가", width="stretch", help="다른 구역(예: 하역장 → 포장실)을 따로 넣어요. 작업 상황과 사진을 구역마다 적어요."):
    zone_list.append(new_zone())
    st.rerun()

pending = [z for z in zone_list if not z["평가함"]]
calls = sum(ZN.calls_needed(len(uploads.get(z["id"], []))) for z in pending if z["상황"].strip() or uploads.get(z["id"]))
if calls > 1:
    st.caption(f"AI를 {calls}번 불러요 (사진은 4장씩 나눠 보내요). 남은 횟수에서 {calls}번이 빠져요.")

left_col, right_col = st.columns([3, 2])
run_ai = left_col.button(
    "AI로 위험성평가 만들기", type="primary", width="stretch",
    help="결과가 있으면 '새로 넣음' 구역만 평가해서 아래 표에 더해요." if has_result else None,
)
run_example = right_col.button(
    "예시로 체험하기",
    width="stretch",
    help="AI를 쓰지 않고, 미리 만든 제조업 예시 결과를 보여줘요. 보고서가 맞게 나오도록 1단계 입력도 예시 사업장으로 바뀌어요.",
)
run_reset = False
if has_result:
    run_reset = st.button(
        "새로 시작하기 (지금 결과 지우기)", width="stretch",
        help="평가한 구역과 결과를 모두 지우고 처음부터 다시 해요.",
    )
count_area = st.empty()  # 남은 횟수 안내 자리 (아래에서 채움)


def risk_changed() -> bool:
    """현장 확인에 답했거나, 판정 고치기에서 바꾼 게 있는지 (안전조치 상태·다치면·개선 후 상태·고친 이유)
    4단계 점검 결과는 다시 만들어도 남으니(체크리스트에 저장) 여기서 세지 않는다."""
    current = st.session_state.get("위험평가")
    if not st.session_state.get("위험평가_원본") or not current:
        return False
    if any(field_answers().values()):
        return True
    shape = lambda rows: [
        (r["안전조치 상태"], r["다치면"], r["개선 후 안전조치 상태"], r["판단 이유"]) for r in rows
    ]
    return shape(base_rows()) != shape(current["위험요인"])


# 결과를 지우는 일(새로 시작하기, 예시로 체험하기)은 결과가 있으면 먼저 물어본다 (11/28 결정)
choice = confirm_rerun(
    "5단계", has_result, run_reset, run_example,
    "지금 위험성평가 결과와 '현장에서 확인해 주세요' 답, '판정 고치기'에서 바꾼 값이 모두 사라져요. 계속할까요?",
)
run_reset, run_example = choice == "ai", choice == "example"


def clear_result() -> None:
    for key in ("위험평가_원본", "위험평가", "위험평가_사진", "위험평가_예시", "위험평가_기준"):
        st.session_state.pop(key, None)
    st.session_state["현장확인_답"] = {}
    st.session_state["위험평가_고친값"] = {}
    st.session_state["위험평가_고치기_번호"] = st.session_state.get("위험평가_고치기_번호", 0) + 1


if run_reset:
    clear_result()
    st.session_state["구역목록"] = [new_zone()]
    st.rerun()

if run_example:
    example = load_example()
    st.session_state["사업장"] = example["사업장"]  # 보고서의 업종·작업이 예시 결과와 맞게
    st.session_state["청취"] = copy.deepcopy(example["청취"])  # 예시 면담 1건 (#53)
    clear_result()
    st.session_state["위험평가_원본"] = example["위험평가"]
    st.session_state["위험평가"] = copy.deepcopy(example["위험평가"])
    st.session_state["위험평가_사진"] = None
    st.session_state["위험평가_예시"] = example["작업상황"]
    done = new_zone()
    done.update({"상황": example["작업상황"], "평가함": True, "개수": len(example["위험평가"]["위험요인"])})
    st.session_state["구역목록"] = [done]
    st.rerun()


def evaluate_pending() -> None:
    """'새로 넣음' 구역을 차례로 평가한다. 사진은 4장씩 나눠 AI를 부르고, 결과는 지금 표 뒤에 더한다.
    중간에 오류가 나면 그때까지 찾은 것은 남기고, 끝내지 못한 구역은 '새로 넣음'으로 둔다."""
    existing = st.session_state.get("위험평가_원본")
    todo = [z for z in zones() if not z["평가함"] and (z["상황"].strip() or uploads.get(z["id"]))]
    if not todo:
        st.warning(
            "새로 평가할 구역이 없어요. '+ 구역 추가'로 구역을 넣어 주세요." if existing else "작업 상황을 먼저 적어주세요."
        )
        return
    no_text = [str(zones().index(z) + 1) for z in todo if not z["상황"].strip()]
    if no_text:
        st.warning(f"구역 {', '.join(no_text)}의 작업 상황을 먼저 적어주세요.")
        return
    rows = [dict(r) for r in existing["위험요인"]] if existing else []
    photos_all = list(st.session_state.get("위험평가_사진") or []) if existing else []
    names = [n for n in [(existing or {}).get("사진파일")] if n]
    candidates = basis_candidates(site.get("업종") if site else None, others=OL.suggest(site))  # 12/1 B안
    added = skipped = finished = 0
    first_call = not existing
    for z in todo:
        files = uploads.get(z["id"], [])
        images = [shrink_photo(f.getvalue()) for f in files]
        groups = ZN.batches(list(range(len(images))))
        zone_added, ok, used = 0, True, 0
        for n, group in enumerate(groups, start=1):
            batch = tuple(images[i] for i in group)
            # 근로자 청취는 처음 평가할 때 첫 호출에만 보낸다 (아차사고 줄이 겹치지 않게)
            interviews = st.session_state.get("청취") if first_call else None
            label = f"구역 {zones().index(z) + 1}" + (f"({z['이름']})" if z["이름"] else "")
            try:
                with st.spinner(f"AI가 {label}의 위험요인을 찾고 있어요..." + (f" ({n}/{len(groups)})" if len(groups) > 1 else "")):
                    ai_risks = analyze(
                        build_request_text(z["상황"].strip(), site, candidates, len(batch), checklist, interviews),
                        batch, MODEL_NAME, build_system_instruction(ACCIDENT_CONFIG),
                        build_response_schema(ACCIDENT_CONFIG["names"]),
                    )
                part = build_result(
                    ai_risks, "사진" if batch else None, ACCIDENT_CONFIG["names"], candidates, checklist, interviews,
                    zone=z["이름"], photo_offset=len(photos_all) + used, photo_count=len(batch),
                )
            except Exception as e:  # 어떤 오류든 원인을 기록하고, 화면에는 쉬운 안내를 보여준다
                st.info(handle_ai_error(e, task="위험평가", has_photo=bool(batch)))
                ok = False
                break
            first_call = False
            used += len(batch)
            if rows:
                rows, a, k = ZN.merge(rows, part["위험요인"])
                zone_added, skipped = zone_added + a, skipped + k
            else:
                rows = part["위험요인"]
                zone_added = len(rows)
        photos_all += [data for data, _ in images[:used]]
        names += [f.name for f in files[:used]]
        added += zone_added
        if not ok:
            break
        z.update({"평가함": True, "사진": [data for data, _ in images], "개수": zone_added})
        finished += 1
    if not rows:
        # 처음 평가에서 위험요인을 하나도 못 찾으면 구역을 다시 고칠 수 있게 되돌린다
        for z in todo:
            z["평가함"] = False
        if finished:
            st.info("AI가 뚜렷한 위험요인을 찾지 못했어요. 작업 상황을 조금 더 자세히 적거나 사진을 넣어 주세요.")
        return
    if not existing:
        # 처음 평가면 전체를 위험한 순서로 줄 세우고 번호를 새로 매긴다
        rows.sort(key=lambda r: J.LEVELS.index(r["판정"]))
        for number, r in enumerate(rows, start=1):
            r["번호"] = number
    result = {"사진파일": ", ".join(names) or None, "위험요인": rows}  # 여러 장이면 이름을 쉼표로 이어 적음
    # 원본(AI 결과)과 고친 결과를 따로 둔다. 6단계 보고서는 "위험평가"를 쓴다.
    st.session_state["위험평가_원본"] = result
    st.session_state["위험평가"] = copy.deepcopy(result)
    st.session_state.pop("위험평가_예시", None)
    st.session_state["위험평가_사진"] = photos_all
    st.session_state["위험평가_고치기_번호"] = st.session_state.get("위험평가_고치기_번호", 0) + 1
    st.session_state.pop("위험평가_기준", None)
    if existing:
        # 이어서 평가: 현장 확인 답·판정 고친 값은 번호가 그대로라 남긴다
        st.session_state["5단계_알림"] = (
            f"구역 {finished}개를 평가해서 위험요인 {added}개를 더했어요."
            + (f" 이미 있는 것과 같은 {skipped}개는 뺐어요." if skipped else "")
        )
    else:
        st.session_state["현장확인_답"] = {}
        st.session_state["위험평가_고친값"] = {}
    if finished == len(todo):
        st.rerun()  # 구역 카드를 '평가함'으로 바로 바꿔 보여준다 (오류가 났으면 안내가 보이게 다시 그리지 않음)


if run_ai:
    if not has_api_key():
        st.warning("AI 열쇠(API 키)가 설정되어 있지 않아요. 관리자에게 알려 주세요.")
    else:
        evaluate_pending()

# 남은 횟수는 버튼을 처리한 뒤에 적는다 (먼저 적으면 방금 쓴 1번이 빠진 숫자가 보임)
count_area.caption(
    f"AI를 {remaining_for_me()}번 더 쓸 수 있어요 (무료 AI를 모두가 나눠 써서 한 사람당 하루 10번). "
    "AI 없이 보려면 \"예시로 체험하기\"를 눌러 주세요."
)

original = st.session_state.get("위험평가_원본")
if original:
    st.subheader("위험성평가 결과")
    if st.session_state.get("5단계_알림"):
        st.success(st.session_state.pop("5단계_알림"))
    if st.session_state.get("위험평가_예시"):
        st.info(
            "예시 결과예요. AI를 쓰지 않고 미리 만든 가상의 제조업 사업장 결과를 보여줘요. "
            "판정 고치기와 보고서 다운로드도 똑같이 해 볼 수 있어요."
        )
        st.caption(f"예시 작업 상황: {st.session_state['위험평가_예시']}")
    elif original["사진파일"]:
        st.caption("사진에 보이는 것을 우선 근거로, 적어주신 글을 보조 설명으로 분석했어요.")
        shown = st.session_state.get("위험평가_사진") or []
        if shown:
            st.image(shown, caption=[f"올린 사진 {i}" for i in range(1, len(shown) + 1)], width=160)
    else:
        st.caption("적어주신 글을 근거로 분석했어요.")

    rows = base_rows()  # AI 결과 + 4단계 점검 결과 + 현장 확인 답 (#58)
    # 4단계 결과나 현장 확인 답으로 기준값이 바뀌면 '판정 고치기' 칸을 새로 그린다 (예전 값이 덮어쓰지 않게)
    base_sign = "|".join(r["안전조치 상태"] for r in rows)
    if st.session_state.get("위험평가_기준", base_sign) != base_sign:
        st.session_state["위험평가_고치기_번호"] = st.session_state.get("위험평가_고치기_번호", 0) + 1
    st.session_state["위험평가_기준"] = base_sign
    generation = st.session_state.get("위험평가_고치기_번호", 0)
    if not rows:
        st.info("AI가 뚜렷한 위험요인을 찾지 못했어요. 작업 내용을 조금 더 자세히 적어 주세요.")
    else:
        to_check = [r for r in rows if r.get("현장 확인 대상")]
        if to_check:
            # 맨 위 "현장에서 확인해 주세요" 목록 (#58 B안)
            with st.container(border=True):
                st.markdown(f"**📋 현장에서 확인해 주세요 ({len(to_check)}건)**")
                st.caption(
                    "사진이나 글로는 안전조치가 있는지 알 수 없었던 큰 위험이에요. 현장에서 보고 답하면 판정이 바로 바뀌어요. "
                    "답하지 않으면 높음(상)과 '확인 필요'로 남아요."
                )

                def save_answer(number: int, key: str) -> None:
                    field_answers()[number] = st.session_state.get(key) or ""

                for r in to_check:
                    key = f"현장확인_{generation}_{r['번호']}"
                    st.markdown(f"**{r['번호']}번** · {r['확인 질문'] or r['내용']}")
                    if r.get("확인 위치"):
                        st.caption(f"확인 위치: {r['확인 위치']} · 위험요인: {r['내용']}")
                    else:
                        st.caption(f"위험요인: {r['내용']}")
                    saved = field_answers().get(r["번호"])
                    st.radio(
                        f"{r['번호']}번 현장 확인 답",
                        FC.ANSWERS,
                        index=FC.ANSWERS.index(saved) if saved in FC.ANSWERS else None,
                        horizontal=True,
                        key=key,
                        label_visibility="collapsed",
                        on_change=save_answer,
                        args=(r["번호"], key),
                    )
            if any(r.get("관련체크리스트_id") for r in rows):
                st.caption("4단계에서 점검한 항목은 그 결과로 안전조치 상태를 정해요 (적합 → 잘 되어 있음, 부적합 → 불충분).")
        elif any(r.get("관련체크리스트_id") for r in rows):
            st.caption("4단계에서 점검한 항목은 그 결과로 안전조치 상태를 정해요 (적합 → 잘 되어 있음, 부적합 → 불충분).")

        table_area = st.container()  # 고친 내용이 위 표에 바로 보이게, 표 자리를 먼저 잡아 둔다

        st.markdown("**판정 고치기**")
        st.caption(
            "AI가 고른 안전조치 상태나 다치면이 현장과 다르면 칸을 눌러 고르세요. 위험성이 표에 따라 바로 바뀌어요. "
            "고쳤다면 '고친 이유'도 한 줄 적어 주세요 (보고서의 판단 이유 뒤에 붙어요)."
        )
        # 고친 값은 따로 적어 둔다: 다른 단계에 갔다 오면 표 칸이 처음 값으로 돌아가서, 그때 다시 채워 넣는다
        saved_edits = st.session_state.setdefault("위험평가_고친값", {})
        editor_key = f"위험평가_고치기_{generation}"
        edited = st.data_editor(
            pd.DataFrame(
                [
                    {
                        "번호": r["번호"],
                        "안전조치 상태": r["안전조치 상태"],
                        "다치면": r["다치면"],
                        "개선 후 안전조치 상태": r["개선 후 안전조치 상태"],
                        "고친 이유": "",
                        "유해·위험요인": r["내용"],
                        **saved_edits.get(r["번호"], {}),
                    }
                    for r in rows
                ]
            ),
            column_config={
                "번호": st.column_config.NumberColumn(disabled=True, width=40),
                "안전조치 상태": st.column_config.SelectboxColumn(options=J.SAFETY_STATES, required=True, width=110),
                "다치면": st.column_config.SelectboxColumn(options=J.SEVERITIES, required=True, width=100),
                "개선 후 안전조치 상태": st.column_config.SelectboxColumn(
                    "개선 후 상태", options=J.SAFETY_STATES, required=True, width=110,
                    help="감소대책을 하면 안전조치 상태가 어떻게 되는지",
                ),
                "고친 이유": st.column_config.TextColumn(width=160, help="판정을 고쳤다면 이유를 한 줄로"),
                "유해·위험요인": st.column_config.TextColumn(disabled=True, width=260),
            },
            hide_index=True,
            width="stretch",
            num_rows="fixed",
            key=editor_key,
        )
        for index, change in (st.session_state.get(editor_key) or {}).get("edited_rows", {}).items():
            saved_edits.setdefault(rows[int(index)]["번호"], {}).update(change)
        final_rows = apply_edits(rows, edited)
        # 6단계 보고서로 넘길 때는 약속한 칸만 (화면용 표시 칸 '판단 이유 고침'은 뺀다)
        st.session_state["위험평가"] = {
            **original,
            "위험요인": [{field: row.get(field) for field in RESULT_FIELDS} for row in final_rows],
        }

        with table_area:
            # 약속한 칸 중 화면용 칸만 골라서, 판정에 색을 넣은 표로 보여준다
            st.html(render_result_table(final_rows, st.session_state.get("위험평가_사진")))
            st.caption(
                "높음(상)은 허용 불가로 바로 개선, 중간(중)은 허용 불가로 7일 이내 개선, "
                "낮음(하)은 허용 가능이에요. 위험성은 안전조치 상태와 다치면으로 정해요 (3단계 판단법)."
            )
            with st.expander("판정 기준 표 보기"):
                st.table(
                    pd.DataFrame(
                        {sev: [J.display_name(J.MATRIX[state][sev]) for state in J.SAFETY_STATES] for sev in J.SEVERITIES},
                        index=pd.Index(J.SAFETY_STATES, name="안전조치 \\ 다치면"),
                    )
                )
                st.caption("출처: 고용노동부 「새로운 위험성평가 안내서」(2023) 3단계 판단법, 우리 팀 판정 기준")
            with st.expander("자세히 보기 (보고서에 들어갈 칸)"):
                detail = pd.DataFrame(final_rows).drop(
                    columns=["관련체크리스트_id", "판단 이유 고침", "현장 확인 대상", "확인 질문", "확인 위치"], errors="ignore"
                )
                detail["관련체크리스트"] = detail["관련체크리스트"].map(lambda ns: ", ".join(f"{n}번" for n in ns or []))
                detail["확인 필요"] = detail["확인 필요"].map(lambda v: "확인 필요" if v else "")
                for col in ["판정", "AI 원안 위험성", "개선 후 위험성"]:
                    detail[col] = detail[col].map(J.display_name)
                st.dataframe(detail, hide_index=True, width="stretch")

        st.divider()
        if st.button("다음: 보고서 다운로드", type="primary", width="stretch"):
            st.switch_page("pages/6_보고서다운로드.py")

# 맨 아래 안내 문구
st.divider()
st.caption("AI 결과는 참고용입니다. 최종 판단은 사업주와 안전 전문가의 확인이 필요합니다.")
