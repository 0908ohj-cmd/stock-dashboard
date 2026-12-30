"""섹터 표본 보강 목록(*_sector.tickers, us_sector_extra.tickers) — 배치·주도섹터·10EMA 탭은 쓰고 추세추종 탭은 안 쓴다."""
import pathlib

import pytest

from data import classification as cls
from data import store, universe
from ui import sector_leadership as sl

SAVED = pathlib.Path(store.__file__).parent / 'saved'
FILES = {'KR_KOSPI': 'kospi_sector.tickers', 'KR_KOSDAQ': 'kosdaq_sector.tickers', 'US': 'us_sector_extra.tickers'}


def _read(name):
    return (SAVED / name).read_text(encoding='utf-8').split()


@pytest.mark.parametrize('key', FILES)
def test_보강_종목은_배치와_주도섹터_대상이다(key):
    extra = _read(FILES[key])
    assert extra and len(extra) == len(set(extra))
    assert set(extra) <= set(store.snapshot_tickers(key))
    assert set(extra) <= {t for t, _ in sl._universe(sl.MARKETS[key])}


@pytest.mark.parametrize('key', FILES)
def test_보강_종목은_모두_테마가_있다(key):
    themes = cls.primary_map(key, _read(FILES[key]))
    assert [t for t, th in themes.items() if th in (cls.UNCLASSIFIED, 'HOLDING_OTHER', 'CONSUMER_OTHER')] == []


def test_코스피와_코스닥_보강_목록은_겹치지_않는다():
    assert not set(_read(FILES['KR_KOSPI'])) & set(_read(FILES['KR_KOSDAQ']))


def test_10ema_탭은_시세를_받은_보강_종목만_더한다(tmp_path, monkeypatch):
    (tmp_path / 'kospi_10ema.tickers').write_text('000001\n000002', encoding='utf-8')
    (tmp_path / 'kospi_sector.tickers').write_text('000002\n000003\n000004', encoding='utf-8')
    monkeypatch.setattr(universe, '_SAVED_DIR', tmp_path)
    monkeypatch.setattr(store, 'load_snapshot', lambda m: {'data': {'000002': {}, '000003': {}}})
    universe.get_kr_10ema_universe.clear()
    try:
        assert universe.get_kr_10ema_universe('KR_KOSPI') == ['000001', '000002', '000003']
    finally:
        universe.get_kr_10ema_universe.clear()
