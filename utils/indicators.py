"""
技术指标计算模块

包含常用技术指标的计算函数：
- MA (移动平均线)
- EMA (指数移动平均线)
- MACD (指数平滑异同移动平均线)
- KDJ (随机指标)
- RSI (相对强弱指标)
- BOLL (布林带)
- 量价分析指标
"""

import numpy as np
import pandas as pd
from typing import Optional, Tuple


def calculate_ma(df: pd.DataFrame, period: int, price_col: str = 'close') -> pd.Series:
    """
    计算简单移动平均线 (MA)

    参数:
        df: DataFrame, 包含价格数据
        period: int, 均线周期
        price_col: str, 价格列名

    返回:
        pd.Series, MA值序列
    """
    return df[price_col].rolling(window=period).mean()


def calculate_ema(df: pd.DataFrame, period: int, price_col: str = 'close') -> pd.Series:
    """
    计算指数移动平均线 (EMA)

    参数:
        df: DataFrame, 包含价格数据
        period: int, 均线周期
        price_col: str, 价格列名

    返回:
        pd.Series, EMA值序列
    """
    return df[price_col].ewm(span=period, adjust=False).mean()


def calculate_macd(
    df: pd.DataFrame,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
    price_col: str = 'close'
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    计算MACD指标

    参数:
        df: DataFrame, 包含价格数据
        fast: int, 快线周期
        slow: int, 慢线周期
        signal: int, 信号线周期
        price_col: str, 价格列名

    返回:
        (DIF, DEA, MACD) 三个指标序列
        DIF: 快线EMA - 慢线EMA
        DEA: DIF的EMA
        MACD: 2 * (DIF - DEA)
    """
    ema_fast = calculate_ema(df, fast, price_col)
    ema_slow = calculate_ema(df, slow, price_col)

    dif = ema_fast - ema_slow  # DIF线
    dea = dif.ewm(span=signal, adjust=False).mean()  # DEA线
    macd = 2 * (dif - dea)  # MACD柱状图

    return dif, dea, macd


def calculate_kdj(
    df: pd.DataFrame,
    n: int = 9,
    m1: int = 3,
    m2: int = 3
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    计算KDJ指标

    参数:
        df: DataFrame, 包含 high, low, close 列
        n: int, RSV计算周期
        m1: int, K值平滑周期
        m2: int, D值平滑周期

    返回:
        (K, D, J) 三个指标序列
    """
    high = df['high'].rolling(window=n).max()
    low = df['low'].rolling(window=n).min()
    close = df['close']

    # RSV = (收盘价 - 最低价) / (最高价 - 最低价) * 100
    rsv = (close - low) / (high - low) * 100

    # K = 2/3 * 前一日K + 1/3 * 当日RSV
    k = rsv.ewm(com=m1 - 1, adjust=False).mean()

    # D = 2/3 * 前一日D + 1/3 * 当日K
    d = k.ewm(com=m2 - 1, adjust=False).mean()

    # J = 3K - 2D
    j = 3 * k - 2 * d

    return k, d, j


def calculate_rsi(df: pd.DataFrame, period: int = 14, price_col: str = 'close') -> pd.Series:
    """
    计算RSI指标 (相对强弱指标)

    参数:
        df: DataFrame, 包含价格数据
        period: int, RSI周期
        price_col: str, 价格列名

    返回:
        pd.Series, RSI值序列 (0-100)
    """
    delta = df[price_col].diff()
    gain = delta.where(delta > 0, 0)
    loss = -delta.where(delta < 0, 0)

    avg_gain = gain.rolling(window=period).mean()
    avg_loss = loss.rolling(window=period).mean()

    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))

    return rsi


def calculate_boll(
    df: pd.DataFrame,
    period: int = 20,
    num_std: float = 2.0,
    price_col: str = 'close'
) -> Tuple[pd.Series, pd.Series, pd.Series]:
    """
    计算布林带 (BOLL)

    参数:
        df: DataFrame, 包含价格数据
        period: int, 均线周期
        num_std: float, 标准差倍数
        price_col: str, 价格列名

    返回:
        (MID, UPPER, LOWER) 三个指标序列
        MID: 中轨（中轨均线）
        UPPER: 上轨（中轨 + num_std * 标准差）
        LOWER: 下轨（中轨 - num_std * 标准差）
    """
    mid = calculate_ma(df, period, price_col)
    std = df[price_col].rolling(window=period).std()

    upper = mid + num_std * std
    lower = mid - num_std * std

    return mid, upper, lower


def calculate_volume_ratio(
    df: pd.DataFrame,
    period: int = 5
) -> pd.Series:
    """
    计算量比 (VR)

    量比 = (当前成交量) / (过去N日平均成交量)

    参数:
        df: DataFrame, 包含 volume 列
        period: int, 平均成交量计算周期

    返回:
        pd.Series, 量比值序列
    """
    avg_volume = df['volume'].rolling(window=period).mean()
    vr = df['volume'] / avg_volume

    return vr


def calculate_turnover_rate(
    df: pd.DataFrame,
    total_shares_col: str = 'total_shares'
) -> pd.Series:
    """
    计算换手率

    换手率 = 成交量 / 流通股本 * 100%

    参数:
        df: DataFrame, 包含 volume 和 total_shares 列
        total_shares_col: str, 总股本列名

    返回:
        pd.Series, 换手率序列 (%)
    """
    if total_shares_col in df.columns:
        turnover = df['volume'] / df[total_shares_col] * 100
        return turnover
    return pd.Series([np.nan] * len(df), index=df.index)


def detect_golden_cross(df: pd.DataFrame, fast_period: int = 20, slow_period: int = 60) -> bool:
    """
    检测均线金叉 (短期均线上穿长期均线)

    参数:
        df: DataFrame, 包含价格数据
        fast_period: int, 快线周期
        slow_period: int, 慢线周期

    返回:
        bool, 是否出现金叉
    """
    ma_fast = calculate_ma(df, fast_period)
    ma_slow = calculate_ma(df, slow_period)

    # 需要至少两天的数据来检测交叉
    if len(ma_fast) < 2:
        return False

    # 前一日: 快线 <= 慢线
    # 当日: 快线 > 慢线
    return (ma_fast.iloc[-2] <= ma_slow.iloc[-2]) and (ma_fast.iloc[-1] > ma_slow.iloc[-1])


def detect_death_cross(df: pd.DataFrame, fast_period: int = 20, slow_period: int = 60) -> bool:
    """
    检测均线死叉 (短期均线下穿长期均线)

    参数:
        df: DataFrame, 包含价格数据
        fast_period: int, 快线周期
        slow_period: int, 慢线周期

    返回:
        bool, 是否出现死叉
    """
    ma_fast = calculate_ma(df, fast_period)
    ma_slow = calculate_ma(df, slow_period)

    if len(ma_fast) < 2:
        return False

    # 前一日: 快线 >= 慢线
    # 当日: 快线 < 慢线
    return (ma_fast.iloc[-2] >= ma_slow.iloc[-2]) and (ma_fast.iloc[-1] < ma_slow.iloc[-1])


def detect_volume_breakout(df: pd.DataFrame, volume_ratio_threshold: float = 1.5) -> bool:
    """
    检测放量突破

    参数:
        df: DataFrame, 包含价格和成交量数据
        volume_ratio_threshold: float, 量比阈值

    返回:
        bool, 是否放量上涨
    """
    if len(df) < 2:
        return False

    vr = calculate_volume_ratio(df, period=5)

    # 当日放量且上涨
    return vr.iloc[-1] > volume_ratio_threshold and df['close'].iloc[-1] > df['close'].iloc[-2]


def get_support_resistance(df: pd.DataFrame, lookback: int = 20) -> Tuple[Optional[float], Optional[float]]:
    """
    获取支撑位和阻力位

    参数:
        df: DataFrame, 包含价格数据
        lookback: int, 回看天数

    返回:
        (support, resistance) 支撑位和阻力位
    """
    if len(df) < lookback:
        lookback = len(df)

    recent_df = df.tail(lookback)

    # 简单策略：最近N日最低价为支撑位，最高价为阻力位
    support = recent_df['low'].min()
    resistance = recent_df['high'].max()

    return support, resistance


def get_trend_status(df: pd.DataFrame, ma_short: int = 20, ma_long: int = 60) -> str:
    """
    判断趋势状态

    参数:
        df: DataFrame, 包含价格数据
        ma_short: int, 短期均线周期
        ma_long: int, 长期均线周期

    返回:
        str: 'up' (上升), 'down' (下降), 'sideways' (震荡)
    """
    current_price = df['close'].iloc[-1]
    ma_short_val = calculate_ma(df, ma_short).iloc[-1]
    ma_long_val = calculate_ma(df, ma_long).iloc[-1]

    if current_price > ma_short_val and ma_short_val > ma_long_val:
        return 'up'
    elif current_price < ma_short_val and ma_short_val < ma_long_val:
        return 'down'
    else:
        return 'sideways'


def calculate_all_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    计算所有常用技术指标

    参数:
        df: DataFrame, 原始OHLCV数据

    返回:
        pd.DataFrame, 包含所有技术指标的数据
    """
    result = df.copy()

    # MA
    result['MA5'] = calculate_ma(df, 5)
    result['MA20'] = calculate_ma(df, 20)
    result['MA60'] = calculate_ma(df, 60)

    # MACD
    result['DIF'], result['DEA'], result['MACD'] = calculate_macd(df)

    # KDJ
    result['K'], result['D'], result['J'] = calculate_kdj(df)

    # RSI
    result['RSI'] = calculate_rsi(df)

    # BOLL
    result['BOLL_MID'], result['BOLL_UP'], result['BOLL_LOW'] = calculate_boll(df)

    # 量比
    result['VR'] = calculate_volume_ratio(df)

    # 趋势状态
    result['trend'] = get_trend_status(df)

    return result


if __name__ == "__main__":
    # 测试代码
    import random
    from datetime import datetime, timedelta

    # 生成模拟数据
    dates = pd.date_range(end=datetime.now(), periods=100)
    close_prices = [100 + i * 0.5 + random.random() * 2 for i in range(100)]

    test_df = pd.DataFrame({
        'date': dates,
        'open': close_prices,
        'high': [p * 1.01 for p in close_prices],
        'low': [p * 0.99 for p in close_prices],
        'close': close_prices,
        'volume': [1000000 + random.randint(0, 500000) for _ in range(100)],
    })
    test_df.set_index('date', inplace=True)

    # 测试指标计算
    print("测试技术指标计算:")
    print("-" * 50)

    indicators_df = calculate_all_indicators(test_df)
    print(indicators_df.tail(10)[['close', 'MA20', 'MA60', 'DIF', 'DEA', 'K', 'D', 'J']])

    print("\n" + "=" * 50)
    print("趋势状态:", get_trend_status(test_df))
    print("是否有金叉:", detect_golden_cross(test_df))
    print("是否有死叉:", detect_death_cross(test_df))
    print("支撑位/阻力位:", get_support_resistance(test_df))
