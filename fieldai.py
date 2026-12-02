"""새로 더한 AI 기능 (평가 뒤 현장 앱 + 2·4단계 보조)

모두 원래 앱의 AI 부르는 길(ai/common.call_ai_json)을 그대로 써서, 하루 사용 횟수 제한도 함께 센다.
AI는 '제안'만 하고, 고르는 것·확정하는 것은 사람이 한다.
- 완료 사진 확인: 정한 대책이 고친 뒤 사진에 보이는지
- TBM 번역: 외국인 근로자용 오늘 조심할 것
- 2단계 법령 고르기: 앱의 법령 목록 안에서만 우리 작업에 맞는 조항
- 4단계 사진 점검: 점검 항목의 안전조치가 사진에 보이는지
"""

import io
import json

from ai import tasks as TK
from ai.common import MODEL_NAME, FriendlyError, call_ai_json, handle_ai_error, has_api_key
from ai.laws import article_label, load_laws


class AiProblem(Exception):
    """화면에 그대로 보여 줄 쉬운 안내"""


def _shrink(data: bytes, side: int = 1280) -> bytes:
    from PIL import Image, ImageOps

    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
        img.thumbnail((side, side))
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=85)
        return out.getvalue()
    except Exception:
        return data


def _call(parts: list, instruction: str, schema: dict, task: str, has_photo: bool = False) -> dict:
    if not has_api_key():
        raise AiProblem("AI 열쇠(API 키)가 설정되어 있지 않아요. 관리자에게 알려 주세요.")
    try:
        return call_ai_json(parts, instruction, schema, MODEL_NAME, task=task)
    except FriendlyError as e:
        raise AiProblem(str(e))
    except Exception as e:  # 원인은 서버 기록에만, 화면에는 쉬운 안내
        raise AiProblem(handle_ai_error(e, task, has_photo=has_photo))


def _image(data: bytes):
    from google.genai import types

    return types.Part.from_bytes(data=_shrink(data), mime_type="image/jpeg")


# ---------------- 완료 사진 확인 ----------------
FIX_SCHEMA = {
    "type": "object",
    "properties": {
        "fixed": {"type": "string", "enum": ["고쳐짐", "덜 고쳐짐", "판단 못함"]},
        "sentence": {"type": "string", "description": "고친 뒤 사진에서 보이는 것 한 문장 (예: 받침이 끼워져 있어요)"},
    },
    "required": ["fixed", "sentence"],
}


def fix_check(after: bytes, hazard: str, measure: str, before: bytes | None = None) -> dict:
    parts = []
    if before:
        parts += ["[고치기 전 사진]", _image(before)]
    parts += ["[고친 뒤 사진]", _image(after), f"[위험요인] {hazard}\n[정한 대책] {measure}"]
    instruction = (
        "너는 산업안전 조치 확인을 돕는다. 정한 대책이 '고친 뒤 사진'에 실제로 보이는지만 본다. "
        "사진에서 분명히 보이면 '고쳐짐', 일부만 되었으면 '덜 고쳐짐', 사진으로 알 수 없으면 '판단 못함'. "
        "sentence에는 사진에서 보이는 것을 30자 안팎의 쉬운 한국어 한 문장(~어요 말투)으로 쓴다. 보이지 않는 것을 지어내지 않는다."
    )
    data = _call(parts, instruction, FIX_SCHEMA, "완료사진확인", has_photo=True)
    fixed = data.get("fixed") if data.get("fixed") in ("고쳐짐", "덜 고쳐짐", "판단 못함") else "판단 못함"
    return {"fixed": fixed, "sentence": str(data.get("sentence") or "").strip()[:120]}


# ---------------- TBM 번역 ----------------
LANGS = {"en": "영어", "vi": "베트남어", "zh": "중국어", "th": "태국어", "uz": "우즈베크어",
         "ne": "네팔어", "km": "크메르어", "id": "인도네시아어"}
TRANSLATE_SCHEMA = {
    "type": "object",
    "properties": {"texts": {"type": "array", "items": {"type": "string"}}},
    "required": ["texts"],
}


def translate(texts: list[str], lang: str) -> list[str]:
    texts = [str(t)[:400] for t in texts][:30]
    if not texts:
        return []
    instruction = (
        f"아래 안전 관련 문장들을 {LANGS[lang]}로 번역한다. 현장 근로자가 바로 알아듣게 짧고 쉬운 말로 쓴다. "
        "숫자·단위·고유명사는 그대로 둔다. 문장 수와 순서를 그대로 지켜 texts 배열로 돌려준다."
    )
    data = _call([json.dumps(texts, ensure_ascii=False)], instruction, TRANSLATE_SCHEMA, "번역")
    out = [str(t) for t in data.get("texts") or []]
    if len(out) != len(texts):
        raise AiProblem("번역 결과가 문장 수와 맞지 않아요. 한 번 더 눌러 주세요.")
    return out


# ---------------- 2단계: 법령 고르기 ----------------
PICK_SCHEMA = {
    "type": "object",
    "properties": {
        "picks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "no": {"type": "integer", "description": "[조항 목록]의 번호"},
                    "task": {"type": "string", "description": "이 조항과 관련된 작업 이름 (주요 작업 중 하나)"},
                    "why": {"type": "string", "description": "왜 관련 있는지 25자 안팎 한 문장"},
                },
                "required": ["no", "task", "why"],
            },
        }
    },
    "required": ["picks"],
}


def pick_laws(site: dict) -> list[dict]:
    """우리 작업(하는 일·설비·물질까지)에 맞는 조항을 앱 법령 목록(설정/법령.json) 안에서만 고른다. 조문은 만들지 않는다."""
    industry = site.get("업종")
    rows = load_laws()["업종별"].get(industry, [])
    labels = [article_label(r) for r in rows]
    if not labels:
        return []
    listing = "\n".join(
        f"{i}. {article_label(r)} - {r.get('주요작업', '')}: {r.get('사진판단포인트', '')}" for i, r in enumerate(rows, start=1)
    )
    tasks = "\n".join(f"- {t}" for t in TK.task_lines(site))
    instruction = (
        "너는 산업안전보건 법령 안내를 돕는다. [주요 작업]을 하는 사업장에 해당하는 조항을 [조항 목록]에서만 고른다. "
        "목록에 없는 조항이나 조문 내용을 지어내지 않는다. 작업의 하는 일·설비·물질을 보고 실제로 해당하는 것만 고르고, "
        "애매하면 고르지 않는다. why는 그 작업의 어떤 위험 때문에 해당하는지 쉬운 말 한 문장으로 쓴다."
    )
    prompt = f"[업종] {industry}\n[주요 작업]\n{tasks}\n\n[조항 목록]\n{listing}"
    data = _call([prompt], instruction, PICK_SCHEMA, "법령고르기")
    picks, seen = [], set()
    for p in data.get("picks") or []:
        try:
            no = int(p.get("no"))
        except (TypeError, ValueError):
            continue
        if 1 <= no <= len(labels) and labels[no - 1] not in seen:
            seen.add(labels[no - 1])
            picks.append({"label": labels[no - 1], "task": str(p.get("task") or "")[:40], "why": str(p.get("why") or "")[:80]})
    return picks


# ---------------- 4단계: 사진으로 점검 ----------------
CHECK_PHOTO_SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string", "enum": ["있음", "없음", "모름"], "description": "점검 항목의 안전조치가 사진에 보이는지"},
        "sentence": {"type": "string", "description": "사진에서 보이는 것 한 문장 (~어요 말투, 30자 안팎)"},
    },
    "required": ["answer", "sentence"],
}


def check_photo(photo: bytes, item: str) -> dict:
    instruction = (
        "너는 산업안전 현장 점검을 돕는다. [점검 항목]이 묻는 안전조치가 사진에서 분명히 보이면 '있음', "
        "분명히 없거나 잘못되어 있으면 '없음', 사진으로 판단할 수 없으면 '모름'을 고른다. 확실하지 않으면 '모름'. "
        "sentence에는 판단 근거가 된 사진 속 모습을 쉬운 한국어 한 문장으로 쓴다. 보이지 않는 것을 지어내지 않는다."
    )
    data = _call([_image(photo), f"[점검 항목] {item[:200]}"], instruction, CHECK_PHOTO_SCHEMA, "점검사진", has_photo=True)
    answer = data.get("answer") if data.get("answer") in ("있음", "없음", "모름") else "모름"
    return {"answer": answer, "sentence": str(data.get("sentence") or "").strip()[:120]}
