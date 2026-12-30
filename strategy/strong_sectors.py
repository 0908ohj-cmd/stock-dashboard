"""💪 현재 주도섹터 — 테마별 '실제로 오른 정도' 순위.

🔥 급부상(next_leaders.hot_sectors)은 거래량 터진 양봉 종목 비율만 보고 등락률은 보지 않는다.
여기서는 테마 종목들의 1주·1개월 등락률 중앙값으로 순위를 매긴다 (2026-12-30 사용자 요청. 비교 뒤
2026-12-31 급부상은 화면에서 숨겼다). 지금 상태를 보여주는 표이지 앞으로 오를 섹터를 맞힌다는 검증은 없다.
Streamlit 무의존.
"""
import numpy as np
import pandas as pd

from strategy.sector_strength import adr20_pct

MIN_N = 3               # 이보다 적은 테마는 순위에서 뺀다 (next_leaders.MIN_SECTOR_N과 같은 뜻)
W1, M1, M3 = 5, 21, 63  # 1주·1개월·3개월 (거래일)
TV_SHORT, TV_BASE = 5, 60
HIGH_N = 252            # 52주
_SKIP = {None, '', 'UNCLASSIFIED', 'HOLDING_OTHER', 'CONSUMER_OTHER'}   # 묶음에 뜻이 없는 테마

STATES = {
    'strong': '강함',          # 1주·1개월 모두 상승
    'turning': '막 오르는 중',  # 1주 상승, 1개월은 아직 하락
    'resting': '쉬는 중',       # 1개월 상승, 1주는 하락
    'weak': '약함',
}


def state_of(w1: float, m1: float) -> str:
    if w1 > 0:
        return 'strong' if m1 > 0 else 'turning'
    return 'resting' if m1 > 0 else 'weak'


def stock_row(ticker: str, df: pd.DataFrame, asof) -> dict | None:
    """종목 한 개의 재료. 기준일 봉이 없거나(수집 지연·거래정지) 1개월 이력이 없으면 None."""
    asof = pd.Timestamp(asof)
    d = df[df.index <= asof]
    d = d[d['Close'] > 0]
    if len(d) <= M1 or d.index[-1] != asof:
        return None
    c = d['Close'].astype(float)
    ret = lambda n: float(c.iloc[-1] / c.iloc[-1 - n] - 1) * 100 if len(c) > n else None
    tv = c * d['Volume'].astype(float)
    base = tv.iloc[-(TV_SHORT + TV_BASE):-TV_SHORT]
    return {
        'ticker': ticker, 'w1': ret(W1), 'm1': ret(M1), 'm3': ret(M3),
        'above21': bool(c.iloc[-1] > c.ewm(span=21, adjust=False).mean().iloc[-1]),
        'gap10': float(c.iloc[-1] / c.ewm(span=10, adjust=False).mean().iloc[-1] - 1) * 100,
        'offHigh': float(c.iloc[-1] / d['High'].astype(float).iloc[-HIGH_N:].max() - 1) * 100,
        'adr': adr20_pct(d),
        'tvNow': float(tv.iloc[-TV_SHORT:].mean()),
        'tvBase': float(base.mean()) if len(base) >= TV_BASE // 2 else None,
    }


def strong_sectors(bars: dict, theme_of: dict, asof, min_n: int = MIN_N) -> list:
    """테마 순위(강한 순). 점수 = 1주·1개월 등락률 중앙값의 테마 간 백분위 평균 (0~100)."""
    by: dict = {}
    for t, df in bars.items():
        th = theme_of.get(t)
        if th in _SKIP:
            continue
        r = stock_row(t, df, asof)
        if r:
            by.setdefault(th, []).append(r)
    med = lambda rs, k: (lambda v: float(np.median(v)) if v else None)([r[k] for r in rs if r[k] is not None])
    out = []
    for th, rs in by.items():
        if len(rs) < min_n:
            continue
        pairs = [(r['tvNow'], r['tvBase']) for r in rs if r['tvBase']]
        w1, m1 = med(rs, 'w1'), med(rs, 'm1')
        out.append({
            'theme': th, 'n': len(rs), 'w1': w1, 'm1': m1, 'm3': med(rs, 'm3'),
            'upShare': sum(r['w1'] > 0 for r in rs) / len(rs),
            'above21': sum(r['above21'] for r in rs) / len(rs),
            'tvRatio': sum(a for a, _ in pairs) / sum(b for _, b in pairs) if pairs else None,
            'state': state_of(w1, m1),
            'top': sorted(rs, key=lambda r: -(r['w1'] + r['m1']))[:5],
        })
    if not out:
        return []
    pct = lambda k: pd.Series([s[k] for s in out]).rank(pct=True) * 100
    for s, a, b in zip(out, pct('w1'), pct('m1')):
        s['score'] = float(a + b) / 2
    return sorted(out, key=lambda s: (-s['score'], -s['w1']))


def thin_sectors(bars: dict, theme_of: dict, asof, min_n: int = MIN_N) -> list:
    """종목이 모자라 순위에서 빠진 테마 [(테마, 종목 수)] — 많은 순. 순위 표 아래 안내용."""
    n: dict = {}
    for t, df in bars.items():
        th = theme_of.get(t)
        if th not in _SKIP and stock_row(t, df, asof):
            n[th] = n.get(th, 0) + 1
    return sorted(((th, k) for th, k in n.items() if k < min_n), key=lambda x: (-x[1], x[0]))


def strong_stocks(bars: dict, theme_of: dict, asof, sectors: list) -> list:
    """현재 주도주 — bars의 모든 종목을 강한 순으로 (걸러내지 않는다, 화면이 상위만 먼저 보여준다).

    점수는 섹터와 같은 방식(1주·1개월 등락률 백분위 평균). sectorRank: 소속 섹터 순위, 순위 없는 섹터면 None.
    """
    rows = [r for r in (stock_row(t, df, asof) for t, df in bars.items()) if r]
    if not rows:
        return []
    pct = lambda k: pd.Series([r[k] for r in rows]).rank(pct=True) * 100
    rank = {s['theme']: i for i, s in enumerate(sectors, 1)}
    out = []
    for r, a, b in zip(rows, pct('w1'), pct('m1')):
        th = theme_of.get(r['ticker']) or 'UNCLASSIFIED'
        out.append({**r, 'theme': th, 'sectorRank': rank.get(th), 'score': float(a + b) / 2,
                    'tvRatio': r['tvNow'] / r['tvBase'] if r['tvBase'] else None})
    return sorted(out, key=lambda r: (-r['score'], -r['w1']))
