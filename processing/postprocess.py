import re

PLATE_REGEX = re.compile(r"^[A-Z]{2}\d{3}[A-Z]{2}$")


def _replace_by_position(raw: str) -> str:
    cleaned = list(raw)
    digit_positions = {2, 3, 4}
    letter_positions = {0, 1, 5, 6}
    for idx, char in enumerate(cleaned):
        if idx in digit_positions:
            if char == "O":
                cleaned[idx] = "0"
            elif char == "B":
                cleaned[idx] = "8"
            elif char == "I":
                cleaned[idx] = "1"
            elif char == "S":
                cleaned[idx] = "5"
        elif idx in letter_positions:
            if char == "0":
                cleaned[idx] = "O"
            elif char == "8":
                cleaned[idx] = "B"
            elif char == "1":
                cleaned[idx] = "I"
    return "".join(cleaned)


def postprocess_plate(text: str) -> dict:
    alnum = re.sub(r"[^A-Z0-9]", "", text.upper())
    trimmed = alnum[:7]
    corrected = _replace_by_position(trimmed) if len(trimmed) == 7 else trimmed
    is_valid = bool(PLATE_REGEX.match(corrected))
    return {
        "raw": text,
        "normalized": corrected,
        "is_valid": is_valid,
        "expected_format": "LLNNNLL",
    }
