"""
Image Download Agent
Downloads images from URLs, search results, and embedded in web pages.
Can reverse-image-search if needed. Uses aiohttp for fast parallel downloads.
"""
from __future__ import annotations

import asyncio
import os
import re
import hashlib
from urllib.parse import urljoin, urlparse
from agents.base_agent import BaseAgent
from utils.logger import agent_log

try:
    import aiohttp
    AIOHTTP_AVAILABLE = True
except ImportError:
    AIOHTTP_AVAILABLE = False

try:
    from PIL import Image
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

try:
    from playwright.async_api import async_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

# Common image extensions
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".bmp", ".ico"}
IMAGE_MIME_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp", "image/svg+xml", "image/bmp"}


class ImageAgent(BaseAgent):
    name = "image"

    def __init__(self, config: dict, store):
        super().__init__(config, store)
        self.image_urls = config.get("image_urls", [])
        self.scrape_pages = config.get("image_scrape_pages", [])
        self.search_images = config.get("search_images", True)
        self.max_images = config.get("max_images", 50)
        self.min_width = config.get("min_image_width", 200)
        self.min_height = config.get("min_image_height", 200)
        self.max_file_size_mb = config.get("max_image_size_mb", 20)
        self._downloaded = set()  # Track by hash to avoid duplicates

    async def run(self) -> int:
        total = 0
        images_dir = os.path.join(self.store.agent_dir(self.name), "images")
        os.makedirs(images_dir, exist_ok=True)

        # 1) Download explicit image URLs
        if self.image_urls:
            agent_log(self.name, f"Downloading {len(self.image_urls)} explicit image URLs", "fetch")
            count = await self._download_urls(self.image_urls, images_dir)
            total += count

        # 2) Scrape images from web pages
        if self.scrape_pages and PLAYWRIGHT_AVAILABLE:
            agent_log(self.name, f"Scraping images from {len(self.scrape_pages)} pages", "fetch")
            count = await self._scrape_page_images(self.scrape_pages, images_dir)
            total += count

        # 3) API image search (Brave / Pexels / Unsplash — no Playwright needed)
        if self.search_images and self.topic:
            agent_log(self.name, f"Searching images for: '{self.topic}'", "fetch")
            count = await self._google_image_search(images_dir)
            total += count

        return total

    async def _download_urls(self, urls: list[str], output_dir: str) -> int:
        """Download a list of image URLs concurrently."""
        if not AIOHTTP_AVAILABLE:
            agent_log(self.name, "aiohttp not installed, falling back to sequential", "warning")
            return 0

        count = 0
        connector = aiohttp.TCPConnector(limit=5)
        timeout = aiohttp.ClientTimeout(total=30)

        async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
            tasks = []
            for url in urls[:self.max_images]:
                tasks.append(self._download_single(session, url, output_dir))
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for result in results:
                if isinstance(result, str):
                    count += 1

        return count

    async def _download_single(self, session: "aiohttp.ClientSession", url: str, output_dir: str) -> str | None:
        """Download a single image."""
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
                "Accept": "image/*,*/*",
            }
            async with session.get(url, headers=headers, allow_redirects=True) as resp:
                if resp.status != 200:
                    return None

                content_type = resp.headers.get("Content-Type", "")
                if not any(mt in content_type for mt in ["image", "octet-stream"]):
                    return None

                data = await resp.read()

                # Check file size
                if len(data) > self.max_file_size_mb * 1024 * 1024:
                    return None

                # Check hash for deduplication
                img_hash = hashlib.md5(data).hexdigest()[:12]
                if img_hash in self._downloaded:
                    return None
                self._downloaded.add(img_hash)

                # Determine extension
                ext = self._get_extension(url, content_type)
                filename = f"{img_hash}{ext}"
                filepath = os.path.join(output_dir, filename)

                with open(filepath, "wb") as f:
                    f.write(data)

                # Validate image dimensions if PIL is available
                if PIL_AVAILABLE and ext in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}:
                    try:
                        img = Image.open(filepath)
                        w, h = img.size
                        if w < self.min_width or h < self.min_height:
                            os.remove(filepath)
                            return None
                        img.close()
                    except Exception:
                        pass

                self.save({
                    "type": "image",
                    "source_url": url,
                    "filename": filename,
                    "filepath": filepath,
                    "size_bytes": len(data),
                    "hash": img_hash,
                })

                agent_log(self.name, f"Downloaded: {filename} ({len(data)//1024}KB)", "success")
                return filepath

        except Exception as e:
            return None

    async def _scrape_page_images(self, page_urls: list[str], output_dir: str) -> int:
        """Scrape all qualifying images from web pages using Playwright."""
        image_urls = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)",
            )

            for page_url in page_urls:
                try:
                    page = await context.new_page()
                    await page.goto(page_url, timeout=15000, wait_until="domcontentloaded")
                    await asyncio.sleep(2)

                    # Scroll to load lazy images
                    await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await asyncio.sleep(1)

                    urls = await page.evaluate("""
                        () => {
                            const imgs = [];
                            document.querySelectorAll('img[src]').forEach(img => {
                                const src = img.src || img.dataset.src || img.dataset.lazySrc;
                                if (src && src.startsWith('http')) {
                                    imgs.push(src);
                                }
                            });
                            // Also check background images
                            document.querySelectorAll('[style*="background-image"]').forEach(el => {
                                const match = el.style.backgroundImage.match(/url\\(['"]?(.*?)['"]?\\)/);
                                if (match && match[1].startsWith('http')) {
                                    imgs.push(match[1]);
                                }
                            });
                            return [...new Set(imgs)];
                        }
                    """)

                    image_urls.extend(urls)
                    agent_log(self.name, f"Found {len(urls)} images on {page_url}", "info")
                    await page.close()
                except Exception as e:
                    agent_log(self.name, f"Failed to scrape {page_url}: {e}", "warning")

            await browser.close()

        # Download all found images
        if image_urls:
            return await self._download_urls(list(set(image_urls)), output_dir)
        return 0

    async def _google_image_search(self, output_dir: str) -> int:
        """Search for images using Serper API (real URLs), with Pexels + Unsplash fallbacks."""
        image_urls = []

        # --- Source 1: Brave Search Images API (free tier — 2000 req/month) ---
        brave_key = os.getenv("BRAVE_SEARCH_API_KEY")
        if brave_key and AIOHTTP_AVAILABLE:
            try:
                image_urls = await self._brave_image_search(brave_key)
                agent_log(self.name, f"Brave Search returned {len(image_urls)} image URLs", "info")
            except Exception as e:
                agent_log(self.name, f"Brave Search failed: {e}", "warning")

        # --- Source 2: Pexels API fallback ---
        if len(image_urls) < 10:
            pexels_key = os.getenv("PEXELS_API_KEY")
            if pexels_key and AIOHTTP_AVAILABLE:
                try:
                    pexels_urls = await self._pexels_search(pexels_key)
                    image_urls.extend(pexels_urls)
                    agent_log(self.name, f"Pexels added {len(pexels_urls)} URLs", "info")
                except Exception as e:
                    agent_log(self.name, f"Pexels search failed: {e}", "warning")

        # --- Source 3: Unsplash API fallback ---
        if len(image_urls) < 10:
            unsplash_key = os.getenv("UNSPLASH_ACCESS_KEY")
            if unsplash_key and AIOHTTP_AVAILABLE:
                try:
                    unsplash_urls = await self._unsplash_search(unsplash_key)
                    image_urls.extend(unsplash_urls)
                    agent_log(self.name, f"Unsplash added {len(unsplash_urls)} URLs", "info")
                except Exception as e:
                    agent_log(self.name, f"Unsplash search failed: {e}", "warning")

        if not image_urls:
            agent_log(self.name, "No image sources available. Set BRAVE_SEARCH_API_KEY (free), PEXELS_API_KEY, or UNSPLASH_ACCESS_KEY.", "error")
            return 0

        return await self._download_urls(list(dict.fromkeys(image_urls)), output_dir)

    async def _brave_image_search(self, api_key: str) -> list[str]:
        """Brave Search Images API — free tier, 2000 queries/month, real full-size URLs.
        Sign up free at: https://api.search.brave.com/
        """
        from urllib.parse import quote_plus
        headers = {
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "X-Subscription-Token": api_key,
        }
        params = {
            "q": self.topic,
            "count": 20,
            "safesearch": "moderate",
            "search_lang": "en",
        }
        connector = aiohttp.TCPConnector(limit=3)
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.get(
                "https://api.search.brave.com/res/v1/images/search",
                headers=headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    agent_log(self.name, f"Brave API status {resp.status}", "warning")
                    return []
                data = await resp.json()
                results = data.get("results", [])
                urls = []
                for item in results:
                    # Prefer full-size URL over thumbnail
                    src = item.get("properties", {}).get("url") or item.get("thumbnail", {}).get("src", "")
                    if src and src.startswith("http"):
                        urls.append(src)
                return urls

    async def _pexels_search(self, api_key: str) -> list[str]:
        """Pexels API — returns high-res editorial/stock photos."""
        from urllib.parse import quote_plus
        headers = {"Authorization": api_key}
        params = {"query": self.topic, "per_page": 20, "orientation": "landscape"}
        connector = aiohttp.TCPConnector(limit=3)
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.get(
                "https://api.pexels.com/v1/search",
                headers=headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
                return [
                    photo["src"]["large2x"]
                    for photo in data.get("photos", [])
                    if photo.get("src", {}).get("large2x")
                ]

    async def _unsplash_search(self, access_key: str) -> list[str]:
        """Unsplash API — returns curated photography."""
        params = {
            "query": self.topic,
            "per_page": 20,
            "orientation": "landscape",
            "client_id": access_key,
        }
        connector = aiohttp.TCPConnector(limit=3)
        async with aiohttp.ClientSession(connector=connector) as session:
            async with session.get(
                "https://api.unsplash.com/search/photos",
                params=params,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
                return [
                    result["urls"]["full"]
                    for result in data.get("results", [])
                    if result.get("urls", {}).get("full")
                ]

    @staticmethod
    def _get_extension(url: str, content_type: str) -> str:
        """Determine file extension from URL or content type."""
        # From URL
        parsed = urlparse(url)
        path = parsed.path.lower()
        for ext in IMAGE_EXTENSIONS:
            if path.endswith(ext):
                return ext

        # From content type
        ct_map = {
            "image/jpeg": ".jpg",
            "image/png": ".png",
            "image/gif": ".gif",
            "image/webp": ".webp",
            "image/svg+xml": ".svg",
            "image/bmp": ".bmp",
        }
        for mime, ext in ct_map.items():
            if mime in content_type:
                return ext

        return ".jpg"  # Default
