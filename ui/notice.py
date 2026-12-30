"""📢 업데이트 안내 팝업 — 사이트에 처음 들어올 때(세션당 1번) 띄운다.

새 안내를 올리면 NOTICE_VERSION과 NOTICE_UNTIL을 **함께** 바꿀 것.
- NOTICE_VERSION(게시일) — 바뀌면 같은 세션·'다시 보지 않기'를 누른 브라우저에도 새 안내가 다시 뜬다.
- NOTICE_UNTIL(자동 팝업 마지막 날) — VERSION만 올리고 이걸 빠뜨리면 UNTIL이 게시일보다 앞이 되어
  자동 팝업이 아예 안 뜬다. tests/test_notice.py가 UNTIL ≥ VERSION을 검사한다(#42 L12).
사이드바 '📢 업데이트 안내' 버튼으로 언제든 다시 열 수 있다.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo

import streamlit as st

NOTICE_VERSION = '2026-12-31'
NOTICE_UNTIL = date(2027, 1, 7)     # 이 날까지(포함)만 자동으로 띄운다 — 이후엔 사이드바 버튼으로만. VERSION과 함께 바꿀 것

NOTICE_MD = """
**섹터 분류와 주도섹터 탭이 크게 바뀌었습니다.**
둘러보시고 **이해가 안 가는 부분이나 피드백**이 있으면 회신 부탁드립니다.

---

**🧭 주도섹터 탭**

- **섹터 분류를 새로 했습니다** — 회사 업종이 아니라 **주가가 같이 움직이는 테마**로 묶었습니다 (예: 우리넷·한컴위드 = 양자보안)
- **🚀 현재 주도 — 10EMA(PP)용** 추가 — 최근 1주·1개월 동안 실제로 오른 섹터와 종목을 강한 순으로 보여줍니다. 매수 신호가 아니라 **관심 종목을 추리는 용도**입니다
- **🔥 급부상**은 화면에서 뺐습니다 — 지금 오르는 섹터는 '현재 주도'에서 보세요
- **표에서 정렬·필터** — 열 이름 옆 ▼를 누르면 됩니다
- **섹터 종목 추가** — 섹터마다 비교할 종목을 늘렸습니다. 추세추종 탭 목록에 없는 종목은 '추세추종 탭에 없음'으로 표시됩니다

**📊 추세추종 탭**

- **찐반등 매수 유효기간 5거래일 → 3거래일** (DAY3~5)

**🕯️ 10EMA(PP) 탭**

- 새로 추가한 섹터 종목도 함께 찾습니다. 추세추종 탭 목록에 없으면 종목명 옆에 '(추세추종 탭에 없음)'이 붙습니다

---

쓰는 법은 주도섹터 탭의 **💡 사용 방법**에 적어 두었습니다.
"""


_COOKIE = 'notice_hide'


@st.dialog('📢 업데이트 안내', width='large')
def _dialog():
    st.markdown(NOTICE_MD)
    if st.button('확인했어요', type='primary', width='stretch'):
        st.session_state['notice_seen'] = NOTICE_VERSION
        st.rerun()
    _, hide = st.columns([3, 1])      # 오른쪽 아래에 작게
    if hide.button('다시 보지 않기', type='tertiary', width='stretch',
                   help='이 안내를 이 브라우저에서 다시 띄우지 않습니다 (새 안내가 올라오면 다시 뜹니다)'):
        st.session_state['notice_seen'] = NOTICE_VERSION
        st.session_state['notice_set_cookie'] = True
        st.rerun()


def _write_cookie():
    """브라우저 쿠키에 '이 버전 숨김'을 게시 종료일까지 저장 — 다음 접속 때 st.context.cookies로 읽는다.
    세션 상태는 새로고침·재접속하면 사라지므로 쿠키를 쓴다."""
    import streamlit.components.v1 as components
    end = datetime(NOTICE_UNTIL.year, NOTICE_UNTIL.month, NOTICE_UNTIL.day, 23, 59, 59, tzinfo=ZoneInfo('Asia/Seoul'))
    max_age = max(0, int((end - datetime.now(ZoneInfo('Asia/Seoul'))).total_seconds()))
    js = (f'document.cookie="{_COOKIE}={NOTICE_VERSION}; max-age={max_age}; path=/; SameSite=Lax; Secure";'
          f'try{{window.parent.document.cookie="{_COOKIE}={NOTICE_VERSION}; max-age={max_age}; path=/; SameSite=Lax; Secure";}}catch(e){{}}')
    components.html(f'<script>{js}</script>', height=0)


def _hidden_by_cookie() -> bool:
    try:
        return st.context.cookies.get(_COOKIE) == NOTICE_VERSION
    except Exception:
        return False


def show_once():
    """게시 기간(NOTICE_UNTIL까지) 안이고, 이 버전에 '다시 보지 않기'(쿠키, 게시 종료일까지)를 안 눌렀고,
    세션에서 이 버전 안내를 아직 안 봤으면 띄운다."""
    if st.session_state.pop('notice_set_cookie', False):
        _write_cookie()
    if datetime.now(ZoneInfo('Asia/Seoul')).date() > NOTICE_UNTIL or _hidden_by_cookie():
        return
    if st.session_state.get('notice_seen') != NOTICE_VERSION:
        st.session_state['notice_seen'] = NOTICE_VERSION    # 닫기(X)로 닫아도 다시 안 뜨게
        _dialog()


def sidebar_button():
    if st.sidebar.button('📢 업데이트 안내', width='stretch'):
        _dialog()
