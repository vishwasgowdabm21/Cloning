"""
Web Scraper Research Agent
General-purpose web scraping with Playwright for JS-heavy sites.
Supports direct URLs, search engine queries, and news sites.
"""

from __future__ import annotations

import asyncio
import os
import re
from urllib.parse import quote_plus
from agents.base_agent import BaseAgent
from utils.logger import agent_log

try:
    from playwright.async_api import async_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

try:
    from bs4 import BeautifulSoup
    BS4_AVAILABLE = True
except ImportError:
    BS4_AVAILABLE = False


class WebScraperAgent(BaseAgent):
    name = "web_scraper"

    def __init__(self, config: dict, store):
        super().__init__(config, store)
        self.urls = config.get("urls", [])
        self.search_queries = config.get("search_queries", [])
        self.max_search_results = config.get("max_search_results", 10)
        self.max_page_chars = config.get("max_page_chars", 15000)
        self.follow_links = config.get("follow_links", False)
        self.max_follow_depth = config.get("max_follow_depth", 1)

    async def run(self) -> int:
        if not PLAYWRIGHT_AVAILABLE:
            agent_log(self.name, "playwright not installed. Run: pip install playwright && playwright install chromium", "error")
            return 0

        total = 0
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 720},
            )

            # 1) Scrape explicit URLs
            for url in self.urls:
                agent_log(self.name, f"Fetching: {url}", "fetch")
                try:
                    data = await self._scrape_page(context, url)
                    if data:
                        self.save(data)
                        total += 1
                except Exception as e:
                    agent_log(self.name, f"Failed {url}: {e}", "error")

            # 2) Search Google for the topic + any extra queries
            queries = [self.topic] + self.search_queries if self.topic else self.search_queries
            for query in queries:
                agent_log(self.name, f"Searching: '{query}'", "fetch")
                try:
                    urls = await self._google_search(context, query)
                    for url in urls[:self.max_search_results]:
                        try:
                            data = await self._scrape_page(context, url)
                            if data:
                                self.save(data)
                                total += 1
                        except Exception as e:
                            agent_log(self.name, f"Failed {url}: {e}", "error")
                        await asyncio.sleep(0.5)
                except Exception as e:
                    agent_log(self.name, f"Search failed for '{query}': {e}", "error")

            await browser.close()

        return total

    async def _scrape_page(self, context, url: str) -> dict | None:
        """Scrape a single page and extract content."""
        page = await context.new_page()
        try:
            await page.goto(url, timeout=20000, wait_until="domcontentloaded")
            await asyncio.sleep(1.5)

            title = await page.title()
            html = await page.content()

            # Extract text content
            text = await page.evaluate("""
                () => {
                    // Remove noise
                    document.querySelectorAll('script, style, nav, header, footer, aside, .ad, .ads, .sidebar, .menu, .cookie')
                        .forEach(el => el.remove());
                    
                    // Try article or main content first
                    const article = document.querySelector('article') 
                        || document.querySelector('[role="main"]')
                        || document.querySelector('main')
                        || document.querySelector('.post-content')
                        || document.querySelector('.entry-content')
                        || document.querySelector('.article-body');
                    
                    if (article && article.innerText.trim().length > 200) {
                        return article.innerText.trim();
                    }
                    return document.body.innerText.trim();
                }
            """)

            # Extract links if follow_links is enabled
            links = []
            if self.follow_links:
                links = await page.evaluate("""
                    () => Array.from(document.querySelectorAll('a[href]'))
                        .map(a => ({ text: a.innerText.trim(), href: a.href }))
                        .filter(a => a.text.length > 5 && a.href.startsWith('http'))
                        .slice(0, 20)
                """)

            # Extract meta description
            meta_desc = await page.evaluate("""
                () => {
                    const meta = document.querySelector('meta[name="description"]') 
                        || document.querySelector('meta[property="og:description"]');
                    return meta ? meta.content : '';
                }
            """)

            if not text or len(text) < 50:
                return None

            return {
                "type": "web_page",
                "url": url,
                "title": title,
                "meta_description": meta_desc,
                "content": text[:self.max_page_chars],
                "content_length": len(text),
                "links": links[:10] if links else [],
            }
        finally:
            await page.close()

    async def _google_search(self, context, query: str) -> list[str]:
        """Search Google and return result URLs."""
        page = await context.new_page()
        try:
            search_url = f"https://www.google.com/search?q={quote_plus(query)}&num={self.max_search_results}"
            await page.goto(search_url, timeout=15000, wait_until="domcontentloaded")
            await asyncio.sleep(2)

            urls = await page.evaluate("""
                () => {
                    const results = [];
                    document.querySelectorAll('div.g a[href]').forEach(a => {
                        const href = a.href;
                        if (href && href.startsWith('http') && !href.includes('google.com')) {
                            results.push(href);
                        }
                    });
                    // Fallback: try other selectors
                    if (results.length === 0) {
                        document.querySelectorAll('a[href]').forEach(a => {
                            const href = a.href;
                            if (href && href.startsWith('http') 
                                && !href.includes('google.com')
                                && !href.includes('youtube.com/results')
                                && !href.includes('accounts.google')) {
                                results.push(href);
                            }
                        });
                    }
                    return [...new Set(results)];
                }
            """)

            agent_log(self.name, f"Google returned {len(urls)} results for '{query}'", "info")
            return urls
        finally:
            await page.close()
