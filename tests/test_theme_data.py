"""저장된 분류 기록과 테마 목록이 서로 맞는지 — 테마를 바꿀 때 한쪽만 고치는 실수를 막는다."""
import json
import pathlib

import pytest

_DATA = pathlib.Path(__file__).resolve().parent.parent / 'data'


def _load(kind, market):
    return json.loads((_DATA / kind / f'{market}.json').read_text(encoding='utf-8'))


@pytest.mark.parametrize('market', ['kr', 'us'])
def test_분류_기록의_테마는_모두_목록에_있다(market):
    codes = {t['code'] for t in _load('taxonomy', market)['themes']}
    for ticker, r in _load('classification', market)['records'].items():
        used = {r['primaryTheme'], *r.get('secondaryThemes', [])} | ({r['suggestedTheme']} if r.get('suggestedTheme') else set())
        assert used <= codes, (ticker, used - codes)


@pytest.mark.parametrize('market', ['kr', 'us'])
def test_테마_코드와_이름은_겹치지_않는다(market):
    themes = _load('taxonomy', market)['themes']
    assert len({t['code'] for t in themes}) == len({t['label'] for t in themes}) == len(themes)


def test_시장_테마_기준_대표_종목():
    """2026-12-30 사용자 결정 — 매출이 아니라 주가가 같이 움직이는 테마."""
    kr = _load('classification', 'kr')['records']
    want = {'115440': 'QUANTUM_SECURITY', '054920': 'QUANTUM_SECURITY', '356680': 'QUANTUM_SECURITY',
            '211270': 'SPACE_AEROSPACE', '347700': 'SPACE_AEROSPACE', '053800': 'CYBERSECURITY',
            '038290': 'GENOMICS_DIAGNOSTICS', '340450': 'GENOMICS_DIAGNOSTICS', '322000': 'SOLAR'}
    # 사용자가 화면에서 다시 확정한 종목은 그 결정이 우선이다
    assert {t: kr[t]['primaryTheme'] for t in want if not kr[t]['overrideByUser']} == \
           {t: c for t, c in want.items() if not kr[t]['overrideByUser']}
