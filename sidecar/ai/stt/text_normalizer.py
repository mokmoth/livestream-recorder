"""Traditional-to-Simplified Chinese text normalization using OpenCC."""

from opencc import OpenCC

_converter = OpenCC("t2s")


def normalize_chinese(text: str) -> str:
    """Convert Traditional Chinese characters to Simplified Chinese.

    Already-Simplified text is returned unchanged.
    Empty strings are returned as-is.

    Args:
        text: Input string, may contain Traditional or Simplified Chinese.

    Returns:
        String with Traditional Chinese converted to Simplified.
    """
    if not text:
        return text
    return _converter.convert(text)
