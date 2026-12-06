"""Stage 1: Deterministic extraction of trade & compliance context (zero LLM calls)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from ..repositories import content as repo
from ..schemas.decision_assistant import (
    ConditionSource,
    DecisionConditionsInput,
    DecisionMode,
    KnownConditionItem,
)

STATIC_COUNTRY_NAMES: dict[str, str] = {
    "CN": "中国",
    "KE": "肯尼亚",
    "UG": "乌干达",
    "NG": "尼日利亚",
    "TZ": "坦桑尼亚",
    "GH": "加纳",
    "ZA": "南非",
    "ET": "埃塞俄比亚",
    "RW": "卢旺达",
    "EG": "埃及",
    "MA": "摩洛哥",
    "CI": "科特迪瓦",
    "SN": "塞内加尔",
    "CM": "喀麦隆",
    "ZM": "赞比亚",
    "CD": "刚果（金）",
    "DJ": "吉布提",
    "AO": "安哥拉",
    "MZ": "莫桑比克",
    "DZ": "阿尔及利亚",
    "TN": "突尼斯",
    "SD": "苏丹",
    "LR": "利比里亚",
    "BI": "布隆迪",
    "MW": "马拉维",
    "ZW": "津巴布韦",
    "BW": "博茨瓦纳",
    "NA": "纳米比亚",
    "TG": "多哥",
    "BJ": "贝宁",
}

# Longest aliases first where prefixes overlap.
COUNTRY_ALIASES: list[tuple[str, str]] = [
    ("肯尼亚", "KE"),
    ("乌干达", "UG"),
    ("尼日利亚", "NG"),
    ("坦桑尼亚", "TZ"),
    ("加纳", "GH"),
    ("南非", "ZA"),
    ("埃塞俄比亚", "ET"),
    ("埃塞", "ET"),
    ("卢旺达", "RW"),
    ("埃及", "EG"),
    ("摩洛哥", "MA"),
    ("科特迪瓦", "CI"),
    ("塞内加尔", "SN"),
    ("喀麦隆", "CM"),
    ("赞比亚", "ZM"),
    ("刚果（金）", "CD"),
    ("刚果(金)", "CD"),
    ("刚果金", "CD"),
    ("吉布提", "DJ"),
    ("安哥拉", "AO"),
    ("莫桑比克", "MZ"),
    ("阿尔及利亚", "DZ"),
    ("突尼斯", "TN"),
    ("苏丹", "SD"),
    ("利比里亚", "LR"),
    ("布隆迪", "BI"),
    ("马拉维", "MW"),
    ("津巴布韦", "ZW"),
    ("博茨瓦纳", "BW"),
    ("纳米比亚", "NA"),
    ("多哥", "TG"),
    ("贝宁", "BJ"),
    ("中国", "CN"),
    ("kenya", "KE"),
    ("uganda", "UG"),
    ("nigeria", "NG"),
    ("tanzania", "TZ"),
    ("ghana", "GH"),
    ("south africa", "ZA"),
    ("ethiopia", "ET"),
    ("rwanda", "RW"),
    ("egypt", "EG"),
    ("morocco", "MA"),
    ("ivory coast", "CI"),
    ("cote d'ivoire", "CI"),
    ("senegal", "SN"),
    ("cameroon", "CM"),
    ("zambia", "ZM"),
    ("djibouti", "DJ"),
    ("angola", "AO"),
    ("mozambique", "MZ"),
    ("algeria", "DZ"),
    ("china", "CN"),
]

# Port alias -> (canonical_port_name, port_country_code)
PORT_ALIASES: list[tuple[str, str, str]] = [
    ("蒙巴萨港", "Mombasa", "KE"),
    ("蒙巴萨", "Mombasa", "KE"),
    ("mombasa", "Mombasa", "KE"),
    ("拉各斯港", "Lagos/Apapa", "NG"),
    ("拉各斯", "Lagos/Apapa", "NG"),
    ("阿帕帕港", "Lagos/Apapa", "NG"),
    ("阿帕帕", "Lagos/Apapa", "NG"),
    ("tin can", "Lagos/Apapa", "NG"),
    ("tincan", "Lagos/Apapa", "NG"),
    ("apapa", "Lagos/Apapa", "NG"),
    ("lagos", "Lagos/Apapa", "NG"),
    ("达累斯萨拉姆港", "Dar es Salaam", "TZ"),
    ("达累斯萨拉姆", "Dar es Salaam", "TZ"),
    ("达港", "Dar es Salaam", "TZ"),
    ("dar es salaam", "Dar es Salaam", "TZ"),
    ("特马港", "Tema", "GH"),
    ("特马", "Tema", "GH"),
    ("tema", "Tema", "GH"),
    ("塔科拉迪港", "Takoradi", "GH"),
    ("塔科拉迪", "Takoradi", "GH"),
    ("takoradi", "Takoradi", "GH"),
    ("德班港", "Durban", "ZA"),
    ("德班", "Durban", "ZA"),
    ("durban", "Durban", "ZA"),
    ("吉布提港", "Djibouti", "DJ"),
    ("阿比让港", "Abidjan", "CI"),
    ("阿比让", "Abidjan", "CI"),
    ("abidjan", "Abidjan", "CI"),
    ("达喀尔港", "Dakar", "SN"),
    ("达喀尔", "Dakar", "SN"),
    ("dakar", "Dakar", "SN"),
    ("蒙罗维亚港", "Monrovia", "LR"),
    ("蒙罗维亚", "Monrovia", "LR"),
    ("monrovia", "Monrovia", "LR"),
]

# Inland city alias -> (canonical_city_name, country_code)
INLAND_CITY_ALIASES: list[tuple[str, str, str]] = [
    ("坎帕拉", "Kampala", "UG"),
    ("kampala", "Kampala", "UG"),
    ("内罗毕", "Nairobi", "KE"),
    ("nairobi", "Nairobi", "KE"),
    ("基加利", "Kigali", "RW"),
    ("kigali", "Kigali", "RW"),
    ("阿布贾", "Abuja", "NG"),
    ("abuja", "Abuja", "NG"),
    ("多多马", "Dodoma", "TZ"),
    ("dodoma", "Dodoma", "TZ"),
    ("阿鲁沙", "Arusha", "TZ"),
    ("arusha", "Arusha", "TZ"),
    ("阿克拉", "Accra", "GH"),
    ("accra", "Accra", "GH"),
    ("库马西", "Kumasi", "GH"),
    ("kumasi", "Kumasi", "GH"),
    ("亚的斯亚贝巴", "Addis Ababa", "ET"),
    ("addis ababa", "Addis Ababa", "ET"),
    ("约翰内斯堡", "Johannesburg", "ZA"),
    ("johannesburg", "Johannesburg", "ZA"),
    ("卢萨卡", "Lusaka", "ZM"),
    ("lusaka", "Lusaka", "ZM"),
]

PRODUCT_ALIASES: list[tuple[str, str]] = [
    ("陶瓷砖", "陶瓷砖"),
    ("瓷砖", "瓷砖"),
    ("卫浴", "卫浴洁具"),
    ("洁具", "卫浴洁具"),
    ("马桶", "卫浴洁具"),
    ("水龙头", "五金卫浴"),
    ("水泥", "水泥"),
    ("熟料", "水泥熟料"),
    ("螺纹钢", "螺纹钢"),
    ("钢筋", "钢筋"),
    ("钢材", "钢材"),
    ("型钢", "型钢"),
    ("铝合金", "铝合金型材"),
    ("铝材", "铝材"),
    ("浮法玻璃", "玻璃"),
    ("玻璃", "玻璃"),
    ("电线电缆", "电线电缆"),
    ("电缆", "电缆"),
    ("电线", "电线"),
    ("灯具", "灯具"),
    ("pvc管", "PVC管材"),
    ("ppr管", "PPR管材"),
    ("管材", "管材"),
    ("防水材料", "防水材料"),
    ("涂料", "涂料"),
    ("油漆", "油漆涂料"),
    ("木地板", "木地板"),
    ("胶合板", "胶合板"),
    ("板材", "板材"),
    ("门窗", "门窗"),
    ("紧固件", "五金紧固件"),
    ("五金", "五金建材"),
    ("太阳能板", "光伏组件"),
    ("光伏", "光伏建材"),
    ("大理石", "石材"),
    ("石材", "石材"),
    ("building materials", "建材"),
    ("建筑材料", "建材"),
    ("建材", "建材"),
]

SHIPMENT_STAGE_LABELS: dict[str, str] = {
    "before_shipment": "装船前 (before_shipment)",
    "in_transit": "运输在途 (in_transit)",
    "at_port_or_clearance": "到港/清关阶段 (at_port_or_clearance)",
    "planning": "前期评估/备货阶段 (planning)",
}

CERTIFICATE_STATUS_LABELS: dict[str, str] = {
    "missing_or_deferred": "尚未取得证书 / 拟到港后补证",
    "obtained": "已取得装运前证书",
    "in_progress": "证书办理/检验进行中",
    "exempt_claimed": "拟申请/主张豁免",
}

_SHIPMENT_STAGE_RULES: list[tuple[str, tuple[str, ...]]] = [
    (
        "before_shipment",
        (
            "先装船",
            "安排装船",
            "让货代装船",
            "装船前",
            "装运前",
            "发货前",
            "出运前",
            "未装船",
            "待装船",
            "还没装船",
            "准备订舱",
            "before shipment",
            "pre-shipment",
        ),
    ),
    ("in_transit", ("在途", "已装船", "已开船", "已经发运", "海运途中", "in transit")),
    ("at_port_or_clearance", ("到港", "清关", "扣关", "查验", "提货", "清关代理")),
    ("planning", ("准备出口", "报价", "接单", "备货", "打算出口", "计划出口")),
]

_CERT_STATUS_RULES: list[tuple[str, tuple[str, ...]]] = [
    (
        "missing_or_deferred",
        (
            "到港再补证",
            "到港补证",
            "后补证",
            "补办",
            "没办",
            "未办理",
            "未取得",
            "还没有证",
            "无证",
            "缺证",
            "没有coc",
            "没有soncap",
            "无coc",
            "无soncap",
        ),
    ),
    ("obtained", ("已取得", "已有coc", "已有证书", "已办好", "已拿到", "已获证")),
    ("in_progress", ("办理中", "申请中", "待出证", "正在检验")),
    ("exempt_claimed", ("豁免", "免检", "不用办", "不适用pvoc")),
]

_REALTIME_INTENTS: list[tuple[str, tuple[str, ...]]] = [
    (
        "port_congestion",
        (
            "堵不堵",
            "堵港",
            "拥堵",
            "塞港",
            "压港",
            "等泊",
            "改港",
            "跳港",
            "实时港况",
            "港口排队",
            "排港",
            "延误",
            "port congestion",
            "congested",
            "delay",
            "delays",
            "reroute",
        ),
    ),
    ("live_weather", ("实时天气", "天气", "台风", "风浪", "气象预警", "海况", "weather")),
    (
        "vessel_tracking",
        ("船位", "ais", "船到哪", "开船了吗", "实时船期", "船期", "到港时间", "vessel tracking"),
    ),
    (
        "freight_forecast",
        ("运价预测", "海运费涨跌", "下周运价", "运费涨", "运费上涨", "运价", "freight forecast", "freight rate"),
    ),
]


def _cue_present(q_low: str, cue: str) -> bool:
    """ASCII cues match whole words only (avoid "ais" in "raise"); CJK cues match as substrings."""
    if cue.isascii():
        return re.search(rf"(?<![a-z0-9]){re.escape(cue)}(?![a-z0-9])", q_low) is not None
    return cue in q_low

_COMPLIANCE_INTENT_CUES: tuple[str, ...] = (
    "pvoc",
    "soncap",
    "coc",
    "coa",
    "idf",
    "form m",
    "paar",
    "清关",
    "关税",
    "增值税",
    "检验",
    "认证",
    "补证",
    "装船前",
    "装运前",
    "标准",
    "单证",
    "费用",
    "周期",
    "合规",
    "监管",
    "强制",
    "合格评定",
)

_ORIGIN_PATTERNS = (
    re.compile(r"从\s*中国"),
    re.compile(r"中国\s*(?:出口|发货|发运|起运|供应)"),
    re.compile(r"国内\s*(?:出口|发货|发运)"),
    re.compile(r"\bfrom\s+china\b", re.IGNORECASE),
)

_TRANSIT_CLAUSE_ZH = re.compile(
    r"(?:经|经过|通过|走)\s*([^，。；！？\s]{1,24}?)(?:港|口岸)?(?:过境|转运|中转)?(?:到|至|去|往|发往|运往|进入|在)\s*([^，。；！？\s]{1,24})"
)
_TRANSIT_CLAUSE_EN = re.compile(
    r"\bvia\s+([A-Za-z][A-Za-z\s]{1,24}?)\s+to\s+([A-Za-z][A-Za-z\s]{1,24}?)(?:[,.!?;]|$)",
    re.IGNORECASE,
)
_HS_RE = re.compile(r"(?:HS|hs|税则号|海关编码)[\s:：#]*(\d{4}(?:\.\d{2,4})?(?:\d{2,6})?)")
_TRANSIT_PREFIX_RE = re.compile(r"(?:经|经过|通过|过境|中转|转运)\s*$")
_PORT_TRANSIT_PREFIX_RE = re.compile(r"(?:经|经过|通过|走|过境|中转|转运)\s*$")
_TRANSIT_SUFFIX_SEARCH_RE = re.compile(r"过境|中转|转运|港过境")
_CLAUSE_BOUNDARY_CHARS = frozenset("，,。；;！？!?\n")
_TRANSIT_SUFFIX_BOUNDARY_WORDS: tuple[str, ...] = (
    "从",
    "去",
    "到",
    "至",
    "往",
    "发往",
    "运往",
    "最终",
    "走",
    "经",
    "通过",
    "、",
    "和",
    "与",
)
_EXPLICIT_DEST_CUES: tuple[str, ...] = (
    "最终去",
    "最终目的",
    "最终清关",
    "最终运往",
    "最终进口国",
    "运往",
    "发往",
    "目的地",
    "final destination",
    "destined for",
    # 二程/转运去向：“到肯尼亚蒙巴萨，然后转去卢旺达”中后者才是最终进口国
    "转去",
    "转到",
    "转至",
    "转往",
    "转运至",
    "转运到",
    "再转",
    "然后去",
    "然后到",
    "然后运到",
    "再运往",
    "再运到",
    "最终到",
    "最后到",
    "最后去",
    "onward to",
    "then to",
)

# 否定去向：“不是去肯尼亚，是去乌干达” 中的肯尼亚不能当作最终进口国
_NEGATED_DEST_RE = re.compile(
    r"(?:不是|并非|而非|而不是|不去|不到|不在|不发|不运|not)\s*(?:去|到|至|运往|发往|在|to)?\s*$",
    re.IGNORECASE,
)
# 并列择一：“肯尼亚还是乌干达” 说明最终进口国尚未确定
_ALTERNATIVE_SEP_RE = re.compile(r"^\s*(?:还是|或者|或是|或|抑或|/|or)\s*$", re.IGNORECASE)


@dataclass
class ExtractedContext:
    mode: DecisionMode
    destination_country: str | None
    compare_countries: list[str]
    transit_port: str | None
    transit_country: str | None
    origin_country: str | None
    product: str | None
    shipment_stage: str | None
    hs_code: str | None
    certificate_status: str | None
    out_of_scope_realtime: bool
    realtime_reasons: list[str]
    has_compliance_intent: bool
    country_names: dict[str, str]
    known_conditions: list[KnownConditionItem] = field(default_factory=list)
    topic_probes: list[str] = field(default_factory=list)

    def country_display(self, code: str) -> str:
        name = self.country_names.get(code, code)
        return f"{name} ({code})" if name != code else code


def _find_alias_matches(
    text: str,
    aliases: list[tuple[str, str]],
) -> list[tuple[int, int, str]]:
    """Find ordered non-overlapping alias matches in text."""
    lowered = text.lower()
    occupied: list[tuple[int, int]] = []
    matches: list[tuple[int, int, str]] = []
    for alias, code in sorted(aliases, key=lambda item: -len(item[0])):
        alias_low = alias.lower()
        is_ascii = alias.isascii()
        start = 0
        while True:
            idx = lowered.find(alias_low, start)
            if idx == -1:
                break
            end = idx + len(alias_low)
            start = idx + 1
            if is_ascii:
                if idx > 0 and lowered[idx - 1].isalnum():
                    continue
                if end < len(lowered) and lowered[end].isalnum():
                    continue
            if any(not (end <= s or idx >= e) for s, e in occupied):
                continue
            occupied.append((idx, end))
            matches.append((idx, end, code))
    matches.sort(key=lambda item: item[0])
    return matches


def _find_port_matches(text: str) -> list[tuple[int, int, str, str]]:
    lowered = text.lower()
    occupied: list[tuple[int, int]] = []
    matches: list[tuple[int, int, str, str]] = []
    for alias, canonical, country_code in sorted(PORT_ALIASES, key=lambda item: -len(item[0])):
        alias_low = alias.lower()
        is_ascii = alias.isascii()
        start = 0
        while True:
            idx = lowered.find(alias_low, start)
            if idx == -1:
                break
            end = idx + len(alias_low)
            start = idx + 1
            if is_ascii:
                if idx > 0 and lowered[idx - 1].isalnum():
                    continue
                if end < len(lowered) and lowered[end].isalnum():
                    continue
            if any(not (end <= s or idx >= e) for s, e in occupied):
                continue
            occupied.append((idx, end))
            matches.append((idx, end, canonical, country_code))
    matches.sort(key=lambda item: item[0])
    return matches


def _find_inland_city_matches(text: str) -> list[tuple[int, int, str, str]]:
    lowered = text.lower()
    occupied: list[tuple[int, int]] = []
    matches: list[tuple[int, int, str, str]] = []
    for alias, canonical, country_code in sorted(INLAND_CITY_ALIASES, key=lambda item: -len(item[0])):
        alias_low = alias.lower()
        is_ascii = alias.isascii()
        start = 0
        while True:
            idx = lowered.find(alias_low, start)
            if idx == -1:
                break
            end = idx + len(alias_low)
            start = idx + 1
            if is_ascii:
                if idx > 0 and lowered[idx - 1].isalnum():
                    continue
                if end < len(lowered) and lowered[end].isalnum():
                    continue
            if any(not (end <= s or idx >= e) for s, e in occupied):
                continue
            occupied.append((idx, end))
            matches.append((idx, end, canonical, country_code))
    matches.sort(key=lambda item: item[0])
    return matches


def _resolve_fragment_country(
    fragment: str,
    country_aliases: list[tuple[str, str]],
    known_codes: set[str],
) -> tuple[str | None, str | None]:
    """Return (country_code, port_name_if_port) from a short clause fragment."""
    ports = _find_port_matches(fragment)
    if ports:
        _, _, port_name, port_country = ports[0]
        return port_country, port_name
    cities = _find_inland_city_matches(fragment)
    if cities:
        return cities[0][3], None
    countries = _find_alias_matches(fragment, country_aliases)
    if countries:
        return countries[0][2], None
    for code_match in re.finditer(r"(?<![A-Za-z0-9])([A-Z]{2})(?![A-Za-z0-9])", fragment):
        code = code_match.group(1)
        if code in known_codes and code != "CN":
            return code, None
    return None, None


def _resolve_port_country(port_name: str | None) -> str | None:
    if not port_name:
        return None
    matches = _find_port_matches(port_name)
    if matches:
        return matches[0][3]
    return None


def _build_topic_probes(
    question: str,
    product: str | None,
    shipment_stage: str | None,
    certificate_status: str | None,
) -> list[str]:
    lowered = question.lower()
    probes: list[str] = []
    candidate_probes = [
        ("pvoc", "pvoc"),
        ("soncap", "soncap"),
        ("coc", "coc"),
        ("coa", "coa"),
        ("idf", "idf"),
        ("form m", "form m"),
        ("paar", "paar"),
        ("icc", "icc"),
        ("清关", "清关"),
        ("关税", "关税"),
        ("检验", "检验"),
        ("认证", "认证"),
        ("标准", "标准"),
        ("费用", "费用"),
        ("装运前", "装运前"),
        ("装船前", "装运前"),
        ("补证", "装运前"),
        ("建材", "建材"),
    ]
    for cue, probe in candidate_probes:
        if cue in lowered and probe not in probes:
            probes.append(probe)
    if shipment_stage == "before_shipment" and "装运前" not in probes:
        probes.append("装运前")
    if certificate_status == "missing_or_deferred" and "coc" not in probes:
        probes.append("coc")
    if product and "建材" not in probes:
        probes.append("建材")
    return probes[:5]


def _clause_bounds(text: str, start: int, end: int) -> tuple[int, int]:
    c_start = start
    while c_start > 0 and text[c_start - 1] not in _CLAUSE_BOUNDARY_CHARS:
        c_start -= 1
    c_end = end
    while c_end < len(text) and text[c_end] not in _CLAUSE_BOUNDARY_CHARS:
        c_end += 1
    return c_start, c_end


def _has_transit_cue_around(
    text: str,
    start: int,
    end: int,
    *,
    allow_zou_prefix: bool = False,
) -> bool:
    c_start, c_end = _clause_bounds(text, start, end)
    before_near = text[max(c_start, start - 6) : start]
    prefix_re = _PORT_TRANSIT_PREFIX_RE if allow_zou_prefix else _TRANSIT_PREFIX_RE
    if prefix_re.search(before_near):
        return True
    if re.search(r"\bvia\s+$", before_near, re.IGNORECASE):
        return True
    after_in_clause = text[end:c_end]
    if re.match(r"^\s+transit\b", after_in_clause, re.IGNORECASE):
        return True
    m = _TRANSIT_SUFFIX_SEARCH_RE.search(after_in_clause)
    if m and m.start() <= 12:
        gap = after_in_clause[: m.start()]
        if not any(sep in gap for sep in _TRANSIT_SUFFIX_BOUNDARY_WORDS):
            return True
    return False


def _has_explicit_dest_cue(text: str, start: int, end: int) -> bool:
    c_start, _ = _clause_bounds(text, start, end)
    before_near = text[max(c_start, start - 10) : start].lower()
    return any(cue in before_near for cue in _EXPLICIT_DEST_CUES)


def _is_negated_dest(text: str, start: int, end: int) -> bool:
    c_start, _ = _clause_bounds(text, start, end)
    return _NEGATED_DEST_RE.search(text[max(c_start, start - 8) : start]) is not None


def _select_transit_port(
    question: str,
    port_matches: list[tuple[int, int, str, str]],
    rule_dest_country: str | None,
) -> tuple[str, str]:
    best = port_matches[0]
    best_rank: tuple[int, int] | None = None
    for idx, (p_start, p_end, port_name, port_country) in enumerate(port_matches):
        is_transit = _has_transit_cue_around(question, p_start, p_end, allow_zou_prefix=True)
        diff_country = rule_dest_country is not None and port_country != rule_dest_country
        if is_transit and diff_country:
            tier = 0
        elif is_transit:
            tier = 1
        elif diff_country:
            tier = 2
        else:
            tier = 3
        rank = (tier, idx)
        if best_rank is None or rank < best_rank:
            best_rank = rank
            best = (p_start, p_end, port_name, port_country)
    return best[2], best[3]


def extract_context(
    session: Session,
    question: str,
    conditions: DecisionConditionsInput,
    mode: DecisionMode = "single",
) -> ExtractedContext:
    """Deterministically extract trade & compliance context from request + DB countries."""
    db_countries = repo.list_countries(session)
    country_names: dict[str, str] = dict(STATIC_COUNTRY_NAMES)
    dynamic_aliases: list[tuple[str, str]] = list(COUNTRY_ALIASES)
    for row in db_countries:
        code = row.code.upper()
        country_names[code] = row.name
        dynamic_aliases.append((row.name, code))
    known_codes = set(country_names.keys())

    # 1. Real-time / out-of-scope boundary detection
    q_low = question.lower()
    realtime_reasons: list[str] = []
    for reason_key, cues in _REALTIME_INTENTS:
        if any(_cue_present(q_low, cue) for cue in cues):
            realtime_reasons.append(reason_key)
    has_compliance_intent = any(_cue_present(q_low, cue) for cue in _COMPLIANCE_INTENT_CUES)
    out_of_scope_realtime = bool(realtime_reasons) and not has_compliance_intent

    # 2. Origin country
    origin_country: str | None = conditions.origin_country
    origin_source: ConditionSource | None = "user" if origin_country else None
    if origin_country is None:
        if any(pattern.search(question) for pattern in _ORIGIN_PATTERNS):
            origin_country = "CN"
            origin_source = "rule"

    # 3. Rule-based geographic extraction (ports vs transit vs destination)
    rule_transit_port: str | None = None
    rule_port_country: str | None = None
    rule_dest_country: str | None = None
    rule_compare_countries: list[str] = []

    # First check explicit transit -> destination clauses
    clause_match = _TRANSIT_CLAUSE_ZH.search(question) or _TRANSIT_CLAUSE_EN.search(question)
    if clause_match:
        frag_from, frag_to = clause_match.group(1), clause_match.group(2)
        from_country, from_port = _resolve_fragment_country(frag_from, dynamic_aliases, known_codes)
        to_country, _ = _resolve_fragment_country(frag_to, dynamic_aliases, known_codes)
        if from_port:
            rule_transit_port = from_port
            rule_port_country = from_country
        elif from_country and from_country != origin_country:
            rule_port_country = from_country
        if to_country and to_country != origin_country:
            rule_dest_country = to_country

    # Scan all port, inland city, and country mentions
    port_matches = _find_port_matches(question)
    city_matches = _find_inland_city_matches(question)
    country_matches = _find_alias_matches(question, dynamic_aliases)
    iso_matches: list[tuple[int, int, str]] = []
    for m in re.finditer(r"(?<![A-Za-z0-9])([A-Z]{2})(?![A-Za-z0-9])", question):
        code = m.group(1)
        if code in known_codes and code != origin_country and code != "CN":
            iso_matches.append((m.start(), m.end(), code))

    ordered_dest_mentions: list[tuple[int, int, str]] = []
    mention_spans: list[tuple[int, int, str]] = []
    for start, end, _city_name, c_code in city_matches:
        if c_code != origin_country and c_code != "CN":
            if _is_negated_dest(question, start, end):
                continue
            prio = 0 if _has_explicit_dest_cue(question, start, end) else 1
            ordered_dest_mentions.append((prio, start, c_code))
            mention_spans.append((start, end, c_code))
    for start, end, c_code in country_matches + iso_matches:
        if c_code == origin_country or c_code == "CN":
            continue
        # Skip country match if it sits inside a matched port span or has a transit cue before/after it
        in_port_span = any(p_s <= start and end <= p_e for p_s, p_e, _, _ in port_matches)
        if in_port_span:
            continue
        if _has_transit_cue_around(question, start, end):
            # Remember transit country when the user writes "经肯尼亚..." or "从肯尼亚蒙巴萨港过境"
            if rule_port_country is None:
                rule_port_country = c_code
            continue
        if _is_negated_dest(question, start, end):
            continue
        prio = 0 if _has_explicit_dest_cue(question, start, end) else 1
        ordered_dest_mentions.append((prio, start, c_code))
        mention_spans.append((start, end, c_code))

    # 两个不同国家以“还是/或”并列且都没有明确去向标记时，最终进口国视为未定，交给澄清流程。
    ambiguous_dest = False
    if mode != "compare" and rule_dest_country is None and not any(prio == 0 for prio, _, _ in ordered_dest_mentions):
        spans = sorted(mention_spans)
        for (a_s, a_e, a_code), (b_s, _b_e, b_code) in zip(spans, spans[1:]):
            if a_code != b_code and _ALTERNATIVE_SEP_RE.match(question[a_e:b_s]):
                ambiguous_dest = True
                break

    text_order_mentions = sorted(ordered_dest_mentions, key=lambda item: item[1])
    distinct_dest_codes: list[str] = []
    for _, _, c_code in text_order_mentions:
        if c_code not in distinct_dest_codes:
            distinct_dest_codes.append(c_code)

    if ambiguous_dest:
        rule_dest_country = None
    elif rule_dest_country is None and ordered_dest_mentions:
        prioritized = min(ordered_dest_mentions, key=lambda item: (item[0], item[1]))
        rule_dest_country = prioritized[2]

    if not rule_transit_port and port_matches:
        rule_transit_port, selected_port_country = _select_transit_port(
            question, port_matches, rule_dest_country
        )
        if rule_port_country is None or selected_port_country != rule_dest_country:
            rule_port_country = selected_port_country

    if mode == "compare":
        if len(distinct_dest_codes) >= 2:
            rule_compare_countries = distinct_dest_codes[:2]
        elif rule_dest_country and len(distinct_dest_codes) == 1:
            rule_compare_countries = [rule_dest_country]

    # 4. Merge user conditions (user ALWAYS wins over rule)
    dest_country: str | None = conditions.destination_country
    dest_source: ConditionSource | None = "user" if dest_country else None
    if dest_country is None and mode != "compare":
        dest_country = rule_dest_country
        if dest_country is not None:
            dest_source = "rule"

    compare_countries: list[str] = list(conditions.compare_countries)
    compare_source: ConditionSource | None = "user" if compare_countries else None
    if not compare_countries and mode == "compare" and len(rule_compare_countries) == 2:
        compare_countries = rule_compare_countries
        compare_source = "rule"

    transit_port: str | None = conditions.transit_port
    transit_port_source: ConditionSource | None = "user" if transit_port else None
    if transit_port is None and rule_transit_port is not None:
        transit_port = rule_transit_port
        transit_port_source = "rule"

    effective_port_country = _resolve_port_country(transit_port) or rule_port_country
    transit_country: str | None = None
    if effective_port_country:
        if dest_country is None or dest_country != effective_port_country:
            transit_country = effective_port_country

    # 5. Product, HS code, shipment stage, certificate status
    product: str | None = conditions.product
    product_source: ConditionSource | None = "user" if product else None
    if product is None:
        for alias, canonical_product in PRODUCT_ALIASES:
            if alias in q_low:
                product = canonical_product
                product_source = "rule"
                break

    hs_code: str | None = conditions.hs_code
    hs_source: ConditionSource | None = "user" if hs_code else None
    if hs_code is None:
        hs_match = _HS_RE.search(question)
        if hs_match:
            hs_code = hs_match.group(1)
            hs_source = "rule"

    shipment_stage: str | None = conditions.shipment_stage
    stage_source: ConditionSource | None = "user" if shipment_stage else None
    if shipment_stage is None:
        for stage_key, cues in _SHIPMENT_STAGE_RULES:
            if any(cue in q_low for cue in cues):
                shipment_stage = stage_key
                stage_source = "rule"
                break

    certificate_status: str | None = conditions.certificate_status
    cert_source: ConditionSource | None = "user" if certificate_status else None
    if certificate_status is None:
        for cert_key, cues in _CERT_STATUS_RULES:
            if any(cue in q_low for cue in cues):
                certificate_status = cert_key
                cert_source = "rule"
                break

    # 6. Build known_conditions list
    known_conditions: list[KnownConditionItem] = []

    def _c_display(code: str) -> str:
        name = country_names.get(code, code)
        return f"{name} ({code})" if name != code else code

    if dest_country and dest_source:
        known_conditions.append(
            KnownConditionItem(
                key="destination_country",
                label="最终进口国",
                value=_c_display(dest_country),
                source=dest_source,
            )
        )
    if compare_countries and compare_source:
        known_conditions.append(
            KnownConditionItem(
                key="compare_countries",
                label="对比国家",
                value=" vs ".join(_c_display(c) for c in compare_countries),
                source=compare_source,
            )
        )
    if origin_country and origin_source:
        known_conditions.append(
            KnownConditionItem(
                key="origin_country",
                label="出口/供应国",
                value=_c_display(origin_country),
                source=origin_source,
            )
        )
    if transit_port and transit_port_source:
        port_val = (
            f"{transit_port} ({_c_display(effective_port_country)})"
            if effective_port_country
            else transit_port
        )
        known_conditions.append(
            KnownConditionItem(
                key="transit_port",
                label="交货/过境港",
                value=port_val,
                source=transit_port_source,
            )
        )
    if transit_country and dest_country and transit_country != dest_country:
        known_conditions.append(
            KnownConditionItem(
                key="transit_country",
                label="过境国家",
                value=_c_display(transit_country),
                source="rule" if transit_port_source != "user" else "user",
            )
        )
    if product and product_source:
        known_conditions.append(
            KnownConditionItem(
                key="product",
                label="出口产品",
                value=product,
                source=product_source,
            )
        )
    if hs_code and hs_source:
        known_conditions.append(
            KnownConditionItem(
                key="hs_code",
                label="HS 编码",
                value=hs_code,
                source=hs_source,
            )
        )
    if shipment_stage and stage_source:
        known_conditions.append(
            KnownConditionItem(
                key="shipment_stage",
                label="出货阶段",
                value=SHIPMENT_STAGE_LABELS.get(shipment_stage, shipment_stage),
                source=stage_source,
            )
        )
    if certificate_status and cert_source:
        known_conditions.append(
            KnownConditionItem(
                key="certificate_status",
                label="证书/单证状态",
                value=CERTIFICATE_STATUS_LABELS.get(certificate_status, certificate_status),
                source=cert_source,
            )
        )

    topic_probes = _build_topic_probes(question, product, shipment_stage, certificate_status)

    return ExtractedContext(
        mode=mode,
        destination_country=dest_country,
        compare_countries=compare_countries,
        transit_port=transit_port,
        transit_country=transit_country,
        origin_country=origin_country,
        product=product,
        shipment_stage=shipment_stage,
        hs_code=hs_code,
        certificate_status=certificate_status,
        out_of_scope_realtime=out_of_scope_realtime,
        realtime_reasons=realtime_reasons,
        has_compliance_intent=has_compliance_intent,
        country_names=country_names,
        known_conditions=known_conditions,
        topic_probes=topic_probes,
    )
