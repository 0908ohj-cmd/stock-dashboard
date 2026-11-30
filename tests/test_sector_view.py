"""주도섹터 탭 화면 보조 로직 (strategy/sector_view.py) — Streamlit 없이 검증한다."""
from strategy.sector_view import (
    LEAD_EXPORT_TOP_N, lead_export_tickers, lead_row_kept, pin_asof, resolve_asof, theme_toggle_codes,
)

OPTS_YESTERDAY = ['2026-11-11', '2026-11-10', '2026-11-07']
OPTS_TODAY = ['2026-11-12', '2026-11-11', '2026-11-10', '2026-11-07']


# ── 기준일: 직접 고른 날만 기억하고 나머지는 최신을 따라간다 (#42 M10) ──

def test_untouched_session_follows_new_batch():
    # 어제 배치로 접속해 기준일을 건드리지 않은 세션 — 새 배치가 들어오면 그 최신일로 바뀌어야 한다.
    # (옛 코드는 '세션에 남은 값이 선택지에 있으면 유지'라 11/11에 고정됐다)
    assert resolve_asof(OPTS_YESTERDAY, None) == '2026-11-11'
    assert resolve_asof(OPTS_TODAY, None) == '2026-11-12'


def test_user_picked_past_date_survives_new_batch():
    pinned = pin_asof('2026-11-10', latest='2026-11-11')
    assert resolve_asof(OPTS_TODAY, pinned) == '2026-11-10'


def test_picking_latest_means_follow_latest():
    # 최신일을 고른 사람은 '그 날짜'가 아니라 '최신'을 원한 것 — 다음 배치에서 같이 넘어가야 한다
    pinned = pin_asof('2026-11-11', latest='2026-11-11')
    assert resolve_asof(OPTS_TODAY, pinned) == '2026-11-12'


def test_pinned_date_that_left_the_options_falls_back_to_latest():
    # 선택지(최근 60거래일) 밖으로 밀려난 날은 고를 수 없다 — 최신일로
    assert resolve_asof(OPTS_TODAY, '2026-08-01') == '2026-11-12'


# ── 테마 토글 목록: 같은 코드가 두 번 나오면 DuplicateWidgetID로 탭 전체가 깨진다 (#42 L10) ──

def _theme(code, main):
    return {'code': code, 'label': code, 'main': main}


def test_toggle_codes_list_each_theme_once_when_fixed_theme_turns_side():
    # taxonomy에서 BIO_PHARMA가 메인 밖으로 바뀌면 고정 목록과 '메인 밖 테마' 양쪽에서 나온다
    themes = [_theme('SEMI', True), _theme('BIO_PHARMA', False), _theme('HOLDING_ETC', False)]
    assert theme_toggle_codes(('BIO_PHARMA', 'FINANCE'), themes) == ['BIO_PHARMA', 'FINANCE', 'HOLDING_ETC']


def test_toggle_codes_skip_main_themes_and_unclassified():
    themes = [_theme('SEMI', True), _theme('UNCLASSIFIED', False), _theme('METALS', False)]
    assert theme_toggle_codes((), themes) == ['METALS']


def test_toggle_codes_without_side_themes_for_hot_table():
    # 급부상 종목 표는 비메인 테마 종목이 아예 없다(#41 L11) — 비메인 토글은 빼고, 고정 목록이라도 비메인이 되면 뺀다
    themes = [_theme('SEMI', True), _theme('BIO_PHARMA', False), _theme('FINANCE', True), _theme('HOLDING_ETC', False)]
    assert theme_toggle_codes(('BIO_PHARMA', 'FINANCE'), themes, non_main=False) == ['FINANCE']
    assert theme_toggle_codes(('BIO_PHARMA', 'FINANCE', 'FINANCE'), themes) == ['BIO_PHARMA', 'FINANCE', 'HOLDING_ETC']


# ── 차기 주도주 필터·주도섹터 WL 내보내기 (2026-11-29 사용자 요청) ──

def _pick(ticker, theme='SEMI', score=50.0):
    return {'ticker': ticker, 'primaryTheme': theme, 'nextScore': score}


def test_lead_row_kept_applies_each_screen_toggle():
    row = _pick('A', 'BIO')
    base = dict(only_top=False, only_trend=False, in_trend=set(), hidden=set(), top_sectors=set())
    assert lead_row_kept(row, **base)
    assert not lead_row_kept(row, **{**base, 'only_trend': True})                    # 추세추종 탭 목록에 없음
    assert lead_row_kept(row, **{**base, 'only_trend': True, 'in_trend': {'A'}})
    assert not lead_row_kept(row, **{**base, 'hidden': {'BIO'}})                       # 꺼진 테마
    assert not lead_row_kept(row, **{**base, 'only_top': True, 'top_sectors': {'SEMI'}})
    assert lead_row_kept(row, **{**base, 'only_top': True, 'top_sectors': {'BIO'}})


def test_lead_export_forces_trend_only_and_keeps_top_20_by_score():
    # 화면 토글과 무관하게 '추세추종 탭 종목만'을 켠 상태로, 점수 순 상위 20개 — 화면 표(상위 20)와 같은 수 (2026-11-30 사용자 요청)
    assert LEAD_EXPORT_TOP_N == 20
    picks = [_pick(f'T{i:02d}', score=i) for i in range(40)] + [_pick('OUT', score=999)]
    in_trend = {f'T{i:02d}' for i in range(40)}
    got = lead_export_tickers(picks, in_trend=in_trend, hidden=set(), only_top=False, top_sectors=set())
    assert got == [f'T{i:02d}' for i in range(39, 19, -1)]   # OUT은 추세추종 탭 목록 밖이라 빠진다


def test_lead_export_follows_screen_theme_and_top3_toggles():
    picks = [_pick('A', 'BIO', 90), _pick('B', 'SEMI', 80), _pick('C', 'POWER', 70)]
    in_trend = {'A', 'B', 'C'}
    assert lead_export_tickers(picks, in_trend=in_trend, hidden={'BIO'}, only_top=False, top_sectors=set()) == ['B', 'C']
    assert lead_export_tickers(picks, in_trend=in_trend, hidden=set(), only_top=True, top_sectors={'SEMI'}) == ['B']
