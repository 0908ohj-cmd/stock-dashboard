"""앱 입장 비밀번호 — 친구들과 공유하는 공용 비밀번호 하나.

저장소가 공개라 링크만 알면 누구나 들어와 백업 복원·섹터 분류 편집으로 GitHub에 커밋할 수 있었다.
비밀번호는 Streamlit Secrets의 APP_PASSWORD에 둔다(코드·저장소에는 없다).
APP_PASSWORD가 없으면 잠그지 않는다 — 배포가 Secrets 등록보다 먼저 나가도 앱이 막히지 않게.
"""
import hmac

SECRET_KEY = 'APP_PASSWORD'
_SESSION_KEY = 'app_authed'


def password_matches(entered: str, expected: str) -> bool:
    """공백을 뺀 입력이 비밀번호와 같은지. 비교 시간으로 글자 수를 짐작하지 못하게 compare_digest."""
    if not expected:
        return False
    return hmac.compare_digest((entered or '').strip().encode(), expected.encode())


def _expected_password(st) -> str:
    try:
        return str(st.secrets.get(SECRET_KEY, '') or '').strip()
    except Exception:       # 로컬에 secrets.toml이 없으면 st.secrets 접근 자체가 예외
        return ''


def require_password() -> None:
    """비밀번호를 통과하지 못했으면 입력창만 그리고 st.stop()으로 나머지 화면을 막는다."""
    import streamlit as st

    expected = _expected_password(st)
    if not expected or st.session_state.get(_SESSION_KEY):
        return

    st.markdown('### 🔒 Stock Watchlist')
    with st.form('app_login', clear_on_submit=True):
        entered = st.text_input('비밀번호', type='password')
        submitted = st.form_submit_button('입장')
    if submitted:
        if password_matches(entered, expected):
            st.session_state[_SESSION_KEY] = True
            st.rerun()
        st.error('비밀번호가 틀렸습니다.')
    st.stop()
