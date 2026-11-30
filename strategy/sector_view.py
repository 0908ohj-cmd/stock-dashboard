"""주도섹터 탭 화면 보조 로직 — 기준일 선택·테마 토글 목록.

화면(ui/sector_leadership.py)이 쓰는 결정 규칙만 모았다. Streamlit 무의존이라 UI 없이 테스트한다.
"""


def pin_asof(picked: str, latest: str) -> str | None:
    """사용자가 기준일 상자에서 고른 날 → 세션에 기억할 값.

    최신일을 고르면 None(= 최신 따라가기)이다. 그 사람은 '그 날짜'가 아니라 '최신'을 원한 것이라,
    다음 배치가 들어오면 같이 넘어가야 한다.
    """
    return None if picked == latest else picked


def resolve_asof(opts: list, pinned: str | None) -> str:
    """이번 실행의 기준일. opts는 최신순 선택지, pinned는 pin_asof가 남긴 값.

    직접 고른 과거 날짜만 유지하고, 그 밖에는 매 실행 최신일(opts[0])을 쓴다. '세션에 남은 값이
    선택지에 있으면 유지'하면 새 배치가 들어와도 옛 최신일이 선택지에 남아 있어 전날 기준에 고정된다(#42 M10).
    """
    return pinned if pinned in opts else opts[0]


def theme_toggle_codes(fixed, themes: list, non_main: bool = True) -> list:
    """테마 토글로 보일 코드 — 고정 목록(fixed) + 메인 밖 테마(미분류 제외), 처음 나온 순서로 한 번씩.

    같은 코드가 두 번 나오면 같은 key의 토글이 두 개 생겨 DuplicateWidgetID로 탭 전체가 깨진다.
    taxonomy에서 고정 목록의 테마(예: 국장 바이오·제약)가 메인 밖으로 바뀌면 그렇게 된다(#42 L10).
    non_main=False: 메인 밖 테마는 고정 목록에 있어도 뺀다 — 급부상 종목 표는 비메인 테마 종목이 없다(#41 L11).
    """
    side = list(fixed) + [t['code'] for t in themes if not t['main'] and t['code'] != 'UNCLASSIFIED']
    if not non_main:
        off = {t['code'] for t in themes if not t['main']}
        side = [c for c in side if c not in off]
    return list(dict.fromkeys(side))


# 주도섹터 WL(TradingView 내보내기)에 담는 🎯 차기 주도주 수 — 화면 표(상위 20)와 같은 수
# (2026-11-29 30개로 시작 → 2026-11-30 사용자 요청으로 화면과 맞춰 20개)
LEAD_EXPORT_TOP_N = 20


def lead_row_kept(row: dict, *, only_top: bool, only_trend: bool, in_trend: set, hidden: set,
                  top_sectors: set) -> bool:
    """차기 주도주 표 토글 판정 — 화면 표·전일 순위·주도섹터 WL 내보내기가 같은 규칙을 쓴다.

    only_top: '상위 3개 섹터 종목만'(top_sectors 안 테마만), only_trend: '추세추종 탭 종목만'(in_trend 안 티커만),
    hidden: 꺼진 테마 토글의 테마 코드.
    """
    return ((not only_top or row['primaryTheme'] in top_sectors)
            and (not only_trend or row['ticker'] in in_trend)
            and row['primaryTheme'] not in hidden)


def lead_export_tickers(picks: list, *, in_trend: set, hidden: set, only_top: bool, top_sectors: set,
                        top_n: int = LEAD_EXPORT_TOP_N) -> list:
    """주도섹터 WL로 내보낼 🎯 차기 주도주 — '추세추종 탭 종목만'은 화면 토글과 무관하게 늘 켠 상태로,
    나머지 토글(상위 3개 섹터·테마)은 화면 그대로 따르고, 점수(nextScore) 순 상위 top_n개 티커."""
    rows = [r for r in picks if lead_row_kept(r, only_top=only_top, only_trend=True, in_trend=in_trend,
                                              hidden=hidden, top_sectors=top_sectors)]
    rows.sort(key=lambda r: -r['nextScore'])
    return [r['ticker'] for r in rows[:top_n]]
