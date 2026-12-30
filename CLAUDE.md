# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 프로젝트 개요

TradingView 스크리너에서 내보낸 CSV/TXT 티커 목록을 업로드하면, 추세추종 전략(지수 조정 → 찐반등 DAY1~5)과 10EMA 기준봉 전략으로 분석해 한국(KOSPI/KOSDAQ)·미국(NASDAQ) 와치리스트를 보여주는 Streamlit 대시보드.

- 배포: Streamlit Cloud (GitHub `0908ohj-cmd/stock-dashboard`, `runtime.txt` = python-3.11)
- UI 라벨·주석·커밋 메시지 모두 한국어. 커밋은 `feat:` / `fix:` / `docs:` / `refactor:` 접두사 사용.

## 명령어

```bash
pip install -r requirements.txt                            # 의존성 설치
streamlit run app.py                                       # 로컬 실행 (port 8501, .streamlit/config.toml)

python3 -m pytest tests/                                   # 전체 테스트
python3 -m pytest tests/test_phases.py -q                  # 파일 단위
python3 -m pytest tests/ -k "jjin" -q                      # 테스트 이름 패턴
```

- 루트의 `실행.bat`·`주식대시보드_실행.bat`는 Windows PC용 런처 (이 Mac과 무관).

## 아키텍처

3계층 구조: `data/`(수집·파싱) → `strategy/`(순수 pandas 분석, Streamlit 무의존) → `ui/`(Streamlit + AgGrid + Plotly). `app.py`가 진입점.

### 데이터 흐름

1. 사이드바에서 CSV(TradingView 스크리너) 또는 TXT(TradingView 와치리스트) 업로드 → `data/fetcher.py`의 `parse_tradingview_csv` / `parse_ticker_txt`가 티커 추출 (`KRX:005930` → `005930`)
2. 티커는 `data/saved/*.tickers`에 저장. `st.secrets`에 `GITHUB_TOKEN`이 있으면 `app.py:_github_save`가 GitHub API로 repo에 자동 커밋 — Streamlit Cloud 재시작 후에도 티커가 유지되는 영속화 장치
3. 각 탭이 `fetch_daily`로 종목별 OHLCV 수집 → strategy 분석 → AgGrid 테이블 렌더

### 시세 수집 (`data/fetcher.py`) — KR 패치 체인이 핵심

yfinance가 1차 소스지만 한국 데이터 품질 문제(마지막 행 NaN, O=H=L=C 불완전 행, Volume=0)가 잦아서 **pykrx → FinanceDataReader 순 fallback 패치**(`_patch_kr_*` 함수들)를 거친다. KR 티커는 6자리 코드에 `.KS`/`.KQ` suffix를 붙여 조회하고 실패하면 반대 suffix로 1회 재시도(코스닥 목록의 코스피 종목도). 지수 심볼(`KOSDAQ`·`IXIC` 등, `fetcher.is_index_symbol`)은 파싱·`snapshot_tickers`·`load_daily`에서 거른다. 종목명은 번들 `data/kr_names.json` → FDR → pykrx 순. KR 시세 관련 수정 시 이 패치 체인을 우회하지 말 것.

### 추세추종 전략 (코스피/코스닥/나스닥 탭 — `ui/watchlist.py`)

지수 상태 머신 `strategy/market_status.py:get_market_status`가 중심:

- `normal` → 지수 종가 EMA21 이탈 시 `correction`(DAY1) → 찐반등(장중 저가 EMA21 아래 + 양봉 + 상승폭 ≥ ADR×0.9 — 전일 종가가 EMA21 아래였다가 당일 종가로 EMA21을 돌파한 날은 장중 저가 조건 면제) 감지 시 `early_signal`(DAY2) → 이후 DAY3~5 (`strategy/phases.py`). 매수 유효기간 = 확인창 = 3거래일(2026-12-17 사용자 결정, 이전 5거래일) — `market_status.CONFIRM_WINDOW` 한 곳이 실패 판정·DAY 라벨·지수 현황·배너·사용 가이드를 모두 정한다
- 찐반등 실패 판정: 3거래일 내 EMA21 미회복(4번째 거래일에 확정) 또는 찐반등 저점 아래 종가(당일 즉시) → `correction` 복귀. 실패한 후보의 **다음 거래일부터 새 찐반등을 다시 탐색**하므로, 실패가 이후의 유효한 반등을 가리지 않는다
  - 확인창 우선(#28): 찐반등이 실패 규칙을 통과하는 동안 DAY3~5 안의 EMA21 재이탈은 새 조정이 아니다 — 찐반등·DAY·RS 기산점을 유지하고 `rebreak_date`로 '재이탈 주의'만 표시. 확인창 안 저점 아래 종가는 즉시 실패(그 재이탈이 새 이탈일), DAY5 다음 거래일에도 EMA21 아래면 지금 이어지는 EMA21 아래 구간의 시작일(재이탈일, 확인창 안 재회복 뒤 다시 내려갔으면 그날)이 새 조정의 이탈일 — 찐반등 탐색·RS 기산점도 그날 기준 (`market_status._effective_start`)
- 종목 지표: 조정 구간 RS(`strategy/rs_correction.py` — 전고점~찐반등일 지수 대비 초과수익), 주도주 점수·하락/상승국면 RS/ADR(`sector_leadership.lead_scores`), 스윙 등급(`strategy/swing_grade.py`)
- 스윙 등급: 사용자가 지정한 스윙로우 날짜들의 저가 시퀀스를 신고(3)/고(2)/저(1)/신저(0)로 레이블 → 최근 구간 가중 4진수 점수 → S / A++~B-- / C / F. 직전과 같은 저가는 고(2)(쌍바닥 = 지지 확인), 같은 거래일로 매핑되는 날짜(금·토 등)는 하나로 합친다. 상태 전이 DFS(`_TRANSITIONS` → `_achievable_intermediate_scores`)로 달성 가능한 점수만 인정하고, 순위 눈금은 서로 다른 저가 패턴(`_grade_scale`)이라 같은 저가 경로가 기존 패턴 등급을 밀지 않는다(같은 저가로만 나오는 점수는 바로 아래 눈금 등급, 날짜 2개면 B--)
- ADR 필터: KR ≥ 2%, US ≥ 4% — 추세추종 탭 표는 미달 종목도 빼지 않고 맨 아래 흐리게(`_build_rows(include_low_adr=True)`, 'ADR미달' 숨은 열 + getRowStyle), 점수 칸 사유 'ADR 미달 (3.86%<4%)'. 다른 호출부(자세히 보기 등)는 기본값대로 뺀다 (2026-11-19 사용자 결정)
- 매수 후보 필터: RS/ADR > 0 · 이평선위치 · 52주 고점대비 ≥ −30% (없으면 −35%로 완화한 상위 5개). **거래량비% 필터는 2026-11-09 제거**
- **세 화면 일관성 원칙** (추세추종 매수 후보 · 차기 주도주 · 순환매): 같은 개념은 같은 정의로 쓰고, 2026-11-09 5년 백테스트에서 효과 없음/역효과인 재료는 세 곳 모두에서 뺀다 — 거래량비(상승일/하락일 거래량, 역효과), 21EMA 위(역효과·중복), RS 가속(효과 없음). 효과가 확인된 52주 고점 근접은 공통 기준. 재료를 추가·제거할 땐 세 곳을 함께 바꿀 것

### 10EMA 전략 (10EMA 탭 — `ui/watchlist_10ema.py` + `strategy/pivot_candle.py`)

최근 63거래일 안의 기준봉(거래량 2배+ + 60일 신고가·VCP 박스 돌파 + 10>21>50 정배열 + 종가 150·200SMA 위 + 종가 상단 30% + 사전 30% 상승) 탐지 → 상태 분류(셋업 케이스1·2/돌파완료/10EMA·중간선·저가 이탈/없음) → 타점(케이스1 = 10EMA, 그 밖 = 기준봉 고가)·현재→타점% 산출. 손절은 사용 가이드에만 있다(케이스1 10EMA − 0.5×ADR, 케이스2 기준봉 저가 − 2%). 사전 필터 `pivot_candle.pp_prefilter`(ADR ≥ 6% · 정배열 · 150·200SMA 위), ThreadPoolExecutor로 병렬 수집.

### 🇺🇸 주도섹터 탭 (`ui/sector_leadership.py` + `strategy/sector_strength.py`)

미국 기술·혁신 성장주 210종목(`data/universe/us_innovation_210.json`, 원본 워치리스트 고정 멤버십) **+ 추세추종 탭 목록(`us.tickers`)**의 섹터 강도 — 2026-11-19 사용자 결정: 추세추종 탭에 들어온 종목은 주도주 유니버스에 자동 편입(KR은 원래 와치리스트+10EMA 목록이 유니버스). 벤치마크 ETF(QQQ·IWM)·지수 심볼은 제외(`sector_leadership._universe`). ADR 필터로 빠진 종목은 추세추종 탭 점수 칸에 'ADR 미달 (3.86%<4%)'(`lead_low_adr`). 설계 기준은 사용자 마스터 명세(2026-11-08).

- 시세는 US 스냅샷만 읽는다. 210종목 + QQQ·IWM은 `data/saved/us_sector.tickers`로 US 배치에 포함된다. 화면에서 실시간 다운로드 금지, 스냅샷에 없으면 MISSING
- 벤치마크는 시장마다 자기 지수 하나(`MARKETS[...].bench`): 코스피 KOSPI, 코스닥 KOSDAQ, 나스닥 NASDAQ(^IXIC, indices 스냅샷) — 추세추종 탭과 동일. 엔진(`sector_strength`)은 벤치마크 1~2개를 모두 지원하고 명세 원안은 QQQ·IWM이었다. ADR20 보정 RS = RS / ADR20. 섹터 값은 종목 **중앙값**. 양봉 = 종가 > 시가, RVOL20 분모는 당일 제외, 10EMA 유지는 각 거래일의 EMA와 비교 — 명세 11장 필수 테스트가 `tests/test_sector_strength.py`에 있다
- 섹터 100점은 구성 5종목 이상 + 데이터 80% 이상일 때만 산출. 결측은 0점이 아니라 UNVERIFIED. A/B는 점수 + 게이트 모두 통과
- 기준일 선택 시 그날 이하 일봉만 쓴다 (point-in-time). 기준일은 사용자가 상자에서 **직접 고른 과거 날짜만** 세션에 기억하고(on_change → `sector_view.pin_asof`/`resolve_asof`), 그 밖엔 매 실행 최신일을 쓴다 — 세션 값을 그대로 쓰면 새 배치가 들어와도 이 탭과 TV 내보내기만 전날 기준에 남았다(#42 M10). 최신일을 고르면 다시 '최신 따라가기'
- **국면별 화면** (`strategy/next_leaders.py`): 시장 지수(코스피 KOSPI, 코스닥 KOSDAQ, 나스닥 NASDAQ)의 `get_phase_label`로 국면을 나눈다. 배점은 `next_leaders.WEIGHTS` 한 곳에서 관리하고 화면 배점표도 이걸 읽는다 — 조정: 하락국면 RS/ADR 35·52주 고점 근접 35·저점 선행 20·장기 추세 10 / 찐반등 이후: 상승국면 RS/ADR 35·하락국면 20·52주 고점 근접 25·양봉 렐볼 10·장기 추세 10. 장기 추세 = 200일선 방향(오늘 200일선 > 20거래일 전 200일선이면 만점, 아니면 0 — `sma200_rising`·`trend_points`, 주가 위치는 안 봄. 2026-11-14 책 추세 템플릿 8조건 5년 검증에서 이것만 효과 — 나머지는 차기 주도주·급부상 모두 효과 없음/반대라 미도입). 차기 주도주 표 '200일선' 열 = ↗ 상승/↘ 하락 + (이격). 구간: 하락국면 = 기산점~찐반등일, 상승국면 = 찐반등 **전날** 종가~기준일(찐반등 당일 포함). 화면 배치는 국면과 무관하게 고정: 지수 현황 → [🧭 차기 주도 — 추세추종용 묶음: 사용 방법(하락국면·상승국면) + 차기 주도섹터·차기 주도주] → [🔥 급부상 — 10EMA PP용 묶음: 사용 방법 + 급부상 섹터·급부상 종목] → 자세히 보기(섹터별 종목 — 추세추종 탭과 같은 열·`watchlist._build_rows`+`lead_scores`, 둘 다 이 탭 기준일 `res['asof']`로 계산(#42 M11) / 분류 수정만, 2026-11-11 A/B 판정·순환매 점수 순위·섹터 지도·전체 순위·계산 방법 화면 제거). 묶음은 테두리 박스, 안쪽 네 칸은 접기(기본 접힘). 급부상 종목 토글: 추세추종 탭 종목만 · 50점 미만도 보기 · 테마( 차기 주도주와 같은 목록(`_theme_toggles`, 항상 표시, 목록은 `sector_view.theme_toggle_codes`로 중복 제거 — 같은 코드가 두 번이면 DuplicateWidgetID로 탭 전체가 깨진다)로 비메인 테마도 토글로 둔다(기본 꺼짐) — 2026-11-18 사용자 결정으로 #41 L11(비메인 제외)을 되돌렸다, 섹터 3종목 미만 종목은 최근 5일 렐볼 양봉이면 '섹터 종목 부족 · 단독 렐볼'로 함께 표시. 급부상 종목 정렬은 **PP 가능성 점수**(`next_leaders.PP_WEIGHTS`: 52주 고점 −20% 이내 30·10EMA 5일 유지 25·정배열 25·렐볼 10·1주 RS/ADR 10, 200일선은 점수 대신 관문 — 2026-11-11 검증: 🔥 섹터 종목 중 이 조건일수록 30일 안 PP 기준봉 비율↑, 수익 예측력은 약함). ADR 6% 미만은 제외, 편입 후 자기 렐볼 양봉이 없는 종목도 제외(종목 자신도 핫해야), PP 가능성 점수 50점 미만은 기본 숨김(`PP_MIN_SCORE`, 토글로 보기), 편입일(지금 이어지는 🔥 구간의 시작 — `HOT_GAP` 넘는 공백이 나올 때까지 30거래일 창 밖 이력까지 거슬러 찾아 창이 밀려도 안 바뀜(#30), 공백 뒤 재점화는 새 편입. 이력 처음부터 이어져 모르면 `startedBefore`. 단독 렐볼은 `bull_since`) 5거래일 전부터의 종가 고점에서 3 ADR 이상 밀리거나 종가가 50·150·200일선 아래면 탈락(`PP_DROP_ADR`·`belowSma50/150/200`, 150·200일선은 PP 기준봉 조건 — `pivot_candle.pp_prefilter`와 같은 정의(`next_leaders.below_sma`)라 50점 미만 보기에서도 제외, 검증: 이후 기준봉 4%·9% 안팎, 매일 재계산이라 회복하면 복귀). 후보·탈락·관문·NEW·단독 렐볼 판정은 `next_leaders.hot_stock_pool` 한 곳(UI는 토글 필터·표시만, #41 M9), 렐볼 양봉 정의는 `sector_strength.bullish_rvol` 하나. 편입일 열은 화면에 없고 NEW(오늘 편입) 배지만. 차기 주도주 표: 순위 아래 전일 대비 ▲▼(같은 조건·토글로 전일 재계산, _prev_ranks), 찐반등 기간엔 전일 상위 20 밖→오늘 진입 종목 NEW. TradingView 주도섹터 WL엔 '🧭 차기 주도주'만 — 화면 표(상위 20)가 아니라 '추세추종 탭 종목만'을 늘 켠 점수 순 상위 20(`sector_view.lead_export_tickers`·`LEAD_EXPORT_TOP_N`, 화면 표와 같은 수 — 2026-11-29 30개로 시작해 2026-11-30 사용자 요청으로 20, 나머지 토글은 화면 그대로). 표·전일 순위·내보내기의 토글 판정은 `sector_view.lead_row_kept` 하나. '🔥 급부상'은 등록만 하고 그룹에서 빠져 내보내지 않는다. 렌더 첫머리에서 `register_lead/hot(market, [])`로 먼저 비운다. 차기 주도섹터·주도주는 조정~찐반등 후 약 2주용이고, 상승 추세에서도 다음 21EMA 이탈 전까지 마지막 기산점·찐반등을 유지한다
- 순환매 종목 점수(`next_leaders.rotation_scores`): 차기 주도와 같은 재료를 최근 1~2주 롤링 구간으로. 종목 100점 = 52주 고점 근접 30 + 10EMA 5일 유지 25 + 1주 RS/ADR 15 + 양봉 렐볼 20 + 장기 추세 10 (ROT_WEIGHTS, 덜 빠짐 없음). 지금은 급부상 종목 후보(`hot_stock_pool`)의 재료(PP 가능성 점수·정배열·50·150·200일선 관문 값)로만 쓴다 — 순환매 섹터 순위·🆕 새 순환매(`rotation_sectors`)는 2026-11-11 화면에서 빠졌고 #46에서 코드도 지웠다
- 🔥 돈 몰린 섹터(`next_leaders.hot_sectors`): 섹터 종목 50%↑가 최근 5일 렐볼(1.5배) 양봉이면 🔥(비메인 '지주·기타' 등도 판정한다 — #41 L11에서 뺐다가 2026-11-18 사용자 결정으로 되돌림, 화면에선 테마 토글로 기본 숨김. `hot_sectors`·`hot_stock_pool`의 `main_codes` 인자는 남아 있고 `_compute`가 넘기지 않는다), 10거래일 안 재점화는 같은 🔥, 최근 30거래일 이력 유지. 섹터 정배열 종목 비율 20%(`HOT_MIN_ALIGNED`, 검증: 기준봉 나온 섹터 26% vs 43~54%)는 🔥 구간 안에서 한 번이라도 넘은 날(통과일, `alignedPassDate`)부터 인정 — 편입일은 통과 뒤 첫 켜짐, 통과한 🔥는 뒤 눌림에서 정배열이 풀려도 이력에 남고 한 번도 못 넘은 구간은 제외(#41 M8, 시작일 하루 기준은 HOT_GAP 재점화로 이어진 긴 구간을 영구히 뺐다). 거래량 조건으로 먼저 켜지고 정배열 20%는 뒤에 넘은 구간은 `latePass`='늦은 통과 (MM/DD)'로 상태 칸에 표시(#65 검증: 종목당 30일 안 기준봉 14.1% vs 바로 통과 24.4%, 평소 13.3% — 2026-11-18 사용자 결정으로 (a′) 유지 + 표시), 표 아래 '🔥 기준과 표시 설명' 표 하나(`_hot_legend`)가 🔥 두 조건·상태·늦은 통과를 설명, 표는 지금 🔥 → 오늘 정배열 비율 순. 2026-11-11 5년 검증에서 급부상 섹터의 61%를 1~2일 만에 잡은 가장 빠른 신호(순환매 점수·🆕는 20~29%, 5~6일 늦음) — 단 🔥 뒤 성과 예측력은 없음(알림 용도). 시장 대비 보정은 효과 없어 안 씀. 2026-11-11 '순환매' 섹션을 '🔥 급부상 섹터'·'🔥 급부상 종목'으로 교체(종목 칸은 🔥 섹터 종목만, 정렬은 PP 가능성 점수, 🆕 토글 삭제, 순환매 점수 섹터 순위는 화면에서 빠졌고 #46에서 코드도 지웠다), 흐름은 🔥 → 6주 안 PP 기준봉·셋업 대기(🔥 뒤 기준봉 발생이 평소의 약 1.3배, 40거래일까지 유지), 10EMA 탭 '🔥 섹터' 열(🔥 판정은 `sector_leadership.hot_history` 단일 출처, 종목의 테마는 10EMA 탭이 `classification.primary_map`으로 직접 찾는다 — 주도섹터 유니버스 밖 종목에도 붙게, #42 M12)
- **🔥 급부상 숨김** (2026-12-31 사용자 결정): 주도섹터 탭 급부상 상자와 10EMA 탭 '🔥 섹터' 열은 `sector_leadership.SHOW_HOT = False`로 화면에서만 뺐다 — 위 급부상 설명은 되살릴 때의 기준이고 계산·테스트는 그대로 있다
- 🚀 현재 주도섹터·현재 주도주(옛 이름 '지금 강한 섹터/종목', `strategy/strong_sectors.py`, 차기 주도 아래 — 2026-12-30 사용자 요청): 테마 종목의 1주·1개월 등락률 **중앙값** 백분위 평균으로 순위(3종목 이상, 지주·기타·소비·기타·미분류 제외). 섹터·종목 모두 그 탭 시장 것만 센다(차기 주도와 같은 기준 — 처음엔 섹터만 두 시장을 합쳤다가 2026-12-31 사용자 결정으로 나눔). 3종목 미만 섹터는 표 아래 '표본 부족'으로 적는다(`thin_sectors`). 현재 주도주에도 차기 주도주와 같은 토글(상위 3개 섹터 종목만·추세추종 탭 종목만)이 있다. 스냅샷만 읽고 ADR 제외 기준은 `_adr_min`으로 다른 칸과 같다. 예측력 검증은 없다(상태 표시용). 바로 아래 '현재 주도주'(`strong_stocks`) = 그 탭 시장의 등록 종목 전체(ADR 미달만 제외)를 같은 점수 방식으로 줄 세운 것 — 섹터 표는 늘 전부, 종목 표는 기본 20개 + 전체 보기 토글(2026-12-31 사용자 결정, 섹터 10위 조건은 강한 종목이 빠져서 뺐다)
- **섹터 표본 보강 목록** (`data/saved/kospi_sector.tickers`·`kosdaq_sector.tickers`·`us_sector_extra.tickers`, 2026-12-31 사용자 결정): 섹터 표본을 늘리려고 손으로 고른 종목. 배치·주도섹터 탭·10EMA 탭이 쓰고 추세추종 탭은 쓰지 않는다(두 탭에 '추세추종 탭에 없음' 표시, 10EMA 탭은 종목명 옆 한 줄 글씨 — 열로 두지 않는다, 2026-12-31 사용자 요청). 고른 기준: 그 시장 상장 + 거래대금 + 최근 120일 시장 초과 수익률이 그 섹터 종목들과 같이 움직임. 10EMA 탭은 스냅샷에 시세가 있는 종목만 더한다(`universe._sector_extra`) — 주간 배치가 `*_10ema.tickers`를 통째로 다시 만들므로 거기에 섞지 말 것. 더할 땐 같이 움직이는지 재고 분류 기록도 만들 것(`tests/test_sector_extra.py`)
- 표 정렬·필터(`ui/sort_table.py`, 2026-12-31 사용자 요청): 주도섹터 탭의 데이터 표 6개(차기 주도섹터·주도주, 급부상 섹터·종목, 현재 주도섹터·주도주)는 `st.markdown`이 아니라 `sort_table(html, cols, key)`로 그린다 — 머리글 ▼에서 정렬·값 필터, 브라우저 안에서만 돌아 재실행이 없다. 열을 더하거나 빼면 `cols`도 같이 고칠 것(개수가 다르면 ValueError). 칸 글자의 첫 숫자로 정렬되지 않는 칸은 td에 `data-s`(정렬)·`data-v`(필터)를 넣는다. 설명·배점표는 그대로 markdown
- '⚙️ RS 구간 설정'(추세추종 탭과 **공유**하는 session_state 키 `{market}_rs_peak`/`{market}_rs_jjin` — `ui/rs_range.py`, 위젯 키만 탭별이고 on_change로 공유 키에 동기화)으로 기산점·찐반등일을 수동 지정 → `detect_phase(peak, jjin)`이 자동값을 대체. 두 탭 모두 `rs_correction.clean_manual_rs_range`로 정리한 같은 값을 점수(`_compute`/`lead_scores`)에 넘기고, 추세추종 탭 자체 RS 구간(저점선행·양봉비)과 '자세히 보기 → 섹터별 종목'의 같은 열은 detect_phase와 같은 규칙의 `resolve_rs_range`로 정한다. `calc_correction_rs`는 기산점 ≥ 찐반등일이면 0 대신 None + `range_error`를 돌려 추세추종 탭이 '구간 설정 오류'를 띄운다(#40 M5). 날짜 위젯의 max_value는 두 탭 모두 지수 최신일로 고정(기준일로 두면 과거 기준일 선택 때 Streamlit이 값을 지웠다), 기준일보다 뒤인 찐반등일·기준일과 같거나 뒤인 기산점은 그 기준일 계산에서만 빼고 경고 — 설정은 남는다(#42 L8). 찐반등일 지정 시 찐반등 국면, 기산점만 자동 찐반등일과 같거나 뒤로 지정하면(상승 추세·찐반등 국면 모두) 그 찐반등을 버리고 '버틴 힘' 화면. 수동 값 때문에 기산점 ≥ 찐반등일(빈 구간 → 덜 빠짐 전원 동점)이 되면 그 수동 값을 무시한다(둘 다 지정이면 기산점부터, 검증은 `rs_correction.is_valid_rs_range` 공용). 무시·조정 사유는 `phase['warning']` → 국면 배너 아래 경고. 휴장일은 직전 거래일로 맞춤
- 변화 감지(`attach_trend`): 1주·2주 전 같은 구성으로 재계산해 10EMA 위 비율 추이·전주 대비 점수를 붙이고, 10EMA 회복률·RS/ADR·RVOL 확산이 함께 좋아지면 '동시 개선'

### 테마 분류 (`data/classification.py` + `scripts/classify_themes.py`)

**분류 기준은 매출 비중이 아니라 '시장에서 주가가 같이 움직이는 테마'** (kr-v2·us-v2, 2026-12-30 사용자 결정 — 예: 한컴위드·우리넷·엑스게이트 = 양자보안, AP위성·스피어 = 우주항공, 마크로젠·지씨지놈 = 유전체·정밀진단). 실제 사업은 `detail`('테마' 열)·`businessSummary`에 남긴다. 테마를 나누거나 합칠 땐 taxonomy와 기록을 함께 옮길 것(`tests/test_theme_data.py`가 어긋남을 잡는다).

종목당 주력 테마 1개 + 보조 태그 + 신뢰도 + 근거 URL. 고정 테마 목록 `data/taxonomy/{us,kr}.json`(버전 관리) 안에서만 고르고 LLM이 새 테마를 만들지 못한다.

- 근거 URL이 없거나 신뢰도 low면 `UNCLASSIFIED`로 두고 `suggestedTheme`만 남긴다. 미분류 종목은 섹터 집계에서 빠진다
- `overrideByUser=True`(주도섹터 탭 > 분류 검토에서 확정)는 자동 분류가 덮어쓰지 않는다. 변경 이력은 `history`
- US 배치(`run_batch_local.sh`)가 매 회차 `--scope missing`으로 신규 편입 종목만 분류한다. 테마 목록 version이 `-draft`로 끝나면 배치는 그 시장을 분류하지 않는다
- 와치리스트 '테마'·'섹터' 컬럼은 새 분류를 먼저 쓴다. 기록이 있는데 미분류(사용자 확정·게이트 탈락)면 '미분류'로 표시하고, 분류 기록이 아예 없는 종목만 폴백한다 (`data/sector.py`) — '테마'는 구 `theme_cache.json`의 detail, '섹터'는 yfinance 산업분류 먼저·없으면 구 캐시 대분류(`yf_sector.resolve_sector`). 렌더 경로에는 LLM 런타임 분류가 없다 — 캐시만 읽고 구 캐시에도 없으면 '기타'. 신규 종목 분류는 배치의 `classify_themes.py`만 맡는다. 구 캐시 갱신(LLM)은 `scripts/refresh_sectors.py`만 `data/theme_classifier`의 1차·2차 분류 부품으로 돌린다 — 렌더에서 부르지 말 것(2차 resolve가 `themes.json`에 대분류를 자동 추가한다). 렌더용 일괄 분류 `classify`는 #46에서 지웠다

### TradingView 내보내기 (`strategy/tv_export.py` + `ui/tv_export.py`)

탭 안의 두 버튼 — 주도섹터 3탭 `📤 주도섹터 WL 내보내기`, 추세추종 3탭 `📤 추세추종 WL 내보내기`(10EMA 탭엔 없음)로 각 탭의 후보를 TradingView 워치리스트 import용 txt로 내보낸다. 포맷은 **한 줄 = 한 섹션**, 줄 맨 앞 `###제목` 뒤에 심볼을 콤마로 잇는다 (KR은 `KRX:` 접두, US는 무접두).

- 그룹 = 섹션 키 접두사(`strategy.tv_export.EXPORT_GROUPS`, `order_sections(registry, group)`로 거른다). 주도섹터 WL = 🧭 차기 주도주 3섹션(시장별 '추세추종 탭 종목만' 상위 20 — 🔥 급부상은 2026-11-29부터 내보내지 않음), 추세추종 WL = 추세추종 탭 표 상위 30개(`watchlist_logic.TREND_EXPORT_TOP_N` — 표 전체는 수백 종목이라 2026-11-29 사용자 요청으로 제한, ADR 미달 먼저 제외, 표 순서 = 주도주 점수 순, 제목 끝 기준일) 3섹션. 파일명은 그룹별(`export_filename(now, group)`). 순서는 `SECTION_ORDER`가 고정. 추세추종 섹션은 2026-11-29부터 매수 후보가 아니라 표 상위 30개다. 10EMA 섹션은 2026-11-11 사용자 요청으로 뺐다 — 10EMA 탭은 `register_ema10(market, [])`로 비우기만 한다. 두 섹션의 `SECTION_ORDER` 키는 다시 켤 때의 자리 때문에 남겨 둔다
- 주도섹터 탭 섹션(🧭 차기 주도주)은 제목 끝에 그 탭의 **기준일 `MM/DD`**를 붙인다(`tv_export.dated_title`, 예: `###🧭 코스피 차기 주도주 11/12,...`) — 파일명은 내려받은 시각이라 기준일을 따로 보여야 한다
- 각 탭은 렌더 첫머리에서 `register_*(market, [])`로 자기 섹션을 **먼저 비운다** — 조기 return 경로에서 직전 실행의 후보가 세션에 남아 파일에 실리는 것을 막는 장치라 제거하지 말 것
- 슬롯은 6개(그룹 2 × 시장 3): `app.py`가 `st.tabs` 직후, 등록 탭이 렌더되기 **전에** `export_slot(group, market)`으로 `st.empty()` 슬롯 6개를 한꺼번에 잡아 잠긴 '⏳' 버튼을 먼저 그리고(재실행 때 아직 안 돈 탭이 직전 실행의 활성 버튼·옛 파일을 들고 있지 않게), **후보를 등록하는 탭(추세추종·주도섹터) 뒤, 10EMA 탭 앞**에서 `fill_export_slots(slots)`로 한꺼번에 채운다. `key` 인자 `{group}_{market}_early`/`_final` (실제 위젯 key는 `tv_export_dl_`·`tv_export_refresh_` 접두). 등록 탭보다 앞에 두면 버튼이 빈 목록으로 그려지고, 10EMA 탭 뒤에 두면 10EMA 스캔(캐시가 비면 수 분)이 끝날 때까지 버튼이 '⏳'로 잠긴다(#43 L17). 10EMA 섹션을 다시 내보내려면 이 일괄 채움을 10EMA 탭 뒤로 되돌리고 `tests/test_app_export_order.py`도 고칠 것
- 담긴 섹션·종목 수는 버튼 툴팁(`summarize_sections`)으로 보여준다 — 탭 안 좁은 자리라 목록을 펼치면 화면을 밀어낸다
- 옆의 `🔄` 버튼은 전체 재실행만 건다. 예전엔 후보 필터가 `@st.fragment` 안이라 필터만 바꾸면 버튼이 한 박자 늦어 필요했지만, fragment는 추세추종 매수 후보 목록과 함께 빠져(e13da8d) 지금은 토글을 바꾸면 전체가 다시 돌아 버튼도 바로 맞는다

### 배치 데이터 신선도

- "배치가 돌았나"(회차 시각) + "종목 마지막 거래일과 같은 배치가 받은 시장 지수(KOSPI·KOSDAQ·NASDAQ)의 마지막 날짜가 같은가"를 함께 본다 — **양방향**, 어느 쪽이 늦어도 미달. 같은 거래소 달력이라 휴장일엔 둘 다 그날이 없어 오경보가 없다. 다른 시장 지수끼리는 비교하지 않는다(KR 배치 뒤엔 매일 KOSPI가 당일, NASDAQ이 전날)
- 종목이 늦다(`behind_index`)는 **지수 마지막 날짜에 도달한 종목 비율 < 90%**(`store.MIN_REACHED_RATIO`, 게이트 `check_snapshot_fresh.MIN_REACHED_RATIO`와 같은 값)로 본다 — 종목 `last_trading_date`는 전 종목 최댓값이라 한 종목만 최신이어도 지연이 묻혔다(2026-10-24 US 252종목 중 53종목, #39 M1). 지수가 늦다(`index_behind`)는 그대로 최댓값 기준. 앱 판정은 배치 유니버스(`snapshot_tickers`) 종목만 센다. 지연·수집 실패 종목은 신선도 캡션 꼬리(`store.lag_note`)에 '지연 n종목'으로 보이고, 실패 종목의 옛 이력은 `FAILED_KEEP_TRADING_DAYS`(5)거래일까지만 보존한다
- `scripts/fetch_snapshot.py`는 지수를 먼저 받고, 종목이 늦으면 종목을·지수가 늦으면 지수를 5분·15분 뒤 재수집. 그래도 어긋나면 `scripts/check_snapshot_fresh.py`가 fresh=false → GitHub 폴백이 다시 받는다. 앱은 `store.get_freshness`의 `behind_index`(종목 지연)·`index_behind`(지수 지연)로 재수집 안내, 지수 패널은 지수별 마지막 날짜(`index_last_dates`)와 지연 지수(`lagging_indices`)를 표시 — indices의 `last_trading_date`는 세 지수의 최댓값이라 판정에 쓰지 않는다. `refetch_indices`는 수집 실패·빈 응답 지수를 `failed`에 남기고 로그한다. 첫 수집에 실패한 지수를 지연 재수집으로도 끝내 못 받으면 `fetch_snapshot.py`가 종료 코드 3(종목은 저장) → `run_batch_local.sh`가 종목을 올리고 회차 판정(미달이면 폴백 즉시) 뒤 실패로 끝내 stockEdge job_wrapper 알림·catchup 재실행으로 이어진다. 재수집으로 받아내면 실패가 아니다
- 2026-11-10 US 배치: NASDAQ 지수는 11/09, 종목 일괄 다운로드는 11/06까지만 받아 하루 낡은 채로 남았던 사례가 계기. 반대 방향은 2026-11-11·11-12 US(종목 11-10·11-11, NASDAQ 11-09·11-10 — 한 방향만 보던 판정 세 곳이 모두 놓쳤다, #24)
- **미확정 봉 방어·수집 이상 알림** (2026-11-23 KR 맥 배치: KRX 비밀번호 만료로 pyKRX 지수 실패 → yfinance 대체, yfinance가 전 종목·지수의 시가를 0으로 준 임시 봉 → 전 종목 INVALID_DATA '산출 불가'): 거래량이 있는데 시가·고가·저가가 0 이하인 행(`store._provisional_mask`, 거래정지는 거래량 0이라 제외)은 새 수집분·기존 레코드 모두 저장하지 않고 스냅샷 `provisional`({티커: 날짜})에 남긴다. 종목의 10% 넘게 남으면 5·15분 뒤 재수집, 그래도 남거나 시장 지수가 미확정이면 `check_snapshot_fresh` fresh=false → 폴백. 네이버 값으로 메우지 말 것(종가가 야후와 다르다 — 11-23 표본 8종목 중 7종목). pyKRX→yfinance 대체(`fetcher.pop_krx_fallbacks`, KRX 계정이 있을 때만)·남은 미확정 봉·수집 실패 3종목 이상(`FAILED_ALERT_MIN`)은 배치가 성공으로 끝나도 `scripts/notify_telegram.py`로 텔레그램 알림. 0이 아닌 종료는 기존대로 job_wrapper가 알린다. GitHub 폴백의 알림은 저장소 시크릿 `TELEGRAM_BOT_TOKEN`·`TELEGRAM_CHAT_ID`가 있어야 간다
- Cloud 앱의 배치 반영(`data/repo_sync.py`)은 `origin`이 아니라 공개 HTTPS 주소에서 fetch (Cloud의 origin은 인증 오류)
- **폴백 즉시 실행**: 맥 배치가 실패(`die`)하거나, 올린 결과가 회차 기준 미달(`check_snapshot_fresh.py` fresh=false)이면 `scripts/lib_fallback.sh`가 `gh workflow run`으로 GitHub 폴백을 바로 띄운다. 예약 cron은 실측 3~8시간 늦게 떠서(KR 18:10 → 00:17~04:43, US 08:50 → 11:00~13:49) 맥이 꺼졌을 때의 안전망으로만 남긴다. 게이트 오류(판정 불가)로는 폴백을 띄우지 않는다 — 버그 하나로 매일 KR 폴백이 돌면 KRX 조회가 늘어난다
- **Cloud 반영 슬롯**(`repo_sync.PULL_SCHEDULES`, 주말 포함 하루 8회): 데이터가 푸시되는 네 경로 직후에 본·보조 슬롯 — KR 예약 폴백 03:00·05:30 / US 맥 배치 08:30·09:15 / US 예약 폴백 12:30·14:30 / KR 맥 배치 17:50·18:40. 배치 시각이나 폴백 cron을 바꾸면 슬롯도 함께 옮길 것(`tests/test_repo_sync.py`가 맥 배치·실측 폴백 시각 대비로 검사). 동기화가 실패하면(`SyncResult.ok=False`) 다음 슬롯을 기다리지 않고 10분부터 두 배씩(상한 60분) 백오프 재시도한다 — 새 커밋 없음은 실패가 아니다

### 캐싱

- ⚠️ `strategy/next_leaders.py`·`strategy/strong_sectors.py`(점수 공식·필드·대상)를 바꾸면 `ui/sector_leadership.SCORE_VERSION`을 반드시 올릴 것 — st.cache_data는 다른 모듈 코드 변경을 감지하지 못해 배포 후 옛 캐시를 읽다 KeyError가 난다(2026-11-10 gap200 사고)
- 추세추종 탭의 '주도주 점수·순위'는 `sector_leadership.lead_scores`(주도섹터 탭과 같은 `_compute`)를 읽는다 — 점수 계산을 두 곳에 만들지 말 것
- 분류 저장(주도섹터 탭 '분류 수정') 뒤 `st.cache_data.clear()` 금지 — 앱 전체·전 사용자 캐시(10EMA 3탭 수 분 스캔)를 날린다(#42 M13). `_compute`는 분류 파일 mtime이 캐시 키(`_data_key`)에 있어 저절로 다시 계산되고, 키에 분류가 없는 추세추종 `_build_rows`만 비운다. 10EMA 스캔의 섹터·테마 열은 TTL(1시간)·다음 배치에 맞춰진다
- `st.cache_data(ttl=1800)` — 지수·와치리스트 행 빌드(`ui/watchlist.py`). 캐시 키로 쓰기 위해 날짜 등 인자를 문자열로 전달하는 패턴을 유지할 것
- **지수 현황 패널의 현재가·등락률만 실시간**(`data/live_index.py`, `st.cache_data(ttl=60)` — 접속·새로고침 때 갱신). 국면·ADR·PP와 그 밖의 모든 지수 계산은 배치 확정 일봉을 쓴다. 현재가는 yfinance `fast_info.last_price`, 등락률은 배치 확정 종가 대비이고 배치에 이미 있는 날짜는 확정값을 쓴다. yfinance KR 지수의 일봉 마지막 날·`previous_close`는 믿지 말 것(측정상 누락·불일치), Cloud에서 pykrx 호출 금지(KRX 차단)
- 파일 기반: `data/classification/*.json`(검증 테마 분류, 우선), `theme_cache.json`(구 테마 캐시 — 폴백용, `scripts/refresh_sectors.sh`: 대상은 `data/saved` 현행 티커 파일(`store.snapshot_tickers`)뿐이고 KRX 조회 없음, 무인자는 미캐시 종목만·재분류는 `--all`/`--stale-days` 명시. `yf_sector_cache.json`의 `scripts/refresh_yf_sectors.sh`도 같은 대상), `data/themes.json`(구 테마 정의), `data/kr_names.json`(KR 종목명 번들)
- `strategy/` 모듈은 Streamlit을 import하지 않는다(단위 테스트 가능성 유지). 캐시가 필요하면 `ui/`·`data/` 계층에서 래핑

### 알아둘 것

- `app.py` 상단의 세션 최초 1회 `st.rerun()`은 AgGrid 첫 탭 레이아웃 버그 우회 — 제거 금지
- 스펙·플랜 문서: `docs/superpowers/specs/`, `docs/superpowers/plans/`
- 전담 에이전트 정의: `.claude/agents/stock-dashboard.md` — 빠른 요약만 담고 있으며, 아키텍처·컨벤션은 이 문서(CLAUDE.md)가 기준
