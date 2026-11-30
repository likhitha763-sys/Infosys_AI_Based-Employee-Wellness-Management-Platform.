"""Translated screen text for the Streamlit frontend.

Pages call t("key") to get text in the chosen language. All texts come from the
backend (backend/app/locales), so there is one place to edit translations.
If the backend cannot be reached, English text is used, then the key itself.
"""

import streamlit as st

import api_client

DEFAULT_LANGUAGE = "en"
FALLBACK_LANGUAGES = {DEFAULT_LANGUAGE: "English"}


def current_language():
    """The language chosen for this browser session."""
    return st.session_state.get("language", DEFAULT_LANGUAGE)


def _texts_for(code):
    """Texts for one language, fetched once per session and then remembered."""
    cache = st.session_state.setdefault("translation_cache", {})
    if code not in cache:
        data, error = api_client.get_translations(code)
        if error or not data:
            return {}  # not remembered, so the next page load tries again
        cache[code] = data["texts"]
    return cache[code]


def t(key):
    """Text for a key in the current language (English, then the key, as backups)."""
    texts = _texts_for(current_language())
    if key in texts:
        return texts[key]
    english = _texts_for(DEFAULT_LANGUAGE)
    return english.get(key, key)


def language_options():
    """{code: name} for the selector. Falls back to English if the backend is down."""
    options = st.session_state.get("language_options")
    if options:
        return options
    data, error = api_client.get_languages()
    if error or not data:
        return FALLBACK_LANGUAGES
    options = {item["code"]: item["name"] for item in data["languages"]}
    st.session_state["language_options"] = options
    return options


def use_saved_language(token):
    """After login: switch the screen to the language saved in the user's profile."""
    data, error = api_client.get_user_language(token)
    if data and not error:
        st.session_state["language"] = data["language"]


def render_language_selector(token=None):
    """A language dropdown. If logged in, the choice is saved to the user's profile."""
    options = language_options()
    codes = list(options)
    current = current_language()
    if current not in codes:
        current = DEFAULT_LANGUAGE

    chosen = st.selectbox(
        t("language_label"),
        codes,
        index=codes.index(current),
        format_func=lambda code: options[code],
        key="language_select",
    )
    if chosen == current:
        return

    st.session_state["language"] = chosen
    if token:
        try:
            _, error = api_client.set_user_language(token, chosen)
        except api_client.SessionExpiredError:
            return  # the page itself will ask the user to log in again
        if error:
            st.warning(error)
    st.rerun()