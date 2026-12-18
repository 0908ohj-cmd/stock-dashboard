"""입장 비밀번호 — 비교 규칙과 app.py에서 화면보다 먼저 걸리는지."""
import ast
import pathlib

from ui.auth import password_matches

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_password_matches():
    assert password_matches('abc123', 'abc123')
    assert password_matches('  abc123 ', 'abc123')      # 붙여넣기 공백 허용
    assert not password_matches('abc12', 'abc123')
    assert not password_matches('', 'abc123')
    assert not password_matches(None, 'abc123')
    assert not password_matches('', '')                  # 비밀번호 미설정이면 비교로 통과시키지 않는다
    assert password_matches('한글비번', '한글비번')


def test_gate_runs_right_after_page_config_before_any_rendering():
    tree = ast.parse((ROOT / 'app.py').read_text(encoding='utf-8'))
    calls = {}
    for node in tree.body:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            f = node.value.func
            name = f.attr if isinstance(f, ast.Attribute) else getattr(f, 'id', None)
            calls.setdefault(name, node.lineno)
    gate = calls['require_password']
    assert calls['set_page_config'] < gate
    # 모듈 최상위의 다른 화면 호출은 모두 게이트 뒤
    others = [ln for n, ln in calls.items() if n not in ('set_page_config', 'require_password', 'mkdir')]
    assert others and min(others) > gate
