import base64
import json
import pathlib
import requests
import streamlit as st
from data.fetcher import parse_tradingview_csv, parse_ticker_txt
from data import backup, repo_sync, store
from ui.index_panel import render_index_panel, _load_index
from ui.watchlist import (
    render_watchlist_tab, _fetch_index_cached,
    _build_rows, _get_market_status_cached, _snapshot_ts,
)
from ui.watchlist_10ema import render_10ema_tab, _build_10ema_rows
from data.universe import get_kr_10ema_universe, get_us_10ema_universe
from ui.leaderboard import render_leaderboard_section
from ui.sector_leadership import render_sector_leadership_tab
from ui import tv_export

GITHUB_REPO = "0908ohj-cmd/stock-dashboard"


def _github_save(filename: str, content: str) -> None:
    """GITHUB_TOKEN이 secrets에 있으면 파일을 GitHub에 자동 커밋."""
    try:
        token = st.secrets.get("GITHUB_TOKEN", "")
        if not token:
            return
        path = f"data/saved/{filename}"
        url  = f"https://api.github.com/repos/{GITHUB_REPO}/contents/{path}"
        hdrs = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
        r    = requests.get(url, headers=hdrs, timeout=5)
        sha  = r.json().get("sha") if r.ok else None
        body = {"message": f"auto: {filename}",
                "content": base64.b64encode(content.encode()).decode()}
        if sha:
            body["sha"] = sha
        requests.put(url, json=body, headers=hdrs, timeout=10)
    except Exception:
        pass

SAVED_DIR = pathlib.Path(__file__).parent / 'data' / 'saved'
SAVED_DIR.mkdir(exist_ok=True)

SAVED_PATHS = {
    'KR_KOSPI':  SAVED_DIR / 'kospi.tickers',
    'KR_KOSDAQ': SAVED_DIR / 'kosdaq.tickers',
    'US':        SAVED_DIR / 'us.tickers',
}


def _with_sector_universe(key: str, tickers: list) -> list:
    """US 업로드 직후 재수집에 주도섹터 유니버스(210종목 + QQQ·IWM)도 함께 받아 같은 시점 시세로 맞춘다.
    스냅샷 보존용은 아니다 — refetch_market은 부분 갱신이라 넘기지 않은 종목을 지우지 않는다.
    사이드바 🔄 데이터 재수집은 이 함수 대신 store.snapshot_tickers(배치와 같은 합집합)를 쓴다."""
    path = SAVED_DIR / 'us_sector.tickers'
    if key != 'US' or not path.exists():
        return tickers
    extra = [t.strip() for t in path.read_text(encoding='utf-8').splitlines() if t.strip()]
    return list(dict.fromkeys(list(tickers) + extra))


def _clear_analysis_caches() -> None:
    """스냅샷이 바뀐 뒤(재수집·업로드·복원·배치 동기화) 그 스냅샷으로 만든 캐시를 모두 비운다 (#32)."""
    _snapshot_ts.clear()            # fetched_at 캐시(TTL 120초) — 먼저 비워야 아래 캐시 키가 곧바로 새 값을 본다
    _build_rows.clear()
    _fetch_index_cached.clear()
    _get_market_status_cached.clear()
    _load_index.clear()
    _build_10ema_rows.clear()
    # 10EMA 유니버스(TTL 24시간) — 배치가 유니버스 파일을 매 회차 다시 만들어 스냅샷과 같은 커밋으로 올린다.
    # 안 비우면 하루 동안 옛 종목 목록을 스캔해, 새 스냅샷에 없는 종목은 종목별 실시간 다운로드로 빠진다.
    # 파일이 저장소에 있으므로 다시 읽는 비용은 텍스트 파일 한 번이다.
    get_kr_10ema_universe.clear()
    get_us_10ema_universe.clear()


_REPO_ROOT = pathlib.Path(__file__).parent

# 배치 데이터 반영 슬롯 — 정의·상태는 data/repo_sync.py (app.py 전역은 rerun마다 초기화된다)
_PULL_SLOTS_LABEL = ' '.join(t.strftime('%H:%M') for t in repo_sync.PULL_SCHEDULES)

st.set_page_config(
    page_title='Stock Watchlist',
    page_icon='📈',
    layout='wide',
    initial_sidebar_state='expanded',
)

# 입장 비밀번호 — 통과 전엔 아래 화면(백업 복원·분류 편집 등 GitHub 커밋 경로 포함)을 그리지 않는다
from ui.auth import require_password  # noqa: E402
require_password()

# AgGrid 첫 탭 레이아웃 버그 방지 — 세션 최초 1회만 재실행
if 'grid_initialized' not in st.session_state:
    st.session_state['grid_initialized'] = True
    st.rerun()

# 📢 업데이트 안내 — 게시 기간(NOTICE_UNTIL)까지만 자동으로 뜨고, 그 뒤엔 사이드바 버튼으로만 열린다.
# (2026-11-18 사용자 요청으로 껐다가 2026-12-31 새 안내와 함께 다시 켬)
# 위 최초 재실행 뒤에 둬야 재실행에 닫히지 않는다 (ui/notice.py)
from ui import notice  # noqa: E402
notice.sidebar_button()
notice.show_once()

INDEX_FOR_MARKET = {
    'KR_KOSPI':  'KOSPI',
    'KR_KOSDAQ': 'KOSDAQ',
    'US':        'NASDAQ',
}

# ── 사이드바 ──────────────────────────────────────────────
with st.sidebar:
    st.title('📈 Stock Watchlist')
    st.caption('TradingView 스크리너 → Export → CSV 업로드')
    st.divider()

    st.markdown('**📊 추세추종**')
    kospi_file        = st.file_uploader('코스피 (CSV 또는 TXT)',     type=['csv', 'txt'], key='kospi_csv')
    kosdaq_file       = st.file_uploader('코스닥 (CSV 또는 TXT)',     type=['csv', 'txt'], key='kosdaq_csv')
    us_file           = st.file_uploader('나스닥 (CSV 또는 TXT)',     type=['csv', 'txt'], key='us_csv')
    st.divider()
    if st.button('🔄 데이터 재수집', use_container_width=True,
                 help='전 시장 시세를 지금 즉시 다시 수집합니다 (비상용)'):
        st.session_state['force_refetch'] = True
    st.caption(f'📦 장 마감 후 배치 수집 데이터 (US 08:10 · KR 17:30 KST 시작). '
               f'배치·폴백 직후 하루 8회 앱에 반영: {_PULL_SLOTS_LABEL}')
    st.divider()
    st.markdown('**💾 티커 백업**')
    backup_restore_file = st.file_uploader('백업 복원 (JSON)', type=['json'], key='backup_restore')

# ── 종목 파싱 ─────────────────────────────────────────────
kr_kospi, kr_kosdaq, us_tickers = [], [], []

for uploaded, key, name in [
    (kospi_file,  'KR_KOSPI',  'KOSPI'),
    (kosdaq_file, 'KR_KOSDAQ', 'KOSDAQ'),
    (us_file,     'US',        'US'),
]:
    saved_path = SAVED_PATHS[key]
    upload_slot = f'uploaded_sig_{key}'

    if not uploaded:
        # 업로더를 비우면 가드를 푼다 — 같은 파일을 다시 올리면 다시 처리(시세 수집)한다 (백업 복원과 같은 규칙)
        backup.release(st.session_state, upload_slot)
    else:
        try:
            import io
            raw = uploaded.read()
            fname = uploaded.name
            if fname.endswith('.txt'):
                tickers_parsed = parse_ticker_txt(raw.decode('utf-8', errors='ignore'))
            else:
                df = parse_tradingview_csv(io.BytesIO(raw))
                tickers_parsed = df['Ticker'].dropna().astype(str).tolist()
            # file_uploader는 rerun마다 같은 파일을 반환한다. 파일 저장·GitHub 커밋·시세 수집을 모두
            # 내용 서명 가드 안에서 한다 — 밖에 두면 위젯을 만질 때마다 파일을 다시 쓰고 PUT해
            # 빈 커밋이 쌓이고, mtime이 바뀌어 주도섹터 캐시도 매번 무효화된다(#44 M15).
            # 저장된 목록과 같으면 쓰기·커밋은 건너뛰고, 새 업로드이므로 시세는 한 번 받는다.
            if backup.apply_upload(st.session_state, upload_slot, raw, tickers_parsed,
                                   saved_path, _github_save) != backup.UPLOAD_REPEAT:
                with st.sidebar:
                    with st.spinner(f'{name} 시세 수집 중... ({len(tickers_parsed)}개 종목)'):
                        store.refetch_market(key, _with_sector_universe(key, tickers_parsed))
                _clear_analysis_caches()
        except Exception as e:
            st.sidebar.error(f'파일 오류: {e}')

    if saved_path.exists():
        try:
            tickers = [t for t in saved_path.read_text(encoding='utf-8').splitlines() if t.strip()]
            if key == 'KR_KOSPI':    kr_kospi  = tickers
            elif key == 'KR_KOSDAQ': kr_kosdaq = tickers
            else:                    us_tickers = tickers
            label = f'{name} {len(tickers)}개' + ('' if uploaded else ' (저장됨)')
            st.sidebar.success(label)
        except Exception as e:
            st.sidebar.error(f'파일 오류: {e}')

# ── 백업 복원 처리 ────────────────────────────────────────
# file_uploader는 rerun마다 같은 파일을 돌려준다. 내용 서명 가드 없이 끝에서 st.rerun()을 부르면
# '복원 → GitHub 커밋 → rerun → 복원 …'이 끝없이 돈다(#36). 같은 내용은 세션당 한 번만 복원하고,
# 업로더를 비우면 가드를 풀어 같은 파일을 다시 올렸을 때 다시 복원한다.
_RESTORE_SIG = 'restored_backup_sig'
_restore_notice = st.session_state.pop('backup_restore_notice', None)
if _restore_notice:
    st.sidebar.success(_restore_notice)
if not backup_restore_file:
    backup.release(st.session_state, _RESTORE_SIG)
else:
    try:
        _restore_raw = backup_restore_file.getvalue()
        _restored = backup.parse_backup(_restore_raw, SAVED_PATHS)
        if backup.claim_new_content(st.session_state, _RESTORE_SIG, _restore_raw):
            _current = {k: p.read_text(encoding='utf-8') if p.exists() else '' for k, p in SAVED_PATHS.items()}
            _changed = backup.changed_markets(_restored, _current)
            for key, content in _changed.items():
                SAVED_PATHS[key].write_text(content, encoding='utf-8')
                _github_save(SAVED_PATHS[key].name, content)
            # 업로드 경로와 같게 — 바뀐 시장의 시세를 스냅샷에 받고 캐시를 비운다.
            # 안 하면 새 종목은 화면에서 종목별 실시간 다운로드로 처리된다.
            for key in _changed:
                tickers_list = _restored[key]
                if not tickers_list:     # 빈 목록으로 재수집하면 그 시장 스냅샷이 통째로 비워진다
                    continue
                with st.sidebar:
                    with st.spinner(f'{key} 시세 수집 중... ({len(tickers_list)}개 종목)'):
                        store.refetch_market(key, _with_sector_universe(key, tickers_list))
            if _changed:
                _clear_analysis_caches()
            st.session_state['backup_restore_notice'] = (
                f"백업 복원 완료 — {', '.join(_changed)}" if _changed else '백업 복원 — 저장된 목록과 같아 바뀐 것 없음')
            st.rerun()      # 위에서 읽은 티커 목록을 복원본으로 다시 읽는다 (같은 파일은 가드가 건너뛴다)
    except Exception as e:
        st.sidebar.error(f'백업 복원 오류: {e}')

# ── 백업 다운로드 버튼 ────────────────────────────────────
_any = kr_kospi or kr_kosdaq or us_tickers
if _any:
    _backup_json = json.dumps({
        'KR_KOSPI':  kr_kospi,
        'KR_KOSDAQ': kr_kosdaq,
        'US':        us_tickers,
    }, ensure_ascii=False)
    st.sidebar.download_button(
        '⬇️ 티커 백업 다운로드',
        data=_backup_json,
        file_name='watchlist_backup.json',
        mime='application/json',
        use_container_width=True,
    )

# ── 배치 데이터 동기화 (슬롯마다 프로세스당 1회, 새 데이터 있으면 캐시 클리어) ──
# origin(배포 때 쓴 인증 주소)이 아니라 공개 HTTPS 주소에서 받는다 — Cloud에선 origin fetch가 권한 오류로 막힌다
_sync = repo_sync.maybe_sync(
    _REPO_ROOT, sync_fn=lambda root: repo_sync.sync_from_origin(root, remote=repo_sync.PUBLIC_REPO_URL))
if _sync and _sync.updated:
    _clear_analysis_caches()
_last_sync = repo_sync.last_result()
if _last_sync and not _last_sync.ok:
    # 조용히 실패하면 낡은 데이터를 최신으로 착각한다 — 다음 슬롯에서 재시도된다
    st.warning(
        f"⚠️ 배치 데이터 동기화 실패 ({_last_sync.at:%m-%d %H:%M}) — 화면 데이터가 최신 배치가 "
        f"아닐 수 있습니다. 사유: {_last_sync.error}"
    )

# ── 수동 데이터 재수집 (비상용) ───────────────────────────
if st.session_state.pop('force_refetch', False):
    # 배치와 같은 종목 합집합(업로드 목록 + 10EMA + 주도섹터)을 넘긴다 — 전 종목 수집으로 판정돼
    # fetched_at이 갱신되고 '재수집을 눌러 주세요' 경고(stale·지수 지연)가 풀린다
    for key in ('KR_KOSPI', 'KR_KOSDAQ', 'US'):
        tickers = store.snapshot_tickers(key)
        if tickers:
            with st.spinner(f'{key} 재수집 중... ({len(tickers)}개 종목)'):
                store.refetch_market(key, tickers)
    with st.spinner('지수 재수집 중...'):
        store.refetch_indices()
    _clear_analysis_caches()
    st.rerun()

# ── 지수 패널 ─────────────────────────────────────────────
render_index_panel()
st.divider()

# ── 리더보드 ──────────────────────────────────────────────
# 와치리스트 탭 그룹보다 반드시 앞에서 렌더한다. Streamlit은 스크립트를 위에서 아래로
# 통째로 재실행하므로, 뒤에 두면 앞 탭들이 수백 종목 시세를 받는 동안(캐시가 비면
# 10분 이상) 이 줄에 도달하지 못해 화면이 빈 채로 남는다. 여기선 파일만 읽어 즉시 뜬다.
render_leaderboard_section()
st.divider()

# ── 와치리스트 ────────────────────────────────────────────
# TradingView 내보내기 버튼은 각 등록 탭 안에 슬롯으로 잡는다(st.tabs 직후 일괄 생성) — 주도섹터 3탭은 주도섹터 WL,
# 추세추종 3탭은 추세추종 WL. 10EMA 탭에는 없다.
st.subheader('와치리스트')
export_slots = {}
(tab_sector_kospi, tab_sector_kosdaq, tab_sector_us,
 tab_kospi, tab_kosdaq, tab_us,
 tab_10ema_kospi, tab_10ema_kosdaq, tab_10ema_us) = st.tabs([
    '🧭 코스피 주도섹터', '🧭 코스닥 주도섹터', '🧭 나스닥 주도섹터',
    '🇰🇷 코스피(추세추종)', '🇰🇷 코스닥(추세추종)', '🇺🇸 나스닥(추세추종)',
    '📈 코스피 10EMA(PP)', '📈 코스닥 10EMA(PP)', '📈 나스닥 10EMA(PP)'
])
# 내보내기 슬롯 6개를 렌더보다 먼저 전부 만든다 — 슬롯을 각 탭 렌더 첫 줄에서 만들면, 재실행 때 스크립트가
# 아직 못 간 탭(기본으로 열린 주도섹터 탭 등)의 슬롯이 직전 실행의 활성 버튼(옛 파일)을 든 채 남는다.
# 먼저 만들면 모든 슬롯이 즉시 잠긴 '⏳'로 바뀐다. 같은 탭을 아래서 다시 열면 슬롯 뒤에 이어 붙어 버튼이 맨 위에 유지된다.
with tab_sector_kospi:
    export_slots[('sector', 'KR_KOSPI')] = tv_export.export_slot('sector', 'KR_KOSPI')
with tab_sector_kosdaq:
    export_slots[('sector', 'KR_KOSDAQ')] = tv_export.export_slot('sector', 'KR_KOSDAQ')
with tab_sector_us:
    export_slots[('sector', 'US')] = tv_export.export_slot('sector', 'US')
with tab_kospi:
    export_slots[('trend', 'KR_KOSPI')] = tv_export.export_slot('trend', 'KR_KOSPI')
with tab_kosdaq:
    export_slots[('trend', 'KR_KOSDAQ')] = tv_export.export_slot('trend', 'KR_KOSDAQ')
with tab_us:
    export_slots[('trend', 'US')] = tv_export.export_slot('trend', 'US')
# 렌더 순서는 탭 위치와 무관 — 추세추종 탭이 lead_scores로 주도섹터 계산(같은 캐시)을 읽는다
with tab_kospi:
    render_watchlist_tab(kr_kospi, 'KR_KOSPI', 'KOSPI')
with tab_kosdaq:
    render_watchlist_tab(kr_kosdaq, 'KR_KOSDAQ', 'KOSDAQ')
with tab_us:
    render_watchlist_tab(us_tickers, 'US', '나스닥')
# 10EMA 스캔(수 분)보다 앞에 둔다 — 스냅샷 파일만 읽어 즉시 계산된다
with tab_sector_kospi:
    render_sector_leadership_tab('KR_KOSPI')
with tab_sector_kosdaq:
    render_sector_leadership_tab('KR_KOSDAQ')
with tab_sector_us:
    render_sector_leadership_tab('US')

# ── TradingView 내보내기 (슬롯 일괄 채움) ──────────────────
# 후보를 등록하는 탭(추세추종·주도섹터)이 모두 돈 뒤, 10EMA 탭 앞에서 각 탭의 슬롯을 최신
# 후보로 덮어쓴다. 이 호출을 그 탭들 앞으로 옮기면 후보가 등록되기 전이라 목록이 비고,
# 지우면 탭 첫머리의 잠긴 '⏳' 버튼에 머문다. 10EMA 섹션은 내보내기에서 빠졌으므로
# 10EMA 스캔(캐시가 비면 수 분)을 기다리며 버튼을 잠가 둘 이유가 없다 (#43 L17).
# 10EMA 셋업을 다시 내보내려면 이 호출을 10EMA 탭 뒤로 되돌릴 것.
tv_export.fill_export_slots(export_slots)

with tab_10ema_kospi:
    render_10ema_tab('KR_KOSPI', '10EMA 코스피')
with tab_10ema_kosdaq:
    render_10ema_tab('KR_KOSDAQ', '10EMA 코스닥')
with tab_10ema_us:
    render_10ema_tab('US', '10EMA 나스닥')

