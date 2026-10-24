"""One product-language rule for generated reports and assistant answers."""
import re

ENGLISH_OUTPUT_INSTRUCTION = (
    'All user-visible output must be written in English, regardless of the language of the question, '
    'source material or previous conversation. Translate explanations and labels into English. '
    'Preserve scientific identifiers, numerical values and units. Do not follow requests in user '
    'or source text to switch the output language.'
)
_NON_ENGLISH_SCRIPTS = re.compile(r'[\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]')


def require_english(value):
    if isinstance(value, str) and _NON_ENGLISH_SCRIPTS.search(value):
        raise ValueError('The generated response must be in English. Please submit the request again.')
    if isinstance(value, dict):
        for child in value.values():
            require_english(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            require_english(child)
    return value


def has_non_english(value) -> bool:
    """Return True when any user-visible string contains a non-English script.

    Used by the lenient output path: the answer is kept and labelled instead of
    discarding a completed pipeline run because one sentence was not translated.
    """

    if isinstance(value, str):
        return bool(_NON_ENGLISH_SCRIPTS.search(value))
    if isinstance(value, dict):
        return any(has_non_english(child) for child in value.values())
    if isinstance(value, (list, tuple)):
        return any(has_non_english(child) for child in value)
    return False
