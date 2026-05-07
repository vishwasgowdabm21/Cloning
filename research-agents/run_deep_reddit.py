#!/usr/bin/env python3
"""
Deep Reddit Scraper — Dynamic Topic Version
Crawls dedicated subreddits page by page, tracks users,
builds timelines, downloads images, and catalogs everything.

It uses Playwright to dynamically discover subreddits based on
a topic and/or search queries if none are provided, making it
"runnable for any video topic."
"""
import asyncio, os, sys, json, re, hashlib, time
from datetime import datetime
from urllib.parse import urljoin, quote_plus
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))
from dotenv import load_dotenv
load_dotenv()

from utils.logger import agent_log, agent_panel, console
from rich.panel import Panel
from rich.table import Table

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("playwright required: pip install playwright && playwright install chromium")
    sys.exit(1)

try:
    import aiohttp
    AIOHTTP = True
except ImportError:
    AIOHTTP = False

# ═══════════════════════════════════════
# Load Configuration dynamically
# ═══════════════════════════════════════
CONFIG_FILE = os.path.join(os.path.dirname(__file__), "research_config.json")
try:
    with open(CONFIG_FILE, "r") as f:
        config = json.load(f)
except Exception as e:
    agent_log("reddit", f"Could not load config: {e}", "error")
    # Provide defaults
    config = {"topic": "Documentary"}

TOPIC = config.get("topic", "Documentary")
CONFIG_SUBREDDITS = config.get("subreddits", [])
MAX_PAGES_PER_SUB = config.get("max_pages_per_sub", 10) # reduced default to avoid hanging
FETCH_COMMENTS = config.get("include_comments", True)
MAX_COMMENTS = config.get("max_comments_per_post", 15)
DOWNLOAD_IMAGES = config.get("search_images", True)
MIN_IMAGE_KB = 10

# Output dynamic path based on topic
SAFE_TOPIC = re.sub(r'[^a-zA-Z0-9_\-\s]', '', TOPIC).strip()
if not SAFE_TOPIC:
    SAFE_TOPIC = "Research"
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output", f"{SAFE_TOPIC} Deep Scrape")
RATE_DELAY = 1.0  # seconds between page loads

# Global memory caches
user_posts = defaultdict(list)
timeline = []
all_images = []
all_claims = []

async def discover_subreddits(ctx, topic):
    """Dynamically search Reddit for subreddits related to the topic."""
    agent_log("reddit", f"Discovering subreddits for topic: '{topic}'...", "fetch")
    page = await ctx.new_page()
    subs_found = set()
    try:
        query = quote_plus(topic)
        url = f"https://old.reddit.com/subreddits/search?q={query}"
        await page.goto(url, timeout=20000, wait_until="domcontentloaded")
        
        # Scrape the subreddit results list
        subreddits = await page.evaluate("""
            () => {
                const subs = [];
                document.querySelectorAll('.search-result-subreddit .search-title').forEach(el => {
                    // Extract name from href (e.g. "https://old.reddit.com/r/Documentaries/")
                    const href = el.href;
                    const match = href.match(/\\/r\\/([^\\/]+)/);
                    if (match && match[1]) {
                        subs.push(match[1]);
                    } else {
                        // fallback: text might be "r/Documentaries" 
                        const textMatch = el.innerText.match(/r\\/([^\\s]+)/);
                        if(textMatch && textMatch[1]) subs.push(textMatch[1]);
                    }
                });
                return subs;
            }
        """)
        
        for sub in (subreddits or []):
            subs_found.add(sub)
            
        agent_log("reddit", f"Found subreddits dynamically: {', '.join(subs_found)}", "success")
            
    except Exception as e:
        agent_log("reddit", f"Subreddit discovery failed: {e}", "warning")
    finally:
        await page.close()
        
    return list(subs_found)

async def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(os.path.join(OUTPUT_DIR, "images"), exist_ok=True)
    os.makedirs(os.path.join(OUTPUT_DIR, "posts"), exist_ok=True)

    all_posts = []
    final_subreddits = list(CONFIG_SUBREDDITS)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
        )

        # 1. Discover subreddits dynamically
        discovered = await discover_subreddits(ctx, TOPIC)
        for sub in discovered:
            if sub not in final_subreddits:
                final_subreddits.append(sub)
                
        # Limit to top 5 subreddits to not over-scrape and take forever
        final_subreddits = final_subreddits[:5]
        if not final_subreddits:
            final_subreddits = ["Documentaries"] # default ultimate fallback

        console.print(Panel(
            f"[bold blue]DEEP SCRAPE: {TOPIC.upper()}[/bold blue]\n"
            f"Subs: {', '.join(f'r/{s}' for s in final_subreddits)}\n"
            f"Max pages per sub: {MAX_PAGES_PER_SUB}\n"
            f"Output: {OUTPUT_DIR}",
            title="🔍 Deep Reddit Investigation", border_style="blue",
        ))

        for sub in final_subreddits:
            agent_log("reddit", f"═══ Crawling r/{sub} ═══", "start")
            posts = await crawl_subreddit(ctx, sub)
            all_posts.extend(posts)
            agent_log("reddit", f"r/{sub}: {len(posts)} posts scraped", "done")

        # 2. Download images
        if DOWNLOAD_IMAGES and all_images:
            agent_log("image", f"Downloading {len(all_images)} images...", "start")
            await download_all_images(all_images)

        await browser.close()

    # ═══ Analysis ═══
    agent_log("analyst", "Building analysis...", "analyze")

    # 1. User profiling — who posts repeatedly
    user_profiles = analyze_users()

    # 2. Timeline
    sorted_timeline = sorted(timeline, key=lambda x: x.get("sort_date", ""))

    # 3. Save everything
    save_all(all_posts, user_profiles, sorted_timeline)

    # Summary
    table = Table(title=f"📊 Scrape Results - {TOPIC} ", show_lines=True)
    table.add_column("Metric", style="bold")
    table.add_column("Count", justify="right")
    table.add_row("Total Posts", str(len(all_posts)))
    table.add_row("Unique Users", str(len(user_posts)))
    table.add_row("Repeat Posters (3+)", str(sum(1 for v in user_posts.values() if len(v) >= 3)))
    table.add_row("Timeline Events", str(len(sorted_timeline)))
    table.add_row("Images Found", str(len(all_images)))
    table.add_row("Claims Tracked", str(len(all_claims)))
    console.print(table)

    console.print(Panel(f"📂 {OUTPUT_DIR}", title="[bold green]Done[/bold green]", border_style="green"))


async def crawl_subreddit(ctx, sub_name):
    """Crawl a subreddit page by page, extracting all posts."""
    posts = []
    page = await ctx.new_page()

    try:
        # We start with top posts of the year or all-time (better signal than just "new" for an arbitrary topic)
        base_url = f"https://old.reddit.com/r/{sub_name}/top/?sort=top&t=all"
        next_url = base_url

        for page_num in range(MAX_PAGES_PER_SUB):
            agent_log("reddit", f"r/{sub_name} page {page_num+1}/{MAX_PAGES_PER_SUB}", "fetch")

            try:
                await page.goto(next_url, timeout=20000, wait_until="domcontentloaded")
                await asyncio.sleep(RATE_DELAY)
            except Exception as e:
                agent_log("reddit", f"Page load failed: {e}", "warning")
                break

            # Extract posts from listing
            page_posts = await page.evaluate("""
                () => {
                    const posts = [];
                    document.querySelectorAll('.thing.link').forEach(el => {
                        const id = el.getAttribute('data-fullname') || '';
                        const titleEl = el.querySelector('a.title');
                        const authorEl = el.querySelector('.tagline .author');
                        const scoreEl = el.querySelector('.score.unvoted');
                        const timeEl = el.querySelector('time');
                        const commentsEl = el.querySelector('.comments');
                        const domainEl = el.querySelector('.domain a');
                        const thumbEl = el.querySelector('.thumbnail img');
                        const flairEl = el.querySelector('.linkflairlabel');
                        
                        // Check for image/link
                        const linkUrl = el.getAttribute('data-url') || '';
                        const isImage = /\\.(jpg|jpeg|png|gif|webp)/i.test(linkUrl);
                        const isSelf = el.classList.contains('self');
                        
                        if (titleEl) {
                            posts.push({
                                id: id,
                                title: titleEl.innerText.trim(),
                                post_url: titleEl.href,
                                link_url: linkUrl,
                                author: authorEl ? authorEl.innerText.trim() : '[deleted]',
                                score: scoreEl ? scoreEl.innerText.trim() : '0',
                                timestamp: timeEl ? timeEl.getAttribute('datetime') || timeEl.getAttribute('title') || '' : '',
                                time_text: timeEl ? timeEl.innerText.trim() : '',
                                comments_count: commentsEl ? commentsEl.innerText.replace(/[^0-9]/g, '') : '0',
                                comments_url: commentsEl ? commentsEl.href : '',
                                domain: domainEl ? domainEl.innerText : '',
                                thumbnail: thumbEl ? thumbEl.src : '',
                                flair: flairEl ? flairEl.innerText.trim() : '',
                                is_image: isImage,
                                is_self: isSelf,
                            });
                        }
                    });
                    return posts;
                }
            """)

            if not page_posts:
                agent_log("reddit", "No more posts found", "info")
                break

            # Process each post
            for post in page_posts:
                # Track user
                author = post.get("author", "[deleted]")
                if author != "[deleted]":
                    user_posts[author].append({
                        "title": post["title"],
                        "url": post["post_url"],
                        "time": post["timestamp"],
                        "score": post["score"],
                        "sub": sub_name,
                    })

                # Track timeline
                if post.get("timestamp"):
                    timeline.append({
                        "sort_date": post["timestamp"],
                        "date": post.get("time_text", post["timestamp"]),
                        "event": post["title"],
                        "author": author,
                        "url": post["post_url"],
                        "score": post["score"],
                        "sub": sub_name,
                    })

                # Track images
                link = post.get("link_url", "")
                if post.get("is_image") or any(ext in link.lower() for ext in ['.jpg','.png','.gif','.webp']):
                    all_images.append({"url": link, "title": post["title"], "sub": sub_name})
                if post.get("thumbnail") and post["thumbnail"].startswith("http"):
                    all_images.append({"url": post["thumbnail"], "title": f"thumb: {post['title']}", "sub": sub_name})

                posts.append(post)

            # Fetch comments for top posts
            if FETCH_COMMENTS:
                # Top 3 most commented posts on page to avoid excessive waits
                top_posts = sorted(page_posts, key=lambda x: int(x.get("comments_count") or 0), reverse=True)[:3]
                for post in top_posts:
                    if post.get("comments_url") and int(post.get("comments_count", 0)) > 2:
                        try:
                            comments = await fetch_comments(ctx, post["comments_url"], post["title"])
                            post["comments"] = comments
                        except Exception as e:
                            pass
                        await asyncio.sleep(0.5)

            # Find next page
            next_btn = await page.evaluate("""
                () => {
                    const next = document.querySelector('.next-button a');
                    return next ? next.href : null;
                }
            """)

            if not next_btn:
                agent_log("reddit", "Reached last page", "info")
                break
            next_url = next_btn

    finally:
        await page.close()

    return posts

async def fetch_comments(ctx, comments_url, post_title):
    """Fetch comments from a post page."""
    if "old.reddit" not in comments_url:
        comments_url = comments_url.replace("www.reddit.com", "old.reddit.com").replace("reddit.com", "old.reddit.com")

    page = await ctx.new_page()
    comments = []
    try:
        await page.goto(comments_url, timeout=15000, wait_until="domcontentloaded")
        await asyncio.sleep(1)

        raw = await page.evaluate("""
            (max) => {
                const comments = [];
                document.querySelectorAll('.comment .entry').forEach(el => {
                    if (comments.length >= max) return;
                    const author = el.querySelector('.tagline .author');
                    const body = el.querySelector('.usertext-body .md');
                    const score = el.querySelector('.score.unvoted');
                    if (body && body.innerText.trim().length > 20) {
                        comments.push({
                            author: author ? author.innerText : '[deleted]',
                            body: body.innerText.trim().substring(0, 3000),
                            score: score ? score.innerText : '0',
                        });
                    }
                });
                return comments;
            }
        """, MAX_COMMENTS)

        comments = raw or []

        # Generic claim keywords across topics
        claim_keywords = ["proof", "evidence", "document", "confirmed", "source", "leaked",
                          "witness", "truth", "fact", "study", "research"]
        for c in comments:
            body_lower = c.get("body", "").lower()
            if any(kw in body_lower for kw in claim_keywords):
                all_claims.append({
                    "claim": c["body"][:500],
                    "author": c["author"],
                    "post_title": post_title,
                    "post_url": comments_url,
                    "score": c["score"],
                })

        # Find images in comments
        img_urls = await page.evaluate("""
            () => {
                const imgs = [];
                document.querySelectorAll('.comment .usertext-body img[src], .comment .usertext-body a[href]').forEach(el => {
                    const url = el.src || el.href || '';
                    if (/\\.(jpg|jpeg|png|gif|webp)/i.test(url)) imgs.push(url);
                });
                return [...new Set(imgs)];
            }
        """)
        for img_url in (img_urls or []):
            all_images.append({"url": img_url, "title": f"comment img: {post_title}", "sub": "comment"})

    finally:
        await page.close()

    return comments

async def download_all_images(images):
    """Download all found images concurrently."""
    if not AIOHTTP:
        agent_log("image", "aiohttp not available, skipping image download", "warning")
        return

    img_dir = os.path.join(OUTPUT_DIR, "images")
    downloaded = set()
    count = 0
    connector = aiohttp.TCPConnector(limit=5)
    timeout = aiohttp.ClientTimeout(total=15)

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        for img in images:
            url = img.get("url", "")
            if not url or not url.startswith("http"):
                continue

            url_hash = hashlib.md5(url.encode()).hexdigest()[:10]
            if url_hash in downloaded:
                continue
            downloaded.add(url_hash)

            try:
                ext = ".jpg"
                for e in [".png", ".gif", ".webp", ".jpeg"]:
                    if e in url.lower():
                        ext = e
                        break

                headers = {"User-Agent": "Mozilla/5.0"}
                async with session.get(url, headers=headers, allow_redirects=True) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        if len(data) > MIN_IMAGE_KB * 1024:
                            filepath = os.path.join(img_dir, f"{url_hash}{ext}")
                            with open(filepath, "wb") as f:
                                f.write(data)
                            count += 1
            except:
                pass

    agent_log("image", f"Downloaded {count}/{len(downloaded)} unique images", "success")

def analyze_users():
    """Analyze user posting patterns."""
    profiles = {}
    def safe_int(val):
        try: return int(val)
        except (ValueError, TypeError): return 0

    for username, posts in user_posts.items():
        if len(posts) < 2:
            continue
        profiles[username] = {
            "total_posts": len(posts),
            "subreddits": list(set(p["sub"] for p in posts)),
            "avg_score": sum(safe_int(p.get("score", 0)) for p in posts) / len(posts),
            "first_post": min((p["time"] for p in posts if p.get("time")), default=""),
            "last_post": max((p["time"] for p in posts if p.get("time")), default=""),
            "titles": [p["title"] for p in posts],
        }

    return dict(sorted(profiles.items(), key=lambda x: x[1]["total_posts"], reverse=True))

def save_all(posts, user_profiles, sorted_timeline):
    """Save all data to disk."""
    # All posts
    with open(os.path.join(OUTPUT_DIR, "all_posts.json"), "w", encoding="utf-8") as f:
        json.dump(posts, f, indent=2, ensure_ascii=False, default=str)

    # User profiles
    with open(os.path.join(OUTPUT_DIR, "user_profiles.json"), "w", encoding="utf-8") as f:
        json.dump(user_profiles, f, indent=2, ensure_ascii=False, default=str)

    # Timeline
    with open(os.path.join(OUTPUT_DIR, "timeline.json"), "w", encoding="utf-8") as f:
        json.dump(sorted_timeline, f, indent=2, ensure_ascii=False, default=str)

    # Claims
    with open(os.path.join(OUTPUT_DIR, "claims.json"), "w", encoding="utf-8") as f:
        json.dump(all_claims, f, indent=2, ensure_ascii=False, default=str)

    # Image catalog
    with open(os.path.join(OUTPUT_DIR, "image_catalog.json"), "w", encoding="utf-8") as f:
        json.dump(all_images, f, indent=2, ensure_ascii=False, default=str)

    # Human-readable timeline
    with open(os.path.join(OUTPUT_DIR, "timeline.md"), "w", encoding="utf-8") as f:
        f.write(f"# {TOPIC} Timeline\n\n")
        for event in sorted_timeline[-200:]:
            f.write(f"- **{event.get('date', '?')}** — {event['event']}\n")
            f.write(f"  ↳ by u/{event.get('author','?')} | Score: {event.get('score','?')} | [Link]({event.get('url','')})\n\n")

    # Repeat posters report
    with open(os.path.join(OUTPUT_DIR, "repeat_posters.md"), "w", encoding="utf-8") as f:
        f.write(f"# Repeat Posters Analysis for {TOPIC}\n\n")
        for user, data in list(user_profiles.items())[:50]:
            f.write(f"## u/{user} — {data['total_posts']} posts\n")
            f.write(f"- Subs: {', '.join(data['subreddits'])}\n")
            f.write(f"- Avg score: {data['avg_score']:.0f}\n")
            f.write(f"- Active: {data['first_post'][:10]} → {data['last_post'][:10]}\n")
            f.write(f"- Posts:\n")
            for t in data['titles'][:10]:
                f.write(f"  - {t}\n")
            f.write("\n")

    agent_log("analyst", f"Saved all data to {OUTPUT_DIR}", "success")

if __name__ == "__main__":
    asyncio.run(main())
