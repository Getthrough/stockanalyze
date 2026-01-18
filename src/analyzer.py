"""
分析引擎模块

负责大盘研判、板块筛选、个股筛选和操作建议生成
"""

import logging
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta

import pandas as pd
import numpy as np

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (
    WEIGHT_TREND, WEIGHT_MOMENTUM, WEIGHT_VOLUME_PRICE,
    WEIGHT_SUPPORT, WEIGHT_POLICY,
    MAX_RECOMMEND_STOCKS, MIN_RECOMMEND_SCORE,
    MARKET_RISK_HIGH, MARKET_RISK_MEDIUM, MARKET_RISK_LOW,
    POSITION_HIGH_RISK, POSITION_MEDIUM_RISK, POSITION_LOW_RISK,
    MA_MEDIUM, MA_LONG,
)
from utils.indicators import (
    calculate_all_indicators, get_trend_status,
    detect_golden_cross, detect_death_cross,
    detect_volume_breakout, get_support_resistance,
)
from utils.keywords import extract_sectors_from_text, score_text_by_sectors

# 设置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class StockAnalyzer:
    """股票分析器"""

    def __init__(self, data_fetcher):
        """
        初始化分析器

        参数:
            data_fetcher: DataFetcher, 数据获取器实例
        """
        self.fetcher = data_fetcher

    def analyze_market(self, trade_date: str = None) -> Dict:
        """
        大盘研判

        参数:
            trade_date: str, 交易日期

        返回:
            dict, 大盘分析结果
        """
        if trade_date is None:
            trade_date = self.fetcher.get_latest_trade_date()

        logger.info(f"分析大盘走势: {trade_date}")

        # 获取上证指数
        sh_index = self.fetcher.get_index_quotes('000001.SH', trade_date)
        # 获取深证成指
        sz_index = self.fetcher.get_index_quotes('399001.SZ', trade_date)

        if not sh_index:
            logger.warning("无法获取大盘数据")
            return self._get_default_market_result()

        # 计算涨跌幅
        sh_change = sh_index.get('change_pct', 0)
        sz_change = sz_index.get('change_pct', 0)
        avg_change = (sh_change + sz_change) / 2

        # 判断风险等级
        if avg_change < MARKET_RISK_HIGH:
            risk_level = 'high'
            risk_desc = '高风险'
            suggested_position = POSITION_HIGH_RISK
        elif avg_change < MARKET_RISK_MEDIUM:
            risk_level = 'medium'
            risk_desc = '中等风险'
            suggested_position = POSITION_MEDIUM_RISK
        else:
            risk_level = 'low'
            risk_desc = '低风险'
            suggested_position = POSITION_LOW_RISK

        # 判断市场情绪
        if avg_change > 1:
            sentiment = 'bullish'
            sentiment_desc = '利好'
        elif avg_change < -1:
            sentiment = 'bearish'
            sentiment_desc = '利空'
        else:
            sentiment = 'neutral'
            sentiment_desc = '中性'

        # 判断主要风险点
        main_risks = self._identify_main_risks(avg_change, risk_level)

        result = {
            'trade_date': trade_date,
            'sh_index': sh_index,
            'sz_index': sz_index,
            'avg_change': avg_change,
            'risk_level': risk_level,
            'risk_desc': risk_desc,
            'sentiment': sentiment,
            'sentiment_desc': sentiment_desc,
            'suggested_position': suggested_position,
            'main_risks': main_risks,
        }

        logger.info(f"大盘研判完成: {result['sentiment_desc']}, {result['risk_desc']}")
        return result

    def _get_default_market_result(self) -> Dict:
        """获取默认的大盘分析结果"""
        return {
            'trade_date': '',
            'sh_index': {},
            'sz_index': {},
            'avg_change': 0,
            'risk_level': 'medium',
            'risk_desc': '中等风险',
            'sentiment': 'neutral',
            'sentiment_desc': '中性',
            'suggested_position': 0.5,
            'main_risks': ['无法获取大盘数据'],
        }

    def _identify_main_risks(self, change: float, risk_level: str) -> List[str]:
        """识别主要风险点"""
        risks = []

        if change < -2:
            risks.append('大盘大幅下跌，市场恐慌情绪蔓延')

        if change < -1:
            risks.append('市场调整压力较大')

        if risk_level == 'high':
            risks.append('建议降低仓位或观望')

        if change > 2:
            risks.append('短期涨幅较大，注意回调风险')

        return risks

    def analyze_sectors(self, quotes: pd.DataFrame, policies: List[Dict]) -> List[Dict]:
        """
        板块筛选和分析

        参数:
            quotes: DataFrame, 股票行情数据
            policies: List[Dict], 政策文章列表

        返回:
            List[Dict], 活跃板块列表
        """
        logger.info("分析板块走势...")

        # 按行业分组
        sectors_stats = self._calculate_sector_stats(quotes)

        # 计算政策热度
        policy_heat = self._calculate_policy_heat(policies)

        # 综合评分
        for sector in sectors_stats:
            sector_name = sector.get('name', '')
            sector['policy_score'] = policy_heat.get(sector_name, 0)
            sector['total_score'] = (
                sector.get('avg_change', 0) * 0.4 +
                sector.get('amount_score', 0) * 0.3 +
                sector.get('active_score', 0) * 0.3 +
                sector.get('policy_score', 0) * 0.5
            )

        # 按总分排序
        sectors_stats.sort(key=lambda x: x.get('total_score', 0), reverse=True)

        logger.info(f"筛选出 {len(sectors_stats)} 个板块")
        return sectors_stats

    def _calculate_sector_stats(self, quotes: pd.DataFrame) -> List[Dict]:
        """计算板块统计数据"""
        # 检查列是否存在
        has_market = 'market' in quotes.columns
        has_industry = 'industry' in quotes.columns

        if not has_industry and not has_market:
            logger.warning("行情数据中没有行业或市场信息，无法进行板块分析")
            return []

        if has_industry:
            # 有行业信息，按行业分组
            grouped = quotes.groupby('industry')
        elif has_market:
            # 没有行业信息，按市场分组
            grouped = quotes.groupby('market')
        else:
            # 两者都没有，创建一个默认分组
            quotes_temp = quotes.copy()
            quotes_temp['default_sector'] = '全部市场'
            grouped = quotes_temp.groupby('default_sector')

        sectors = []

        for name, group in grouped:
            # 计算板块平均涨跌幅
            avg_change = group['pct_chg'].mean()
            avg_amount = group['amount'].mean()
            avg_vol = group['vol'].mean()

            # 计算活跃度（上涨股票占比）
            active_count = len(group[group['pct_chg'] > 0])
            active_ratio = active_count / len(group) if len(group) > 0 else 0

            # 资金流入估算（简单使用成交额）
            amount_score = avg_amount / 1e8  # 转换为亿元

            sectors.append({
                'name': name,
                'count': len(group),
                'avg_change': avg_change,
                'avg_amount': avg_amount,
                'amount_score': amount_score,
                'avg_vol': avg_vol,
                'active_count': active_count,
                'active_ratio': active_ratio,
                'active_score': active_ratio * 100,
                'total_score': 0,
                'policy_score': 0,
            })

        logger.info(f"计算了 {len(sectors)} 个板块的统计数据")
        return sectors

    def _calculate_policy_heat(self, policies: List[Dict]) -> Dict:
        """计算政策热度"""
        heat = {}

        for policy in policies:
            sectors = policy.get('sectors', [])
            for sector in sectors:
                heat[sector] = heat.get(sector, 0) + 1

        return heat

    def analyze_stock(self, stock_code: str, stock_name: str, sector_name: str,
                      trade_date: str = None) -> Dict:
        """
        单只股票分析

        参数:
            stock_code: str, 股票代码
            stock_name: str, 股票名称
            sector_name: str, 所属板块
            trade_date: str, 交易日期

        返回:
            dict, 股票分析结果
        """
        if trade_date is None:
            trade_date = self.fetcher.get_latest_trade_date()

        # 获取K线数据
        end_date = datetime.strptime(trade_date, '%Y%m%d')
        start_date = (end_date - timedelta(days=120)).strftime('%Y%m%d')
        end_date_str = end_date.strftime('%Y%m%d')

        kline_df = self.fetcher.get_kline(stock_code, start_date, end_date_str)

        if len(kline_df) < 20:
            logger.warning(f"股票 {stock_code} 数据不足，跳过分析")
            return None

        # 计算技术指标
        kline_df = calculate_all_indicators(kline_df)

        # 获取最新数据
        latest = kline_df.iloc[-1]
        latest_prev = kline_df.iloc[-2] if len(kline_df) >= 2 else latest

        # 技术面评分
        trend_score = self._evaluate_trend(kline_df, latest)
        momentum_score = self._evaluate_momentum(kline_df, latest, latest_prev)
        volume_price_score = self._evaluate_volume_price(kline_df, latest, latest_prev)
        support_score = self._evaluate_support(kline_df, latest)

        # 综合评分
        total_score = (
            trend_score * WEIGHT_TREND +
            momentum_score * WEIGHT_MOMENTUM +
            volume_price_score * WEIGHT_VOLUME_PRICE +
            support_score * WEIGHT_SUPPORT
        )

        # 生成操作建议
        action = self._generate_action(total_score, trend_score, momentum_score, latest)

        result = {
            'code': stock_code,
            'name': stock_name,
            'sector': sector_name,
            'close': latest['close'],
            'change_pct': latest.get('pct_chg', 0),
            'volume': latest.get('vol', 0),
            'amount': latest.get('amount', 0),
            'trend_score': trend_score,
            'momentum_score': momentum_score,
            'volume_price_score': volume_price_score,
            'support_score': support_score,
            'policy_score': 0,
            'total_score': total_score,
            'action': action,
            'reason': self._generate_reason(action, latest, kline_df),
            'risk_points': self._identify_risk_points(latest, kline_df),
            'education': self._generate_education(kline_df),
        }

        return result

    def _evaluate_trend(self, df: pd.DataFrame, latest: pd.Series) -> float:
        """评估趋势得分"""
        score = 0

        # 价格在均线上方
        if latest['close'] > latest.get('MA20', 0):
            score += 20
        if latest['close'] > latest.get('MA60', 0):
            score += 20

        # 均线多头排列
        ma20 = latest.get('MA20', 0)
        ma60 = latest.get('MA60', 0)
        if ma20 > ma60:
            score += 20

        # 趋势状态
        trend = get_trend_status(df)
        if trend == 'up':
            score += 30
        elif trend == 'sideways':
            score += 10
        # 下降趋势不加分

        # 金叉
        if detect_golden_cross(df):
            score += 10

        return min(score, 100)

    def _evaluate_momentum(self, df: pd.DataFrame, latest: pd.Series, latest_prev: pd.Series) -> float:
        """评估动量得分"""
        score = 0

        # MACD金叉
        dif = latest.get('DIF', 0)
        dea = latest.get('DEA', 0)
        dif_prev = latest_prev.get('DIF', 0)
        dea_prev = latest_prev.get('DEA', 0)

        if dif > dea:
            score += 20
            if dif_prev <= dea_prev:  # 金叉
                score += 20

        # KDJ
        k = latest.get('K', 50)
        d = latest.get('D', 50)
        j = latest.get('J', 50)

        if k > d:
            score += 10
        if j > k:  # J值大于K值，上涨动能
            score += 10

        # 不超买
        if j < 100:
            score += 20
        if j > 0:
            score += 20

        return min(score, 100)

    def _evaluate_volume_price(self, df: pd.DataFrame, latest: pd.Series, latest_prev: pd.Series) -> float:
        """评估量价得分"""
        score = 0

        # 放量上涨
        vr = latest.get('VR', 1)
        if vr > 1.5 and latest['close'] > latest_prev['close']:
            score += 30
        elif vr > 1.2:
            score += 15

        # 缩量下跌
        if vr < 1 and latest['close'] < latest_prev['close']:
            score += 20

        # 连续上涨
        if len(df) >= 3:
            rise_count = 0
            for i in range(-1, -4, -1):
                if df.iloc[i]['close'] > df.iloc[i - 1]['close'] if i > -len(df) else False:
                    rise_count += 1
            score += rise_count * 10

        # 放量突破
        if detect_volume_breakout(df):
            score += 20

        return min(score, 100)

    def _evaluate_support(self, df: pd.DataFrame, latest: pd.Series) -> float:
        """评估支撑阻力得分"""
        score = 0

        # 获取支撑位和阻力位
        support, resistance = get_support_resistance(df)

        # 价格在支撑位上方
        if support and latest['close'] > support:
            score += 30

        # 距离阻力位有一定空间
        if resistance:
            distance = (resistance - latest['close']) / latest['close'] * 100
            if distance > 5:
                score += 20
            elif distance > 2:
                score += 10

        # 接近支撑位时缩量
        if support:
            distance_to_support = (latest['close'] - support) / latest['close'] * 100
            if distance_to_support < 3:
                vr = latest.get('VR', 1)
                if vr < 1:
                    score += 30

        return min(score, 100)

    def _generate_action(self, total_score: float, trend_score: float,
                       momentum_score: float, latest: pd.Series) -> str:
        """生成操作建议"""
        action = '观望'  # 默认观望

        if total_score >= 70:
            action = '买入'
        elif total_score >= 50:
            action = '持有'
        elif total_score <= 30:
            action = '卖出'
        elif total_score <= 40:
            action = '观望'

        return action

    def _generate_reason(self, action: str, latest: pd.Series, df: pd.DataFrame) -> str:
        """生成推荐理由"""
        reasons = []

        if action == '买入':
            if latest['close'] > latest.get('MA20', 0):
                reasons.append("股价站上20日均线")
            if latest.get('DIF', 0) > latest.get('DEA', 0):
                reasons.append("MACD金叉")
            if latest.get('K', 0) > latest.get('D', 0):
                reasons.append("KDJ向上")
            if latest.get('VR', 1) > 1.5:
                reasons.append("放量上涨")

        elif action == '卖出':
            if latest['close'] < latest.get('MA20', 0):
                reasons.append("跌破20日均线")
            if latest.get('DIF', 0) < latest.get('DEA', 0):
                reasons.append("MACD死叉")
            if latest.get('K', 0) < latest.get('D', 0):
                reasons.append("KDJ向下")

        elif action == '观望':
            reasons.append("技术信号不明确，建议观望")

        if not reasons:
            reasons.append("综合技术指标分析")

        return "；".join(reasons)

    def _identify_risk_points(self, latest: pd.Series, df: pd.DataFrame) -> List[str]:
        """识别风险点"""
        risks = []

        # 超买风险
        j = latest.get('J', 50)
        if j >= 100:
            risks.append("KDJ指标显示超买，短期存在回调风险")

        # 距离均线过远
        ma20 = latest.get('MA20', 0)
        if ma20 > 0:
            deviation = abs(latest['close'] - ma20) / ma20 * 100
            if deviation > 10:
                risks.append(f"股价偏离20日均线较远({deviation:.1f}%)，注意回调风险")

        # 缩量上涨
        vr = latest.get('VR', 1)
        if vr < 1:
            risks.append("上涨但成交量萎缩，上涨动力不足")

        # 跌破重要均线
        if latest['close'] < ma20:
            risks.append("股价跌破20日均线，趋势转弱")

        # 连续下跌
        if len(df) >= 3:
            fall_count = 0
            for i in range(-1, -4, -1):
                if df.iloc[i]['close'] < df.iloc[i - 1]['close'] if i > -len(df) else False:
                    fall_count += 1
            if fall_count >= 2:
                risks.append("连续下跌，趋势转弱")

        return risks

    def _generate_education(self, df: pd.DataFrame) -> str:
        """生成教学内容"""
        education = []

        # MA均线教学
        latest = df.iloc[-1]
        ma20 = latest.get('MA20', 0)
        ma60 = latest.get('MA60', 0)

        if ma20 > 0:
            if latest['close'] > ma20:
                education.append("【MA均线】当前股价在20日均线之上，说明中期趋势向上")
            else:
                education.append("【MA均线】当前股价在20日均线之下，说明中期趋势向下")

            if ma20 > ma60:
                education.append("【均线多头】20日均线在60日均线之上，均线多头排列")
            else:
                education.append("【均线空头】20日均线在60日均线之下，均线空头排列")

        # MACD教学
        dif = latest.get('DIF', 0)
        dea = latest.get('DEA', 0)
        macd = latest.get('MACD', 0)

        if dif > dea:
            education.append("【MACD金叉】DIF线在DEA线之上，买入信号")
        else:
            education.append("【MACD死叉】DIF线在DEA线之下，卖出信号")

        if macd > 0:
            education.append("【MACD柱状图】正值，多方力量占优")
        else:
            education.append("【MACD柱状图】负值，空方力量占优")

        # KDJ教学
        k = latest.get('K', 50)
        d = latest.get('D', 50)
        j = latest.get('J', 50)

        if j >= 100:
            education.append("【KDJ超买】J值超过100，进入超买区，短期可能回调")
        elif j <= 0:
            education.append("【KDJ超卖】J值低于0，进入超卖区，短期可能反弹")

        if k > d:
            education.append("【KDJ金叉】K值大于D值")
        else:
            education.append("【KDJ死叉】K值小于D值")

        # VR量比教学
        vr = latest.get('VR', 1)
        if vr > 1.5:
            education.append(f"【量比】量比为{vr:.1f}，成交量放大，市场活跃")
        elif vr < 0.8:
            education.append(f"【量比】量比为{vr:.1f}，成交量萎缩，关注市场变化")

        return "；".join(education)

    def recommend_stocks(self, quotes: pd.DataFrame, policies: List[Dict],
                         max_stocks: int = MAX_RECOMMEND_STOCKS) -> List[Dict]:
        """
        推荐股票

        参数:
            quotes: DataFrame, 股票行情数据
            policies: List[Dict], 政策文章列表
            max_stocks: int, 最多推荐数量

        返回:
            List[Dict], 推荐股票列表
        """
        logger.info(f"筛选推荐股票，最多 {max_stocks} 只...")

        # 获取活跃板块
        active_sectors = self.analyze_sectors(quotes, policies)
        top_sectors = [s['name'] for s in active_sectors[:5]]  # 取前5个活跃板块

        # 从活跃板块中筛选股票
        # 如果有 'industry' 列
        if 'industry' in quotes.columns:
            candidate_stocks = quotes[quotes['industry'].isin(top_sectors)]
        elif 'market' in quotes.columns:
            candidate_stocks = quotes[quotes['market'].isin(top_sectors)]
        else:
            # 如果都没有，筛选全部股票
            candidate_stocks = quotes

        # 筛选股票（按成交额排序，选取活跃股票）
        candidate_stocks = candidate_stocks.nlargest(min(max_stocks, len(candidate_stocks)), 'amount')

        recommendations = []
        count = 0

        for _, row in candidate_stocks.iterrows():
            if count >= max_stocks:
                break

            stock_code = row.get('ts_code', '')
            stock_name = row.get('name', '')
            sector_name = row.get('industry', '') if 'industry' in row.index else row.get('market', '')

            # 分析单只股票
            analysis = self.analyze_stock(stock_code, stock_name, sector_name)

            if analysis and analysis['total_score'] >= MIN_RECOMMEND_SCORE:
                # 政策加分
                if analysis['sector'] in top_sectors:
                    analysis['policy_score'] = 50
                    analysis['total_score'] += WEIGHT_POLICY * 50

                recommendations.append(analysis)

            count += 1

        # 按总分排序
        recommendations.sort(key=lambda x: x.get('total_score', 0), reverse=True)
        recommendations = recommendations[:max_stocks]

        logger.info(f"最终推荐 {len(recommendations)} 只股票")
        return recommendations


if __name__ == "__main__":
    # 测试代码
    print("=== 测试分析引擎 ===")
    print("提示: 需要先配置正确的数据源和API Token")
