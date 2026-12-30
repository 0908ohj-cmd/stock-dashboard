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
