import numpy as np
import pandas as pd

from strategy import strong_sectors as ss

IDX = pd.bdate_range('2026-01-01', periods=120)


def _df(w1=0.0, m1=0.0, idx=IDX, last_vol=1000.0):
    """마지막 5일 +w1%, 21일 전 대비 +m1%가 되게 만든 종가."""
    c = np.full(len(idx), 100.0)
    end = 100 * (1 + m1 / 100)
    c[-5:] = end
    c[-21:-5] = end / (1 + w1 / 100)
    v = np.full(len(idx), 1000.0)
    v[-5:] = last_vol
    return pd.DataFrame({'Open': c, 'High': c, 'Low': c, 'Close': c, 'Volume': v}, index=idx)


def _bars(**themes):
    bars, th = {}, {}
    for name, (w1, m1, n) in themes.items():
        for i in range(n):
            bars[f'{name}{i}'] = _df(w1, m1)
            th[f'{name}{i}'] = name
    return bars, th


def test_등락률이_높은_테마가_위로_온다():
    bars, th = _bars(A=(10, 20, 3), B=(1, 2, 3), C=(-5, -8, 3))
    out = ss.strong_sectors(bars, th, IDX[-1])
    assert [s['theme'] for s in out] == ['A', 'B', 'C']
    assert abs(out[0]['w1'] - 10) < 1e-6 and abs(out[0]['m1'] - 20) < 1e-6
    assert out[0]['upShare'] == 1 and out[2]['upShare'] == 0


def test_한_종목만_급등해도_중앙값이라_테마가_올라가지_않는다():
    bars, th = _bars(A=(0, 0, 4), B=(3, 3, 3))
    bars['A0'] = _df(80, 80)
    assert ss.strong_sectors(bars, th, IDX[-1])[0]['theme'] == 'B'


def test_세_종목_미만과_기타_묶음은_뺀다():
    bars, th = _bars(A=(1, 1, 2), HOLDING_OTHER=(9, 9, 5), UNCLASSIFIED=(9, 9, 5), B=(1, 1, 3))
    assert [s['theme'] for s in ss.strong_sectors(bars, th, IDX[-1])] == ['B']


def test_기준일_뒤_데이터는_쓰지_않는다():
    bars, th = _bars(A=(10, 20, 3))
    asof = IDX[-10]
    cut = {t: d[d.index <= asof] for t, d in bars.items()}
    assert ss.strong_sectors(bars, th, asof) == ss.strong_sectors(cut, th, asof)


def test_기준일_봉이_없는_종목은_뺀다():
    bars, th = _bars(A=(1, 1, 4))
    bars['A0'] = bars['A0'].iloc[:-1]
    assert ss.strong_sectors(bars, th, IDX[-1])[0]['n'] == 3


def test_상태와_거래대금_배수():
    assert [ss.state_of(*x) for x in ((1, 1), (1, -1), (-1, 1), (-1, -1))] == ['strong', 'turning', 'resting', 'weak']
    bars = {f'A{i}': _df(0, 0, last_vol=3000.0) for i in range(3)}
    assert abs(ss.strong_sectors(bars, {t: 'A' for t in bars}, IDX[-1])[0]['tvRatio'] - 3) < 1e-6


def test_데이터가_없으면_빈_목록():
    assert ss.strong_sectors({}, {}, IDX[-1]) == []


def test_강한_종목은_모든_종목을_강한_순으로_돌려준다():
    bars, th = _bars(A=(10, 20, 3), B=(-3, 5, 3))
    bars['A1'], bars['X'] = _df(15, 30), _df(50, 50)       # X는 분류 기록이 없는 종목
    sec = ss.strong_sectors(bars, th, IDX[-1])
    out = ss.strong_stocks(bars, th, IDX[-1], sec)
    assert [r['ticker'] for r in out][:2] == ['X', 'A1'] and len(out) == len(bars)
    assert out[0]['theme'] == 'UNCLASSIFIED' and out[0]['sectorRank'] is None
    assert out[1]['sectorRank'] == 1 and abs(out[1]['offHigh']) < 1e-6 and out[1]['gap10'] > 0
    assert ss.strong_stocks({}, {}, IDX[-1], []) == []


def test_표본이_부족한_섹터는_따로_알려준다():
    bars, th = _bars(A=(1, 1, 2), B=(1, 1, 3), C=(1, 1, 1), HOLDING_OTHER=(9, 9, 1))
    assert ss.thin_sectors(bars, th, IDX[-1]) == [('A', 2), ('C', 1)]
