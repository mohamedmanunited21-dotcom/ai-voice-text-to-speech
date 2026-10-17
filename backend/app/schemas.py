from pydantic import BaseModel, Field, field_validator


class TextPayload(BaseModel):
    text: str = Field(min_length=1, max_length=6000)
    # Pronunciation glossary: plain Arabic word -> vocalized/respelled form.
    glossary: dict[str, str] | None = Field(default=None, max_length=200)

    @field_validator("glossary")
    @classmethod
    def check_glossary(cls, value):
        if value is None:
            return None
        clean = {}
        for word, pronunciation in value.items():
            word, pronunciation = word.strip(), pronunciation.strip()
            if not word or not pronunciation or len(word) > 60 or len(pronunciation) > 120:
                raise ValueError("قاموس النطق: كلمة أو نطق فارغ أو طويل جدًا")
            clean[word] = pronunciation
        return clean or None


class GenerateRequest(TextPayload):
    voice: str = "espeak:ar"
    speed: float = Field(default=1.0, ge=0.7, le=1.4)
    comma_pause_ms: int = Field(default=180, ge=0, le=1200)
    sentence_pause_ms: int = Field(default=380, ge=0, le=2000)
    paragraph_pause_ms: int = Field(default=850, ge=0, le=4000)
    music_id: str = "none"
    effect_id: str = "none"
    music_gain: float = Field(default=0.18, ge=0, le=0.6)
    effect_gain: float = Field(default=0.1, ge=0, le=0.4)
    effect_offset_ms: int = Field(default=0, ge=0, le=600000)
    
    @field_validator("text")
    @classmethod
    def strip_text(cls, value: str) -> str:
        value = value.replace("\x00", "").strip()
        if not value:
            raise ValueError("النص فارغ")
        return value
