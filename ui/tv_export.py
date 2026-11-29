"""📤 TradingView 내보내기 — 각 탭이 등록한 후보 목록을 txt 한 장으로 묶는다.

탭이 자기 후보를 `register_*`로 세션에 등록하고, 탭 안 버튼 두 종류(주도섹터 WL·추세추종 WL)가
그것을 그룹별로 모은다. 슬롯 6개(그룹 2 × 시장 3)를 각 탭 첫머리에 `st.empty()`로 잡아 잠긴
버튼을 그려 두고(`export_slot`), 후보를 등록하는 탭이 다 돌아간 뒤(10EMA 탭 앞) 한꺼번에
활성 버튼으로 덮어쓴다(`fill_export_slots`). 10EMA 탭에는 버튼이 없다.

문자열 조립 자체는 `strategy/tv_export.py`(Streamlit 무의존)에 있다.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from strategy.tv_export import (
    GROUP_SECTOR, GROUP_TREND,
    build_export, dated_title, export_filename, order_sections, summarize_sections,
)

# 배포 컨테이너(Streamlit Cloud)는 UTC다 — 그대로 쓰면 파일명 스탬프가 9시간 어긋난다
KST = ZoneInfo('Asia/Seoul')

_REGISTRY_KEY = '_tv_export_sections'

_BUTTON_LABEL = {
    GROUP_SECTOR: '📤 주도섹터 WL 내보내기',
    GROUP_TREND:  '📤 추세추종 WL 내보내기',
}

_TREND_TITLE = {
    'KR_KOSPI':  '🇰🇷 코스피 추세추종',
    'KR_KOSDAQ': '🇰🇷 코스닥 추세추종',
    'US':        '🇺🇸 나스닥 추세추종',
}
_EMA10_TITLE = {
    'KR_KOSPI':  '📈 10EMA 코스피',
    'KR_KOSDAQ': '📈 10EMA 코스닥',
    'US':        '📈 10EMA 나스닥',
}
def _register(key: str, title: str, tickers, market: str) -> None:
    """섹션 하나를 세션에 등록. 같은 키를 다시 부르면 최신 값으로 덮어쓴다."""
    registry = st.session_state.setdefault(_REGISTRY_KEY, {})
    registry[key] = (title, list(tickers), market)


def register_trend(market: str, tickers, asof: str | None = None) -> None:
    """추세추종 탭 표 상위 30개(ADR 미달 제외, 표 순서 — `watchlist_logic.trend_export_tickers`) — 추세추종 WL. 제목 끝에 기준일(MM/DD)을 붙인다.

    빈 목록도 반드시 등록해야 한다 — 등록을 건너뛰면 직전 실행에서 남은 목록이
    세션에 그대로 살아남아 이미 사라진 종목이 파일에 실린다.
    """
    _register(f'trend_{market}', dated_title(_TREND_TITLE.get(market, market), asof), tickers, market)


_LEAD_TITLE = {
    'KR_KOSPI':  '🎯 코스피 차기 주도주',
    'KR_KOSDAQ': '🎯 코스닥 차기 주도주',
    'US':        '🎯 나스닥 차기 주도주',
}


def register_lead(market: str, tickers, asof: str | None = None) -> None:
    """주도섹터 WL — 🎯 차기 주도주 '추세추종 탭 종목만' 상위 30(`sector_view.lead_export_tickers`). 제목 끝에 기준일(MM/DD)을 붙인다."""
    _register(f'lead_{market}', dated_title(_LEAD_TITLE.get(market, market), asof), tickers, market)


_HOT_TITLE = {
    'KR_KOSPI':  '🔥 코스피 급부상',
    'KR_KOSDAQ': '🔥 코스닥 급부상',
    'US':        '🔥 나스닥 급부상',
}


def register_hot(market: str, tickers, asof: str | None = None) -> None:
    """주도섹터 탭 '🔥 급부상 종목' (PP 가능성 점수 순, 화면 그대로). 2026-11-29부터 어느 내보내기 그룹에도 없어
    파일엔 실리지 않는다 — 선비움 계약과 다시 켤 때를 위해 등록은 유지. 제목 끝에 기준일(MM/DD)을 붙인다."""
    _register(f'hot_{market}', dated_title(_HOT_TITLE.get(market, market), asof), tickers, market)


def register_ema10(market: str, tickers) -> None:
    """10EMA 탭의 셋업 완성 종목."""
    _register(f'ema10_{market}', _EMA10_TITLE.get(market, market), tickers, market)


def render_export_button(slot, group: str, key: str, pending: bool = False) -> None:
    """`group`(주도섹터·추세추종)의 섹션을 다운로드 버튼으로. `slot`은 탭 안에 잡아둔 st.empty().

    **슬롯마다 두 번 불린다.** Streamlit은 스크립트를 위에서 아래로 실행하는데, 탭 분석은 캐시가
    비면 시간이 걸린다 — 탭 뒤에서만 그리면 그동안 이 자리가 통째로 비어 버린다(버튼이
    아예 없는 것처럼 보인다). 그래서 탭보다 먼저 `pending=True`로 비활성 로딩 버튼을
    그려 자리를 채우고, 후보를 등록하는 탭이 다 돌아간 뒤 같은 슬롯을 활성 버튼으로
    덮어쓴다. 내보내기에서 빠진 10EMA 탭은 기다리지 않는다(app.py, #43 L17).

    두 호출이 한 실행 안에 공존하므로 위젯 `key`가 서로 달라야 한다 — 같으면
    Streamlit이 DuplicateWidgetID로 앱을 통째로 죽인다.
    """
    container = slot.container()
    with container:
        sections = order_sections(st.session_state.get(_REGISTRY_KEY, {}), group)
        body = build_export(sections)

        # 담긴 내역은 툴팁으로 — 탭 안 좁은 자리라 목록을 펼치면 화면을 밀어낸다
        summary = summarize_sections(sections)

        # 내보내기 · 갱신 두 버튼을 한 줄에. 갱신은 아이콘만이라 폭이 훨씬 작다
        btn_col, refresh_col = st.columns([4, 1], vertical_alignment='bottom')

        with btn_col:
            if pending:
                # 아직 탭들이 후보를 등록하는 중이다. 이 시점의 목록은 일부만
                # 찬 반쪽짜리라, 내주는 것보다 잠가 두는 편이 낫다 — 사용자가 모르고
                # 받아 가면 후보가 통째로 빠진 파일을 TradingView에 올리게 된다.
                # 탭이 끝나면 2차 렌더가 이 자리를 활성 버튼으로 덮어쓴다.
                st.button('⏳ 후보 분석 중…', disabled=True,
                          use_container_width=True,
                          key=f'tv_export_dl_{key}',
                          help='탭 분석이 끝나면 내보내기가 활성화됩니다')
            elif not body:
                st.button(_BUTTON_LABEL[group], disabled=True,
                          use_container_width=True,
                          key=f'tv_export_dl_{key}',
                          help='내보낼 종목이 없습니다')
            else:
                st.download_button(
                    _BUTTON_LABEL[group],
                    data=body,
                    file_name=export_filename(datetime.now(KST), group),
                    mime='text/plain',
                    use_container_width=True,
                    key=f'tv_export_dl_{key}',
                    help=f'TradingView 워치리스트 → 가져오기에 그대로 올릴 수 있는 txt\n\n{summary}',
                )

        with refresh_col:
            # 수동 전체 재실행 버튼. 예전엔 후보 필터가 탭 안 st.fragment라 필터만 바꾸면 목록이 한 박자
            # 늦었다 — fragment는 추세추종 매수 후보 목록과 함께 빠져(e13da8d) 지금은 토글을 바꾸면 전체가
            # 다시 돌아 버튼도 바로 맞는다. 분석 중에 누르면 처음부터 다시 도는 꼴이라 그동안은 같이 잠근다.
            if st.button('🔄', use_container_width=True,
                         disabled=pending,
                         key=f'tv_export_refresh_{key}',
                         help='토글·설정을 바꿨다면 눌러서 내보낼 목록을 맞추세요'):
                st.rerun()


def export_slot(group: str, market: str):
    """탭 첫머리에서 부른다 — 좁은 컬럼에 슬롯을 잡고 잠긴 로딩 버튼을 먼저 그린 뒤 슬롯을 돌려준다.

    (그룹, 시장) 쌍마다 한 번씩만 불러야 위젯 key(`{group}_{market}_early`)가 안 겹친다.
    """
    col, _ = st.columns([3, 9])
    slot = col.empty()
    render_export_button(slot, group, key=f'{group}_{market}_early', pending=True)
    return slot


def fill_export_slots(slots: dict) -> None:
    """`{(group, market): slot}` 전부를 최신 등록 목록의 활성 버튼으로 덮어쓴다 — 등록 탭 뒤, 10EMA 탭 앞."""
    for (group, market), slot in slots.items():
        render_export_button(slot, group, key=f'{group}_{market}_final')
