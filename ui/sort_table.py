"""주도섹터 탭 HTML 표에 엑셀 자동필터 같은 정렬·필터를 붙인다 (st.components.v2, 브라우저 안에서만 동작).

st.markdown은 스크립트를 지우므로 표를 v2 컴포넌트로 그린다. 정렬·필터는 이미 그린 행의 순서·표시만 바꿔서
서버 재실행이 없고, 토글을 바꿔 표가 다시 그려져도 고른 정렬·필터가 남는다.

칸 값: td에 data-s(정렬 값)·data-v(필터 값)가 있으면 그것을, 없으면 정렬은 칸의 첫 숫자(글자 열은 글자),
필터는 칸의 글자를 쓴다. 값이 없는 칸('—')은 어느 방향으로 정렬해도 맨 아래.
"""
import streamlit as st

NUM = {'num': True, 'hi': '높은 순', 'lo': '낮은 순'}
RANK = {'num': True, 'hi': '아래 순위부터', 'lo': '1위부터'}
TEXT = {'num': False, 'hi': '가나다 역순', 'lo': '가나다순', 'filter': True}
NAME = {'num': False, 'hi': '가나다 역순', 'lo': '가나다순'}
CHECK = {'num': True, 'hi': '✓ 먼저', 'lo': '✓ 없는 것 먼저', 'filter': True}
NONE = None             # 종목 나열처럼 정렬할 뜻이 없는 열


def ordered(hi: str, lo: str, filter: bool = True) -> dict:
    """글자지만 순서가 있는 열(상태 등) — 칸에 data-s 숫자를 넣고 메뉴 문구를 직접 정한다."""
    return {'num': True, 'hi': hi, 'lo': lo, 'filter': filter}


_CSS = """
.slx table.sl-t th,.slx table.sl-t td{border:1px solid rgba(128,128,128,.18)}
.slx table.sl-t th{opacity:1;color:rgba(128,128,128,1)}
.slx table.sl-t th{padding-right:8px;word-break:keep-all}
.slx table.sl-t th:first-child{padding-left:10px;padding-right:5px}
.slx table.sl-t td:first-child{padding-left:10px}
.slx th.on{color:#2563eb;background:rgba(37,99,235,.07)}
.slx th button{all:unset;box-sizing:border-box;cursor:pointer;display:flex;align-items:center;justify-content:space-between;
  gap:4px;width:100%;color:inherit;font:inherit;letter-spacing:inherit}
.slx th button:focus-visible{outline:2px solid #2563eb;outline-offset:2px;border-radius:3px}
.slx th .ic{flex:none;font-size:.62rem;line-height:1;padding:3px;border:1px solid rgba(128,128,128,.4);border-radius:4px}
.slx th button:hover .ic{border-color:#2563eb;color:#2563eb}
.slx th.on .ic{background:#2563eb;border-color:#2563eb;color:#fff}
.slx .none{padding:14px;font-size:.85rem;opacity:.7}
.slx-menu{position:fixed;z-index:1000000;min-width:170px;max-width:280px;padding:6px;border-radius:8px;font-size:.84rem;
  border:1px solid rgba(128,128,128,.4);box-shadow:0 6px 24px rgba(0,0,0,.18)}
.slx-menu button{all:unset;box-sizing:border-box;display:block;width:100%;padding:7px 10px;border-radius:5px;cursor:pointer}
.slx-menu button:hover,.slx-menu button:focus-visible,.slx-menu label:hover{background:rgba(128,128,128,.14)}
.slx-menu button.sel{color:#2563eb;font-weight:700}
.slx-menu .vals{max-height:240px;overflow:auto;border-top:1px solid rgba(128,128,128,.25);margin-top:5px;padding-top:5px}
.slx-menu label{display:flex;gap:7px;align-items:center;padding:5px 10px;border-radius:5px;cursor:pointer}
"""

_JS = r"""
const BLANK = '(없음)';
const txt = td => (td.querySelector('.sl-name') || td).textContent.trim();
const filterVal = td => td.dataset.v ?? (txt(td) || BLANK);
function sortVal(td, col) {
  if (td.dataset.s !== undefined) return td.dataset.s === '' ? null : Number(td.dataset.s);
  const t = txt(td);
  if (!col.num) return td.dataset.v ?? (t === '—' || !t ? null : t);
  const m = t.replace(/,/g, '').match(/[+\-−]?\d+(\.\d+)?/);
  return m ? Number(m[0].replace('−', '-')) : null;
}
export default function (component) {
  const { data, parentElement } = component;
  let root = parentElement.querySelector('.slx');
  if (!root) { root = document.createElement('div'); root.className = 'slx'; parentElement.appendChild(root); }
  const state = root._state || (root._state = { sort: null, off: {} });   // off: {열 이름: 끈 값 집합}
  root._close && root._close();
  root.innerHTML = data.html;
  const table = root.querySelector('table'), body = table.tBodies[0], rows = [...body.rows];
  const ths = [...table.tHead.rows[0].cells], cols = data.cols;
  const id = i => ths[i].dataset.id;
  ths.forEach(th => { th.dataset.id = th.textContent.replace(/\s*\(.*$/, '').trim(); });   // 기간이 바뀌어도 같은 열로 본다
  const none = document.createElement('div');
  none.className = 'none'; none.textContent = '필터에 맞는 행이 없습니다.'; none.hidden = true; table.after(none);

  function apply() {
    let list = rows.slice();
    const k = state.sort ? ths.findIndex((_, i) => cols[i] && id(i) === state.sort.id) : -1;
    if (k >= 0) {
      const dir = state.sort.desc ? -1 : 1;
      const keyed = list.map((r, i) => ({ r, i, v: sortVal(r.cells[k], cols[k]) }));
      keyed.sort((a, b) => {
        if (a.v === null || b.v === null) return (a.v === null) - (b.v === null) || a.i - b.i;
        const c = typeof a.v === 'number' ? a.v - b.v : a.v.localeCompare(b.v, 'ko');
        return c * dir || a.i - b.i;
      });
      list = keyed.map(x => x.r);
    }
    body.append(...list);
    let shown = 0;
    rows.forEach(r => {
      const hide = ths.some((_, i) => cols[i] && cols[i].filter && state.off[id(i)]?.has(filterVal(r.cells[i])));
      r.style.display = hide ? 'none' : ''; shown += !hide;
    });
    none.hidden = shown > 0;
    ths.forEach((th, i) => {
      if (!cols[i]) return;
      const s = i === k, f = cols[i].filter && rows.some(r => state.off[id(i)]?.has(filterVal(r.cells[i])));
      th.classList.toggle('on', !!(s || f));
      th.querySelector('.ic').textContent = s ? (state.sort.desc ? '↓' : '↑') : '▼';
      th.setAttribute('aria-sort', s ? (state.sort.desc ? 'descending' : 'ascending') : 'none');
    });
  }

  let menu = null, opener = null;
  const outside = e => { if (menu && !menu.contains(e.target) && !(opener && opener.contains(e.target))) close(); };
  const esc = e => { if (e.key === 'Escape' && menu) { const o = opener; close(); o && o.focus(); } };
  const scrolled = e => { if (menu && !(e.target instanceof Node && menu.contains(e.target))) close(); };
  function close() {
    if (menu) menu.remove();
    menu = opener = null;
    document.removeEventListener('pointerdown', outside, true);
    document.removeEventListener('keydown', esc, true);
    window.removeEventListener('scroll', scrolled, true);
    window.removeEventListener('resize', close);
  }
  root._close = close;

  function open(i, btn) {
    const same = opener === btn; close(); if (same) return;
    const col = cols[i]; opener = btn;
    menu = document.createElement('div'); menu.className = 'slx-menu';
    const app = document.querySelector('.stApp') || document.body, cs = getComputedStyle(app);
    menu.style.background = cs.backgroundColor; menu.style.color = cs.color; menu.style.fontFamily = cs.fontFamily;
    const item = (label, sel, fn) => {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = label;
      if (sel) b.className = 'sel';
      b.onclick = () => { fn(); apply(); close(); btn.focus({ preventScroll: true }); }; menu.append(b);
    };
    const cur = state.sort && state.sort.id === id(i) ? state.sort.desc : null;
    const hi = () => item('↓ ' + col.hi, cur === true, () => { state.sort = { id: id(i), desc: true }; });
    const lo = () => item('↑ ' + col.lo, cur === false, () => { state.sort = { id: id(i), desc: false }; });
    if (col.hi.startsWith('가나다') || col.lo === '1위부터') { lo(); hi(); } else { hi(); lo(); }
    item('원래 순서', false, () => { state.sort = null; });
    if (col.filter) {
      const vals = [...new Set(rows.map(r => filterVal(r.cells[i])))].sort((a, b) => a.localeCompare(b, 'ko'));
      const off = state.off[id(i)] || (state.off[id(i)] = new Set());
      const box = document.createElement('div'); box.className = 'vals';
      const checks = [];
      const row = (label, on, fn) => {
        const l = document.createElement('label'), c = document.createElement('input');
        c.type = 'checkbox'; c.checked = on; c.onchange = () => fn(c.checked);
        l.append(c, document.createTextNode(label)); box.append(l); return c;
      };
      const sync = () => { all.checked = vals.every(v => !off.has(v)); all.indeterminate = !all.checked && vals.some(v => !off.has(v)); };
      const all = row('전체 선택', true, on => {
        vals.forEach(v => on ? off.delete(v) : off.add(v)); checks.forEach(c => { c.checked = on; }); sync(); apply();
      });
      vals.forEach(v => checks.push(row(v, !off.has(v), on => { on ? off.delete(v) : off.add(v); sync(); apply(); })));
      sync(); menu.append(box);
    }
    document.body.append(menu);
    const b = btn.getBoundingClientRect(), w = menu.offsetWidth, h = menu.offsetHeight;
    menu.style.left = Math.max(8, Math.min(b.left - 6, innerWidth - w - 8)) + 'px';
    menu.style.top = (b.bottom + 6 + h > innerHeight && b.top - h - 6 > 0 ? b.top - h - 6 : b.bottom + 6) + 'px';
    document.addEventListener('pointerdown', outside, true);
    document.addEventListener('keydown', esc, true);
    window.addEventListener('scroll', scrolled, true);
    window.addEventListener('resize', close);
  }

  ths.forEach((th, i) => {
    if (!cols[i]) return;
    const btn = document.createElement('button'), lab = document.createElement('span'), ic = document.createElement('span');
    btn.type = 'button'; btn.title = '눌러서 정렬' + (cols[i].filter ? '·필터' : '');
    lab.append(...th.childNodes); ic.className = 'ic'; btn.append(lab, ic); th.append(btn);
    btn.onclick = () => open(i, btn);
  });
  apply();
  return close;
}
"""

_mount = st.components.v2.component('sl_sort_table', css=_CSS, js=_JS, isolate_styles=False)


def sort_table(table_html: str, cols: list, key: str) -> None:
    """표 하나(<table> 1개 + 표 아래 설명)를 그린다. cols: 열마다 위 상수 하나, 순서는 <th>와 같다."""
    n = table_html.split('</thead>', 1)[0].count('<th>')
    if n != len(cols):
        raise ValueError(f'열 수가 다릅니다: 표 {n}개, cols {len(cols)}개')
    _mount(data={'html': table_html, 'cols': cols}, key=key)
