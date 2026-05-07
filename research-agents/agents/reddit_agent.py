"""
Reddit Research Agent
Scrapes subreddits for posts and comments.
Uses PRAW if credentials are available, otherwise falls back
to Playwright-based scraping (no API key needed), or a pure
requests+html fallback if Playwright can't launch on this machine.
"""
import asyncio, os, re, json, tempfile
from datetime import datetime
from agents.base_agent import BaseAgent
from utils.logger import agent_log

# ── Fix macOS EPERM on Playwright temp dir ────────────────────────────────
# Ensure Playwright can write its artifact temp dirs. On some macOS setups
# /var/folders/... is mounted noexec/noperm for the running user; override
# TMPDIR to a guaranteed-writable location before any Playwright import.
_safe_tmp = os.path.expanduser("~/Library/Caches/playwright-tmp")
os.makedirs(_safe_tmp, exist_ok=True)
os.environ.setdefault("TMPDIR", _safe_tmp)

try:
    import praw
    PRAW_AVAILABLE = True
except ImportError:
    PRAW_AVAILABLE = False

try:
    from playwright.async_api import async_playwright
    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False

try:
    import requests as _requests
    from urllib.parse import quote_plus as _qp
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False


class RedditAgent(BaseAgent):
    name = "reddit"

    def __init__(self, config, store):
        super().__init__(config, store)
        self.subreddits = config.get("subreddits", [])
        self.max_posts = config.get("max_posts_per_sub", 25)
        self.sort_by = config.get("sort_by", "relevance")
        self.time_filter = config.get("time_filter", "month")
        self.include_comments = config.get("include_comments", True)
        self.max_comments = config.get("max_comments_per_post", 10)

    async def run(self):
        # Check if PRAW credentials are available
        has_creds = all([
            os.getenv("REDDIT_CLIENT_ID"),
            os.getenv("REDDIT_CLIENT_SECRET"),
            os.getenv("REDDIT_USERNAME"),
            os.getenv("REDDIT_PASSWORD"),
        ])

        if has_creds and PRAW_AVAILABLE:
            agent_log(self.name, "Using PRAW (authenticated API)", "info")
            return await self._run_praw()
        elif PLAYWRIGHT_AVAILABLE:
            agent_log(self.name, "No API creds — trying Playwright scraper", "info")
            try:
                return await self._run_playwright()
            except Exception as e:
                agent_log(self.name, f"Playwright failed ({e}), falling back to requests scraper", "warning")
                if REQUESTS_AVAILABLE:
                    return await self._run_requests()
                return 0
        elif REQUESTS_AVAILABLE:
            agent_log(self.name, "Playwright not available — using requests scraper", "info")
            return await self._run_requests()
        else:
            agent_log(self.name, "Need either PRAW creds, playwright, or requests installed", "error")
            return 0

    # ══════════════════════════════════════════════
    # Playwright scraping (no API key needed)
    # ══════════════════════════════════════════════
    async def _run_playwright(self):
        total = 0
        async with async_playwright() as p:
            # Re-apply safe TMPDIR right before launch — Playwright reads env at launch time
            os.environ["TMPDIR"] = _safe_tmp
            browser = await p.chromium.launch(
                headless=True,
                args=["--disable-dev-shm-usage", "--no-sandbox", f"--user-data-dir={_safe_tmp}/chrome-data"],
            )
            ctx = await browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
                viewport={"width": 1280, "height": 900},
            )

            # Dynamically discover subreddits if not provided
            subs_to_scrape = list(self.subreddits)
            if not subs_to_scrape:
                agent_log(self.name, f"No subreddits provided, discovering based on topic: '{self.topic}'", "fetch")
                discovered = await self._discover_subreddits_pw(ctx)
                subs_to_scrape = discovered[:5] if discovered else ["all"]
                agent_log(self.name, f"Discovered subreddits: {', '.join(subs_to_scrape)}", "info")

            for sub in subs_to_scrape:
                agent_log(self.name, f"Scraping r/{sub} for '{self.topic}'", "fetch")
                try:
                    count = await self._scrape_sub_pw(ctx, sub)
                    total += count
                    agent_log(self.name, f"r/{sub}: {count} posts", "success")
                except Exception as e:
                    agent_log(self.name, f"r/{sub} failed: {e}", "error")

            await browser.close()
        return total

    async def _discover_subreddits_pw(self, ctx):
        """Scrape reddit search to find relevant subreddits for the topic."""
        from urllib.parse import quote_plus
        page = await ctx.new_page()
        subs_found = []
        try:
            query = quote_plus(self.topic)
            url = f"https://old.reddit.com/subreddits/search?q={query}"
            
            await page.goto(url, timeout=20000, wait_until="domcontentloaded")
            subs = await page.evaluate("""
                () => {
                    const subs = [];
                    document.querySelectorAll('.search-result-subreddit .search-title').forEach(el => {
                        const match = el.href.match(/\\/r\\/([^\\/]+)/);
                        if (match && match[1]) {
                            subs.push(match[1]);
                        } else {
                            const textMatch = el.innerText.match(/r\\/([^\\s]+)/);
                            if (textMatch && textMatch[1]) subs.push(textMatch[1]);
                        }
                    });
                    return subs;
                }
            """)
            subs_found = subs or []
        except Exception as e:
            agent_log(self.name, f"Subreddit discovery failed: {e}", "warning")
        finally:
            await page.close()
        return subs_found

    async def _scrape_sub_pw(self, ctx, sub):
        """Scrape a subreddit search page using old.reddit.com (cleaner HTML)."""
        from urllib.parse import quote_plus
        page = await ctx.new_page()
        count = 0

        try:
            # Use old.reddit.com search — easier to parse
            query = quote_plus(self.topic)
            url = f"https://old.reddit.com/r/{sub}/search?q={query}&restrict_sr=on&sort={self.sort_by}&t={self.time_filter}"
            
            await page.goto(url, timeout=20000, wait_until="domcontentloaded")
            await asyncio.sleep(2)

            # Extract search results
            posts = await page.evaluate("""
                () => {
                    const results = [];
                    document.querySelectorAll('.search-result-link, .search-result').forEach(el => {
                        const titleEl = el.querySelector('a.search-title, a.search-link');
                        const metaEl = el.querySelector('.search-result-meta, .search-time');
                        const snippetEl = el.querySelector('.search-result-body');
                        const scoreEl = el.querySelector('.search-score');
                        const commentsEl = el.querySelector('.search-comments');
                        
                        if (titleEl) {
                            results.push({
                                title: titleEl.innerText.trim(),
                                url: titleEl.href,
                                meta: metaEl ? metaEl.innerText.trim() : '',
                                snippet: snippetEl ? snippetEl.innerText.trim().substring(0, 2000) : '',
                                score: scoreEl ? scoreEl.innerText.trim() : '',
                                comments_text: commentsEl ? commentsEl.innerText.trim() : '',
                            });
                        }
                    });
                    return results;
                }
            """)

            if not posts or len(posts) == 0:
                # Fallback: try the listing page format
                posts = await page.evaluate("""
                    () => {
                        const results = [];
                        document.querySelectorAll('.thing.link, div[data-fullname]').forEach(el => {
                            const titleEl = el.querySelector('a.title, a[data-event-action="title"]');
                            const scoreEl = el.querySelector('.score.unvoted, .score');
                            const commentsEl = el.querySelector('.comments, a[data-event-action="comments"]');
                            const timeEl = el.querySelector('time, .live-timestamp');
                            
                            if (titleEl) {
                                results.push({
                                    title: titleEl.innerText.trim(),
                                    url: titleEl.href,
                                    score: scoreEl ? scoreEl.innerText.trim() : '0',
                                    comments_text: commentsEl ? commentsEl.innerText.trim() : '0',
                                    meta: timeEl ? timeEl.getAttribute('title') || timeEl.innerText : '',
                                    snippet: '',
                                });
                            }
                        });
                        return results;
                    }
                """)

            agent_log(self.name, f"Found {len(posts)} posts in r/{sub}", "info")

            for post in posts[:self.max_posts]:
                post_data = {
                    "type": "reddit_post",
                    "subreddit": sub,
                    "title": post.get("title", ""),
                    "url": post.get("url", ""),
                    "score": post.get("score", "0"),
                    "comments_count": post.get("comments_text", "0"),
                    "meta": post.get("meta", ""),
                    "snippet": post.get("snippet", ""),
                    "source": "playwright_scrape",
                }

                # Optionally fetch post content + comments
                if self.include_comments and post.get("url"):
                    try:
                        details = await self._fetch_post_details(ctx, post["url"])
                        post_data.update(details)
                    except Exception:
                        pass

                self.save(post_data)
                count += 1
                await asyncio.sleep(0.3)

        finally:
            await page.close()
        return count

    # ══════════════════════════════════════════════
    # Requests fallback (no browser, no API key)
    # ══════════════════════════════════════════════
    async def _run_requests(self):
        """Pure requests-based Reddit scraper using old.reddit.com HTML."""
        total = 0
        subs_to_scrape = list(self.subreddits) or ["all"]
        headers = {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept": "text/html,application/xhtml+xml",
        }
        for sub in subs_to_scrape:
            agent_log(self.name, f"[requests] Scraping r/{sub} for '{self.topic}'", "fetch")
            try:
                count = await asyncio.to_thread(self._scrape_sub_requests, sub, headers)
                total += count
                agent_log(self.name, f"r/{sub}: {count} posts (requests)", "success")
            except Exception as e:
                agent_log(self.name, f"r/{sub} requests scrape failed: {e}", "error")
        return total

    def _scrape_sub_requests(self, sub, headers):
        from urllib.parse import quote_plus
        query = quote_plus(self.topic)
        url = f"https://old.reddit.com/r/{sub}/search?q={query}&restrict_sr=on&sort={self.sort_by}&t={self.time_filter}"
        count = 0
        try:
            resp = _requests.get(url, headers=headers, timeout=15)
            resp.raise_for_status()
            # Basic regex extraction from old.reddit HTML (no BS4 needed)
            titles = re.findall(r'class="search-title[^"]*"[^>]*href="([^"]+)"[^>]*>([^<]+)<', resp.text)
            # Fallback: grab <a class="title"> links from listing pages
            if not titles:
                titles = re.findall(r'class="title[^"]*"[^>]*href="(/r/[^"]+)"[^>]*>([^<]{10,200})<', resp.text)
            for href, title in titles[:self.max_posts]:
                post_url = href if href.startswith("http") else f"https://old.reddit.com{href}"
                self.save({
                    "type": "reddit_post",
                    "subreddit": sub,
                    "title": title.strip(),
                    "url": post_url,
                    "source": "requests_scrape",
                })
                count += 1
        except Exception as e:
            agent_log(self.name, f"requests GET failed for r/{sub}: {e}", "error")
        return count

    async def _fetch_post_details(self, ctx, post_url):
        """Fetch full post content and top comments from a Reddit post."""
        # Convert to old.reddit.com for cleaner HTML
        if "reddit.com" in post_url and "old.reddit" not in post_url:
            post_url = post_url.replace("www.reddit.com", "old.reddit.com")
            post_url = post_url.replace("reddit.com", "old.reddit.com")

        page = await ctx.new_page()
        try:
            await page.goto(post_url, timeout=15000, wait_until="domcontentloaded")
            await asyncio.sleep(1)

            data = await page.evaluate("""
                (maxComments) => {
                    // Post body
                    const selftext = document.querySelector('.usertext-body .md');
                    const body = selftext ? selftext.innerText.trim().substring(0, 5000) : '';
                    
                    // Post author
                    const authorEl = document.querySelector('.tagline .author');
                    const author = authorEl ? authorEl.innerText : '';
                    
                    // Comments
                    const comments = [];
                    document.querySelectorAll('.comment .entry').forEach(el => {
                        if (comments.length >= maxComments) return;
                        const commentAuthor = el.querySelector('.tagline .author');
                        const commentBody = el.querySelector('.usertext-body .md');
                        const commentScore = el.querySelector('.score.unvoted');
                        if (commentBody) {
                            comments.push({
                                author: commentAuthor ? commentAuthor.innerText : '[deleted]',
                                body: commentBody.innerText.trim().substring(0, 2000),
                                score: commentScore ? commentScore.innerText : '0',
                            });
                        }
                    });
                    
                    return { selftext: body, author, top_comments: comments };
                }
            """, self.max_comments)

            return data
        finally:
            await page.close()

    # ══════════════════════════════════════════════
    # PRAW API (if credentials available)
    # ══════════════════════════════════════════════
    async def _run_praw(self):
        reddit = await asyncio.to_thread(self._create_reddit)
        agent_log(self.name, f"Authenticated as: {reddit.user.me()}", "success")
        total = 0

        # Dynamically discover subreddits if not provided
        subs_to_scrape = list(self.subreddits)
        if not subs_to_scrape:
            agent_log(self.name, f"No subreddits provided, discovering based on topic: '{self.topic}'", "fetch")
            try:
                subs = await asyncio.to_thread(lambda: list(reddit.subreddits.search(self.topic, limit=5)))
                subs_to_scrape = [sub.display_name for sub in subs] if subs else ["all"]
                agent_log(self.name, f"Discovered subreddits (PRAW): {', '.join(subs_to_scrape)}", "info")
            except Exception as e:
                agent_log(self.name, f"PRAW Subreddit discovery failed: {e}", "warning")
                subs_to_scrape = ["all"]

        for sub_name in subs_to_scrape:
            agent_log(self.name, f"Searching r/{sub_name} — '{self.topic}'", "fetch")
            try:
                count = await asyncio.to_thread(self._scrape_sub_praw, reddit, sub_name)
                total += count
                agent_log(self.name, f"r/{sub_name}: {count} posts", "success")
            except Exception as e:
                agent_log(self.name, f"r/{sub_name} failed: {e}", "error")
        return total

    def _create_reddit(self):
        return praw.Reddit(
            client_id=os.getenv("REDDIT_CLIENT_ID"),
            client_secret=os.getenv("REDDIT_CLIENT_SECRET"),
            username=os.getenv("REDDIT_USERNAME"),
            password=os.getenv("REDDIT_PASSWORD"),
            user_agent=os.getenv("REDDIT_USER_AGENT", "ResearchAgent/1.0"),
        )

    def _scrape_sub_praw(self, reddit, sub_name):
        subreddit = reddit.subreddit(sub_name)
        count = 0
        for post in subreddit.search(self.topic, sort=self.sort_by,
                time_filter=self.time_filter, limit=self.max_posts):
            data = {
                "type": "reddit_post", "subreddit": sub_name,
                "title": post.title, "author": str(post.author),
                "score": post.score, "upvote_ratio": post.upvote_ratio,
                "num_comments": post.num_comments,
                "url": f"https://reddit.com{post.permalink}",
                "created_utc": datetime.utcfromtimestamp(post.created_utc).isoformat(),
                "selftext": post.selftext[:5000] if post.selftext else "",
                "flair": post.link_flair_text, "source": "praw",
            }
            if self.include_comments and post.num_comments > 0:
                try:
                    post.comments.replace_more(limit=0)
                    data["top_comments"] = [{
                        "author": str(c.author), "score": c.score,
                        "body": c.body[:2000],
                    } for c in post.comments[:self.max_comments]]
                except:
                    data["top_comments"] = []
            self.save(data)
            count += 1
        return count
