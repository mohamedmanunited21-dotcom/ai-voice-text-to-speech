"""Arabic direction heuristics and clearly labelled limited diacritization.

An optional CATT model can be enabled with DIACRITIZER=catt. It is NOT installed
by default, and its model weights are downloaded separately per CATT instructions.
"""
import os
import re
from functools import lru_cache

HARAKAT = re.compile(r"[\u064b-\u0652\u0670]")
AR_WORD = re.compile(r"[\u0621-\u064a]+(?:[\u064b-\u0652\u0670]+[\u0621-\u064a]*)*")
# Case endings (iʿrab) are deliberately omitted for nouns: they depend on the sentence
# role, which a word-level dictionary cannot know. Fixed adverbial forms are kept.
DICTIONARY = {
    "في": "فِي", "من": "مِنْ", "على": "عَلَى", "إلى": "إِلَى", "عن": "عَنْ",
    "هذا": "هَذَا", "هذه": "هَذِهِ", "ذلك": "ذَلِكَ", "الذي": "الَّذِي",
    "التي": "الَّتِي", "كان": "كَانَ", "كانت": "كَانَتْ", "هو": "هُوَ",
    "هي": "هِيَ", "نحن": "نَحْنُ", "أنا": "أَنَا", "أنت": "أَنْتَ",
    "اللغة": "اللُّغَة", "العربية": "الْعَرَبِيَّة", "صوت": "صَوْت",
    "النص": "النَّصّ", "النصوص": "النُّصُوص", "العالم": "الْعَالَم",
    "مرحبا": "مَرْحَبًا", "السلام": "السَّلَام", "عليكم": "عَلَيْكُمْ",
    "الله": "اللَّه", "اليوم": "الْيَوْم", "صباحا": "صَبَاحًا",
    "مساء": "مَسَاءً", "الخير": "الْخَيْر", "مصر": "مِصْر",
    "السودان": "السُّودَان", "السعودية": "السُّعُودِيَّة",
    "ذهب": "ذَهَبَ", "الطالب": "الطَّالِب", "المدرسة": "الْمَدْرَسَة",
    "جميل": "جَمِيل", "قصة": "قِصَّة", "أهلا": "أَهْلًا",
}


def limited_diacritize(text: str, glossary: dict[str, str] | None = None, use_default: bool = True) -> tuple[str, int]:
    table = {**(DICTIONARY if use_default else {}), **(glossary or {})}
    replaced = 0
    def convert(match: re.Match[str]) -> str:
        nonlocal replaced
        word = match.group()
        if HARAKAT.search(word):
            return word  # manual diacritics always have precedence
        result = table.get(word)
        if result is not None:
            replaced += 1
            return result
        return word
    return AR_WORD.sub(convert, text), replaced


def apply_glossary(text: str, glossary: dict[str, str] | None) -> str:
    """Apply only the user's pronunciation glossary (words with manual harakat are untouched)."""
    return limited_diacritize(text, glossary, use_default=False)[0] if glossary else text


@lru_cache(maxsize=1)
def _get_catt():
    from catt_tashkeel import CATTEncoderOnly
    return CATTEncoderOnly()


def diacritize(text: str, glossary: dict[str, str] | None = None) -> dict:
    text = normalize_numbers(text)
    if os.getenv("DIACRITIZER", "limited") == "catt":
        try:
            # Preserve segments already containing harakat (including user edits).
            # Token-based CATT output alignment is model-specific. Avoid overwriting
            # existing vocalized words: apply CATT only to paragraphs with no harakat.
            chunks = re.split(r"(\n+)", text)
            results = []
            for chunk in chunks:
                if not chunk or chunk.isspace() or HARAKAT.search(chunk):
                    results.append(chunk)
                else:
                    results.append(_get_catt().do_tashkeel(chunk, verbose=False))
            return {"text": "".join(results), "mode": "catt", "warning": "راجع التشكيل آليًا، خصوصًا الأسماء والحالات الإعرابية."}
        except Exception as exc:
            fallback, count = limited_diacritize(text, glossary)
            return {"text": fallback, "mode": "limited", "matches": count, "warning": f"تعذر تشغيل CATT ({type(exc).__name__})؛ تم تطبيق قاموس محدود فقط. راجع النص يدويًا."}
    output, count = limited_diacritize(text, glossary)
    return {"text": output, "mode": "limited", "matches": count, "warning": "التشكيل التجريبي يغطي كلمات محدودة فقط ولا يضيف حركات الإعراب الأخيرة؛ لا يُعد تشكيلاً آليًا كاملًا. يمكن تثبيت CATT اختياريًا أو تعديل النص يدويًا."}


STYLES = [
    ("ad", "إعلاني حيوي", ["اشتري", "احصل", "خصم", "عرض", "منتج", "اطلب", "حصري"], "music_hope"),
    ("news", "إخباري رسمي", ["أعلنت", "صرح", "الوزارة", "اليوم", "خبر", "عاجل", "وكالة"], "none"),
    ("story", "قصصي هادئ", ["كان يا", "قصة", "حكاية", "فجأة", "يحكى", "ذات يوم"], "music_ambient"),
    ("documentary", "وثائقي تأملي", ["تاريخ", "الطبيعة", "السودان", "البيئة", "المزارع", "المحيط", "الحضارة"], "music_ambient"),
    ("education", "تعليمي واضح", ["نتعلم", "الدرس", "شرح", "الخطوة", "تعريف", "كيف", "مثال"], "none"),
]


def suggest_style(text: str) -> dict:
    scores = [(sum(text.lower().count(w) for w in words), key, name, bg) for key, name, words, bg in STYLES]
    score, key, name, bg = max(scores, key=lambda s: s[0])
    if score == 0:
        key, name, bg = "neutral", "سرد محايد", "none"
    return {
        "id": key, "name": name, "music_id": bg,
        "confidence": "heuristic-low" if score <= 1 else "heuristic-medium",
        "explanation": "اقتراح استدلالي بالكلمات المفتاحية، قابل للتغيير وليس تحليل مشاعر بنموذج ذكاء اصطناعي.",
        "voice_tone_controlled": False,
    }


ABBREVIATIONS = {"د.", "أ.", "م.", "أ.د.", "ا.د.", "Dr.", "Mr.", "Mrs.", "Ms.", "St."}
CLAUSE_END = ("،", ",", ":", "؛")


def _merge_abbreviations(sentences: list[str]) -> list[str]:
    """Re-join pieces that were split after an abbreviation such as 'د.'."""
    merged: list[str] = []
    carry = ""
    for piece in sentences:
        piece = f"{carry} {piece}" if carry else piece
        carry = piece if piece.split()[-1] in ABBREVIATIONS else ""
        if not carry:
            merged.append(piece)
    if carry:
        merged.append(carry)
    return merged


def split_passages(text: str) -> list[tuple[str, str]]:
    """Return (content, pause_kind_after) preserving paragraph vs sentence breaks."""
    units: list[tuple[str, str]] = []
    for paragraph in re.split(r"\n\s*\n+", text):
        if not paragraph.strip():
            continue
        # Single newlines count as sentence boundaries, not silent paragraph breaks.
        sentences = re.split(r"(?<=[.!؟!؛،,:])\s+|\n+", paragraph.strip())
        cleaned = _merge_abbreviations([s.strip() for s in sentences if s.strip()])
        for j, sentence in enumerate(cleaned):
            units.append((sentence, ("comma" if sentence.endswith(CLAUSE_END) else "sentence") if j < len(cleaned) - 1 else "paragraph"))
    if units:
        units[-1] = (units[-1][0], "none")
    return units


# ---------------------------------------------------------------- numbers -> spoken Arabic
# Words are written without final case endings (same policy as DICTIONARY). Gender
# agreement with the counted noun is not modelled: counts use the masculine forms.
_ONES = ["صِفْر", "وَاحِد", "اثْنَان", "ثَلَاثَة", "أَرْبَعَة", "خَمْسَة", "سِتَّة", "سَبْعَة", "ثَمَانِيَة", "تِسْعَة"]
_TEENS = {10: "عَشَرَة", 11: "أَحَدَ عَشَرَ", 12: "اثْنَا عَشَرَ", 13: "ثَلَاثَةَ عَشَرَ", 14: "أَرْبَعَةَ عَشَرَ",
          15: "خَمْسَةَ عَشَرَ", 16: "سِتَّةَ عَشَرَ", 17: "سَبْعَةَ عَشَرَ", 18: "ثَمَانِيَةَ عَشَرَ", 19: "تِسْعَةَ عَشَرَ"}
_TENS = {20: "عِشْرُون", 30: "ثَلَاثُون", 40: "أَرْبَعُون", 50: "خَمْسُون", 60: "سِتُّون", 70: "سَبْعُون", 80: "ثَمَانُون", 90: "تِسْعُون"}
_HUNDREDS = {1: "مِئَة", 2: "مِئَتَان", 3: "ثَلَاثُمِئَة", 4: "أَرْبَعُمِئَة", 5: "خَمْسُمِئَة", 6: "سِتُّمِئَة", 7: "سَبْعُمِئَة", 8: "ثَمَانُمِئَة", 9: "تِسْعُمِئَة"}
# (value, singular, dual, plural for counts 3-10, accusative singular for counts 11-99)
_SCALES = [
    (10**9, "مِلْيَار", "مِلْيَارَان", "مِلْيَارَات", "مِلْيَارًا"),
    (10**6, "مِلْيُون", "مِلْيُونَان", "مَلَايِين", "مِلْيُونًا"),
    (10**3, "أَلْف", "أَلْفَان", "آلَاف", "أَلْفًا"),
]
_MAX_SPOKEN = 10**12 - 1


def _below_100(n: int) -> str:
    if n < 10:
        return _ONES[n]
    if n < 20:
        return _TEENS[n]
    unit, ten = n % 10, n // 10 * 10
    return f"{_ONES[unit]} وَ{_TENS[ten]}" if unit else _TENS[ten]


def _below_1000(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    parts = [p for p in (_HUNDREDS.get(hundreds), _below_100(rest) if rest else None) if p]
    return " وَ".join(parts)


def int_to_arabic_words(n: int) -> str:
    """Cardinal number -> vocalized Arabic words. Beyond 999 billion, digits are read one by one."""
    if n < 0:
        return "سَالِب " + int_to_arabic_words(-n)
    if n == 0:
        return _ONES[0]
    if n > _MAX_SPOKEN:
        return digits_to_words(str(n))
    parts = []
    for value, single, dual, plural, accusative in _SCALES:
        group, n = divmod(n, value)
        if not group:
            continue
        tail = group % 100
        if group == 1:
            parts.append(single)
        elif group == 2:
            parts.append(dual)
        elif 3 <= tail <= 10:
            parts.append(f"{_below_1000(group)} {plural}")
        elif tail >= 11:
            parts.append(f"{_below_1000(group)} {accusative}")
        else:
            words = _below_1000(group)
            if tail == 2:  # e.g. 102 thousand: the dual loses its nun before the counted noun
                words = words[: -len("اثْنَان")] + "اثْنَا"
            parts.append(f"{words} {single}")
    if n:
        parts.append(_below_1000(n))
    return " وَ".join(parts)


def digits_to_words(digits: str) -> str:
    return " ".join(_ONES[int(d)] for d in digits)


_NUMBER_TRANSLATION = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٬٫٪", "01234567890123456789,.%")
_NUMBER = re.compile(r"(?<![\d.])(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?(\s*%)?(?!\d)")


def _spell_number(match: re.Match[str]) -> str:
    whole, fraction, percent = match.group(1).replace(",", ""), match.group(2), match.group(3)
    if (len(whole) > 1 and whole.startswith("0") and fraction is None) or len(whole) > 12:
        words = digits_to_words(whole)  # phone numbers, codes, huge values
    else:
        words = int_to_arabic_words(int(whole))
    if fraction:
        words += " فَاصِلَة " + digits_to_words(fraction)
    if percent:
        words += " فِي الْمِئَة"
    return words


def normalize_numbers(text: str) -> str:
    """Replace Arabic-Indic/Latin digits, decimals, thousands separators and % with spoken words."""
    return _NUMBER.sub(_spell_number, text.translate(_NUMBER_TRANSLATION))
