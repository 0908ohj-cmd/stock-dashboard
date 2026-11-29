from datetime import datetime

import pytest

from strategy.tv_export import (
    EXPORT_GROUPS,
    GROUP_SECTOR,
    GROUP_TREND,
    SECTION_ORDER,
    build_export,
    build_section,
    dated_title,
    export_filename,
    order_sections,
    summarize_sections,
    to_tv_symbol,
)

_REG = {
    'ema10_US':        ('10EMA 나스닥', ['NVDA'], 'US'),
    'hot_US':          ('🔥 나스닥 급부상', ['PLTR'], 'US'),
    'trend_US':        ('🇺🇸 나스닥 추세추종', ['AAPL'], 'US'),
    'lead_KR_KOSDAQ':  ('🎯 코스닥 차기 주도주', ['053800'], 'KR_KOSDAQ'),
    'trend_KR_KOSPI':  ('🇰🇷 코스피 추세추종', ['005930'], 'KR_KOSPI'),
    'lead_KR_KOSPI':   ('🎯 코스피 차기 주도주', ['000660'], 'KR_KOSPI'),
}


# ── to_tv_symbol ──────────────────────────────────────────
def test_kr_ticker_gets_krx_prefix():
    assert to_tv_symbol('005930', 'KR_KOSPI') == 'KRX:005930'


def test_kosdaq_ticker_also_gets_krx_prefix():
    # TradingView는 코스닥 종목도 KRX 거래소로 취급한다
    assert to_tv_symbol('247540', 'KR_KOSDAQ') == 'KRX:247540'


def test_us_ticker_has_no_prefix():
    assert to_tv_symbol('NVDA', 'US') == 'NVDA'


def test_existing_prefix_is_not_duplicated():
    assert to_tv_symbol('KRX:005930', 'KR_KOSPI') == 'KRX:005930'


def test_lowercase_market_code_still_gets_krx_prefix():
    # 리더보드 저장소는 시장을 'kr'/'us' 소문자로 다룬다 — 대소문자로 접두사가
    # 갈리면 리더보드 KR 섹션만 조용히 접두사 없이 나간다
    assert to_tv_symbol('005930', 'kr') == 'KRX:005930'


def test_surrounding_whitespace_is_trimmed():
    assert to_tv_symbol('  NVDA  ', 'US') == 'NVDA'


def test_empty_ticker_returns_none():
    assert to_tv_symbol('', 'US') is None


def test_whitespace_only_ticker_returns_none():
    assert to_tv_symbol('   ', 'KR_KOSPI') is None


def test_non_string_ticker_returns_none():
    # 시세 수집 실패 행이 None/NaN을 남길 수 있다 — 한 종목 때문에 export 전체가
    # 죽으면 안 되므로 조용히 건너뛴다
    assert to_tv_symbol(None, 'US') is None


# ── build_section ─────────────────────────────────────────
def test_section_joins_header_and_symbols_with_commas():
    line = build_section('🇰🇷 코스피 후보', ['005930', '000660'], 'KR_KOSPI')
    assert line == '###🇰🇷 코스피 후보,KRX:005930,KRX:000660'


def test_section_preserves_input_order():
    line = build_section('🇺🇸 나스닥 후보', ['NVDA', 'AAPL', 'AVGO'], 'US')
    assert line == '###🇺🇸 나스닥 후보,NVDA,AAPL,AVGO'


def test_section_drops_duplicates_keeping_first_position():
    line = build_section('US', ['NVDA', 'AAPL', 'NVDA'], 'US')
    assert line == '###US,NVDA,AAPL'


def test_section_skips_invalid_tickers_but_keeps_the_rest():
    line = build_section('US', ['NVDA', '', None, 'AAPL'], 'US')
    assert line == '###US,NVDA,AAPL'


def test_empty_ticker_list_produces_no_section():
    assert build_section('빈 섹션', [], 'US') is None


def test_section_of_only_invalid_tickers_produces_no_section():
    assert build_section('빈 섹션', ['', None], 'US') is None


# ── dated_title ───────────────────────────────────────────
# 주도섹터 탭 섹션(🎯 차기 주도주·🔥 급부상)은 기준일 결과다 — 파일명은 내려받은 시각이라
# 제목에 기준일이 없으면 오늘 날짜 파일에 어제 기준 목록이 실려도 알 수 없다 (#42 M10)
def test_dated_title_appends_month_and_day_of_asof():
    assert dated_title('🎯 코스피 차기 주도주', '2026-11-12') == '🎯 코스피 차기 주도주 11/12'


def test_dated_title_zero_pads_month_and_day():
    assert dated_title('🔥 나스닥 급부상', '2026-01-05') == '🔥 나스닥 급부상 01/05'


def test_dated_title_without_asof_keeps_title():
    # 렌더 첫머리의 '먼저 비우기' 등록은 기준일을 모른다 — 제목만 그대로
    assert dated_title('🎯 코스피 차기 주도주', None) == '🎯 코스피 차기 주도주'
    assert dated_title('🎯 코스피 차기 주도주', '') == '🎯 코스피 차기 주도주'


def test_dated_section_line_keeps_date_inside_header():
    # 날짜에 콤마가 섞이면 TradingView가 심볼로 읽는다 — 헤더 한 칸 안에 들어가야 한다
    line = build_section(dated_title('🎯 코스피 차기 주도주', '2026-11-12'), ['005930'], 'KR_KOSPI')
    assert line == '###🎯 코스피 차기 주도주 11/12,KRX:005930'


# ── build_export ──────────────────────────────────────────
def test_export_puts_each_section_on_its_own_line():
    body = build_export([
        ('👑 리더보드 US', ['NVDA'], 'US'),
        ('🇰🇷 코스피 후보', ['005930'], 'KR_KOSPI'),
    ])
    assert body == '###👑 리더보드 US,NVDA\n###🇰🇷 코스피 후보,KRX:005930\n'


def test_export_omits_sections_with_no_symbols():
    # 빈 섹션이 `###제목`만 남으면 TradingView에 빈 그룹이 생긴다
    body = build_export([
        ('👑 리더보드 US', ['NVDA'], 'US'),
        ('🇰🇷 코스피 후보', [], 'KR_KOSPI'),
    ])
    assert body == '###👑 리더보드 US,NVDA\n'


def test_export_with_no_usable_section_is_empty_string():
    assert build_export([('빈 섹션', [], 'US')]) == ''


def test_export_of_nothing_is_empty_string():
    assert build_export([]) == ''


# ── order_sections ────────────────────────────────────────
def test_sections_come_out_in_fixed_order_not_registration_order():
    # 탭은 화면에 보이는 순서와 무관하게 등록된다 — 파일 안 순서는 항상 같아야
    # 사용자가 매번 같은 자리에서 같은 그룹을 본다
    registry = {
        'ema10_US': ('10EMA 나스닥', ['NVDA'], 'US'),
        'trend_US': ('나스닥 후보', ['AAPL'], 'US'),
        'trend_KR_KOSPI': ('코스피 후보', ['005930'], 'KR_KOSPI'),
    }
    titles = [title for title, _, _ in order_sections(registry, GROUP_TREND)]
    assert titles == ['코스피 후보', '나스닥 후보']


def test_unregistered_sections_are_left_out():
    registry = {'trend_US': ('나스닥 후보', ['AAPL'], 'US')}
    assert len(order_sections(registry, GROUP_TREND)) == 1


def test_empty_registry_yields_nothing():
    assert order_sections({}, GROUP_SECTOR) == []


def test_sector_group_has_only_lead_in_fixed_order():
    # 2026-11-29: 주도섹터 WL은 🎯 차기 주도주만 — 🔥 급부상은 화면에만 남고 내보내지 않는다
    assert EXPORT_GROUPS[GROUP_SECTOR] == ('lead_',)
    titles = [t for t, _, _ in order_sections(_REG, GROUP_SECTOR)]
    assert titles == ['🎯 코스피 차기 주도주', '🎯 코스닥 차기 주도주']


def test_trend_group_has_only_trend_sections_in_market_order():
    titles = [t for t, _, _ in order_sections(_REG, GROUP_TREND)]
    assert titles == ['🇰🇷 코스피 추세추종', '🇺🇸 나스닥 추세추종']


def test_ema10_belongs_to_no_group():
    for group in EXPORT_GROUPS:
        assert all('10EMA' not in t for t, _, _ in order_sections(_REG, group))


def test_unknown_key_of_a_group_is_kept_at_the_end_of_that_group():
    reg = {'trend_NEW': ('새 시장 추세추종', ['X'], 'US'), 'trend_US': ('🇺🇸 나스닥 추세추종', ['AAPL'], 'US')}
    assert [t for t, _, _ in order_sections(reg, GROUP_TREND)] == ['🇺🇸 나스닥 추세추종', '새 시장 추세추종']


def test_key_of_no_group_is_left_out():
    reg = {'mystery_tab': ('새 탭', ['TSLA'], 'US')}
    assert order_sections(reg, GROUP_SECTOR) == [] and order_sections(reg, GROUP_TREND) == []


def test_unknown_group_raises():
    with pytest.raises(KeyError):
        order_sections(_REG, 'ema10')


def test_leaderboards_are_not_exported():
    assert not any(k.startswith('leaderboard') for k in SECTION_ORDER)


# ── summarize_sections ────────────────────────────────────
def test_summary_lists_each_section_with_its_count():
    # 버튼 툴팁용 — 누르기 전에 무엇이 담겼는지 보이게 한다
    summary = summarize_sections([
        ('👑 리더보드 US', ['NVDA', 'AMD'], 'US'),
        ('🇰🇷 코스피 후보', ['005930'], 'KR_KOSPI'),
    ])
    assert summary == '👑 리더보드 US 2개\n🇰🇷 코스피 후보 1개'


def test_summary_counts_only_usable_tickers():
    summary = summarize_sections([('👑 리더보드 US', ['NVDA', '', None], 'US')])
    assert summary == '👑 리더보드 US 1개'


def test_summary_leaves_out_empty_sections():
    summary = summarize_sections([
        ('👑 리더보드 US', ['NVDA'], 'US'),
        ('🇰🇷 코스닥 후보', [], 'KR_KOSDAQ'),
    ])
    assert summary == '👑 리더보드 US 1개'


def test_summary_of_nothing_is_empty_string():
    assert summarize_sections([]) == ''


# ── export_filename ───────────────────────────────────────
def test_filename_carries_minute_level_timestamp():
    assert export_filename(datetime(2026, 8, 15, 10, 30), GROUP_TREND) == 'watchlist_tv_trend_20260815_1030.txt'


def test_filename_zero_pads_single_digit_parts():
    assert export_filename(datetime(2026, 1, 2, 3, 4), GROUP_TREND) == 'watchlist_tv_trend_20260102_0304.txt'


def test_filename_names_the_group():
    assert export_filename(datetime(2026, 11, 29, 9, 5), GROUP_SECTOR) == 'watchlist_tv_sector_20261129_0905.txt'
    assert export_filename(datetime(2026, 11, 29, 9, 5), GROUP_TREND) == 'watchlist_tv_trend_20261129_0905.txt'
