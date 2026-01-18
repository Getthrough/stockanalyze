"""
A股每日复盘分析系统 - 配置文件
"""

# ==================== 数据源配置 ====================
# tushare API配置
# 免费版注册地址: https://tushare.pro/register
TUSHARE_TOKEN = "02fc78c6f0f69099045548eaa0836d67298a33b60180979de54af807"  # 替换为你的token

# baostock配置（备选数据源）
BAOSTOCK_API = "http://api.baostock.com/baostock"

# 选择使用的数据源: 'tushare' 或 'baostock'
DATA_SOURCE = "tushare"

# ==================== 爬虫配置 ====================
# 请求头，模拟浏览器
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# 政策来源网站
# 注意：部分政府网站有反爬虫保护，可能被403拦截
POLICY_SOURCES = {
    # "gov.cn": {
    #     "name": "国务院",
    #     "base_url": "https://www.gov.cn",
    #     "news_url": "https://sousuo.www.gov.cn/zcwjk/policyDocumentLibrary",  # 需要重写爬虫解析逻辑
    # },
    "ndrc.gov.cn": {
        "name": "发改委",
        "base_url": "https://www.ndrc.gov.cn",
        "news_url": "https://www.ndrc.gov.cn/xxgk/zcfb/",
    },
    # "miit.gov.cn": {
    #     "name": "工信部",
    #     "base_url": "https://www.miit.gov.cn",
    #     "news_url": "https://www.miit.gov.cn/jgsj/index.html",  # 403 Forbidden，反爬虫保护
    # },
    "pbc.gov.cn": {
        "name": "央行",
        "base_url": "https://www.pbc.gov.cn",
        "news_url": "https://www.pbc.gov.cn/huobizhengceersi/214481/index.html",
    },
    "finance.sina.com.cn": {
        "name": "新浪财经",
        "base_url": "https://finance.sina.com.cn",
        "news_url": "https://finance.sina.com.cn/roll/",
    },
}

# 爬取配置
CRAWL_TIMEOUT = 30  # 请求超时时间（秒）
CRAWL_RETRY = 3     # 失败重试次数
MAX_ARTICLES = 20   # 每个网站最多抓取文章数

# ==================== 股票筛选配置 ====================
# 基础过滤条件
MIN_VOLUME = 50_000_000  # 最小成交额（元），默认5000万
MIN_MARKET_CAP = 5_000_000_000   # 最小市值（元），50亿
MAX_MARKET_CAP = 50_000_000_000  # 最大市值（元），500亿

# 排除条件
EXCLUDE_ST = True      # 排除ST股票
EXCLUDE_STOPPED = True  # 排除停牌股票
EXCLUDE_LIMIT_DOWN = True  # 排除跌停股票

# 技术指标参数
MA_SHORT = 5    # 短期均线
MA_MEDIUM = 20  # 中期均线
MA_LONG = 60    # 长期均线

MACD_FAST = 12   # MACD快线
MACD_SLOW = 26   # MACD慢线
MACD_SIGNAL = 9  # MACD信号线

KDJ_N = 9        # KDJ N参数
KDJ_M1 = 3       # KDJ M1参数
KDJ_M2 = 3       # KDJ M2参数

# ==================== 评分体系配置 ====================
# 各维度权重
WEIGHT_TREND = 0.30       # 趋势权重
WEIGHT_MOMENTUM = 0.25    # 动量权重
WEIGHT_VOLUME_PRICE = 0.20  # 量价权重
WEIGHT_SUPPORT = 0.15     # 支撑阻力权重
WEIGHT_POLICY = 0.10      # 政策权重

# 技术指标阈值
TREND_THRESHOLD = 0.5     # 趋势阈值
MOMENTUM_THRESHOLD = 0.5  # 动量阈值
VOLUME_THRESHOLD = 1.5    # 放量阈值

# 推荐股票数量
MAX_RECOMMEND_STOCKS = 5  # 最多推荐股票数
MIN_RECOMMEND_SCORE = 60   # 最低推荐分数

# ==================== 大盘研判配置 ====================
# 大盘风险级别
MARKET_RISK_HIGH = -3.0    # 大盘跌幅超过3%为高风险
MARKET_RISK_MEDIUM = -1.0  # 大盘跌幅1%-3%为中风险
MARKET_RISK_LOW = 0.0      # 大盘上涨为低风险

# 不同风险等级的建议仓位
POSITION_HIGH_RISK = 0.0   # 高风险时空仓
POSITION_MEDIUM_RISK = 0.3 # 中风险时30%仓位
POSITION_LOW_RISK = 0.7    # 低风险时70%仓位

# ==================== 缓存配置 ====================
CACHE_DIR = "data/cache"
POLICY_DIR = "data/policies"
CACHE_EXPIRE_HOURS = 24    # 缓存过期时间（小时）

# ==================== 报告配置 ====================
OUTPUT_DIR = "output/reports"
TEMPLATE_DIR = "templates"
TEMPLATE_FILE = "report_template.html"

# ==================== 日志配置 ====================
LOG_LEVEL = "INFO"  # DEBUG, INFO, WARNING, ERROR
LOG_FILE = "logs/stock_analyze.log"

# ==================== 定时任务配置 ====================
# cron表达式，默认每个工作日收盘后（15:30）运行
CRON_EXPRESSION = "30 15 * * 1-5"

# 时区设置
TIMEZONE = "Asia/Shanghai"
