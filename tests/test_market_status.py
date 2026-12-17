import pandas as pd
import numpy as np
import pytest
from strategy.market_status import detect_jjin_bounce, get_market_status
from strategy.phases import get_phase_label


def _make_df(closes, opens=None, highs=None, lows=None, volumes=None):
    n = len(closes)
    dates = pd.date_range('2026-01-01', periods=n, freq='B')
    opens = opens or closes[:]
    highs = highs or [c * 1.01 for c in closes]
    lows  = lows  or [c * 0.99 for c in closes]
    volumes = volumes or [1_000_000] * n
    return pd.DataFrame(
        {'Open': opens, 'High': highs, 'Low': lows, 'Close': closes, 'Volume': volumes},
        index=dates,
    )


def _correction_df():
    """
    25일 상승(100→124) → 10일 하락(음봉, EMA21 이탈) → 1일 찐반등.
    반등 시 EMA21≈110 > close=105 보장.
    """
    up_c  = [100 + i for i in range(25)]
    up_o  = [100 + i for i in range(25)]
    # 10일 하락: open > close (음봉), body=3
    down_c = [124, 121, 118, 115, 112, 109, 106, 103, 100, 97]
    down_o = [127, 124, 121, 118, 115, 112, 109, 106, 103, 100]
    # 반등: close=105 (전일 97 대비 +8.2% ≥ ADR(20일)≈2.75% × 0.9)
    bounce_c, bounce_o = 105, 97
    closes  = up_c  + down_c  + [bounce_c]
    opens   = up_o  + down_o  + [bounce_o]
    highs   = [max(o, c) * 1.005 for o, c in zip(opens, closes)]
    lows    = [min(o, c) * 0.995 for o, c in zip(opens, closes)]
    volumes = [1_000_000] * len(closes)
    return _make_df(closes, opens=opens, highs=highs, lows=lows, volumes=volumes)


def test_detect_jjin_bounce_returns_none_on_plain_downtrend():
    closes = [100 - i for i in range(30)]
    df = _make_df(closes)
    assert detect_jjin_bounce(df) is None


def test_detect_jjin_bounce_detects_adr_covering_candle():
    df = _correction_df()
    result = detect_jjin_bounce(df)
    assert result is not None
    assert result['pct'] > 0


def test_detect_jjin_bounce_gap_up_qualifies():
    """갭업도 조건 충족 시 인정"""
    up_c  = [100 + i for i in range(25)]
    up_o  = [100 + i for i in range(25)]
    down_c = [124, 121, 118, 115, 112, 109, 106, 103, 100, 97]
    down_o = [127, 124, 121, 118, 115, 112, 109, 106, 103, 100]
    # 갭업: close=108 (전일 97 대비 +11.3% ≥ ADR(20일)≈2.28% × 0.9)
    gap_c, gap_o = 108, 97
    closes  = up_c  + down_c  + [gap_c]
    opens   = up_o  + down_o  + [gap_o]
    highs   = [max(o, c) * 1.002 for o, c in zip(opens, closes)]
    lows    = [min(o, c) * 0.998 for o, c in zip(opens, closes)]
    volumes = [1_000_000] * len(closes)
    df = _make_df(closes, opens=opens, highs=highs, lows=lows, volumes=volumes)
    assert detect_jjin_bounce(df) is not None


def test_detect_jjin_bounce_fails_when_rise_below_adr_90pct():
    """장중 저가 EMA21 아래 양봉이어도 상승폭이 ADR(20일) × 0.9 미만이면 찐반등이 아니다."""
    up_c  = [100 + i for i in range(25)]
    up_o  = [100 + i for i in range(25)]
    down_c = [124, 121, 118, 115, 112, 109, 106, 103, 100, 97]
    down_o = [127, 124, 121, 118, 115, 112, 109, 106, 103, 100]
    # 반등: close=99 (전일 97 대비 +2.06%) < ADR(20일)≈2.47% × 0.9 ≈ 2.23%
    bounce_c, bounce_o = 99, 97
    closes  = up_c  + down_c  + [bounce_c]
    opens   = up_o  + down_o  + [bounce_o]
    highs   = [max(o, c) * 1.005 for o, c in zip(opens, closes)]
    lows    = [min(o, c) * 0.995 for o, c in zip(opens, closes)]
    volumes = [1_000_000] * len(closes)
    df = _make_df(closes, opens=opens, highs=highs, lows=lows, volumes=volumes)
    assert detect_jjin_bounce(df) is None


def test_get_market_status_normal():
    closes = [100 + i for i in range(30)]
    df = _make_df(closes)
    status = get_market_status(df)
    assert status['state'] == 'normal'


def test_get_market_status_correction():
    closes = [100 + i for i in range(25)] + [80] * 5
    df = _make_df(closes)
    status = get_market_status(df)
    assert status['state'] == 'correction'
    assert status['correction_start'] is not None


def test_get_market_status_early_signal():
    df = _correction_df()
    status = get_market_status(df)
    assert status['state'] == 'early_signal'
    assert status['jjin_date'] is not None
    assert status['jjin_pct'] > 0


# ── 실패한 찐반등이 이후의 새 찐반등을 가리면 안 된다 ─────────────
# detect_jjin_bounce가 조정 최저점 이후 '첫 번째' 반등만 반환하면, 그 반등이
# 실패 판정된 뒤 신저가 없이 나온 새 반등은 영원히 감지되지 않는다.

def _oc_df(pairs):
    opens  = [o for o, _ in pairs]
    closes = [c for _, c in pairs]
    highs  = [max(o, c) * 1.005 for o, c in pairs]
    lows   = [min(o, c) * 0.995 for o, c in pairs]
    return _make_df(closes, opens=opens, highs=highs, lows=lows)


_UP    = [(100 + i, 100 + i) for i in range(25)]
_DOWN  = list(zip([127, 124, 121, 118, 115, 112, 109, 106, 103, 100],
                  [124, 121, 118, 115, 112, 109, 106, 103, 100, 97]))
_B1    = [(97, 105)]                                       # 첫 찐반등
_WIN5  = [(107, 104), (106, 103), (105, 102), (104, 101), (103, 100)]  # 확인창(3거래일) 미회복 → 실패
_POST  = [(102, 99), (100, 97)]                            # 실패 확정 후 조정 지속 (신저가 없음)
_B2    = [(97, 104)]                                       # 새 찐반등 (+7.2% ≥ ADR)


def test_new_jjin_detected_after_failed_jjin_without_new_low():
    """첫 찐반등 실패 후 신저가 없이 나온 새 찐반등 → early_signal로 전환돼야 한다."""
    df = _oc_df(_UP + _DOWN + _B1 + _WIN5 + _POST + _B2)
    status = get_market_status(df)
    assert status['state'] == 'early_signal'
    assert status['jjin_date'] == df.index[-1]


def test_second_failed_jjin_reports_latest_failure():
    """새 찐반등도 실패하면 correction 복귀 + 최근 실패일 보고."""
    b2_fail = [(106, 103), (105, 102), (104, 101), (103, 100), (102, 99), (101, 98)]
    df = _oc_df(_UP + _DOWN + _B1 + _WIN5 + _POST + _B2 + b2_fail)
    b2_date = df.index[-(len(b2_fail) + 1)]
    status = get_market_status(df)
    assert status['state'] == 'correction'
    assert status['failed_jjin_date'] == b2_date


_RECOV = [(104, 112), (112, 118), (118, 124)]        # EMA21 위로 회복
# B1 실패창 안 3번째 봉이 찐반등 조건 충족 (EMA21 아래에서 마감 → B1은 여전히 실패)
_WIN_CAND = [(107, 102), (102, 99), (99, 107), (107, 104), (104, 101), (101, 100)]


def test_normal_state_reports_new_jjin_not_failed_one():
    """EMA21 회복 후 보고되는 찐반등은 실패한 첫 반등이 아니라 마지막 유효 반등이어야 한다."""
    df = _oc_df(_UP + _DOWN + _B1 + _WIN5 + _POST + _B2 + _RECOV)
    b2_date = df.index[len(_UP) + len(_DOWN) + len(_B1) + len(_WIN5) + len(_POST)]
    status = get_market_status(df)
    assert status['state'] == 'normal'
    assert status['jjin_date'] == b2_date


def test_new_jjin_inside_failed_window_is_detected():
    """실패한 찐반등의 확인 대기창(DAY3~5) 안에서 나온 새 찐반등도 감지돼야 한다."""
    df = _oc_df(_UP + _DOWN + _B1 + _WIN_CAND)
    cand_date = df.index[len(_UP) + len(_DOWN) + len(_B1) + 2]
    status = get_market_status(df)
    assert status['state'] == 'early_signal'
    assert status['jjin_date'] == cand_date


@pytest.mark.parametrize('offset', [0, 2])
def test_get_market_status_survives_duplicate_dates(offset):
    """중복 날짜 인덱스에서도 크래시하지 않는다 — 찐반등일 자체든 그 이후 날짜든."""
    df = _oc_df(_UP + _DOWN + _B1 + _WIN5)
    dup_date = df.index[len(_UP) + len(_DOWN) + offset]
    df = pd.concat([df, df.loc[[dup_date]]]).sort_index()
    status = get_market_status(df)
    assert status['state'] in ('normal', 'correction', 'early_signal')


def test_failed_jjin_reported_after_ema21_recovery():
    """EMA21 회복 후에도 '반등이 있었으나 실패' 이력은 남아야 한다 —
    '찐반등 미확인'으로 표시되면 분석가가 반등 시도 자체가 없었다고 오해한다."""
    # B1은 3거래일 내 EMA21 미회복으로 실패 → 이후 ADR 미달의 완만한 상승으로만 회복
    # (새 찐반등 후보 없이 EMA21 위로 올라오는 경우)
    gradual = [(100, 101), (101, 102), (102, 103), (103, 104), (104, 105),
               (105, 106), (106, 107), (107, 108), (108, 109)]
    df = _oc_df(_UP + _DOWN + _B1 + _WIN5 + gradual)
    b1_date = df.index[len(_UP) + len(_DOWN)]
    status = get_market_status(df)
    assert status['state'] == 'normal'
    assert status['jjin_date'] is None
    assert status['failed_jjin_date'] == b1_date


# ── 찐반등 탐색 범위: last_start ~ EMA21 회복일 (#25, #27) ─────────────
# 실패 조건은 '찐반등 저점 아래 종가'와 '3거래일 내 EMA21 미회복' 둘뿐이다.
# 탐색 시작점을 조정 구간 전체의 최저 Low로 잡으면 찐반등 뒤의 장중 꼬리 하나가
# 찐반등을 탐색 범위 밖으로 밀어낸다.

def test_jjin_survives_intraday_wick_below_jjin_low():
    """#25: 찐반등(Low 96.515) 다음 날 장중 저가만 95.5로 깨고 종가 103(저점 위) → 찐반등 유지, DAY4."""
    df = _oc_df(_UP + _DOWN + _B1 + [(104, 103), (103, 104)])
    b1_date = df.index[len(_UP) + len(_DOWN)]
    wick_date = df.index[len(_UP) + len(_DOWN) + 1]
    df.loc[wick_date, 'Low'] = 95.5
    status = get_market_status(df)
    assert status['state'] == 'early_signal'
    assert status['jjin_date'] == b1_date
    assert status['failed_jjin_date'] is None
    assert get_phase_label(df, 2.0) == 'DAY4'


def test_failed_jjin_recorded_when_jjin_bar_made_correction_low():
    """#25: 찐반등봉이 조정 최저가(96.0)를 만든 뒤 종가 95가 그 저점을 깨면 실패 이력이 남아야 한다."""
    df = _oc_df(_UP + _DOWN + [(97, 105)] + [(104, 101), (101, 95)])
    b1_date = df.index[len(_UP) + len(_DOWN)]
    df.loc[b1_date, 'Low'] = 96.0
    status = get_market_status(df)
    assert status['state'] == 'correction'
    assert status['jjin_date'] is None
    assert status['failed_jjin_date'] == b1_date


# #27: 찐반등 없이 완만하게 조정 → 완만하게 EMA21 회복 → EMA21 바로 위 횡보 → 21EMA 터치 +2% 양봉
_SLOW_UP   = [(100 + 0.5 * i, 100.5 + 0.5 * i) for i in range(30)]       # 100 → 115 완만 상승
_SLOW_DOWN = [(115 - 0.6 * i, 114.4 - 0.6 * i) for i in range(8)]       # 완만 하락 (인덱스 36 봉 EMA21 이탈)
_SLOW_REC  = [(110.2 + 0.5 * i, 110.7 + 0.5 * i) for i in range(8)]     # 완만 회복 (인덱스 39 봉 EMA21 위, ADR 미달)
_SIDE      = [(114.2, 114.0), (114.0, 114.3), (114.3, 114.1), (114.1, 114.2)] * 2  # EMA21(≈113) 바로 위 횡보


def test_ema21_touch_after_recovery_is_not_jjin():
    """#27: 찐반등 없이 EMA21을 회복한 뒤(이탈 18거래일 후) 장중 21EMA 터치 +2% 양봉은 찐반등이 아니다."""
    df = _oc_df(_SLOW_UP + _SLOW_DOWN + _SLOW_REC + _SIDE + [(113.6, 116.5)])
    df.iloc[-1, df.columns.get_loc('Low')] = 112.8       # 장중 EMA21(≈113.5) 아래
    status = get_market_status(df)
    assert status['state'] == 'normal'
    assert status['jjin_date'] is None
    assert get_phase_label(df, 2.0) == 'Normal'


def test_breakout_jjin_on_recovery_day_is_detected():
    """탐색 상한(EMA21 회복일)은 포함 — 회복일 자체가 찐반등봉(돌파형)이면 DAY2로 인정."""
    df = _oc_df(_UP + _DOWN + [(97, 115)])          # 종가 97 → 115, EMA21(≈111) 위로 돌파
    status = get_market_status(df)
    assert status['state'] == 'normal'
    assert status['jjin_date'] == df.index[-1]
    assert get_phase_label(df, 2.0) == 'DAY2'


# ── 확인창 우선 (#28, A안) ─────────────────────────────────
# 찐반등이 실패 규칙을 통과하는 동안 DAY3~5 확인창 안의 EMA21 재이탈은 새 조정이 아니다.
# 찐반등 02-19(저가 96.515) → 02-20 종가 113으로 EMA21(≈110.5) 회복 → 02-23 종가 108로 재이탈(EMA21≈110.3)
_REC1    = [(105, 113)]
_REBREAK = [(113, 108)]
_T = pd.Timestamp


def test_rebreak_inside_confirm_window_keeps_jjin():
    """#28: 확인창 안 재이탈 → 찐반등·DAY·RS 기산점 유지, 재이탈일 플래그."""
    from strategy.next_leaders import detect_phase
    from strategy.rs_correction import _index_peak_date
    df = _oc_df(_UP + _DOWN + _B1 + _REC1 + _REBREAK)
    status = get_market_status(df)
    assert status['state'] == 'early_signal'
    assert status['jjin_date'] == _T('2026-02-19')
    assert status['correction_start'] == _T('2026-02-10')      # 원래 조정의 이탈일
    assert status['rebreak_date'] == _T('2026-02-23')
    assert status['failed_jjin_date'] is None
    assert get_phase_label(df, 2.0) == 'DAY4'
    assert _index_peak_date(df, status['correction_start']) == _T('2026-02-04')
    phase = detect_phase(df, df.index[-1])
    assert (phase['mode'], phase['label']) == ('rebound', 'DAY4')
    assert phase['peakDate'] == _T('2026-02-04')
    assert phase['jjinDate'] == _T('2026-02-19')


def test_rebreak_then_close_below_jjin_low_fails_immediately():
    """확인창 안 재이탈 뒤 종가가 찐반등 저점(96.515) 아래(95) → 즉시 실패, 그 재이탈이 새 조정의 이탈일."""
    df = _oc_df(_UP + _DOWN + _B1 + _REC1 + _REBREAK + [(108, 95)])
    status = get_market_status(df)
    assert status['state'] == 'correction'
    assert status['jjin_date'] is None
    assert status['failed_jjin_date'] == _T('2026-02-19')
    assert status['correction_start'] == _T('2026-02-23')
    assert status['rebreak_date'] is None
    assert get_phase_label(df, 2.0) == 'DAY1'


# 재이탈 후 EMA21(≈109~110) 아래, 찐반등 저점 위에서 횡보 — ADR 미달이라 새 찐반등 후보 없음
_BELOW2 = [(108, 107), (107, 106)]     # 02-24(DAY5) ~ 02-25(DAY5 다음 거래일)


def test_still_below_ema21_on_day_after_day5_starts_new_correction():
    """DAY5(02-24)까지는 찐반등 유지, DAY5 다음 거래일(02-25)에도 EMA21 아래면 새 조정 DAY1 —
    이탈일은 실제로 종가가 EMA21 아래로 내려간 재이탈일(02-23)이다."""
    from strategy.next_leaders import detect_phase
    from strategy.rs_correction import _index_peak_date
    df = _oc_df(_UP + _DOWN + _B1 + _REC1 + _REBREAK + _BELOW2)

    day5 = get_market_status(df.iloc[:-1])
    assert day5['state'] == 'early_signal'
    assert day5['jjin_date'] == _T('2026-02-19')
    assert day5['correction_start'] == _T('2026-02-10')
    assert day5['rebreak_date'] == _T('2026-02-23')
    assert get_phase_label(df.iloc[:-1], 2.0) == 'DAY5'

    status = get_market_status(df)
    assert status['state'] == 'correction'
    assert status['correction_start'] == _T('2026-02-23')
    assert status['jjin_date'] is None
    assert status['rebreak_date'] is None
    assert get_phase_label(df, 2.0) == 'DAY1'
    # 새 조정의 RS 기산점은 기존 규칙 — 직전 EMA21 회복(02-20) 이후 최고 종가
    assert _index_peak_date(df, status['correction_start']) == _T('2026-02-20')
    phase = detect_phase(df, df.index[-1])
    assert (phase['mode'], phase['correctionStart'], phase['peakDate']) == (
        'correction', _T('2026-02-23'), _T('2026-02-20'))


def test_rebreak_recover_rebreak_inside_window_starts_at_last_breakdown():
    """돌파형 찐반등(02-19) → 재이탈(02-20) → 재회복(02-23 종가 113) → 다시 이탈(02-24) → DAY5 다음 날(02-25)에도
    EMA21 아래면, 새 조정의 이탈일은 지금 이어지는 하락 구간의 시작일(02-24)이다."""
    from strategy.rs_correction import _index_peak_date
    df = _oc_df(_UP + _DOWN + [(97, 115), (115, 108), (108, 113), (113, 107), (107, 106)])

    day5 = get_market_status(df.iloc[:-1])                     # 02-24 화면 판정은 그대로
    assert (day5['state'], day5['jjin_date'], day5['rebreak_date']) == (
        'early_signal', _T('2026-02-19'), _T('2026-02-24'))

    status = get_market_status(df)
    assert status['state'] == 'correction'
    assert status['correction_start'] == _T('2026-02-24')
    assert _index_peak_date(df, status['correction_start']) == _T('2026-02-23')


def test_bounce_inside_window_becomes_jjin_of_new_correction():
    """재이탈(02-23) 뒤 확인창 안에서 나온 반등(02-24, +4.4%, EMA21 아래)은 DAY5 다음 날(02-25)에도
    EMA21 아래면 새 조정(이탈일 02-23)의 찐반등 후보로 잡힌다 — 02-24까지의 화면은 그대로."""
    from strategy.next_leaders import detect_phase
    df = _oc_df(_UP + _DOWN + _B1 + _REC1 + [(113, 103), (103, 107.5), (107.5, 107)])

    day5 = get_market_status(df.iloc[:-1])
    assert (day5['state'], day5['jjin_date'], day5['rebreak_date']) == (
        'early_signal', _T('2026-02-19'), _T('2026-02-23'))
    assert get_phase_label(df.iloc[:-1], 2.0) == 'DAY5'

    status = get_market_status(df)
    assert status['state'] == 'early_signal'
    assert status['correction_start'] == _T('2026-02-23')
    assert status['jjin_date'] == _T('2026-02-24')
    assert status['rebreak_date'] is None
    assert get_phase_label(df, 2.0) == 'DAY3'
    phase = detect_phase(df, df.index[-1])
    assert (phase['label'], phase['jjinDate'], phase['peakDate']) == (
        'DAY3', _T('2026-02-24'), _T('2026-02-20'))


def test_rebreak_then_recovery_returns_to_normal_flow():
    """재이탈 뒤 다시 EMA21 위(02-24 종가 113) → 정상 상태, 원래 찐반등의 DAY 카운트 유지, 재이탈 플래그 해제."""
    df = _oc_df(_UP + _DOWN + _B1 + _REC1 + _REBREAK + [(108, 113)])
    status = get_market_status(df)
    assert status['state'] == 'normal'
    assert status['jjin_date'] == _T('2026-02-19')
    assert status['correction_start'] == _T('2026-02-10')
    assert status['rebreak_date'] is None
    assert get_phase_label(df, 2.0) == 'DAY5'


def test_rebreak_protection_ends_when_jjin_fails_unrecovered_at_day5_next():
    """돌파형 찐반등(02-19) 다음 날 재이탈 → DAY3~5 내내 EMA21 아래(규칙 ① 실패가 02-25 확정) →
    02-25 EMA21 위로 돌파. 실패한 찐반등은 재이탈을 덮지 못하므로 02-20이 이탈일이고,
    02-25는 그 조정의 돌파형 찐반등이다."""
    df = _oc_df(_UP + _DOWN + [(97, 115), (115, 108)] + _BELOW2 + [(106, 116)])
    status = get_market_status(df)
    assert status['state'] == 'normal'
    assert status['correction_start'] == _T('2026-02-20')
    assert status['jjin_date'] == _T('2026-02-25')
    assert status['failed_jjin_date'] == _T('2026-02-19')
    assert get_phase_label(df, 2.0) == 'DAY2'


@pytest.mark.parametrize('dup', ['2026-02-10', '2026-02-19', '2026-02-23', '2026-02-24', '2026-02-25'])
def test_confirm_window_survives_duplicate_dates(dup):
    """확인창 판정도 중복 날짜(이탈일·찐반등일·재이탈일·DAY5·그다음 날)에서 크래시하지 않는다."""
    df = _oc_df(_UP + _DOWN + _B1 + _REC1 + _REBREAK + _BELOW2)
    df = pd.concat([df, df.loc[[_T(dup)]]]).sort_index()
    status = get_market_status(df)
    assert status['state'] in ('normal', 'correction', 'early_signal')


def test_jjin_bounce_skips_incomplete_ohlc_row():
    """Close만 있고 OHL이 NaN인 불완전 행(지수 패치 잔재 등)을 찐반등으로 오검출하면 안 된다."""
    dates = pd.date_range('2026-01-01', periods=35, freq='B')
    opens  = [100.0] * 30 + [100.0, 98.0, 96.0, 94.0] + [np.nan]
    closes = [100.0] * 30 + [98.0, 96.0, 94.0, 92.0]  + [96.7]   # 마지막 행 +5.1%
    highs  = [101.0] * 30 + [100.5, 98.5, 96.5, 94.5] + [np.nan]
    lows   = [99.0]  * 30 + [97.5, 95.5, 93.5, 91.5]  + [np.nan]
    vols   = [1_000_000] * 34 + [1_300_000]
    df = pd.DataFrame({'Open': opens, 'High': highs, 'Low': lows,
                       'Close': closes, 'Volume': vols}, index=dates)

    assert detect_jjin_bounce(df) is None


# ── 입력 정규화: 정렬 안 된 입력·중복 날짜 (#40 L1) ─────────────
# 진입부에서 날짜순 정렬 + 같은 날짜는 마지막 행(store 병합에서 나중에 들어온 최신 값)만 남긴다.

def test_unsorted_input_gives_same_status_as_sorted():
    """정렬 안 된 입력도 정렬한 입력과 같은 결과 — EMA·이탈일이 뒤섞인 순서로 계산되면 안 된다."""
    df = _oc_df(_UP + _DOWN + _B1 + _REC1 + _REBREAK)
    shuffled = df.iloc[np.random.default_rng(0).permutation(len(df))]
    assert get_market_status(shuffled) == get_market_status(df)


@pytest.mark.parametrize('dup', ['2026-02-10', '2026-02-19', '2026-02-23'])
def test_duplicate_date_uses_last_row(dup):
    """같은 날짜가 두 번이면 뒤 행(최신 값)을 쓴다 — 앞의 낡은 행이 계산에 섞이면 안 된다.
    이탈일(02-10)·찐반등일(02-19)·재이탈일(02-23)에 낡은 행을 끼워 넣는다."""
    df = _oc_df(_UP + _DOWN + _B1 + _REC1 + _REBREAK)
    stale = df.copy()
    stale.loc[_T(dup), ['Open', 'High', 'Low', 'Close']] = [150.0, 151.0, 149.0, 150.0]
    mixed = pd.concat([stale, df.loc[[_T(dup)]]])        # 진짜 행이 맨 뒤 — 정렬도 안 된 상태
    assert get_market_status(mixed) == get_market_status(df)


def test_detect_jjin_bounce_normalizes_unsorted_input():
    df = _correction_df()
    shuffled = df.iloc[::-1]
    assert detect_jjin_bounce(shuffled) == detect_jjin_bounce(df)


# ── 매수 유효기간·확인창 3거래일 (2026-12-17, 이전 5거래일) ─────────────

def test_unrecovered_jjin_waits_through_day5_then_fails_next_day():
    """EMA21 미회복이면 DAY3·4·5까지 대기, DAY5 다음 거래일에 DAY1."""
    bars = [(107, 104), (106, 103), (105, 102), (104, 101)]
    labels = [get_phase_label(_oc_df(_UP + _DOWN + _B1 + bars[:n]), 2.0) for n in range(5)]
    assert labels == ['DAY2', 'DAY3', 'DAY4', 'DAY5', 'DAY1']


def test_recovered_jjin_becomes_normal_after_day5():
    """EMA21을 회복했으면 DAY5 다음 거래일부터 Normal — DAY6·DAY7은 없다."""
    bars = [(105, 113), (113, 115), (115, 117), (117, 119), (119, 121)]
    labels = [get_phase_label(_oc_df(_UP + _DOWN + _B1 + bars[:n]), 2.0) for n in range(6)]
    assert labels == ['DAY2', 'DAY3', 'DAY4', 'DAY5', 'Normal', 'Normal']


def test_index_panel_covers_every_phase_label():
    from ui.index_panel import PHASE_COLORS, PHASE_DESC
    labels = ['DAY1', 'DAY2', 'DAY3', 'DAY4', 'DAY5', 'Normal']
    assert list(PHASE_COLORS) == list(PHASE_DESC) == labels
    assert [PHASE_DESC[f'DAY{n}'][:9] for n in (3, 4, 5)] == ['매수 유효 1일차', '매수 유효 2일차', '매수 유효 마지막']
