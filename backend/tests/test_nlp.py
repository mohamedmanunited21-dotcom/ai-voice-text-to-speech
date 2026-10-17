from app.nlp import DICTIONARY, diacritize, split_passages, suggest_style


def test_preserve_manual_diacritics():
    result = diacritize("ذَهَبَ الطالب إلى المدرسة")
    assert result["text"].startswith("ذَهَبَ")
    assert DICTIONARY["الطالب"] in result["text"]
    assert result["mode"] == "limited"


def test_paragraphs_and_sentences():
    lines = split_passages("هذا نص. وهذا نص آخر.\n\nفقرة جديدة؟")
    assert len(lines) == 3
    assert lines[0][1] == "sentence"
    assert lines[1][1] == "paragraph"
    assert lines[2][1] == "none"


def test_style_is_transparent_heuristic():
    result = suggest_style("في السودان بدأت حكاية المزارع")
    assert result["id"] == "documentary"
    assert result["voice_tone_controlled"] is False


def test_comma_pause_detection():
    parts = split_passages("الصباح جميل، والجو معتدل. يوم جميل.")
    assert len(parts) == 3
    assert parts[0][1] == "comma"


def test_no_fixed_case_ending_on_nouns():
    text = diacritize("في السودان")["text"]
    assert text.endswith(DICTIONARY["السودان"])
    assert text[-1] not in "\u064b\u064c\u064d\u064e\u064f\u0650"


def test_abbreviation_not_split():
    parts = split_passages("قال د. أحمد إن السعر جيد. نعم")
    assert parts[0][0] == "قال د. أحمد إن السعر جيد."
    assert len(parts) == 2


def test_colon_is_clause_pause():
    parts = split_passages("قال: نعم. تم")
    assert parts[0] == ("قال:", "comma")


def test_integers_to_words():
    from app.nlp import int_to_arabic_words as w
    assert w(0) == "صِفْر"
    assert w(11) == "أَحَدَ عَشَرَ"
    assert w(21) == "وَاحِد وَعِشْرُون"
    assert w(2026) == "أَلْفَان وَسِتَّة وَعِشْرُون"
    assert w(3000) == "ثَلَاثَة آلَاف"
    assert w(15000) == "خَمْسَةَ عَشَرَ أَلْفًا"
    assert w(102000) == "مِئَة وَاثْنَا أَلْف"
    assert w(1_500_000) == "مِلْيُون وَخَمْسُمِئَة أَلْف"
    assert w(2_000_000) == "مِلْيُونَان"
    assert w(10**12).split()[0] == "وَاحِد"  # beyond range: digit by digit


def test_normalize_numbers_forms():
    from app.nlp import normalize_numbers as n
    assert "فَاصِلَة" in n("بنسبة 3.5") and "." not in n("بنسبة 3.5")
    assert n("٢٠٢٦") == n("2026") and "أَلْفَان" in n("عام2026")
    assert n("1,000") == n("1000") == "أَلْف"
    assert n("50%").endswith("فِي الْمِئَة")
    assert n("0123") == "صِفْر وَاحِد اثْنَان ثَلَاثَة"  # leading zero: read as digits
    assert n("انتهى.") == "انتهى."
    assert n("5.") == n("5") + "."  # sentence-final period is not a decimal point


def test_diacritize_converts_numbers():
    assert "2026" not in diacritize("عام 2026")["text"]


def test_glossary_overrides_dictionary_but_not_manual_harakat():
    out = diacritize("في السودان", {"السودان": "سُودَان"})["text"]
    assert out.endswith("سُودَان") and "السُّودَان" not in out
    from app.nlp import apply_glossary
    assert apply_glossary("سيسم", {"سيسم": "سِيسَم"}) == "سِيسَم"
    assert apply_glossary("سِيسَم", {"سيسم": "x"}) == "سِيسَم"
    assert apply_glossary("سيسم", None) == "سيسم"
