import re

import pytest

from ui import sector_leadership as sl
from ui import sort_table as stb


def test_열_수가_표와_다르면_바로_알린다():
    with pytest.raises(ValueError):
        stb.sort_table('<table><thead><tr><th>가</th><th>나</th></tr></thead></table>', [stb.NUM], key='x')


def test_체크_칸은_정렬값과_필터값을_따로_갖는다():
    assert sl._td_check(True) == '<td data-s="1" data-v="✓ 있음">✓</td>'
    assert sl._td_check(None) == '<td data-s="0" data-v="없음"></td>'


def test_추이_칸은_기준일_값으로_정렬한다():
    hist = [{'pctAbove10': .9}, {'pctAbove10': .1}, {'pctAbove10': .4}]
    assert re.search(r'data-s="0\.4"', sl._td_trend(hist))
    assert 'data-s=""' in sl._td_trend(None)


def test_필터_값의_따옴표와_꺾쇠는_이스케이프한다():
    assert sl._td_v('"<b>', 'x') == '<td data-v="&quot;&lt;b&gt;">x</td>'


def test_등락률_순위는_높은_순이고_같은_값은_같은_순위다():
    rows = [{'w1': 5, 'm1': 1, 'm3': None}, {'w1': 9, 'm1': 1, 'm3': -2}, {'w1': -1, 'm1': 0, 'm3': 3}]
    assert sl._ranks(rows) == {'w1': [2, 1, 3], 'm1': [1, 1, 3], 'm3': [None, 2, 1]}
    assert '2위' in sl._td_ret(5, 2) and '위' not in sl._td_ret(None, None)
