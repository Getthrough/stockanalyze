"""
行情数据获取模块

支持tushare和baostock两种数据源
获取A股市场的基础行情、K线数据、板块数据等
"""

import os
import json
import time
import logging
from datetime import datetime, timedelta
from typing import Optional, List, Dict
from pathlib import Path

import pandas as pd
import numpy as np

# 尝试导入tushare
try:
    import tushare as ts
    TUSHARE_AVAILABLE = True
except ImportError:
    TUSHARE_AVAILABLE = False

# 尝试导入baostock
try:
    import baostock as bs
    BAOSTOCK_AVAILABLE = True
except ImportError:
    BAOSTOCK_AVAILABLE = False

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (
    TUSHARE_TOKEN, DATA_SOURCE, CACHE_DIR, CACHE_EXPIRE_HOURS,
    MIN_VOLUME, MIN_MARKET_CAP, MAX_MARKET_CAP,
    EXCLUDE_ST, EXCLUDE_STOPPED, EXCLUDE_LIMIT_DOWN
)

# 设置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class DataFetcher:
    """行情数据获取基类"""

    def __init__(self):
        self._initialize()

    def _initialize(self):
        """初始化数据源连接"""
        pass

    def get_stock_list(self) -> pd.DataFrame:
        """获取股票列表"""
        raise NotImplementedError

    def get_daily_quotes(self, trade_date: str = None) -> pd.DataFrame:
        """获取日线行情"""
        raise NotImplementedError

    def get_kline(self, ts_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """获取K线数据"""
        raise NotImplementedError

    def get_index_quotes(self, index_code: str = '000001.SH', trade_date: str = None) -> pd.DataFrame:
        """获取指数行情"""
        raise NotImplementedError

    def get_industry_list(self) -> pd.DataFrame:
        """获取行业分类"""
        raise NotImplementedError

    def get_concept_list(self) -> pd.DataFrame:
        """获取概念分类"""
        raise NotImplementedError


class TushareFetcher(DataFetcher):
    """基于tushare的数据获取器"""

    def __init__(self, token: str = None):
        self.token = token or TUSHARE_TOKEN
        if not TUSHARE_AVAILABLE:
            raise ImportError("tushare未安装，请运行: pip install tushare")
        super().__init__()

    def _initialize(self):
        """初始化tushare API"""
        if self.token == "YOUR_TUSHARE_TOKEN_HERE":
            logger.warning("未配置TUSHARE_TOKEN，请先在config.py中设置")
            logger.warning("免费token申请地址: https://tushare.pro/register")

        ts.set_token(self.token)
        self.pro = ts.pro_api()
        logger.info("tushare API初始化成功")

    def get_stock_list(self) -> pd.DataFrame:
        """
        获取股票列表

        返回:
            DataFrame, 包含股票基本信息
        """
        logger.info("获取股票列表...")
        try:
            df = self.pro.stock_basic(exchange='', list_status='L',
                                       fields='ts_code,symbol,name,area,industry,market,list_date')
        except Exception as e:
            error_msg = str(e)
            if "每小时" in error_msg or "每分钟" in error_msg or "次数" in error_msg:
                logger.error(f"Tushare API访问频率限制: {e}")
                logger.info("建议切换到备用数据源(baostock)或等待后重试")
            else:
                logger.error(f"获取股票列表失败: {e}")
            raise

        # 过滤主板和创业板
        df = df[df['market'].isin(['主板', '创业板', '中小板'])]

        logger.info(f"获取到 {len(df)} 只股票")
        return df

    def get_daily_quotes(self, trade_date: str = None) -> pd.DataFrame:
        """
        获取日线行情

        参数:
            trade_date: str, 交易日期 (YYYYMMDD)，默认为最近交易日

        返回:
            DataFrame, 包含OHLCV数据
        """
        if trade_date is None:
            trade_date = self.get_latest_trade_date()

        logger.info(f"获取 {trade_date} 日线行情...")

        try:
            # 获取日线数据
            df = self.pro.daily(trade_date=trade_date)

            if df.empty:
                logger.warning(f"未获取到 {trade_date} 的行情数据")
                return df

            # 获取每日基础指标（总市值、流通市值）
            df_basic = self.pro.daily_basic(trade_date=trade_date,
                                            fields='ts_code,trade_date,turnover_rate,volume_ratio,pe,pb,total_mv,circ_mv')

            # 合并数据
            df = df.merge(df_basic, on=['ts_code', 'trade_date'], how='left')

            logger.info(f"获取到 {len(df)} 只股票的行情数据")
            return df
        except Exception as e:
            error_msg = str(e)
            if "每小时" in error_msg or "每分钟" in error_msg or "次数" in error_msg:
                logger.error(f"Tushare API访问频率限制: {e}")
                logger.info("建议切换到备用数据源(baostock)或等待后重试")
            else:
                logger.error(f"获取日线行情失败: {e}")
            raise

    def get_kline(self, ts_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """
        获取K线数据

        参数:
            ts_code: str, 股票代码 (格式: 000001.SZ)
            start_date: str, 开始日期 (YYYYMMDD)
            end_date: str, 结束日期 (YYYYMMDD)

        返回:
            DataFrame, K线数据
        """
        try:
            df = self.pro.daily(ts_code=ts_code, start_date=start_date, end_date=end_date)
            return df
        except Exception as e:
            logger.error(f"获取K线数据失败: {e}")
            raise

    def get_index_quotes(self, index_code: str = '000001.SH', trade_date: str = None) -> Dict:
        """
        获取指数行情

        参数:
            index_code: str, 指数代码 (000001.SH=上证指数, 399001.SZ=深证成指)
            trade_date: str, 交易日期

        返回:
            dict, 指数信息
        """
        if trade_date is None:
            trade_date = self.get_latest_trade_date()

        try:
            # 获取指数日线数据
            df = self.pro.index_daily(ts_code=index_code, start_date=trade_date, end_date=trade_date)

            if df.empty:
                logger.warning(f"未获取到指数 {index_code} 的行情数据")
                return {}

            row = df.iloc[0]
            return {
                'code': index_code,
                'name': self.get_index_name(index_code),
                'date': row['trade_date'],
                'close': row['close'],
                'open': row['open'],
                'high': row['high'],
                'low': row['low'],
                'vol': row['vol'],
                'amount': row['amount'],
                'change_pct': row['pct_chg'],
            }
        except Exception as e:
            logger.error(f"获取指数行情失败: {e}")
            return {}

    def get_index_name(self, index_code: str) -> str:
        """获取指数名称"""
        index_names = {
            '000001.SH': '上证指数',
            '399001.SZ': '深证成指',
            '399006.SZ': '创业板指',
            '399905.SZ': '中证500',
            '000300.SH': '沪深300',
        }
        return index_names.get(index_code, index_code)

    def get_industry_list(self) -> pd.DataFrame:
        """获取行业分类"""
        df = self.pro.index_classify(level='L1', src='SW2021')
        return df

    def get_concept_list(self) -> pd.DataFrame:
        """获取概念分类"""
        # tushare需要通过概念板块接口获取
        # 这里先返回空，后续可扩展
        return pd.DataFrame()

    def get_trade_calendar(self, start_date: str = None, end_date: str = None) -> pd.DataFrame:
        """获取交易日历"""
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=365)).strftime('%Y%m%d')
        if end_date is None:
            end_date = datetime.now().strftime('%Y%m%d')

        try:
            df = self.pro.trade_cal(exchange='SSE', start_date=start_date, end_date=end_date)
            return df
        except Exception as e:
            logger.error(f"获取交易日历失败: {e}")
            raise

    def get_latest_trade_date(self) -> str:
        """获取最近交易日期"""
        df = self.get_trade_calendar()
        df = df[df['is_open'] == 1]
        return df.tail(1)['cal_date'].values[0]

    def get_stock_industry(self, ts_code: str) -> str:
        """获取股票所属行业"""
        df = self.pro.daily_basic(ts_code=ts_code, fields='ts_code,industry')
        if not df.empty:
            return df.iloc[0]['industry']
        return ''


class BaostockFetcher(DataFetcher):
    """基于baostock的数据获取器"""

    def __init__(self):
        if not BAOSTOCK_AVAILABLE:
            raise ImportError("baostock未安装，请运行: pip install baostock")
        super().__init__()

    def _initialize(self):
        """初始化baostock登录"""
        lg = bs.login()
        if lg.error_code != '0':
            raise Exception(f"baostock登录失败: {lg.error_msg}")
        logger.info("baostock API登录成功")

    def get_stock_list(self) -> pd.DataFrame:
        """获取股票列表"""
        logger.info("获取股票列表...")

        # 尝试多种方式获取股票列表
        data_list = []

        # 方式1: 不指定日期
        try:
            logger.info("尝试获取全部股票列表...")
            rs = bs.query_all_stock()
            logger.info(f"API响应状态码: {rs.error_code}, 错误信息: {rs.error_msg}")
            while (rs.error_code == '0') & rs.next():
                data_list.append(rs.get_row_data())
            logger.info(f"获取到 {len(data_list)} 只股票")
        except Exception as e:
            logger.warning(f"方式1失败: {e}")

        # 如果方式1失败或无数据，尝试方式2: 使用最近日期
        if not data_list:
            try:
                logger.info("尝试使用日期查询股票列表...")
                # 获取最近的几个交易日
                recent_dates = [
                    (datetime.now() - timedelta(days=days)).strftime('%Y-%m-%d')
                    for days in [0, 1, 2, 3, 4, 5]
                ]
                for date_str in recent_dates:
                    rs = bs.query_all_stock(day=date_str)
                    temp_list = []
                    while (rs.error_code == '0') & rs.next():
                        temp_list.append(rs.get_row_data())
                    if temp_list:
                        data_list = temp_list
                        logger.info(f"使用日期 {date_str} 获取股票列表")
                        break
            except Exception as e:
                logger.warning(f"方式2失败: {e}")

        if not data_list:
            logger.error("无法获取股票列表，baostock API 可能无响应")
            # 返回一个空的DataFrame避免程序崩溃
            return pd.DataFrame(columns=['ts_code', 'name', 'industry', 'market', 'list_date'])

        df = pd.DataFrame(data_list, columns=rs.fields)

        # 转换列名
        df = df.rename(columns={
            'code': 'ts_code',
            'code_name': 'name',
            'ipoDate': 'list_date',
        })

        # 格式化代码 (baostock格式: sh.600000 -> 600000.SH)
        df['ts_code'] = df['ts_code'].apply(lambda x: x[3:] + '.' + x[:2].upper())

        logger.info(f"最终获取到 {len(df)} 只股票")
        return df

    def get_daily_quotes(self, trade_date: str = None) -> pd.DataFrame:
        """获取日线行情"""
        if trade_date is None:
            trade_date = self.get_latest_trade_date()

        # baostock日期格式: YYYY-MM-DD
        baostock_date = f"{trade_date[:4]}-{trade_date[4:6]}-{trade_date[6:8]}"

        logger.info(f"获取 {baostock_date} 日线行情...")

        # 获取股票列表
        stock_list = self.get_stock_list()

        # 限制处理数量，避免耗时太长
        max_stocks = 500  # 最多处理500只股票
        if len(stock_list) > max_stocks:
            logger.info(f"股票总数 {len(stock_list)} 超过限制，仅处理前 {max_stocks} 只")
            stock_list = stock_list.head(max_stocks)

        data_list = []
        count = 0
        total_count = len(stock_list)

        for ts_code in stock_list['ts_code']:
            # baostock格式转换
            bs_code = f"{ts_code[7:].lower()}.{ts_code[:6]}"

            rs = bs.query_history_k_data_plus(
                bs_code,
                "date,code,open,high,low,close,preclose,volume,amount,pctChg",
                start_date=baostock_date,
                end_date=baostock_date,
                frequency="d",
                adjustflag="3"
            )

            if rs.error_code == '0' and rs.next():
                row = rs.get_row_data()
                row[0] = ts_code  # 转换代码格式
                data_list.append(row)

            count += 1
            # 每100只输出进度
            if count % 100 == 0:
                logger.info(f"已获取 {count}/{total_count} 只股票的行情数据")
                time.sleep(0.5)  # 限流

        if data_list:
            df = pd.DataFrame(data_list, columns=['ts_code', 'date', 'open', 'high', 'low', 'close',
                                                   'preclose', 'volume', 'amount', 'pct_chg'])

            # 转换数据类型
            numeric_cols = ['open', 'high', 'low', 'close', 'preclose', 'volume', 'amount', 'pct_chg']
            df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric, errors='coerce')

            df['trade_date'] = df['date'].str.replace('-', '')
            df['vol'] = df['volume']  # 兼容字段名

            logger.info(f"获取到 {len(df)} 只股票的行情数据")
            return df

        return pd.DataFrame()

    def get_kline(self, ts_code: str, start_date: str, end_date: str) -> pd.DataFrame:
        """获取K线数据"""
        # baostock格式转换
        bs_code = f"{ts_code[7:].lower()}.{ts_code[:6]}"

        # 日期格式转换
        bs_start = f"{start_date[:4]}-{start_date[4:6]}-{start_date[6:8]}"
        bs_end = f"{end_date[:4]}-{end_date[4:6]}-{end_date[6:8]}"

        rs = bs.query_history_k_data_plus(
            bs_code,
            "date,code,open,high,low,close,volume,amount",
            start_date=bs_start,
            end_date=bs_end,
            frequency="d",
            adjustflag="3"
        )

        data_list = []
        while rs.error_code == '0' and rs.next():
            data_list.append(rs.get_row_data())

        df = pd.DataFrame(data_list, columns=rs.fields)

        # 转换列名
        df = df.rename(columns={'code': 'ts_code', 'date': 'trade_date'})
        df['trade_date'] = df['trade_date'].str.replace('-', '')

        # 转换数据类型
        numeric_cols = ['open', 'high', 'low', 'close', 'volume', 'amount']
        df[numeric_cols] = df[numeric_cols].apply(pd.to_numeric, errors='coerce')

        return df

    def get_index_quotes(self, index_code: str = 'sh.000001', trade_date: str = None) -> Dict:
        """获取指数行情"""
        if trade_date is None:
            trade_date = self.get_latest_trade_date()

        baostock_date = f"{trade_date[:4]}-{trade_date[4:6]}-{trade_date[6:8]}"

        rs = bs.query_history_k_data_plus(
            index_code,
            "date,code,open,high,low,close,volume,amount,pctChg",
            start_date=baostock_date,
            end_date=baostock_date,
            frequency="d",
            adjustflag="3"
        )

        if rs.error_code == '0' and rs.next():
            row = rs.get_row_data()
            return {
                'code': index_code,
                'name': self.get_index_name(index_code),
                'date': trade_date,
                'close': float(row[5]),
                'open': float(row[2]),
                'high': float(row[3]),
                'low': float(row[4]),
                'vol': float(row[6]),
                'amount': float(row[7]),
                'change_pct': float(row[8]),
            }

        return {}

    def get_index_name(self, index_code: str) -> str:
        """获取指数名称"""
        index_names = {
            'sh.000001': '上证指数',
            'sz.399001': '深证成指',
            'sz.399006': '创业板指',
            'sz.399905': '中证500',
            'sh.000300': '沪深300',
        }
        return index_names.get(index_code, index_code)

    def get_industry_list(self) -> pd.DataFrame:
        """获取行业分类"""
        # baostock行业接口有限，这里简化处理
        return pd.DataFrame()

    def get_concept_list(self) -> pd.DataFrame:
        """获取概念分类"""
        return pd.DataFrame()

    def get_trade_calendar(self, start_date: str = None, end_date: str = None) -> pd.DataFrame:
        """获取交易日历"""
        if start_date is None:
            start_date = (datetime.now() - timedelta(days=365)).strftime('%Y-%m-%d')
        if end_date is None:
            end_date = datetime.now().strftime('%Y-%m-%d')

        # baostock 可能没有 query_trade_calendar 方法，使用简化的实现
        # 返回一个模拟的交易日历，实际使用时可以查询最近交易日
        logger.warning("baostock 暂不支持交易历查询，使用简化实现")

        # 生成一个简单的交易日历（排除周末）
        from datetime import datetime as dt, timedelta as td

        current = dt.strptime(start_date, '%Y-%m-%d')
        end = dt.strptime(end_date, '%Y-%m-%d')

        dates = []
        while current <= end:
            # 排除周末（0=周一, 6=周日）
            if current.weekday() < 5:
                dates.append({
                    'cal_date': current.strftime('%Y%m%d'),
                    'is_open': 1
                })
            current += td(days=1)

        return pd.DataFrame(dates)

    def get_latest_trade_date(self) -> str:
        """获取最近交易日期"""
        try:
            df = self.get_trade_calendar()
            if df.empty:
                # 如果日历为空，返回今天（假设是工作日）
                return datetime.now().strftime('%Y%m%d')
            df = df[df['is_open'] == 1]
            if df.empty:
                return datetime.now().strftime('%Y%m%d')
            # 强制转换为字符串类型
            date_val = df.tail(1)['cal_date'].values[0]
            # 使用 item() 获取标量值并转换为字符串
            if hasattr(date_val, 'item'):
                date_str = date_val.item()
            else:
                date_str = str(date_val)
            return date_str
        except Exception as e:
            logger.warning(f"获取最近交易日期失败: {e}")
            return datetime.now().strftime('%Y%m%d')


class DataFetcherFactory:
    """数据获取器工厂类"""

    @staticmethod
    def create(data_source: str = None, auto_fallback: bool = True) -> DataFetcher:
        """
        创建数据获取器

        参数:
            data_source: str, 数据源类型 ('tushare' 或 'baostock')
            auto_fallback: bool, 是否启用自动切换到备用数据源

        返回:
            DataFetcher, 数据获取器实例
        """
        data_source = data_source or DATA_SOURCE

        if data_source == 'tushare':
            try:
                return TushareFetcher()
            except Exception as e:
                logger.error(f"Tushare初始化失败: {e}")
                if auto_fallback and BAOSTOCK_AVAILABLE:
                    logger.info("自动切换到备用数据源: baostock")
                    return BaostockFetcher()
                raise
        elif data_source == 'baostock':
            return BaostockFetcher()
        else:
            raise ValueError(f"不支持的数据源: {data_source}")

    @staticmethod
    def create_with_retry(data_source: str = None, retry_limit: int = 1) -> DataFetcher:
        """
        创建数据获取器，带重试机制

        参数:
            data_source: str, 数据源类型
            retry_limit: int, 重试次数

        返回:
            DataFetcher, 数据获取器实例
        """
        data_source = data_source or DATA_SOURCE

        # 尝试主数据源
        for attempt in range(retry_limit + 1):
            try:
                if data_source == 'tushare':
                    return TushareFetcher()
                elif data_source == 'baostock':
                    return BaostockFetcher()
            except Exception as e:
                logger.warning(f"尝试 {data_source} 失败 (第{attempt+1}次): {e}")

                if attempt < retry_limit:
                    logger.info("等待后重试...")
                    time.sleep(2)

        # 如果主数据源失败，尝试备用数据源
        if data_source == 'tushare' and BAOSTOCK_AVAILABLE:
            logger.info("主数据源(tushare)不可用，切换到备用数据源(baostock)")
            return BaostockFetcher()
        elif data_source == 'baostock' and TUSHARE_AVAILABLE:
            logger.info("主数据源(baostock)不可用，切换到备用数据源(tushare)")
            return TushareFetcher()
        else:
            raise Exception(f"所有数据源均不可用，请检查网络连接和配置")


def filter_stocks(df: pd.DataFrame) -> pd.DataFrame:
    """
    过滤股票

    参数:
        df: DataFrame, 股票行情数据

    返回:
        DataFrame, 过滤后的股票数据
    """
    if df.empty:
        return df

    # 剔除ST股票
    if EXCLUDE_ST:
        df = df[~df['name'].str.contains('ST', na=False)]
        df = df[~df['name'].str.contains('退', na=False)]

    # 剔除停牌股票
    if EXCLUDE_STOPPED:
        if 'vol' in df.columns:
            df = df[df['vol'] > 0]

    # 成交额过滤
    if 'amount' in df.columns:
        df = df[df['amount'] >= MIN_VOLUME]

    # 市值过滤
    if 'total_mv' in df.columns:
        df = df[(df['total_mv'] >= MIN_MARKET_CAP) &
                (df['total_mv'] <= MAX_MARKET_CAP)]

    logger.info(f"过滤后剩余 {len(df)} 只股票")
    return df


def load_cache(cache_file: str, max_age_hours: int = CACHE_EXPIRE_HOURS) -> Optional[Dict]:
    """
    加载缓存

    参数:
        cache_file: str, 缓存文件路径
        max_age_hours: int, 最大缓存时间（小时）

    返回:
        dict or None, 缓存数据，如果过期或不存在则返回None
    """
    if not os.path.exists(cache_file):
        return None

    # 检查缓存是否过期
    file_time = os.path.getmtime(cache_file)
    cache_age = (time.time() - file_time) / 3600

    if cache_age > max_age_hours:
        logger.info(f"缓存已过期: {cache_file}")
        return None

    try:
        with open(cache_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            logger.info(f"加载缓存: {cache_file}")
            return data
    except Exception as e:
        logger.warning(f"加载缓存失败: {e}")
        return None


def save_cache(cache_file: str, data: Dict):
    """
    保存缓存

    参数:
        cache_file: str, 缓存文件路径
        data: dict, 要缓存的数据
    """
    os.makedirs(os.path.dirname(cache_file), exist_ok=True)

    try:
        with open(cache_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info(f"保存缓存: {cache_file}")
    except Exception as e:
        logger.warning(f"保存缓存失败: {e}")


if __name__ == "__main__":
    # 测试代码
    try:
        # 创建数据获取器
        fetcher = DataFetcherFactory.create()

        # 获取股票列表
        print("\n=== 获取股票列表 ===")
        stock_list = fetcher.get_stock_list()
        print(stock_list.head(10))

        # 获取指数行情
        print("\n=== 获取指数行情 ===")
        index_quotes = fetcher.get_index_quotes()
        print(index_quotes)

        # 获取日线行情
        print("\n=== 获取日线行情 ===")
        daily_quotes = fetcher.get_daily_quotes()
        print(daily_quotes.head(10))

    except Exception as e:
        logger.error(f"测试失败: {e}")
        logger.info("提示: 请先在config.py中配置正确的TUSHARE_TOKEN")
