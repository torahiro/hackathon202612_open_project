"""文章どうしの「似ている度合い」を出す

日本語は単語の区切りがないので、2文字ずつの組(バイグラム)に分けて比べる。
英数字(CORS、Leaflet など)は単語のまま比べ、一致したら重めに数える。
"""
import re

_ASCII_WORD = re.compile(r"[a-z0-9_.\-]{2,}")
# 英数字・空白・句読点・かっこ(全角も含む)は日本語のバイグラムから外す
_NON_JA = re.compile(r"[a-z0-9_.\-\s、。!?():,！？（）：，「」]")


def grams(text):
    normalized_text = str(text or "").lower()
    tokens = set(_ASCII_WORD.findall(normalized_text))
    japanese_text = _NON_JA.sub("", normalized_text)
    tokens.update(
        japanese_text[index:index + 2]
        for index in range(len(japanese_text) - 1)
    )
    return tokens


def similarity(a, b):
    """0以上の値。0.25 あたりから「似ている」とみなす"""
    left_grams = grams(a)
    right_grams = grams(b)
    if not left_grams or not right_grams:
        return 0.0
    matches = sum(
        2 if len(token) > 2 else 1
        for token in left_grams
        if token in right_grams
    )
    return matches / min(len(left_grams), len(right_grams))


def find_similar(text, entries, skip_id=None, limit=3, threshold=0.25):
    """辞書のエントリ(dict)から、text に似ていて解決方法があるものを返す"""
    if len(str(text or "").strip()) < 4:
        return []
    scored = []
    for entry in entries:
        if entry["id"] == skip_id or not entry["s"]:
            continue
        score = similarity(text, entry["p"] + " " + entry["s"])
        if score >= threshold:
            scored.append((score, entry))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [e for _, e in scored[:limit]]
