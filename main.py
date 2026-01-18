#!/usr/bin/env python3
"""
A股每日复盘分析系统 - 主程序入口

每日执行以下步骤：
1. 获取市场行情数据
2. 爬取政策文章
3. 分析大盘和板块
4. 筛选推荐股票
5. 生成HTML报告
"""

import os
import sys
import logging
import argparse
from datetime import datetime

# 将项目根目录添加到Python路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (
    DATA_SOURCE, OUTPUT_DIR, POLICY_DIR, LOG_FILE,
    CRON_EXPRESSION, TIMEZONE,
    TUSHARE_TOKEN
)
from src.data_fetcher import DataFetcherFactory, filter_stocks
from src.policy_crawler import crawl_all_sources, save_policies, load_policies
from src.analyzer import StockAnalyzer
from src.reporter import ReportGenerator, get_default_report_path

# 设置日志
os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


class StockAnalysisSystem:
    """股票分析系统主类"""

    def __init__(self):
        self.fetcher = None
        self.analyzer = None
        self.reporter = None
        self._initialize()

    def _initialize(self):
        """初始化系统组件"""
        logger.info("=" * 60)
        logger.info("A股每日复盘分析系统启动")
        logger.info("=" * 60)

        # 初始化数据获取器（使用重试机制，支持自动切换备用数据源）
        try:
            self.fetcher = DataFetcherFactory.create_with_retry(DATA_SOURCE, retry_limit=1)
            logger.info(f"数据源: {DATA_SOURCE}")
        except Exception as e:
            logger.error(f"初始化数据源失败: {e}")
            logger.error("请检查网络连接或尝试切换到备用数据源")
            raise

        # 初始化分析器
        self.analyzer = StockAnalyzer(self.fetcher)

        # 初始化报告生成器
        self.reporter = ReportGenerator()

        logger.info("系统初始化完成")

    def run_daily_analysis(self, trade_date: str = None) -> dict:
        """
        执行每日分析

        参数:
            trade_date: str, 交易日期 (YYYYMMDD)，默认为最近交易日

        返回:
            dict, 分析结果
        """
        logger.info("\n" + "=" * 60)
        logger.info("开始每日分析")
        logger.info("=" * 60)

        # 第1步：获取股票列表和行情数据
        logger.info("\n【步骤1/5】获取市场行情数据...")

        # 尝试获取股票列表，遇到频率限制则自动切换数据源
        try:
            stock_list = self.fetcher.get_stock_list()
        except Exception as e:
            error_msg = str(e)
            # 检测各种频率限制错误（每天、每小时、每分钟、次数）
            if "每天" in error_msg or "每小时" in error_msg or "每分钟" in error_msg or "次数" in error_msg or "权限" in error_msg:
                logger.warning(f"当前数据源遇到访问频率限制: {e}")
                logger.info("自动切换到备用数据源: baostock")
                try:
                    self.fetcher = DataFetcherFactory.create('baostock')
                    self.analyzer = StockAnalyzer(self.fetcher)
                    stock_list = self.fetcher.get_stock_list()
                except Exception as e2:
                    logger.error(f"切换数据源失败: {e2}")
                    raise
            else:
                raise

        # 获取交易日期和日线行情
        try:
            if trade_date is None:
                trade_date = self.fetcher.get_latest_trade_date()

            daily_quotes = self.fetcher.get_daily_quotes(trade_date)

            if daily_quotes.empty:
                logger.warning("未获取到行情数据，使用历史数据...")
                # 可以加载缓存数据或使用最近交易日数据
                return None
        except Exception as e:
            logger.error(f"获取日线行情失败: {e}")
            raise

        # 合并股票名称信息
        # 检查 stock_list 中有哪些列
        merge_cols = ['ts_code', 'name']
        if 'industry' in stock_list.columns:
            merge_cols.append('industry')
        if 'market' in stock_list.columns:
            merge_cols.append('market')

        daily_quotes = daily_quotes.merge(
            stock_list[merge_cols],
            on='ts_code',
            how='left'
        )

        # 过滤股票
        filtered_quotes = filter_stocks(daily_quotes)

        logger.info(f"分析日期: {trade_date}")
        logger.info(f"股票总数: {len(daily_quotes)}, 过滤后: {len(filtered_quotes)}")

        # 第2步：爬取政策文章
        logger.info("\n【步骤2/5】爬取政策文章...")
        policies = self._get_policies()

        logger.info(f"获取到 {len(policies)} 篇政策文章")

        # 第3步：分析大盘
        logger.info("\n【步骤3/5】分析大盘走势...")
        market_analysis = self.analyzer.analyze_market(trade_date)

        logger.info(f"市场情绪: {market_analysis['sentiment_desc']}")
        logger.info(f"风险等级: {market_analysis['risk_desc']}")
        logger.info(f"建议仓位: {market_analysis['suggested_position'] * 100:.0f}%")

        # 第4步：分析板块和推荐股票
        logger.info("\n【步骤4/5】分析板块并推荐股票...")
        sectors_analysis = self.analyzer.analyze_sectors(filtered_quotes, policies)

        # 显示活跃板块
        logger.info("活跃板块TOP5:")
        for i, sector in enumerate(sectors_analysis[:5], 1):
            logger.info(
                f"  {i}. {sector['name']}: 平均涨跌幅{sector['avg_change']:+.2f}%, "
                f"股票{sector['count']}只, 综合评分{sector['total_score']:.1f}"
            )

        # 推荐股票
        recommendations = self.analyzer.recommend_stocks(filtered_quotes, policies)

        logger.info(f"\n推荐股票 ({len(recommendations)}只):")
        for stock in recommendations:
            logger.info(
                f"  • {stock['name']}({stock['code']}) - {stock['action']} "
                f"评分:{stock['total_score']:.1f} "
                f"涨跌幅:{stock['change_pct']:+.2f}%"
            )

        # 第5步：生成报告
        logger.info("\n【步骤5/5】生成HTML报告...")
        output_path = get_default_report_path()

        html_content = self.reporter.generate_html(
            market_analysis=market_analysis,
            sectors_analysis=sectors_analysis,
            recommendations=recommendations,
            policies=policies,
            output_path=output_path
        )

        # 生成简报文本
        summary_text = self.reporter.generate_summary_text(
            market_analysis=market_analysis,
            sectors_analysis=sectors_analysis,
            recommendations=recommendations
        )

        logger.info(f"\nHTML报告已保存到: {output_path}")
        logger.info("\n" + "=" * 60)
        logger.info("每日分析简报")
        logger.info("=" * 60)
        logger.info(summary_text)

        return {
            'trade_date': trade_date,
            'market_analysis': market_analysis,
            'sectors_analysis': sectors_analysis,
            'recommendations': recommendations,
            'policies': policies,
            'output_path': output_path,
            'summary': summary_text,
        }

    def _get_policies(self) -> list:
        """
        获取政策文章

        先尝试加载缓存，如果不存在或过期则重新爬取

        返回:
            list, 政策文章列表
        """
        # 尝试加载今天的缓存
        today_str = datetime.now().strftime('%Y%m%d')
        policies = load_policies(today_str)

        if policies:
            logger.info("使用缓存的政策文章")
            return policies

        # 缓存不存在，重新爬取
        try:
            policies = crawl_all_sources()
            # 保存到缓存
            save_policies(policies)
            return policies
        except Exception as e:
            logger.warning(f"爬取政策文章失败: {e}")
            return []

    def check_dependencies(self) -> bool:
        """
        检查依赖项

        返回:
            bool, 是否所有依赖都满足
        """
        logger.info("检查系统依赖...")

        errors = []

        # 检查数据源配置
        if DATA_SOURCE == "tushare" and TUSHARE_TOKEN == "YOUR_TUSHARE_TOKEN_HERE":
            errors.append("请先在config.py中配置TUSHARE_TOKEN")
            errors.append("免费token申请地址: https://tushare.pro/register")

        # 检查必要目录
        required_dirs = [OUTPUT_DIR, POLICY_DIR, "data/cache"]
        for dir_path in required_dirs:
            os.makedirs(dir_path, exist_ok=True)

        if errors:
            for error in errors:
                logger.error(error)
            return False

        logger.info("依赖检查通过")
        return True


def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='A股每日复盘分析系统')
    parser.add_argument('--date', type=str, help='分析日期 (YYYYMMDD)，默认为最近交易日')
    parser.add_argument('--check', action='store_true', help='检查系统配置')
    parser.add_argument('--no-crawl', action='store_true', help='不爬取政策，使用缓存')

    args = parser.parse_args()

    # 创建系统实例
    system = StockAnalysisSystem()

    # 检查配置
    if not system.check_dependencies():
        logger.error("系统配置检查失败，请修正后重试")
        sys.exit(1)

    if args.check:
        logger.info("配置检查完成")
        sys.exit(0)

    # 执行分析
    try:
        result = system.run_daily_analysis(args.date)

        if result:
            logger.info(f"\n分析完成！报告路径: {result['output_path']}")
            logger.info("请在浏览器中打开HTML报告查看详情")
        else:
            logger.warning("分析未能完成")

    except KeyboardInterrupt:
        logger.info("\n用户中断，程序退出")
        sys.exit(0)
    except Exception as e:
        logger.error(f"分析过程中发生错误: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
