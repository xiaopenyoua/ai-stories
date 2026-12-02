#!/usr/bin/env python3
"""校验 Pagekin「设定 + 故事架构」交付目录。

用法:
    python3 validate_foundation.py <作品目录> [--strict] [--json]

退出码: 0 = 无错误; 1 = 有错误（--strict 时警告也算错误）; 2 = 用法/读取错误。
仅使用 Python 标准库。
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime
from pathlib import Path

GENRES = {
    "玄幻", "仙侠", "都市", "科幻", "历史", "军事", "游戏", "末世",
    "悬疑", "灵异", "言情", "古言", "现言", "奇幻", "武侠", "轻小说",
    "同人", "职场",
}
AUDIENCES = {"男频", "女频", "双性向", "全龄"}
POVS = {"third_limited", "first_person", "third_omniscient", "multi_pov"}
STRUCTURES = {"three_act", "heros_journey", "save_the_cat", "kishotenketsu", "multi_thread", "freeform"}
LANGUAGES = {"zh-CN", "en-US"}
ROLES = {"主角", "反派", "配角", "龙套"}
ROLE_ALIASES = {
    "protagonist": "主角", "antagonist": "反派", "supporting": "配角", "minor": "龙套",
}
REQUIRED_CHARACTER_FIELDS = ["定位", "性别", "年龄", "外貌", "性格", "背景", "动机", "能力", "成长轨迹"]
PREMISE_HEADINGS = ["一句话前提", "核心冲突链", "金手指定位", "悬念骨架"]
WORLD_HEADINGS = ["核心规则与体系漏洞", "阶层断层与资源战场", "隐喻与深层危机"]
CHAPTER_OUTLINE_LINE = re.compile(
    r"^(?:[-*+]\s*|\d+[.)、]\s*)?(?:第\s*[0-9一二三四五六七八九十百零〇两]+\s*"
    r"(?:[-–—~～至到]\s*[0-9一二三四五六七八九十百零〇两]+\s*)?章|chapters?\s+\d+)",
    re.IGNORECASE,
)
CN_DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4,
             "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
CN_UNITS = {"十": 10, "百": 100, "千": 1000}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, where: str, message: str) -> None:
        self.errors.append(f"[{where}] {message}")

    def warn(self, where: str, message: str) -> None:
        self.warnings.append(f"[{where}] {message}")


def char_length(text: str) -> int:
    """Pagekin 的全局写作要求按 Unicode 码点计数。"""
    return len(list(text.strip()))


def cn_to_int(token: str) -> int | None:
    if token.isdigit():
        return int(token)
    total, digit = 0, 0
    for ch in token:
        if ch in CN_DIGITS:
            digit = CN_DIGITS[ch]
        elif ch in CN_UNITS:
            total += (digit or 1) * CN_UNITS[ch]
            digit = 0
        else:
            return None
    return total + digit


def read_text(path: Path, report: Report) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        report.error(path.name, "文件不存在")
    except UnicodeDecodeError:
        report.error(path.name, "不是 UTF-8 文本")
    except OSError as exc:
        report.error(path.name, f"读取失败：{exc}")
    return ""


def strip_markdown_title(text: str) -> str:
    lines = text.splitlines()
    if lines and lines[0].startswith("# "):
        lines = lines[1:]
    return "\n".join(lines).strip()


def split_h2(text: str) -> list[tuple[str, str, int]]:
    """返回 [(标题, 正文, 起始行号)]，只认二级标题。"""
    lines = text.splitlines()
    sections: list[tuple[str, str, int]] = []
    current_title: str | None = None
    current_body: list[str] = []
    current_line = 0
    for index, line in enumerate(lines, start=1):
        if line.startswith("## "):
            if current_title is not None:
                sections.append((current_title, "\n".join(current_body).strip(), current_line))
            current_title = line[3:].strip()
            current_body = []
            current_line = index
        elif current_title is not None:
            current_body.append(line)
    if current_title is not None:
        sections.append((current_title, "\n".join(current_body).strip(), current_line))
    return sections


def normalize_heading(title: str) -> str:
    title = re.sub(r"[（(].*?[)）]", "", title).strip()
    return title.replace("：", "").replace(":", "").strip()


def check_config(folder: Path, report: Report) -> dict:
    path = folder / "config.json"
    if not path.exists():
        report.error(path.name, "文件不存在")
        return {}
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        report.error(path.name, f"不是合法 JSON：{exc}")
        return {}
    if not isinstance(config, dict):
        report.error(path.name, "顶层必须是对象")
        return {}

    for field in ["genre", "targetAudience", "totalChapters", "wordsPerChapter", "coreOutline"]:
        if field not in config or config[field] in (None, ""):
            report.error(path.name, f"缺少必填字段 {field}")

    genre = config.get("genre")
    if genre and genre not in GENRES:
        report.error(path.name, f"类型「{genre}」不在 Pagekin 的 18 个类型中：{', '.join(sorted(GENRES))}")
    audience = config.get("targetAudience")
    if audience and audience not in AUDIENCES:
        report.error(path.name, f"目标读者「{audience}」必须是：{', '.join(sorted(AUDIENCES))}")

    for field in ["totalChapters", "wordsPerChapter"]:
        value = config.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            report.error(path.name, f"{field} 必须是正整数，当前为 {value!r}")
    words = config.get("wordsPerChapter")
    if isinstance(words, int) and words < 100:
        report.error(path.name, f"每章字数 {words} 低于 Pagekin 输入框下限 100")

    if config.get("narrativePOV") and config["narrativePOV"] not in POVS:
        report.error(path.name, f"narrativePOV「{config['narrativePOV']}」必须是：{', '.join(sorted(POVS))}")
    if config.get("plotStructure") and config["plotStructure"] not in STRUCTURES:
        report.error(path.name, f"plotStructure「{config['plotStructure']}」必须是：{', '.join(sorted(STRUCTURES))}")
    if config.get("writingLanguage") and config["writingLanguage"] not in LANGUAGES:
        report.error(path.name, f"writingLanguage「{config['writingLanguage']}」必须是 zh-CN 或 en-US")

    threshold = config.get("narrativeThreadDormantChapterThreshold")
    if threshold is not None and (not isinstance(threshold, int) or not 1 <= threshold <= 50):
        report.error(path.name, f"伏笔沉寂提醒必须是 1–50 的整数，当前为 {threshold!r}")

    core = config.get("coreOutline")
    if isinstance(core, str):
        length = len(core.strip())
        if length < 150:
            report.warn(path.name, f"核心大纲只有 {length} 字；Pagekin 提示词要求不少于 150 字")
    style = config.get("writingStyle")
    if isinstance(style, str) and style.strip() and len(style.strip()) < 100:
        report.warn(path.name, f"文风只有 {len(style.strip())} 字；Pagekin 提示词要求不少于 100 字")

    guidance = config.get("globalGuidance")
    if not isinstance(guidance, str) or not guidance.strip():
        report.warn(path.name, "globalGuidance 为空；建议至少写 4 条全局写作规则")
    else:
        rules = [line.strip() for line in guidance.splitlines() if line.strip()]
        outline_lines = sum(1 for line in rules if CHAPTER_OUTLINE_LINE.match(line))
        if not 4 <= len(rules) <= 8:
            report.error(path.name, f"globalGuidance 必须 4–8 条，当前 {len(rules)} 条")
        if char_length(guidance) > 600:
            report.error(path.name, f"globalGuidance 有 {char_length(guidance)} 字，超过 600 字上限")
        if outline_lines >= 2:
            report.error(path.name, "globalGuidance 含 2 行以上逐章大纲；Pagekin 会判无效")

    for field, label in [("subGenre", "细分类型"), ("protagonistProfile", "主角人设"),
                         ("worldSetting", "世界观"), ("goldenFinger", "金手指")]:
        if not config.get(field):
            report.warn(path.name, f"{label}（{field}）为空；后续生成容易跑偏")
    return config


POV_LABELS_ZH = {
    "第三人称有限": "third_limited", "第三人称限知": "third_limited", "第三人称有限视角": "third_limited",
    "第一人称": "first_person", "第一人称视角": "first_person",
    "第三人称全知": "third_omniscient", "第三人称全知视角": "third_omniscient",
    "多视角轮换": "multi_pov", "多视角": "multi_pov", "多视角轮换视角": "multi_pov",
}
STRUCT_LABELS_ZH = {
    "三幕结构": "three_act", "三幕式": "three_act",
    "英雄之旅": "heros_journey",
    "节拍表": "save_the_cat",
    "起承转合": "kishotenketsu",
    "多线叙事": "multi_thread", "多线": "multi_thread",
    "自由结构": "freeform", "自由": "freeform",
}
LANG_LABELS_ZH = {"简体中文": "zh-CN", "中文": "zh-CN", "English": "en-US", "英文": "en-US"}


def normalize_setting_text(value: str) -> str:
    return re.sub(r"\s+", "", value or "")


def parse_numbered_setting_sections(text: str) -> dict[int, tuple[str, str, int]]:
    """新版 00-设定.md：## 1. 类型 / ## 2. 篇幅 / ... / ## 15. 核心大纲。"""
    sections: dict[int, tuple[str, str, int]] = {}
    for title, content, line in split_h2(text):
        match = re.match(r"(\d+)\.\s*(.+)$", title.strip())
        if match:
            sections[int(match.group(1))] = (match.group(2).strip(), content.strip(), line)
    return sections


def check_setting_sheet(folder: Path, report: Report, config: dict) -> None:
    path = folder / "00-设定.md"
    text = read_text(path, report)
    if not text:
        return
    numbered = parse_numbered_setting_sections(text)
    if numbered:
        for number in range(1, 16):
            if number not in numbered:
                report.error(path.name, f"缺少第 {number} 项「## {number}. …」")
        values = {number: content for number, (_label, content, _line) in numbered.items()}
        outline = values.get(15, "")
        if not outline:
            report.error(path.name, "第 15 项「核心大纲」正文为空")
        for number, label in [(1, "类型"), (3, "目标读者"), (4, "叙事视角"), (5, "故事结构"),
                              (6, "细分类型"), (7, "写作语言"), (8, "伏笔沉寂提醒"),
                              (9, "主角人设"), (10, "世界观"), (11, "金手指"), (12, "文风"),
                              (13, "全局写作要求")]:
            if number not in numbered:
                continue
            if not values[number] and number not in (6, 14):
                report.warn(path.name, f"第 {number} 项「{label}」为空；为空时 Pagekin 仍可保存，但后续生成容易跑偏")

        def compare(field: str, expected: object, actual: str | None) -> None:
            if actual is None or actual == "":
                report.warn(path.name, f"{field} 为空，无法与 config.json 比对")
                return
            if str(expected) != str(actual):
                report.error(path.name, f"{field} 为「{actual}」，与 config.json 的「{expected}」不一致")

        def compare_number(field: str, expected: object, actual: str | None) -> None:
            if actual is None or actual == "":
                report.warn(path.name, f"{field} 为空，无法与 config.json 比对")
                return
            compare(field, expected, re.sub(r"[^0-9]", "", actual))

        compare("类型", config.get("genre", ""), values.get(1))
        compare("目标读者", config.get("targetAudience", ""), values.get(3))
        compare("细分类型", config.get("subGenre", ""), values.get(6))
        if 4 in values:
            compare("叙事视角", config.get("narrativePOV", ""), POV_LABELS_ZH.get(values[4], values[4]))
        if 5 in values:
            compare("故事结构", config.get("plotStructure", ""), STRUCT_LABELS_ZH.get(values[5], values[5]))
        if 7 in values:
            compare("写作语言", config.get("writingLanguage", "zh-CN"), LANG_LABELS_ZH.get(values[7], values[7]))
        if 8 in values:
            compare_number("伏笔沉寂提醒", config.get("narrativeThreadDormantChapterThreshold", 3), values[8])
        if 2 in values:
            total = words = None
            for line in values[2].splitlines():
                match = re.match(r"总章数[：:]\s*(.+)", line.strip())
                if match:
                    total = match.group(1)
                match = re.match(r"每章字数[：:]\s*(.+)", line.strip())
                if match:
                    words = match.group(1)
            compare_number("总章数", config.get("totalChapters", ""), total)
            compare_number("每章字数", config.get("wordsPerChapter", ""), words)
        if 13 in values:
            rules = [line.strip() for line in values[13].splitlines() if line.strip()]
            if not 4 <= len(rules) <= 8:
                report.error(path.name, f"第 13 项「全局写作要求」必须 4–8 条，当前 {len(rules)} 条")
            if char_length(values[13]) > 600:
                report.error(path.name, f"第 13 项「全局写作要求」有 {char_length(values[13])} 字，超过 600 字上限")
        config_outline = config.get("coreOutline")
        if isinstance(config_outline, str) and outline and normalize_setting_text(config_outline) != normalize_setting_text(outline):
            report.warn(path.name, "第 15 项「核心大纲」与 config.json 的 coreOutline 不一致；请确认粘贴的是哪一份")
        return

    # 兼容旧格式：## 基本设定 的 bullet + ## 核心大纲 / ## 主角人设 …
    if "## 核心大纲" not in text:
        report.error(path.name, "缺少「## 核心大纲」小节（新版格式应为「## 15. 核心大纲」）")
    sections = {normalize_heading(title): content for title, content, _ in split_h2(text)}
    outline = sections.get("核心大纲", "")
    if not outline:
        report.error(path.name, "「核心大纲」正文为空")
    for required in ["基本设定", "主角人设", "世界观", "金手指", "文风", "全局写作要求"]:
        if required not in sections:
            report.warn(path.name, f"缺少「## {required}」小节；如果该字段暂时留空可忽略")

    if not config:
        return
    basics: dict[str, str] = {}
    for line in sections.get("基本设定", "").splitlines():
        match = re.match(r"^-\s*([^：:]+)[：:]\s*(.*)$", line)
        if match:
            basics[match.group(1).strip()] = match.group(2).strip()

    def compare(field: str, expected: object, actual: str | None) -> None:
        if actual is None or actual == "":
            report.warn(path.name, f"「基本设定」缺少「{field}」，无法与 config.json 比对")
            return
        if str(expected) != str(actual):
            report.error(path.name, f"「{field}」为「{actual}」，与 config.json 的「{expected}」不一致")

    def compare_number(field: str, expected: object, actual: str | None) -> None:
        if actual is None or actual == "":
            report.warn(path.name, f"「基本设定」缺少「{field}」，无法与 config.json 比对")
            return
        compare(field, expected, re.sub(r"[^0-9]", "", actual))

    compare("类型", config.get("genre", ""), basics.get("类型"))
    compare("细分类型", config.get("subGenre", ""), basics.get("细分类型"))
    compare("目标读者", config.get("targetAudience", ""), basics.get("目标读者"))
    compare_number("总章数", config.get("totalChapters", ""), basics.get("总章数"))
    compare_number("每章字数", config.get("wordsPerChapter", ""), basics.get("每章字数"))
    if "叙事视角" in basics:
        compare("叙事视角", config.get("narrativePOV", ""), POV_LABELS_ZH.get(basics["叙事视角"], basics["叙事视角"]))
    else:
        report.warn(path.name, "「基本设定」缺少「叙事视角」")
    if "故事结构" in basics:
        compare("故事结构", config.get("plotStructure", ""), STRUCT_LABELS_ZH.get(basics["故事结构"], basics["故事结构"]))
    else:
        report.warn(path.name, "「基本设定」缺少「故事结构」")
    if "写作语言" in basics:
        compare("写作语言", config.get("writingLanguage", "zh-CN"), LANG_LABELS_ZH.get(basics["写作语言"], basics["写作语言"]))
    else:
        report.warn(path.name, "「基本设定」缺少「写作语言」")
    if "伏笔沉寂提醒" in basics:
        compare_number("伏笔沉寂提醒", config.get("narrativeThreadDormantChapterThreshold", 3), basics["伏笔沉寂提醒"])
    else:
        report.warn(path.name, "「基本设定」缺少「伏笔沉寂提醒」")
    config_outline = config.get("coreOutline")
    if isinstance(config_outline, str) and outline and normalize_setting_text(config_outline) != normalize_setting_text(outline):
        report.warn(path.name, "「核心大纲」正文与 config.json 的 coreOutline 不一致；请确认粘贴的是哪一份")



def check_premise(folder: Path, report: Report) -> None:
    path = folder / "01-故事前提.md"
    text = read_text(path, report)
    if not text:
        return
    body = strip_markdown_title(text)
    if len(body) < 50:
        report.error(path.name, f"故事前提只有 {len(body)} 字；Pagekin 要求超过 50 字才算已确认")
    sections = split_h2(body)
    content_length = sum(len(content) for _, content, _ in sections)
    if not 300 <= content_length <= 500:
        report.warn(path.name, f"故事前提正文 {content_length} 字；建议 300–500 字（不含 Markdown 标题）")
    found = {normalize_heading(title): (content, line) for title, content, line in sections}
    for required in PREMISE_HEADINGS:
        if required not in found:
            report.error(path.name, f"缺少二级标题「## {required}」")
        elif not found[required][0]:
            report.error(path.name, f"「{required}」正文为空")
    logline = found.get("一句话前提")
    if logline and logline[0]:
        length = len(logline[0].strip())
        if not 30 <= length <= 50:
            report.warn(path.name, f"一句话前提 {length} 字；建议 30–50 字")
        if not re.search(r"当|when", logline[0], re.IGNORECASE):
            report.warn(path.name, "一句话前提没有「当…」结构；可检查是否包含身份、触发、行动、后果")


def check_characters(folder: Path, report: Report) -> set[str]:
    path = folder / "02-角色名单.md"
    text = read_text(path, report)
    if not text:
        return set()
    chars: dict[str, dict] = {}
    order: list[str] = []
    current: str | None = None
    current_lines: dict[str, list[str]] = {}
    line_no = 0
    for index, line in enumerate(text.splitlines(), start=1):
        match = re.match(r"^##\s*角色[：:]\s*(.+?)\s*$", line)
        if match:
            if current is not None:
                chars[current] = current_lines
            current = match.group(1).strip()
            line_no = index
            if current in chars:
                report.error(path.name, f"角色「{current}」重复")
            current_lines = {}
            order.append(current)
            continue
        if current is None:
            continue
        field_match = re.match(r"^-\s*([^：:]+)[：:]\s*(.*)$", line)
        if field_match:
            key, value = field_match.group(1).strip(), field_match.group(2).strip()
            current_lines.setdefault(key, []).append(value)
    if current is not None:
        chars[current] = current_lines

    canonical: dict[str, dict] = {}
    for heading_name, fields in chars.items():
        explicit = (fields.get("姓名") or [""])[0].strip()
        name = explicit or heading_name
        if not explicit:
            report.warn(path.name, f"角色「{heading_name}」没有「- 姓名」行；新模板要求显式写姓名，方便按字段粘贴")
        elif explicit != heading_name:
            report.warn(path.name, f"角色标题「{heading_name}」与「- 姓名：{explicit}」不一致；以姓名为准")
        if name in canonical:
            report.error(path.name, f"角色「{name}」重复")
        canonical[name] = fields

    if len(canonical) < 3:
        report.error(path.name, f"角色名单只有 {len(canonical)} 人；Pagekin 要求至少 3 人")
    if not any((fields.get("定位") or [""])[0] in ("主角", "protagonist") for fields in canonical.values()):
        report.error(path.name, "角色名单没有「定位：主角」")
    for name, fields in canonical.items():
        location = (fields.get("定位") or [""])[0]
        if location not in ROLES and location not in ROLE_ALIASES:
            report.error(path.name, f"角色「{name}」的定位「{location}」无效；只能是主角/反派/配角/龙套")
        for field in REQUIRED_CHARACTER_FIELDS:
            if not (fields.get(field) or [""])[0].strip():
                report.error(path.name, f"角色「{name}」缺少「{field}」")
        for field, values in fields.items():
            if field in ("关系", "关系网", "姓名"):
                continue
            value = values[0]
            if len(value) > 120:
                report.warn(path.name, f"角色「{name}」的「{field}」{len(value)} 字；Pagekin 生成合同建议 ≤120 字")
        relations = fields.get("关系", []) + fields.get("关系网", [])
        for relation in relations:
            parts = re.split(r"[｜|：:]", relation, maxsplit=1)
            if len(parts) < 2 or not parts[1].strip():
                report.error(path.name, f"角色「{name}」的关系网「{relation}」缺少分隔（格式：对象：关系）")
                continue
            target = parts[0].strip()
            if not target:
                report.error(path.name, f"角色「{name}」的关系网有一条空的对象")
            elif target == name:
                report.error(path.name, f"角色「{name}」的关系网指向自己")
            elif target not in canonical:
                report.error(path.name, f"角色「{name}」的关系对象「{target}」不在名单内")
        if not relations:
            report.warn(path.name, f"角色「{name}」没有关系网行；核心角色建议至少一条")
    return set(canonical)


def check_world(folder: Path, report: Report) -> None:
    path = folder / "03-世界观.md"
    text = read_text(path, report)
    if not text:
        return
    body = strip_markdown_title(text)
    if len(body) < 50:
        report.error(path.name, f"世界观只有 {len(body)} 字；Pagekin 要求超过 50 字才算已确认")
    sections = {normalize_heading(title): content for title, content, _ in split_h2(body)}
    for required in WORLD_HEADINGS:
        if required not in sections:
            report.error(path.name, f"缺少二级标题「## {required}」")
        elif not sections[required]:
            report.error(path.name, f"「{required}」正文为空")


def parse_outline(text: str) -> list[tuple[int, str, str, int]]:
    entries: list[tuple[int, str, str, int]] = []
    current: tuple[int, str, list[str], int] | None = None
    heading_re = re.compile(r"^##\s*第\s*([0-9一二三四五六七八九十百千零〇两]+)\s*章\s*[：:]\s*(.*)$")
    english_re = re.compile(r"^##\s*Chapter\s+(\d+)\s*[：:]\s*(.*)$", re.IGNORECASE)
    group_re = re.compile(r"^##\s*第\s*[0-9一二三四五六七八九十百千零〇两]+\s*[-–—~～至到]\s*[0-9一二三四五六七八九十百千零〇两]+\s*章")
    for index, line in enumerate(text.splitlines(), start=1):
        if group_re.match(line):
            if current:
                entries.append((current[0], current[1], "\n".join(current[2]).strip(), current[3]))
                current = None
            entries.append((-1, "", line, index))
            continue
        match = heading_re.match(line) or english_re.match(line)
        if match:
            if current:
                entries.append((current[0], current[1], "\n".join(current[2]).strip(), current[3]))
            number = cn_to_int(match.group(1))
            current = (number if number is not None else -1, match.group(2).strip(), [], index)
        elif current is not None:
            current[2].append(line)
    if current:
        entries.append((current[0], current[1], "\n".join(current[2]).strip(), current[3]))
    return entries


def check_outline(folder: Path, report: Report, config: dict, character_names: set[str]) -> None:
    path = folder / "04-情节大纲.md"
    text = read_text(path, report)
    if not text:
        return
    total = config.get("totalChapters")
    if not isinstance(total, int) or total <= 0:
        report.error(path.name, "config.json 的 totalChapters 无效，无法检查大纲覆盖")
        return
    body = strip_markdown_title(text)
    if len(body) < 50:
        report.error(path.name, f"情节大纲只有 {len(body)} 字；Pagekin 要求超过 50 字才算有内容")
    heading_re = re.compile(r"^##\s*第\s*[0-9一二三四五六七八九十百千零〇两]+\s*章\s*[：:]")
    english_re = re.compile(r"^##\s*Chapter\s+\d+\s*[：:]", re.IGNORECASE)
    for index, line in enumerate(body.splitlines(), start=1):
        if line.startswith("## ") and not heading_re.match(line) and not english_re.match(line):
            report.error(path.name, f"第 {index} 行是情节大纲不支持的二级标题：{line.strip()}；Pagekin 只认「## 第N章：标题」")
    entries = parse_outline(body)
    if not entries:
        report.error(path.name, "没有找到「## 第N章：标题」格式的章节条目")
        return
    for number, title, content, line in entries:
        if number == -1:
            report.error(path.name, f"第 {line} 行是合并/非法章标题：{title or content}；一个标题只能对应一章")
            continue
        if not title:
            report.error(path.name, f"第 {number} 章标题为空")
        if not content:
            report.error(path.name, f"第 {number} 章正文为空")
        if re.search(r"```|~~~|大纲批次进度|后续概览|Outline batch progress|Later overview", content, re.IGNORECASE):
            report.error(path.name, f"第 {number} 章正文含代码围栏或批次占位行")
        if re.search(r"本大纲已覆盖至第|This outline covers chapters", content):
            report.error(path.name, f"第 {number} 章正文含 Pagekin 自动覆盖说明；交付文件不要带")
        if content:
            length = len(content)
            if length < 300:
                report.warn(path.name, f"第 {number} 章大纲只有 {length} 字；建议 300–800 字")
            elif length > 800:
                report.warn(path.name, f"第 {number} 章大纲 {length} 字；建议 300–800 字（每章目标约 600）")
        if character_names and title and not re.search(r"[《「“]", title):
            pass

    numbers = [entry[0] for entry in entries if entry[0] >= 0]
    if not numbers:
        report.error(path.name, "没有有效章节号")
        return
    seen: set[int] = set()
    previous = None
    for number in numbers:
        if number in seen:
            report.error(path.name, f"第 {number} 章重复出现")
        seen.add(number)
        if previous is not None and number != previous + 1:
            report.error(path.name, f"章号不连续：第 {previous} 章之后是第 {number} 章")
        previous = number
    if numbers[0] == 0:
        pass
    elif numbers[0] != 1:
        report.error(path.name, f"第一个章节是第 {numbers[0]} 章；应从第 1 章（或第 0 章序章）开始")
    expected_last = total
    actual_last = max(numbers)
    if actual_last != expected_last:
        report.error(path.name, f"大纲覆盖到第 {actual_last} 章，但 totalChapters 是 {total}；Pagekin 不会把架构标为已确认")

    if character_names:
        full = body
        missing = sorted(name for name in character_names if name not in full)
        if missing:
            report.warn(path.name, f"这些角色没有在大纲中出现：{', '.join(missing)}")


def check_threads(folder: Path, report: Report, config: dict) -> None:
    path = folder / "06-伏笔与线索.md"
    if not path.exists():
        return
    text = read_text(path, report)
    if not text:
        return
    total = config.get("totalChapters")
    rows: list[list[str]] = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if cells and all(set(cell) <= set("-: ") for cell in cells):
            continue
        if cells and cells[0] in ("名称", "线索"):
            continue
        rows.append(cells)
    if not rows:
        report.warn(path.name, "没有找到伏笔表格行；若暂不需要可删除此文件")
        return
    if not 3 <= len(rows) <= 8:
        report.warn(path.name, f"伏笔有 {len(rows)} 条；Pagekin 的 AI 建议是 3–8 条真正有用的线索")
    for index, cells in enumerate(rows, start=1):
        if len(cells) < 4:
            report.error(path.name, f"第 {index} 条伏笔少于 4 列（名称｜类型｜埋设章｜回收章）")
            continue
        name, _kind, start_text, end_text = cells[:4]
        if not name:
            report.error(path.name, f"第 {index} 条伏笔名称为空")
        try:
            start = int(re.sub(r"[^0-9]", "", start_text))
            end = int(re.sub(r"[^0-9]", "", end_text))
        except ValueError:
            report.error(path.name, f"伏笔「{name}」的埋设/回收章不是数字：{start_text}/{end_text}")
            continue
        if not isinstance(total, int) or total <= 0:
            continue
        if not 1 <= start <= total or not 1 <= end <= total:
            report.error(path.name, f"伏笔「{name}」的章号超出 1..{total}")
        if start > end:
            report.error(path.name, f"伏笔「{name}」的埋设章 {start} 晚于回收章 {end}")


def check_blueprints(folder: Path, report: Report) -> None:
    paths = sorted(folder.glob("05-章节蓝图*.md"))
    if not paths:
        return
    for path in paths:
        check_blueprint_file(path, report)


def check_blueprint_file(path: Path, report: Report) -> None:
    text = read_text(path, report)
    if not text:
        return
    body = strip_markdown_title(text)
    entries = parse_outline(body)
    if not entries:
        report.warn(path.name, "没有找到「## 第N章：标题」格式的蓝图条目；若暂时不需要可删除此文件")
    for number, title, content, line in entries:
        if number < 1:
            report.error(path.name, f"第 {line} 行蓝图章号无效")
            continue
        for field in ["章节定位", "出场人物", "主角小目标", "冲突与转折", "悬念钩子"]:
            if not re.search(rf"^-\s*{field}[：:]", content, re.MULTILINE):
                report.error(path.name, f"第 {number} 章蓝图缺少「- {field}：」")
        characters_match = re.search(r"^-\s*出场人物[：:]\s*(.+)$", content, re.MULTILINE)
        if characters_match:
            names = [name.strip() for name in re.split(r"[、,，]", characters_match.group(1)) if name.strip()]
            if not names:
                report.error(path.name, f"第 {number} 章蓝图没有出场人物")


def write_report(folder: Path, errors: list[str], warnings: list[str]) -> None:
    lines = [
        "# 校验报告",
        "",
        f"- 检查目录：`{folder}`",
        f"- 检查时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 结果：{'通过' if not errors else f'未通过（{len(errors)} 个错误）'}",
        "",
    ]
    if errors:
        lines += ["## 错误", ""] + [f"- {item}" for item in errors] + [""]
    if warnings:
        lines += ["## 警告", ""] + [f"- {item}" for item in warnings] + [""]
    lines += [
        "## Pagekin 手动粘贴顺序",
        "",
        "1. `00-设定.md` 第 1–8 项 → 设定页对应控件（类型、篇幅、目标读者、视角、结构、细分类型、写作语言、伏笔提醒）",
        "2. `00-设定.md` 第 9–14 项 → 设定页「设定细则」六个输入框",
        "3. `00-设定.md` 第 15 项 → 设定页「核心大纲」",
        "4. `01-故事前提.md` → 架构页「故事前提」编辑器",
        "5. `02-角色名单.md` → 角色名单页逐个「新建角色」，按字段粘贴",
        "6. `03-世界观.md` → 架构页「世界观」编辑器",
        "7. `04-情节大纲.md` → 架构页「情节大纲」编辑器",
        "",
        "粘贴后确认设定底栏「设定已齐」、架构页「4 / 4 已确认」；不要再对已粘贴的节点「AI 生成架构」。",
        "",
    ]
    (folder / "校验报告.md").write_text("\n".join(lines), encoding="utf-8")


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("用法: python3 validate_foundation.py <作品目录> [--strict] [--json] [--report]", file=sys.stderr)
        return 2
    folder = Path(argv[1]).expanduser()
    strict = "--strict" in argv
    as_json = "--json" in argv
    make_report = "--report" in argv
    if not folder.is_dir():
        print(f"目录不存在: {folder}", file=sys.stderr)
        return 2

    report = Report()
    config = check_config(folder, report)
    check_setting_sheet(folder, report, config)
    check_premise(folder, report)
    names = check_characters(folder, report)
    check_world(folder, report)
    check_outline(folder, report, config, names)
    check_threads(folder, report, config)
    check_blueprints(folder, report)

    warnings = report.warnings
    errors = report.errors
    if strict:
        errors = errors + warnings
        warnings = []

    if as_json:
        print(json.dumps({
            "folder": str(folder),
            "ok": not errors,
            "errors": errors,
            "warnings": warnings,
        }, ensure_ascii=False, indent=2))
    else:
        print(f"Pagekin 设定与架构校验")
        print(f"目录: {folder}")
        if errors:
            print(f"\n错误 ({len(errors)}):")
            for item in errors:
                print(f"  - {item}")
        if warnings:
            print(f"\n警告 ({len(warnings)}):")
            for item in warnings:
                print(f"  - {item}")
        print()
        print("结果: " + ("通过" if not errors else f"未通过（{len(errors)} 个错误）"))
    if make_report:
        write_report(folder, errors, warnings)
        if not as_json:
            print(f"报告已写入: {folder / '校验报告.md'}")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
