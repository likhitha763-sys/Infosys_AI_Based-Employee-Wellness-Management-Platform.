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
    """After login: ask the sidebar to switch to the language saved in the profile."""
    data, error = api_client.get_user_language(token)
    if data and not error:
        st.session_state["pending_language"] = data["language"]


def _on_language_change():
    """Runs when the user picks a language: apply it, and save it if logged in."""
    code = st.session_state.get("language_select", DEFAULT_LANGUAGE)
    st.session_state["language"] = code
    st.session_state.pop("language_error", None)

    token = st.session_state.get("token")
    if not token:
        return
    try:
        _, error = api_client.set_user_language(token, code)
    except api_client.SessionExpiredError:
        return  # the page itself will ask the user to log in again
    if error:
        st.session_state["language_error"] = error


def render_language_selector():
    """A language dropdown. If logged in, the choice is saved to the user's profile."""
    options = language_options()
    codes = list(options)

    pending = st.session_state.pop("pending_language", None)
    if pending in codes:
        st.session_state["language"] = pending
        st.session_state["language_select"] = pending

    current = current_language()
    if current not in codes:
        current = DEFAULT_LANGUAGE
    if st.session_state.get("language_select") not in codes:
        st.session_state["language_select"] = current

    st.caption(t("language_label"))
    st.selectbox(
        "Language",
        codes,
        format_func=lambda code: options[code],
        key="language_select",
        on_change=_on_language_change,
        label_visibility="collapsed",
    )
    error = st.session_state.pop("language_error", None)
    if error:
        st.warning(error)
        
def tr(key, default):
    """Text for a key in the current language.

    If the key is missing there, English is used, then `default` (the English
    text written right in the page). So a page never shows a raw key.
    """
    texts = _texts_for(current_language())
    if key in texts:
        return texts[key]
    return _texts_for(DEFAULT_LANGUAGE).get(key, default)


def trf(key, default, **values):
    """Like tr(), but fills in {placeholders}, e.g. trf("hello", "Hi {name}", name="Asha")."""
    template = tr(key, default)
    try:
        return template.format(**values)
    except (KeyError, IndexError, ValueError):
        return default.format(**values)  # a broken translation falls back to English