"""
报告生成模块

使用Jinja2模板生成HTML格式的每日复盘报告
"""

import os
import logging
from datetime import datetime
from typing import Dict, List

from jinja2 import Environment, FileSystemLoader, Template

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import OUTPUT_DIR, TEMPLATE_DIR, TEMPLATE_FILE

# 设置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class ReportGenerator:
    """报告生成器"""

    def __init__(self, template_dir: str = TEMPLATE_DIR, template_file: str = TEMPLATE_FILE):
        """
        初始化报告生成器

        参数:
            template_dir: str, 模板目录
            template_file: str, 模板文件名
        """
        self.template_dir = template_dir
        self.template_file = template_file

        # 创建Jinja2环境
        self.env = Environment(
            loader=FileSystemLoader(template_dir),
            autoescape=True
        )

    def generate_html(
        self,
        market_analysis: Dict,
        sectors_analysis: List[Dict],
        recommendations: List[Dict],
        policies: List[Dict] = None,
        output_path: str = None
    ) -> str:
        """
        生成HTML报告

        参数:
            market_analysis: dict, 大盘分析结果
            sectors_analysis: List[Dict], 板块分析结果
            recommendations: List[Dict], 推荐股票列表
            policies: List[Dict], 政策文章列表
            output_path: str, 输出文件路径

        返回:
            str, 生成的HTML内容
        """
        logger.info("开始生成HTML报告...")

        # 准备模板数据
        template_data = self._prepare_template_data(
            market_analysis,
            sectors_analysis,
            recommendations,
            policies
        )

        # 加载模板
        try:
            template = self.env.get_template(self.template_file)
        except Exception as e:
            logger.error(f"加载模板失败: {e}")
            return self._generate_fallback_html(template_data)

        # 渲染模板
        html_content = template.render(**template_data)

        # 保存到文件
        if output_path:
            self._save_html(html_content, output_path)

        logger.info("HTML报告生成完成")
        return html_content

    def _prepare_template_data(
        self,
        market_analysis: Dict,
        sectors_analysis: List[Dict],
        recommendations: List[Dict],
        policies: List[Dict]
    ) -> Dict:
        """
        准备模板数据

        参数:
            market_analysis: dict, 大盘分析结果
            sectors_analysis: List[Dict], 板块分析结果
            recommendations: List[Dict], 推荐股票列表
            policies: List[Dict], 政策文章列表

        返回:
            dict, 模板数据字典
        """
        # 格式化日期
        trade_date = market_analysis.get('trade_date', datetime.now().strftime('%Y%m%d'))
        formatted_date = f"{trade_date[:4]}-{trade_date[4:6]}-{trade_date[6:8]}"

        # 格式化指数数据
        sh_index = market_analysis.get('sh_index', {})
        sz_index = market_analysis.get('sz_index', {})

        # 准备大盘数据
        market_data = {
            'date': formatted_date,
            'sh_close': sh_index.get('close', 0),
            'sh_change': sh_index.get('change_pct', 0),
            'sz_close': sz_index.get('close', 0),
            'sz_change': sz_index.get('change_pct', 0),
            'risk_level': market_analysis.get('risk_level', 'medium'),
            'risk_desc': market_analysis.get('risk_desc', '中等风险'),
            'sentiment': market_analysis.get('sentiment', 'neutral'),
            'sentiment_desc': market_analysis.get('sentiment_desc', '中性'),
            'suggested_position': market_analysis.get('suggested_position', 0.5),
            'main_risks': market_analysis.get('main_risks', []),
        }

        # 准备板块数据
        sectors_data = [
            {
                'name': s['name'],
                'avg_change': f"{s.get('avg_change', 0):.2f}%",
                'count': s.get('count', 0),
                'active_ratio': f"{s.get('active_ratio', 0) * 100:.1f}%",
                'total_score': f"{s.get('total_score', 0):.1f}",
            }
            for s in sectors_analysis[:5]  # 只取前5个板块
        ]

        # 准备推荐股票数据
        stocks_data = []
        for stock in recommendations:
            # 格式化数字
            close = stock.get('close', 0)
            change_pct = stock.get('change_pct', 0)
            amount = stock.get('amount', 0) / 1e8  # 转换为亿元
            total_score = stock.get('total_score', 0)

            # 确定颜色
            change_color = 'green' if change_pct > 0 else 'red'
            action_color = {
                '买入': 'green',
                '持有': 'blue',
                '卖出': 'red',
                '观望': 'gray'
            }.get(stock.get('action', '观望'), 'gray')

            stocks_data.append({
                'code': stock.get('code', ''),
                'name': stock.get('name', ''),
                'sector': stock.get('sector', ''),
                'close': f"{close:.2f}",
                'change_pct': f"{change_pct:+.2f}%",
                'change_color': change_color,
                'amount': f"{amount:.1f}亿",
                'action': stock.get('action', '观望'),
                'action_color': action_color,
                'total_score': f"{total_score:.1f}",
                'reason': stock.get('reason', ''),
                'risk_points': stock.get('risk_points', []),
                'education': stock.get('education', ''),
                'scores': {
                    'trend': f"{stock.get('trend_score', 0):.0f}",
                    'momentum': f"{stock.get('momentum_score', 0):.0f}",
                    'volume_price': f"{stock.get('volume_price_score', 0):.0f}",
                    'support': f"{stock.get('support_score', 0):.0f}",
                }
            })

        # 准备政策要闻
        policy_news = []
        if policies:
            for policy in policies[:10]:  # 最多显示10条
                policy_news.append({
                    'title': policy.get('title', ''),
                    'source': policy.get('source', ''),
                    'sectors': ', '.join(policy.get('sectors', [])),
                })

        return {
            'date': formatted_date,
            'generated_at': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'market': market_data,
            'sectors': sectors_data,
            'stocks': stocks_data,
            'policies': policy_news,
        }

    def _generate_fallback_html(self, template_data: Dict) -> str:
        """
        生成备用HTML（当模板加载失败时）

        参数:
            template_data: dict, 模板数据

        返回:
            str, HTML内容
        """
        html = f"""
<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{template_data['date']} A股每日复盘报告</title>
    <style>
        body {{
            font-family: Arial, sans-serif;
            max-width: 1200px;
            margin: 0 auto;
            padding: 20px;
            line-height: 1.6;
        }}
        h1, h2, h3 {{
            color: #333;
        }}
        .section {{
            margin: 30px 0;
            padding: 20px;
            border: 1px solid #ddd;
            border-radius: 8px;
        }}
        .stock-card {{
            margin: 20px 0;
            padding: 15px;
            border: 1px solid #eee;
            border-left: 4px solid #4CAF50;
        }}
        .green {{ color: #4CAF50; }}
        .red {{ color: #f44336; }}
        .blue {{ color: #2196F3; }}
        .gray {{ color: #9E9E9E; }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 10px 0;
        }}
        th, td {{
            padding: 10px;
            text-align: left;
            border-bottom: 1px solid #ddd;
        }}
        th {{
            background-color: #f5f5f5;
        }}
        .badge {{
            padding: 4px 8px;
            border-radius: 4px;
            font-size: 12px;
            color: white;
        }}
        .badge-green {{ background-color: #4CAF50; }}
        .badge-red {{ background-color: #f44336; }}
        .badge-blue {{ background-color: #2196F3; }}
        .badge-gray {{ background-color: #9E9E9E; }}
    </style>
</head>
<body>
    <h1>{template_data['date']} A股每日复盘报告</h1>

    <div class="section">
        <h2>一、市场概况</h2>
        <p>上证指数: {template_data['market']['sh_close']:.2f} ({template_data['market']['sh_change']:+.2f}%)</p>
        <p>深证成指: {template_data['market']['sz_close']:.2f} ({template_data['market']['sz_change']:+.2f}%)</p>
        <p>市场情绪: {template_data['market']['sentiment_desc']}</p>
        <p>风险等级: {template_data['market']['risk_desc']}</p>
        <p>建议仓位: {template_data['market']['suggested_position'] * 100:.0f}%</p>
    </div>

    <div class="section">
        <h2>二、风险提示</h2>
        <ul>
            {"".join(f"<li>{risk}</li>" for risk in template_data['market']['main_risks'])}
        </ul>
    </div>

    <div class="section">
        <h2>三、个股推荐 ({len(template_data['stocks'])}只)</h2>
        {"".join(self._generate_stock_card(stock) for stock in template_data['stocks'])}
    </div>

    <div class="section">
        <h2>四、政策要闻</h2>
        <ul>
            {"".join(f"<li>{p['title']} ({p['source']})</li>" for p in template_data['policies'])}
        </ul>
    </div>

    <p style="text-align: center; color: #999; margin-top: 50px;">
        报告生成时间: {template_data['generated_at']} | 仅供参考，不构成投资建议
    </p>
</body>
</html>
"""
        return html

    def _generate_stock_card(self, stock: Dict) -> str:
        """生成股票卡片HTML"""
        action_color = stock['action_color']

        risk_points_html = "".join(f"<li>{rp}</li>" for rp in stock['risk_points'])

        return f"""
        <div class="stock-card">
            <h3>{stock['name']} ({stock['code']}) - {stock['sector']}</h3>
            <p>收盘价: {stock['close']} | 涨跌幅: <span class="{stock['change_color']}">{stock['change_pct']}</span></p>
            <p>操作建议: <span class="badge badge-{action_color}">{stock['action']}</span></p>
            <p>推荐理由: {stock['reason']}</p>
            <p>教学知识点: {stock['education']}</p>
            <p><strong>风险提示:</strong></p>
            <ul>{risk_points_html}</ul>
            <p><strong>评分详情:</strong> 趋势{stock['scores']['trend']} | 动量{stock['scores']['momentum']} | 量价{stock['scores']['volume_price']} | 支撑{stock['scores']['support']}</p>
        </div>
        """

    def _save_html(self, html_content: str, output_path: str):
        """
        保存HTML文件

        参数:
            html_content: str, HTML内容
            output_path: str, 输出文件路径
        """
        # 确保输出目录存在
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        logger.info(f"HTML报告已保存到: {output_path}")

    def generate_summary_text(
        self,
        market_analysis: Dict,
        sectors_analysis: List[Dict],
        recommendations: List[Dict]
    ) -> str:
        """
        生成简报文本

        参数:
            market_analysis: dict, 大盘分析结果
            sectors_analysis: List[Dict], 板块分析结果
            recommendations: List[Dict], 推荐股票列表

        返回:
            str, 简报文本
        """
        lines = []

        # 标题
        lines.append("=" * 50)
        lines.append(f"A股每日复盘简报 {market_analysis.get('trade_date', '')}")
        lines.append("=" * 50)

        # 大盘概况
        lines.append("\n【市场概况】")
        sh_index = market_analysis.get('sh_index', {})
        sz_index = market_analysis.get('sz_index', {})
        lines.append(f"上证指数: {sh_index.get('close', 0):.2f} ({sh_index.get('change_pct', 0):+.2f}%)")
        lines.append(f"深证成指: {sz_index.get('close', 0):.2f} ({sz_index.get('change_pct', 0):+.2f}%)")
        lines.append(f"市场情绪: {market_analysis.get('sentiment_desc', '')}")
        lines.append(f"风险等级: {market_analysis.get('risk_desc', '')}")
        lines.append(f"建议仓位: {market_analysis.get('suggested_position', 0.5) * 100:.0f}%")

        # 活跃板块
        lines.append("\n【活跃板块TOP5】")
        for i, sector in enumerate(sectors_analysis[:5], 1):
            lines.append(f"{i}. {sector['name']}: 平均涨跌幅{sector.get('avg_change', 0):+.2f}%, 活跃股票{sector.get('active_count', 0)}只")

        # 推荐股票
        lines.append("\n【个股推荐】")
        if not recommendations:
            lines.append("今日暂无推荐，建议观望")
        else:
            for stock in recommendations:
                lines.append(f"• {stock['name']}({stock['code']}) - {stock.get('action', '观望')}")
                lines.append(f"  理由: {stock.get('reason', '')}")
                lines.append(f"  评分: {stock.get('total_score', 0):.1f}")

        lines.append("\n" + "=" * 50)
        lines.append("风险提示: 本报告仅供参考，不构成投资建议。")
        lines.append("投资有风险，入市需谨慎。")

        return "\n".join(lines)


def get_default_report_path() -> str:
    """
    获取默认报告文件路径

    返回:
        str, 报告文件路径
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    date_str = datetime.now().strftime('%Y%m%d')
    filename = f"report_{date_str}.html"
    return os.path.join(OUTPUT_DIR, filename)


if __name__ == "__main__":
    # 测试代码
    print("=== 测试报告生成器 ===")

    # 创建测试数据
    test_market = {
        'trade_date': '20250118',
        'sh_index': {'close': 3080.0, 'change_pct': 1.5},
        'sz_index': {'close': 10200.0, 'change_pct': 1.2},
        'risk_level': 'low',
        'risk_desc': '低风险',
        'sentiment': 'bullish',
        'sentiment_desc': '利好',
        'suggested_position': 0.7,
        'main_risks': ['短期涨幅较大，注意回调风险'],
    }

    test_sectors = [
        {'name': '半导体', 'avg_change': 3.5, 'count': 45, 'active_count': 30, 'active_ratio': 0.67},
        {'name': '新能源', 'avg_change': 2.8, 'count': 60, 'active_count': 35, 'active_ratio': 0.58},
        {'name': '医药', 'avg_change': 1.5, 'count': 50, 'active_count': 25, 'active_ratio': 0.5},
    ]

    test_stocks = [
        {
            'code': '600000.SH',
            'name': '测试股票A',
            'sector': '半导体',
            'close': 25.50,
            'change_pct': 3.5,
            'amount': 500000000,
            'action': '买入',
            'reason': '股价站上20日均线；MACD金叉；放量上涨',
            'risk_points': ['短期涨幅较大，注意回调风险'],
            'education': '【MA均线】当前股价在20日均线之上',
            'trend_score': 80,
            'momentum_score': 75,
            'volume_price_score': 70,
            'support_score': 60,
            'total_score': 73.5,
        }
    ]

    # 生成报告
    generator = ReportGenerator()
    html = generator.generate_html(test_market, test_sectors, test_stocks)

    # 保存报告
    output_path = get_default_report_path()
    generator._save_html(html, output_path)
    print(f"测试报告已生成: {output_path}")

    # 生成简报
    summary = generator.generate_summary_text(test_market, test_sectors, test_stocks)
    print("\n" + summary)
