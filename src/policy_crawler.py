"""
政策爬虫模块

从各大政府网站和财经网站抓取最新政策文章
"""

import os
import json
import time
import logging
import re
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from pathlib import Path

import requests
from bs4 import BeautifulSoup

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config import (
    HEADERS, POLICY_SOURCES, CRAWL_TIMEOUT,
    CRAWL_RETRY, MAX_ARTICLES, POLICY_DIR
)
from utils.keywords import extract_sectors_from_text, score_text_by_sectors

# 设置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class PolicyCrawler:
    """政策爬虫基类"""

    def __init__(self, source_key: str, source_config: Dict):
        self.source_key = source_key
        self.source_config = source_config
        self.name = source_config.get('name', source_key)
        self.base_url = source_config.get('base_url', '')
        self.news_url = source_config.get('news_url', '')

    def fetch(self, url: str) -> Optional[str]:
        """
        获取网页内容

        参数:
            url: str, 目标URL

        返回:
            str or None, 网页HTML内容
        """
        for attempt in range(CRAWL_RETRY):
            try:
                response = requests.get(url, headers=HEADERS, timeout=CRAWL_TIMEOUT)
                response.raise_for_status()
                response.encoding = response.apparent_encoding
                return response.text
            except Exception as e:
                logger.warning(f"请求失败 (尝试 {attempt + 1}/{CRAWL_RETRY}): {e}")
                if attempt < CRAWL_RETRY - 1:
                    time.sleep(2)

        logger.error(f"无法获取页面: {url}")
        return None

    def extract_articles(self) -> List[Dict]:
        """
        提取文章列表

        返回:
            List[Dict], 文章列表
        """
        raise NotImplementedError

    def extract_article_content(self, article_url: str) -> Dict:
        """
        提取文章内容

        参数:
            article_url: str, 文章URL

        返回:
            Dict, 包含文章信息的字典
        """
        raise NotImplementedError

    def crawl(self, limit: int = MAX_ARTICLES) -> List[Dict]:
        """
        执行爬取

        参数:
            limit: int, 最多抓取文章数

        返回:
            List[Dict], 文章列表
        """
        logger.info(f"开始爬取 {self.name} 的政策文章...")

        articles = self.extract_articles()
        articles = articles[:limit]

        # 提取文章内容
        for i, article in enumerate(articles):
            logger.info(f"提取文章 {i+1}/{len(articles)}: {article.get('title', '')}")

            content_data = self.extract_article_content(article['url'])
            article.update(content_data)

            # 提取涉及的板块
            full_text = article.get('title', '') + article.get('content', '')
            sectors = extract_sectors_from_text(full_text)
            sector_scores = score_text_by_sectors(full_text)

            article['sectors'] = sectors
            article['sector_scores'] = sector_scores
            article['source'] = self.name

            # 避免请求过快
            time.sleep(1)

        logger.info(f"{self.name} 爬取完成，共 {len(articles)} 篇文章")
        return articles


class GovCnCrawler(PolicyCrawler):
    """国务院网站爬虫"""

    def extract_articles(self) -> List[Dict]:
        """提取国务院政策文件列表"""
        html = self.fetch(self.news_url)
        if not html:
            return []

        soup = BeautifulSoup(html, 'html.parser')
        articles = []

        # 查找政策文件列表（需要根据实际网页结构调整）
        # 这里提供一个通用的实现，实际使用时需要根据网页结构调整
        items = soup.find_all('a', href=re.compile(r'/zhengce/content/'))

        for item in items[:MAX_ARTICLES * 2]:
            title = item.get_text(strip=True)
            href = item.get('href', '')

            # 过滤有效链接
            if title and href and len(title) > 5:
                url = href if href.startswith('http') else self.base_url + href
                articles.append({
                    'title': title,
                    'url': url,
                    'date': datetime.now().strftime('%Y-%m-%d'),
                })

        return articles[:MAX_ARTICLES]

    def extract_article_content(self, article_url: str) -> Dict:
        """提取文章内容"""
        html = self.fetch(article_url)
        if not html:
            return {'content': ''}

        soup = BeautifulSoup(html, 'html.parser')

        # 提取日期
        date_elem = soup.find('span', class_='date')
        publish_date = date_elem.get_text(strip=True) if date_elem else datetime.now().strftime('%Y-%m-%d')

        # 提取正文
        content_elem = soup.find('div', class_='content') or soup.find('div', id='content')
        content = content_elem.get_text(strip=True) if content_elem else ''

        return {
            'publish_date': publish_date,
            'content': content,
        }


class SinaFinanceCrawler(PolicyCrawler):
    """新浪财经爬虫"""

    def extract_articles(self) -> List[Dict]:
        """提取新浪财经新闻列表"""
        html = self.fetch(self.news_url)
        if not html:
            return []

        soup = BeautifulSoup(html, 'html.parser')
        articles = []

        # 查找新闻列表
        items = soup.find_all('a', href=re.compile(r'/s/\w+'))

        for item in items[:MAX_ARTICLES * 3]:
            title = item.get_text(strip=True)
            href = item.get('href', '')

            if title and href and len(title) > 10:
                url = href if href.startswith('http') else self.base_url + href
                articles.append({
                    'title': title,
                    'url': url,
                    'date': datetime.now().strftime('%Y-%m-%d'),
                })

        return articles[:MAX_ARTICLES]

    def extract_article_content(self, article_url: str) -> Dict:
        """提取文章内容"""
        html = self.fetch(article_url)
        if not html:
            return {'content': ''}

        soup = BeautifulSoup(html, 'html.parser')

        # 提取日期
        date_elem = soup.find('span', class_='date') or soup.find('meta', property='article:published_time')
        if date_elem:
            publish_date = date_elem.get_text(strip=True) if date_elem.name == 'span' else date_elem.get('content', '')
        else:
            publish_date = datetime.now().strftime('%Y-%m-%d')

        # 提取正文
        content_elem = soup.find('div', class_='article') or soup.find('div', id='artibody')
        content = content_elem.get_text(strip=True) if content_elem else ''

        return {
            'publish_date': publish_date,
            'content': content,
        }


class GenericPolicyCrawler(PolicyCrawler):
    """通用政策爬虫（用于没有特定实现的网站）"""

    def extract_articles(self) -> List[Dict]:
        """通用文章列表提取"""
        html = self.fetch(self.news_url)
        if not html:
            return []

        soup = BeautifulSoup(html, 'html.parser')
        articles = []

        # 查找所有链接
        links = soup.find_all('a', href=True)

        for link in links[:MAX_ARTICLES * 5]:
            title = link.get_text(strip=True)
            href = link.get('href', '')

            # 过滤有效链接（排除导航、页脚等）
            if (title and href and len(title) > 10 and len(title) < 100 and
                not any(x in href for x in ['#', 'javascript:', 'mailto:', '.css', '.js'])):

                url = href if href.startswith('http') else self.base_url + href
                articles.append({
                    'title': title,
                    'url': url,
                    'date': datetime.now().strftime('%Y-%m-%d'),
                })

        return articles[:MAX_ARTICLES]

    def extract_article_content(self, article_url: str) -> Dict:
        """通用文章内容提取"""
        html = self.fetch(article_url)
        if not html:
            return {'content': ''}

        soup = BeautifulSoup(html, 'html.parser')

        # 提取日期（尝试多种常见class）
        date_elem = (soup.find('span', class_=re.compile(r'date|time', re.I)) or
                    soup.find('meta', property=re.compile(r'article:published_time|date', re.I)))

        if date_elem:
            publish_date = (date_elem.get_text(strip=True) if date_elem.name == 'span'
                          else date_elem.get('content', ''))
        else:
            publish_date = datetime.now().strftime('%Y-%m-%d')

        # 提取正文（尝试多种常见class）
        content_elem = (soup.find('div', class_=re.compile(r'content|article|text', re.I)) or
                       soup.find('div', id=re.compile(r'content|article', re.I)) or
                       soup.find('article'))

        content = content_elem.get_text(strip=True) if content_elem else ''

        return {
            'publish_date': publish_date,
            'content': content,
        }


class PolicyCrawlerFactory:
    """政策爬虫工厂类"""

    @staticmethod
    def create(source_key: str, source_config: Dict) -> PolicyCrawler:
        """
        创建爬虫实例

        参数:
            source_key: str, 网站标识
            source_config: dict, 网站配置

        返回:
            PolicyCrawler, 爬虫实例
        """
        # 根据域名选择合适的爬虫实现
        domain = source_config.get('news_url', '')

        if 'gov.cn' in domain:
            return GovCnCrawler(source_key, source_config)
        elif 'sina.com.cn' in domain:
            return SinaFinanceCrawler(source_key, source_config)
        else:
            return GenericPolicyCrawler(source_key, source_config)


def crawl_all_sources(sources: Dict = None, limit_per_source: int = MAX_ARTICLES) -> List[Dict]:
    """
    爬取所有配置的网站

    参数:
        sources: dict, 网站配置字典，默认使用配置文件中的配置
        limit_per_source: int, 每个网站最多抓取文章数

    返回:
        List[Dict], 所有文章列表
    """
    sources = sources or POLICY_SOURCES
    all_articles = []

    for source_key, source_config in sources.items():
        try:
            crawler = PolicyCrawlerFactory.create(source_key, source_config)
            articles = crawler.crawl(limit=limit_per_source)
            all_articles.extend(articles)
        except Exception as e:
            logger.error(f"爬取 {source_key} 失败: {e}")

    return all_articles


def get_hot_sectors(articles: List[Dict], top_n: int = 10) -> List[Dict]:
    """
    从文章中提取热门板块

    参数:
        articles: List[Dict], 文章列表
        top_n: int, 返回前N个热门板块

    返回:
        List[Dict], 热门板块列表
    """
    sector_scores = {}

    for article in articles:
        scores = article.get('sector_scores', {})
        for sector, score in scores.items():
            sector_scores[sector] = sector_scores.get(sector, 0) + score

    # 按分数排序
    sorted_sectors = sorted(sector_scores.items(), key=lambda x: x[1], reverse=True)

    result = []
    for sector, score in sorted_sectors[:top_n]:
        # 找到涉及该板块的文章
        related_articles = [a for a in articles if sector in a.get('sectors', [])]

        result.append({
            'sector': sector,
            'score': score,
            'article_count': len(related_articles),
            'related_articles': related_articles[:3],  # 最多返回3篇相关文章
        })

    return result


def save_policies(articles: List[Dict], output_dir: str = None) -> str:
    """
    保存爬取的政策文章

    参数:
        articles: List[Dict], 文章列表
        output_dir: str, 输出目录

    返回:
        str, 保存的文件路径
    """
    if output_dir is None:
        output_dir = POLICY_DIR

    os.makedirs(output_dir, exist_ok=True)

    # 生成文件名
    date_str = datetime.now().strftime('%Y%m%d')
    filename = f"policies_{date_str}.json"
    filepath = os.path.join(output_dir, filename)

    # 保存为JSON
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(articles, f, ensure_ascii=False, indent=2)

    logger.info(f"政策文章已保存到: {filepath}")
    return filepath


def load_policies(date_str: str = None, policy_dir: str = None) -> List[Dict]:
    """
    加载保存的政策文章

    参数:
        date_str: str, 日期字符串 (YYYYMMDD)，默认为今天
        policy_dir: str, 政策目录

    返回:
        List[Dict], 文章列表
    """
    if policy_dir is None:
        policy_dir = POLICY_DIR

    if date_str is None:
        date_str = datetime.now().strftime('%Y%m%d')

    filename = f"policies_{date_str}.json"
    filepath = os.path.join(policy_dir, filename)

    if not os.path.exists(filepath):
        logger.warning(f"政策文件不存在: {filepath}")
        return []

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            articles = json.load(f)
            logger.info(f"加载了 {len(articles)} 篇政策文章")
            return articles
    except Exception as e:
        logger.error(f"加载政策文章失败: {e}")
        return []


if __name__ == "__main__":
    # 测试代码
    print("=== 测试政策爬虫 ===")

    # 爬取所有网站
    articles = crawl_all_sources()

    print(f"\n共获取 {len(articles)} 篇文章")

    # 显示部分文章
    print("\n=== 文章列表 ===")
    for i, article in enumerate(articles[:5]):
        print(f"\n{i+1}. {article.get('title', '')}")
        print(f"   来源: {article.get('source', '')}")
        print(f"   日期: {article.get('publish_date', '')}")
        print(f"   板块: {', '.join(article.get('sectors', []))}")

    # 获取热门板块
    print("\n=== 热门板块 ===")
    hot_sectors = get_hot_sectors(articles)
    for sector_info in hot_sectors[:5]:
        print(f"{sector_info['sector']}: {sector_info['score']}分 ({sector_info['article_count']}篇)")

    # 保存结果
    save_policies(articles)
