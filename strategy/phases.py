import pandas as pd


def get_phase_label(df: pd.DataFrame, index_adr: float) -> str:
    """현재 페이즈 반환: 'DAY1' | 'DAY2' | 'DAY3' ~ 'DAY5' | 'Normal'
    DAY 체계:
      DAY1 = 조정 중 (EMA21 아래, 찐반등 없거나 실패)
      DAY2 = 찐반등 감지 당일
      DAY3 = 찐반등 이후 1 거래일 (매수 유효 1일차)
      DAY4 = 찐반등 이후 2 거래일 (매수 유효 2일차)
      DAY5 = 찐반등 이후 3 거래일 (매수 유효 마지막)
      DAY5까지 EMA21 미회복 시 다음 거래일에 DAY1 복귀, 회복했으면 Normal
    매수 유효기간 = 확인창(market_status.CONFIRM_WINDOW).
    index_adr는 쓰지 않는다 — 찐반등 판정은 get_market_status가 지수 자체의 ADR로 한다(호출부 호환용 인자).
    """
    from strategy.market_status import CONFIRM_WINDOW, LAST_DAY, get_market_status
    from strategy.trading_days import trading_days_after

    if len(df) < 25:
        return 'Normal'

    status = get_market_status(df)
    state  = status['state']

    if state == 'normal':
        jjin_date = status.get('jjin_date')
        if jjin_date is not None:
            days_since = trading_days_after(df, jjin_date)
            if days_since <= CONFIRM_WINDOW:  # DAY5까지는 DAY 레이블 유지 (EMA21 회복 여부 무관)
                return f'DAY{min(days_since + 2, LAST_DAY)}'
        return 'Normal'
    if state == 'correction':
        return 'DAY1'
    if state == 'early_signal':
        days_since = trading_days_after(df, status['jjin_date'])
        return f'DAY{min(days_since + 2, LAST_DAY)}'

    return 'Normal'
