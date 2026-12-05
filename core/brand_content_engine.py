"""
Multi-Brand Content Generation & Phone Design Engine (Phase 2).
Supports:
- Option A: New source content generation via active AI provider (DeepSeek / Grok / Venice AI)
  with Topic, Keywords, Source Brand, Country, Language, Word Count, Instructions,
  Country Phone Codes, Emoji Design (None / 3 Selected / 3 Random), and Number Formatting.
- Option B: Existing ranking content preservation.
- Multi-Brand Option A: Same Structure Brand Replacement.
- Multi-Brand Option B: Brand Replacement + ~30% Mandatory AI Rewriting with 3 Title Options
  (Use Default Title / Upload Title+Content TXT / Generate Title via AI).
"""

import json
import logging
import random
import re
from typing import Any, Dict, List, Optional, Tuple
import requests

from core.ai_generator import get_ai_provider_config

logger = logging.getLogger(__name__)

COUNTRY_PHONE_CODES = [
    ("United States / Canada (+1)", "+1"),
    ("United Kingdom (+44)", "+44"),
    ("India (+91)", "+91"),
    ("Australia (+61)", "+61"),
    ("Spain (+34)", "+34"),
    ("Germany (+49)", "+49"),
    ("Italy (+39)", "+39"),
    ("France (+33)", "+33"),
    ("Brazil (+55)", "+55"),
    ("Portugal (+351)", "+351"),
    ("Mexico (+52)", "+52"),
    ("UAE (+971)", "+971"),
    ("Singapore (+65)", "+65"),
]

TARGET_COUNTRIES = [
    "United States", "United Kingdom", "Canada", "Australia", "India",
    "Spain", "Germany", "Italy", "France", "Brazil", "Portugal", "Mexico", "UAE", "Singapore"
]

LANGUAGES = [
    "English", "Spanish", "Portuguese", "German", "Italian", "French"
]

PHONE_FORMAT_OPTIONS = [
    "No Changes",
    "Random Simple Special Characters",
    "Random Multi Special Characters",
    ":", "'", ".", "_", "-", "~", "*", ";", "|"
]

def _dedup_list(items: List[str]) -> List[str]:
    seen = set()
    out: List[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out


SIMPLE_PHONE_SEPARATORS = _dedup_list([
    "-", "/", "*", ".", "_", "~", ":", ";", "|", " ",
    "·", "‑", "‒", "–", "—", "―", "‗", "‘", "’", "‚", "‛", "“", "”", "„", "‟",
    "•", "‣", "․", "‥", "…", "‧", "′", "″", "‴", "‵", "‶", "ⷷ", "‷",
    "❛", "❜", "❝", "❞", "ʹ", "ʺ", "ʻ", "ʼ", "ʽ", "ʾ", "ʿ", "ˀ", "ˁ",
    "˂", "˃", "˄", "˅", "ˆ", "ˇ", "ˈ", "ˉ", "ˊ", "ˋ", "ˌ", "ˍ", "ˎ", "ˏ",
    "ː", "ˑ", "˒", "˓", "˔", "˕", "˖", "˗", "˘", "˙", "˚", "˛", "˜", "˝",
    "ˠ", "ˡ", "～", "﹐", "﹒", "﹔", "﹕", "，", "．", "：", "；", "、", "。", "〃", "〝", "〞",
])
# Keep exact user simple special characters without stray 'ⷷ'
SIMPLE_PHONE_SEPARATORS = [c for c in SIMPLE_PHONE_SEPARATORS if c != "ⷷ"]

MULTI_PHONE_SEPARATORS = _dedup_list([
    "↣", "➬", "➤", "⟹", "⤷", "▲", "✯", "⁖", "💤", "-↣", "-➤", "-⟹", "~", "*",
    "→", "↔", "↜", "↝", "↞", "↠", "↢", "↤", "↦", "↫", "↬", "↭", "↮", "↯",
    "↰", "↱", "↲", "↳", "↴", "↶", "↷", "↼", "↽", "↾", "↿", "⇀", "⇁", "⇂", "⇃",
    "⇄", "⇅", "⇆", "⇇", "⇈", "⇉", "⇊", "⇋", "⇌", "⇍", "⇚", "⇛", "⇜", "⇝", "⇠", "⇢",
    "⇤", "⇥", "⇦", "⇨", "▶", "➔", "➘", "➙", "➚", "➛", "➜", "➝", "➞", "➟", "➠", "➡",
    "➢", "➣", "➥", "➦", "➧", "➨", "➩", "➪", "➫", "➬", "➭", "➮", "➯", "➱", "➲",
    "➳", "➴", "➵", "➶", "➷", "➸", "➹", "➺", "➻", "➼", "➽", "➾", "⤴", "⤵", "↵",
    "⇰", "⇱", "⇲", "⇴", "⇵", "⇷", "⇸", "⇹", "⇺", "⇽", "⇾", "⇿", "⬳", "⟿", "⤉", "⤈",
    "⇻", "⇼", "⬴", "⤀", "⬵", "⤁", "⬹", "⤔", "⬺", "⤕", "⬶", "⤅", "⬻", "⤖", "⬷", "⤐",
    "⬼", "⤗", "⬽", "⤘", "⤝", "⤞", "⤟", "⤠", "⬐", "⬎", "⬑", "⬏", "⤶", "⭀", "⥱",
    "⭂", "⭈", "⭊", "⥵", "⭁", "⭇", "⭉", "⥲", "⭋", "⭌", "⥳", "⥴", "⥆", "⥅", "⥹", "⥻",
    "⬰", "⥈", "⬾", "⥇", "⥷", "⭃", "⥺", "⭄", "⥰", "⬿", "⤳", "⥊", "⥋", "⥎", "⥐", "⥒",
    "⥓", "⥖", "⥗", "⥚", "⥛", "⥜", "⥝", "⥞", "⥟", "⥦", "⥨", "⥧", "⥩", "⥪", "⥬", "⥫",
    "⥭", "⤌", "⤍", "⤎", "⤏", "⬸", "⤑", "⟵", "⟶", "⟷", "⬅", "⬌", "⬄", "⟻", "⟼",
    "⤙", "⤚", "⤛", "⤜", "⥼", "⥽", "⤼", "⤽", "⤾", "⤿", "⤺", "⤻", "⟸", "⟺",
    "⤂", "⤃", "⤄", "⤆", "⤇", "⇐", "⇒", "⇔", "⭅", "⭆",
    "☆", "★", "⭒", "✫", "✩", "✰", "⋆", "⭑", "✭", "✮", "✧", "✦", "✬", "⍟", "✪", "❂",
    "✶", "✴", "✵", "✷", "✸", "✹", "❊", "✢", "✥", "✣", "✤", "❈", "✻", "✼", "✲", "✽",
    "✱", "❃", "⁑", "⁂", "࿏", "❄", "✿", "❀", "✾", "❁", "❅",
])

EMOJI_POOL = _dedup_list([
    "📞", "☎️", "📱", "✈️", "🛫", "💬", "✅", "⚡", "🌐", "🔔", "⭐", "🎧", "🕒", "💼",
    "🛬", "🛩️", "🚁", "🛸", "🛰️", "💺", "🎫", "🧳", "🚗", "🚕", "🚙", "🚌", "🚎", "🚐",
    "🚘", "🚖", "🚆", "🚄", "🚅", "🚇", "🚉", "🚂", "🚊", "🚢", "🛳️", "⛴️", "⛵", "🚤",
    "🚲", "🛵", "🏍️", "🚡", "🚠", "🚟", "🚀", "🏨", "🏩", "🏠", "🏡", "🏘️", "🛏️", "🛋️",
    "🛎️", "🔑", "🚪", "🏢", "🌍", "🌎", "🌏", "🗺️", "🧭", "🏝️", "🏖️", "🏜️", "🏕️", "🏞️",
    "🏔️", "⛰️", "🌋", "🗻", "🏙️", "🌆", "🌃", "🌉", "🗼", "🗽", "🏰", "🏯", "🛕", "⛪",
    "🕌", "🌊", "🐚", "🪸", "🐬", "🐠", "🐳", "🏄", "🌴", "🌵", "🌲", "🌳", "🌺", "🌸",
    "🌻", "🌈", "☀️", "🌅", "🌄", "🌇", "🛂", "🛃", "🛄", "🛅", "🪪", "📄", "📋", "💳",
    "🎒", "👜", "👝", "🧥", "👕", "👖", "👟", "🕶️", "👒", "🧢", "🧴", "🪥", "🧼", "📷",
    "🎤", "🧑‍💼", "👩‍💼", "👨‍💼", "🙋", "🤝", "🗣️", "🆘", "ℹ️", "❓", "❗", "💡", "📍", "📌",
    "➜", "➝", "➞", "➤", "➥", "➦", "⬈", "⬉", "⬊", "⬋", "⬆️", "⬇️", "⬅️", "➡️", "↗️", "↘️", "↔️",
    "📸", "🤳", "🎡", "🎢", "🎠", "🏊", "🚣", "🧗", "🚴", "🐎", "🎭", "🎨", "🛍️", "🍽️", "🍹",
    "🎉", "🎊", "🍴", "🥂", "🍷", "☕", "🥐", "🍕", "🍔", "🍜", "🍣", "🍱", "🥗", "🍰", "🍦",
    "🌤️", "⛅", "🌥️", "🌦️", "🌧️", "⛈️", "🌩️", "🌨️", "❄️", "☃️", "🌪️", "🌬️", "🌡️", "✈︎",
    "✧", "✦", "✨", "★", "☆", "❖", "◆", "◇", "●", "○", "◉", "◎", "➠", "➟", "⟶",
    "🏆", "🥇", "🥈", "🥉", "🏅", "🎖️", "👑", "💯", "🏵️", "🎯", "🥳", "😀", "😃", "😄",
    "😁", "😊", "😇", "🙂", "😉", "🥰", "😍", "🤩", "😎", "🤗", "🫶", "❤️", "💖", "💗",
    "💕", "💞", "🌟", "🌠", "📈", "📊", "🌱", "🌿", "🌞", "🔝", "💪", "🏃", "🏋️", "🪜",
    "🧠", "📚", "📖", "📕", "📘", "📗", "📙", "🎓", "🏫", "🧑‍🎓", "👨‍🎓", "👩‍🎓", "✏️", "📝",
    "🔬", "🔭", "🧪", "🧑‍🏫", "👨‍🏫", "👩‍🏫", "🔥", "💫", "🦾", "🥊", "🏹", "👊", "✊", "🙌",
    "🙏", "💚", "💛", "💙", "🤍", "🕊️", "🦋", "🗝️", "🛤️", "🏁", "✔️", "☑️", "👏", "📜",
    "🎁", "🍀", "💰", "💎", "🧧", "🔍", "🔎", "🖌️", "✍️", "🧩", "❇️", "❋", "✳️", "✴️",
    "✺", "✹", "✸", "✷", "✶", "❂", "❃", "➚", "⇧", "⇗", "⇨",
])

SAMPLE_TXT_FORMAT = """===
BRAND: United Airlines
TITLE: How to Contact United Airlines Customer Support 24/7
CONTENT:
United Airlines provides dedicated 24/7 customer assistance for flight bookings, cancellations, and baggage inquiries.

How Do I Reach United Airlines?
You can reach United Airlines support via their official help desk or phone support line for immediate travel assistance.
===
BRAND: American Airlines
TITLE: American Airlines Help Desk & Reservations Guide
CONTENT:
American Airlines offers round-the-clock support for reservations, itinerary changes, and loyalty program queries.
==="""


def format_phone_number(
    raw_number: str,
    country_code: str = "+1",
    separator: str = "No Changes",
    emoji_mode: str = "None",
    selected_emojis: Optional[List[str]] = None,
) -> str:
    """Formats a phone number with country code, separator style, and optional 3 emojis."""
    num = (raw_number or "").strip()
    if not num:
        return ""

    # Prepend country code if user entered local digits without '+'
    if not num.startswith("+") and country_code:
        digits_only = re.sub(r"[^\d]", "", num)
        cc_digits = re.sub(r"[^\d]", "", country_code)
        if digits_only and not digits_only.startswith(cc_digits):
            num = f"{country_code} {num}"

    if separator and separator != "No Changes":
        digits = re.sub(r"[^\d+]", "", num)
        # Group cleanly: e.g. +1-800-555-0199 or 3-3-4 chunks
        if digits.startswith("+"):
            cc_len = len(re.sub(r"[^\d]", "", country_code)) if country_code else 1
            prefix = digits[: 1 + cc_len]
            rest = digits[1 + cc_len :]
        else:
            prefix = ""
            rest = digits

        if len(rest) >= 9:
            chunks = [rest[:3], rest[3:6], rest[6:]]
        elif len(rest) >= 6:
            chunks = [rest[:3], rest[3:]]
        else:
            chunks = [rest] if rest else []

        parts = ([prefix] if prefix else []) + chunks
        if separator == "Random Simple Special Characters":
            sep_choices = [random.choice(SIMPLE_PHONE_SEPARATORS) for _ in range(max(0, len(parts) - 1))]
            formatted = parts[0] if parts else ""
            for idx, part in enumerate(parts[1:]):
                formatted += sep_choices[idx] + part
        elif separator == "Random Multi Special Characters":
            # Split digits into smaller groups sometimes (like +55-↣11↣52↣82↣26↣09 or +55 (11) 5282⤷ 2609)
            style_roll = random.randint(0, 2)
            if style_roll == 0 and len(rest) >= 8:
                sym = random.choice(MULTI_PHONE_SEPARATORS)
                pairs = [rest[i:i+2] for i in range(0, len(rest), 2)]
                formatted = (f"{prefix}-" if prefix else "") + sym.join(pairs)
            elif style_roll == 1 and len(parts) >= 3:
                sym = random.choice(MULTI_PHONE_SEPARATORS) + " "
                formatted = f"{parts[0]} ({parts[1]}) {parts[2]}{sym}{''.join(parts[3:])}"
            else:
                formatted = parts[0] if parts else ""
                for part in parts[1:]:
                    formatted += random.choice(MULTI_PHONE_SEPARATORS) + part
        else:
            formatted = separator.join(parts)
    else:
        formatted = num

    emojis_prefix = ""
    if emoji_mode == "Random Three Emojis":
        chosen = random.sample(EMOJI_POOL, 3)
        emojis_prefix = "".join(chosen) + " "
    elif emoji_mode == "Select Three Emojis" and selected_emojis:
        chosen = [e for e in selected_emojis if e][:3]
        if chosen:
            emojis_prefix = "".join(chosen) + " "

    return f"{emojis_prefix}{formatted}".strip()


def _call_active_ai(system_prompt: str, user_prompt: str, max_tokens: int = 4000, temperature: float = 0.7) -> str:
    """Calls the configured active AI provider (DeepSeek / Grok / Venice AI)."""
    provider, api_key, endpoint, model, extra_payload = get_ai_provider_config()
    if not api_key:
        raise RuntimeError(f"API key is not configured for active AI provider '{provider}'. Please set it in Settings.")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload: Dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    payload.update(extra_payload)

    resp = requests.post(endpoint, headers=headers, json=payload, timeout=90)
    if resp.status_code != 200:
        raise RuntimeError(f"{provider} API error ({resp.status_code}): {resp.text[:300]}")
    raw_content = resp.json()["choices"][0]["message"]["content"].strip()
    # Strip any <think>...</think> reasoning blocks emitted by reasoning models
    raw_content = re.sub(r"<think>.*?</think>", "", raw_content, flags=re.DOTALL | re.IGNORECASE).strip()
    return raw_content


def sanitize_ai_plain_text(text: str, is_title: bool = False) -> str:
    """Strips code fences, template/assignment syntax like '{title} =', and JSON wrappers."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""

    # Remove <think>...</think> and fenced code wrappers
    cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL | re.IGNORECASE).strip()
    cleaned = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    cleaned = cleaned.strip()

    # Strip leading variable/template assignments like "{title} =", "title =", "{content} =", "Title:"
    cleaned = re.sub(
        r'^\s*(?:\{\s*(?:title|content|article|body)\s*\}|(?:title|content|article|body))\s*[:=]\s*',
        '',
        cleaned,
        flags=re.IGNORECASE,
    ).strip()

    # Strip wrapping quotes if the whole string was quoted
    if len(cleaned) >= 2 and ((cleaned[0] == '"' and cleaned[-1] == '"') or (cleaned[0] == "'" and cleaned[-1] == "'")):
        cleaned = cleaned[1:-1].strip()

    # Remove any stray "{title}" / "{content}" lines inside body
    if not is_title:
        lines = []
        for ln in cleaned.splitlines():
            ln_clean = re.sub(
                r'^\s*(?:\{\s*(?:title|content|article|body)\s*\}|(?:title|content|article|body))\s*[:=]\s*',
                '',
                ln,
                flags=re.IGNORECASE,
            )
            # Skip standalone fence markers
            if ln_clean.strip().startswith("```"):
                continue
            lines.append(ln_clean)
        cleaned = "\n".join(lines).strip()
    else:
        cleaned = re.sub(r"[\r\n]+", " ", cleaned).strip()

    return cleaned


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    text = re.sub(r"<think>.*?</think>", "", (raw_text or ""), flags=re.DOTALL | re.IGNORECASE).strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()

    json_candidate = text
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        json_candidate = text[start : end + 1]
    try:
        parsed = json.loads(json_candidate, strict=False)
        if isinstance(parsed, dict) and ("title" in parsed or "content" in parsed):
            return {
                "title": sanitize_ai_plain_text(str(parsed.get("title", "")), is_title=True),
                "content": sanitize_ai_plain_text(str(parsed.get("content", "")), is_title=False),
            }
    except Exception:
        pass

    # Regex fallback for JSON-like output
    t_m = re.search(r'"title"\s*:\s*"((?:\\.|[^"\\])*)"', text, re.DOTALL)
    c_m = re.search(r'"content"\s*:\s*"((?:\\.|[^"\\])*)"', text, re.DOTALL)
    if not c_m:
        c_m2 = re.search(r'"content"\s*:\s*"(.*)$', text, re.DOTALL)
        content_val = c_m2.group(1).rstrip('"} \r\n') if c_m2 else ""
    else:
        content_val = c_m.group(1)
    title_val = t_m.group(1) if t_m else ""
    if title_val or content_val:
        return {
            "title": sanitize_ai_plain_text(title_val.replace('\\n', '\n').replace('\\"', '"'), is_title=True),
            "content": sanitize_ai_plain_text(content_val.replace('\\n', '\n').replace('\\"', '"'), is_title=False),
        }

    # Non-JSON assignment/heading fallback (e.g. "{title} = ...\n{content} = ..." or "Title: ...\nContent: ...")
    assign_t = re.search(
        r'(?:^|\n)\s*(?:\{\s*title\s*\}|title)\s*[:=]\s*(.+)',
        text,
        flags=re.IGNORECASE,
    )
    assign_c = re.search(
        r'(?:^|\n)\s*(?:\{\s*(?:content|body|article)\s*\}|content|body|article)\s*[:=]\s*([\s\S]+)$',
        text,
        flags=re.IGNORECASE,
    )
    if assign_t or assign_c:
        t_clean = sanitize_ai_plain_text(assign_t.group(1), is_title=True) if assign_t else ""
        c_clean = sanitize_ai_plain_text(assign_c.group(1), is_title=False) if assign_c else ""
        if c_clean or t_clean:
            return {"title": t_clean, "content": c_clean}

    # Plain-text fallback: first non-empty line as title, remaining as content
    non_empty = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("```")]
    if len(non_empty) >= 2:
        return {
            "title": sanitize_ai_plain_text(non_empty[0].lstrip("# ").strip(), is_title=True),
            "content": sanitize_ai_plain_text("\n\n".join(non_empty[1:]), is_title=False),
        }

    raise ValueError("Could not parse structured title/content from AI response.")


def generate_source_article_via_ai(
    topic: str,
    keywords: str,
    source_brand: str,
    country: str,
    language: str,
    word_count: int,
    instructions: str,
    formatted_phones: List[str],
) -> Tuple[str, str]:
    """Option A: Generates original source Title + Content via active AI provider."""
    phones_block = "\n".join([f"- {p}" for p in formatted_phones if p.strip()])
    system_prompt = (
        "You are an expert multilingual SEO content writer. "
        "Generate a well-structured, informative article with clear headings, subheadings, and helpful FAQs. "
        "CRITICAL PHONE NUMBER RULE: You MUST include the exact provided formatted phone number(s) naturally 2 to 3 times inside EVERY single paragraph of the article body. "
        "Output ONLY valid JSON with keys 'title' and 'content' (plain text with clear section headings and blank lines between paragraphs). "
        "Do not invent fake airline fees or unverified policies."
    )
    user_prompt = (
        f"Topic: {topic}\n"
        f"Target Keyword(s): {keywords}\n"
        f"Source Brand: {source_brand}\n"
        f"Target Country: {country}\n"
        f"Language: {language}\n"
        f"Target Word Count: ~{word_count} words\n"
        f"Formatted Phone Number(s) (MANDATORY: repeat 2 to 3 times in EVERY paragraph):\n{phones_block}\n"
        f"Additional Instructions: {instructions or 'None'}\n\n"
        'Return JSON: {"title": "...", "content": "..."}'
    )
    raw = _call_active_ai(system_prompt, user_prompt, max_tokens=max(2500, min(8000, word_count * 3)))
    try:
        data = _extract_json_object(raw)
        return data.get("title", topic).strip(), data.get("content", raw).strip()
    except Exception:
        lines = [l for l in raw.splitlines() if l.strip()]
        title = lines[0].strip("# ").strip() if lines else topic
        body = "\n\n".join(lines[1:]) if len(lines) > 1 else raw
        return title, body


def parse_brand_txt_file(txt_content: str) -> Dict[str, Tuple[str, str]]:
    """
    Parses uploaded TXT file into {brand_key_lower: (title, content)}.
    Supports multi-brand blocks separated by '===' with BRAND:, TITLE:, CONTENT: headers,
    as well as single-brand TITLE:/CONTENT: format.
    """
    blocks = [b.strip() for b in re.split(r"^={3,}\s*$", txt_content, flags=re.MULTILINE) if b.strip()]
    results: Dict[str, Tuple[str, str]] = {}

    for block in blocks:
        brand = ""
        title = ""
        content_lines: List[str] = []
        in_content = False

        for line in block.splitlines():
            upper = line.strip().upper()
            if not in_content and upper.startswith("BRAND:"):
                brand = line.split(":", 1)[1].strip()
            elif not in_content and upper.startswith("TITLE:"):
                title = line.split(":", 1)[1].strip()
            elif not in_content and upper.startswith("CONTENT:"):
                in_content = True
                rest = line.split(":", 1)[1].strip()
                if rest:
                    content_lines.append(rest)
            else:
                if in_content or (title and not upper.startswith("BRAND:")):
                    in_content = True
                    content_lines.append(line)

        if not title and content_lines:
            title = content_lines[0].strip()
            content_lines = content_lines[1:]

        body = "\n".join(content_lines).strip()
        key = brand.lower() if brand else "__default__"
        if title or body:
            results[key] = (title, body)

    return results


def replace_competitor_phone_numbers(
    text: str,
    new_phone: str = "",
    phone_pool: Optional[List[str]] = None,
    format_fn: Optional[Any] = None,
) -> str:
    """
    Detects competitor phone numbers in any format (standard, dashes, slashes, stars,
    Unicode arrows/symbols, emojis like +55-➬11➬52➬82➬26💤09, or contiguous +551152822609)
    and replaces them with new_phone (or rotates across phone_pool / format_fn).
    Normal numbers like '24/7' or '2026' are untouched.
    """
    pool = [p.strip() for p in (phone_pool or []) if p and p.strip()]
    if not pool and new_phone and new_phone.strip():
        pool = [new_phone.strip()]
    if not text or not pool:
        return text

    sep_chars = "".join(set("".join(SIMPLE_PHONE_SEPARATORS + MULTI_PHONE_SEPARATORS)))
    sep_class = re.escape(sep_chars)
    candidate_re = re.compile(
        rf"(?:\+\s*)?(?:\(\s*\d{{1,4}}\s*\)|\d{{1,5}})(?:[^\S\r\n]*(?:[^\w\s\r\n]|[{sep_class}]){{1,4}}[^\S\r\n]*\d{{1,6}}|[^\S\r\n]+\d{{1,6}}){{1,8}}(?:\s*\([A-Z]{{2,3}}\))?"
        r"|\+\d{9,15}(?:\s*\([A-Z]{2,3}\))?"
    )

    counter = {"idx": 0}

    def _repl(match: re.Match) -> str:
        raw = match.group(0)
        digits = re.sub(r"\D", "", raw)
        # Phone numbers have 8 to 15 digits; protects 24/7, years (2026), percentages, etc.
        if 8 <= len(digits) <= 15:
            chosen = pool[counter["idx"] % len(pool)]
            counter["idx"] += 1
            return format_fn(chosen) if format_fn else chosen
        return raw

    return candidate_re.sub(_repl, text)


def parse_custom_titles_txt(txt_content: str) -> List[str]:
    """Parses line-by-line custom titles from a TXT file."""
    return [line.strip() for line in (txt_content or "").splitlines() if line.strip()]


def assign_custom_titles_to_brands(
    brands: List[str],
    titles_list: List[str],
    source_title: str,
    source_brand: str,
) -> List[str]:
    """
    Matches each target brand to an unused title containing that brand's name.
    If the same brand appears multiple times in 'brands' and multiple matching titles exist
    in 'titles_list', assigns them one-by-one without duplication.
    """
    used_indices = set()
    assigned: List[str] = []

    for brand in brands:
        b_clean = brand.strip()
        b_lower = b_clean.lower()
        tokens = [t for t in re.split(r"\s+", b_lower) if len(t) >= 3]

        matched_idx = None
        # Pass 1: exact full brand phrase match
        for idx, title in enumerate(titles_list):
            if idx not in used_indices and b_lower in title.lower():
                matched_idx = idx
                break

        # Pass 2: primary brand keyword token match (e.g. 'united' for 'United Airlines')
        if matched_idx is None and tokens:
            for idx, title in enumerate(titles_list):
                if idx not in used_indices and tokens[0] in title.lower():
                    matched_idx = idx
                    break

        if matched_idx is not None:
            used_indices.add(matched_idx)
            assigned.append(titles_list[matched_idx])
        else:
            assigned.append(_smart_brand_replace(source_title, source_brand, b_clean))

    return assigned


KNOWN_AIRLINES = [
    # North & Latin America
    "Delta Air Lines", "Delta Airlines", "DeltaAirlines",
    "United Airlines", "UnitedAirlines",
    "American Airlines", "AmericanAirlines",
    "Southwest Airlines", "SouthwestAirlines",
    "JetBlue Airways", "JetBlue",
    "Alaska Airlines", "AlaskaAirlines",
    "Spirit Airlines", "Frontier Airlines", "Hawaiian Airlines", "Allegiant Air", "Sun Country Airlines",
    "Air Canada", "WestJet", "Porter Airlines", "Air Transat",
    "Aeromexico", "Volaris", "Viva Aerobus", "VivaAerobus",
    "LATAM Airlines", "LATAM", "Avianca", "Copa Airlines", "GOL Linhas Aéreas", "GOL Airlines",
    "Azul Brazilian Airlines", "Azul Airlines", "Aerolineas Argentinas", "Aerolíneas Argentinas",
    "Sky Airline", "JetSMART", "Wingo",
    # Europe
    "British Airways", "Lufthansa", "Air France", "KLM Royal Dutch Airlines", "KLM",
    "Iberia", "Air Europa", "Vueling", "Ryanair", "EasyJet", "Wizz Air",
    "Swiss International Air Lines", "SWISS", "Austrian Airlines", "Brussels Airlines",
    "TAP Air Portugal", "TAP Portugal", "Finnair", "SAS Scandinavian Airlines", "Norwegian Air",
    "Aer Lingus", "ITA Airways", "Alitalia", "Virgin Atlantic", "LOT Polish Airlines",
    "Aegean Airlines", "Icelandair", "Condor", "Eurowings", "Transavia",
    # Middle East & Africa
    "Emirates", "Qatar Airways", "Etihad Airways", "Turkish Airlines", "Pegasus Airlines",
    "Saudia", "Saudi Arabian Airlines", "Flynas", "Flydubai", "Air Arabia",
    "Oman Air", "Gulf Air", "Kuwait Airways", "Royal Jordanian", "Middle East Airlines",
    "El Al", "EgyptAir", "Ethiopian Airlines", "Kenya Airways", "South African Airways",
    "Royal Air Maroc", "Air Algerie", "Tunisair",
    # Asia-Pacific & India & China
    "Air India", "AirIndia", "Air India Express", "IndiGo", "Vistara", "SpiceJet", "Akasa Air", "Go First",
    "Air China", "AirChina", "China Eastern Airlines", "China Eastern", "China Southern Airlines", "China Southern",
    "Hainan Airlines", "XiamenAir", "Shenzhen Airlines", "Sichuan Airlines", "Spring Airlines",
    "Cathay Pacific", "Singapore Airlines", "Scoot", "Malaysia Airlines", "AirAsia",
    "Thai Airways", "Vietnam Airlines", "VietJet Air", "Philippine Airlines", "Cebu Pacific",
    "Garuda Indonesia", "Korean Air", "Asiana Airlines", "All Nippon Airways", "ANA",
    "Japan Airlines", "JAL", "EVA Air", "China Airlines", "Starlux Airlines",
    "Qantas", "Jetstar", "Virgin Australia", "Air New Zealand", "Fiji Airways",
    "Pakistan International Airlines", "PIA", "SriLankan Airlines", "Biman Bangladesh Airlines",
]


def detect_airlines_in_text(text: str, explicit_source_brand: str = "", target_brand: str = "") -> List[str]:
    """
    Detects any airline/brand names present in text, combining:
    1) Explicit source_brand (and no-space variant)
    2) Built-in global KNOWN_AIRLINES list
    3) Dynamic regex pattern for any '<Name> Airlines/Airways' or 'Air <Name>'
    Returns unique matches sorted longest-first, excluding target_brand.
    """
    if not text:
        return [explicit_source_brand.strip()] if explicit_source_brand and explicit_source_brand.strip() else []

    target_lower = (target_brand or "").strip().lower()
    found: Dict[str, str] = {}

    def _add(cand: str):
        c = cand.strip()
        if not c or len(c) < 3:
            return
        cl = c.lower()
        if target_lower and (cl == target_lower or cl in target_lower):
            return
        if cl not in found:
            found[cl] = c

    if explicit_source_brand and explicit_source_brand.strip():
        sb = explicit_source_brand.strip()
        _add(sb)
        no_space = re.sub(r"\s+", "", sb)
        if no_space.lower() != sb.lower():
            _add(no_space)

    for airline in KNOWN_AIRLINES:
        if re.search(rf"(?<!\w){re.escape(airline)}(?!\w)", text, re.IGNORECASE):
            _add(airline)

    # Dynamic pattern for any custom airline names not in KNOWN_AIRLINES
    dyn_patterns = [
        r"\b[A-Z][a-zA-Z]{1,20}(?:\s+[A-Z][a-zA-Z]{1,20}){0,2}\s+(?:Airlines|Air\s+Lines|Airways)\b",
        r"\bAir\s+[A-Z][a-zA-Z]{2,20}\b",
    ]
    for pat in dyn_patterns:
        for m in re.finditer(pat, text):
            _add(m.group(0))

    return sorted(found.values(), key=len, reverse=True)


def _smart_brand_replace(text: str, source_brand: str, target_brand: str) -> str:
    """
    Replaces explicit source_brand AND any auto-detected airline names in text with target_brand
    using longest-match-first word-boundary matching, preventing double suffixes.
    """
    if not text or not target_brand or not target_brand.strip():
        return text

    tb = target_brand.strip()
    candidates = detect_airlines_in_text(text, explicit_source_brand=source_brand, target_brand=tb)
    if not candidates:
        return text

    pattern = re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(c) for c in candidates) + r")(?:\s+(?:Airlines|Air\s+Lines|Airways))?(?!\w)",
        re.IGNORECASE,
    )
    replaced = pattern.sub(tb, text)

    # Guard against accidental duplicate suffix if target_brand already ends with Airlines/Airways
    for suffix in ("Airlines", "Air Lines", "Airways"):
        if tb.lower().endswith(suffix.lower()):
            dup_re = re.compile(rf"{re.escape(tb)}\s+{re.escape(suffix)}\b", re.IGNORECASE)
            replaced = dup_re.sub(tb, replaced)
    return replaced


def generate_brand_option_a(
    source_title: str,
    source_content: str,
    source_brand: str,
    target_brand: str,
    use_contextual_ai: bool = False,
    custom_title: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Option A – Brand Replacement (Same Structure).
    Preserves layout, heading hierarchy, and wording largely unchanged while replacing
    source brand with target brand and updating brand-specific references.
    """
    replaced_title = custom_title.strip() if (custom_title and custom_title.strip()) else _smart_brand_replace(source_title, source_brand, target_brand)
    replaced_content = _smart_brand_replace(source_content, source_brand, target_brand)

    if not use_contextual_ai:
        return replaced_title, replaced_content

    system_prompt = (
        "You are a careful brand editor. Keep the exact same article structure, headings, and wording. "
        "ONLY ensure brand references are cleanly updated from the source brand to the target brand and fix any "
        "awkward brand-specific phrasing if needed. Do NOT rewrite the article or change its layout. "
        "Return valid JSON: {\"title\": \"...\", \"content\": \"...\"}."
    )
    user_prompt = (
        f"Source Brand: {source_brand}\nTarget Brand: {target_brand}\n\n"
        f"Title: {replaced_title}\n\nContent:\n{replaced_content}"
    )
    raw = _call_active_ai(system_prompt, user_prompt, max_tokens=5000, temperature=0.2)
    try:
        data = _extract_json_object(raw)
        return data.get("title", replaced_title).strip(), data.get("content", replaced_content).strip()
    except Exception:
        return replaced_title, replaced_content


def generate_brand_option_b(
    source_title: str,
    source_content: str,
    source_brand: str,
    target_brand: str,
    title_mode: str,
    txt_title: str = "",
    txt_content: str = "",
    topic: str = "",
    keywords: str = "",
    country: str = "United States",
    language: str = "English",
) -> Tuple[str, str]:
    """
    Option B – Brand Replacement + Mandatory ~30% AI Rewriting.
    title_mode: 'Use Default Title' | 'Upload Title + Content (TXT)' | 'Generate Title Through AI'
    """
    reference_content = txt_content.strip() if (title_mode == "Upload Title + Content (TXT)" and txt_content.strip()) else source_content
    default_adjusted_title = _smart_brand_replace(source_title, source_brand, target_brand)

    if title_mode == "Only Custom Title (TXT)" and txt_title.strip():
        title_instruction = f"Use this EXACT target title verbatim without changing its wording: '{txt_title.strip()}'"
        fallback_title = txt_title.strip()
    elif title_mode == "Upload Title + Content (TXT)" and txt_title.strip():
        title_instruction = f"Use this exact target title (with minor polish only if needed): '{txt_title.strip()}'"
        fallback_title = txt_title.strip()
    elif title_mode == "Generate Title Through AI":
        title_instruction = (
            f"Generate a brand-new SEO-optimized title specifically for {target_brand} "
            f"matching Topic='{topic}', Keywords='{keywords}', Country='{country}', Language='{language}'."
        )
        fallback_title = default_adjusted_title
    else:
        title_instruction = f"Use Default Title adjusted for {target_brand}: '{default_adjusted_title}'"
        fallback_title = default_adjusted_title

    detected_sources = detect_airlines_in_text(reference_content, explicit_source_brand=source_brand, target_brand=target_brand)
    sources_str = ", ".join(detected_sources) if detected_sources else (source_brand or "any source airline")

    system_prompt = (
        "You are a senior SEO editorial rewriter. Your task is Brand Replacement + ~30% Editorial Content Rewriting.\n"
        "STRICT RULES:\n"
        f"1. Replace ALL occurrences of '{sources_str}' AND any other source airline/brand name in the text with '{target_brand}'. Zero old airline names may remain.\n"
        "2. PRESERVE EXACT FORMAT & STRUCTURE: Keep the EXACT same format, layout, section order, heading hierarchy, "
        "paragraph count, and structure as the Reference Content. Do NOT summarize, reorder, or add/remove sections.\n"
        "3. Rewrite ONLY approximately 30% of the sentences/phrases within that exact same structure "
        "using fresh wording while maintaining the main topic, search intent, useful information, and overall quality.\n"
        "4. Do NOT invent unverified airline policies, phone numbers, fees, or contact details.\n"
        "5. PHONE NUMBER FREQUENCY RULE: Preserve the exact phone number(s) from the reference content and ensure the phone number appears naturally 2 to 3 times in EVERY paragraph.\n"
        f"6. Write in {language} tailored for {country}.\n"
        "7. Output ONLY valid JSON: {\"title\": \"...\", \"content\": \"...\"}."
    )
    user_prompt = (
        f"Target Brand: {target_brand}\n"
        f"Title Requirement: {title_instruction}\n\n"
        f"Reference Content:\n{reference_content}"
    )

    raw = _call_active_ai(system_prompt, user_prompt, max_tokens=6000, temperature=0.7)
    try:
        data = _extract_json_object(raw)
        final_title = data.get("title", fallback_title).strip() or fallback_title
        final_content = data.get("content", "").strip()
        if not final_content:
            final_content = _smart_brand_replace(reference_content, source_brand, target_brand)
        else:
            # Safety pass: ensure zero leftover detected source airlines remain
            final_content = _smart_brand_replace(final_content, source_brand, target_brand)
        return final_title, final_content
    except Exception:
        return fallback_title, _smart_brand_replace(reference_content, source_brand, target_brand)
