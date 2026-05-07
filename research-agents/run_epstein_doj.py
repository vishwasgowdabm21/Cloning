#!/usr/bin/env python3
"""
DOJ Epstein Files Scraper
Finds and downloads Epstein-related documents from DOJ,
court document sites, and document hosting services.
Uses Playwright to handle JS-heavy sites.
"""
import asyncio, os, sys, json, hashlib, re

sys.path.insert(0, os.path.dirname(__file__))
from dotenv import load_dotenv
load_dotenv()

from utils.logger import agent_log, console
from rich.panel import Panel

try:
    from playwright.async_api import async_playwright
except ImportError:
    print("playwright required"); sys.exit(1)

try:
    import aiohttp
    AIOHTTP = True
except ImportError:
    AIOHTTP = False

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "output", "Epstein DOJ Documents")
DOC_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt", ".csv", ".xls", ".xlsx"}

# Known document sources
DOCUMENT_SOURCES = [
    # DOJ FOIA reading room
    "https://www.justice.gov/archives/jm/criminal-resource-manual-156-sex-trafficking-children",
    # CourtListener Epstein cases
    "https://www.courtlistener.com/docket/4355835/giuffre-v-maxwell/",
    "https://www.courtlistener.com/docket/17318376/united-states-v-maxwell/",
    # DocumentCloud collections
    "https://www.documentcloud.org/app?q=epstein",
    # Archive.org
    "https://archive.org/search?query=epstein+documents",
]

# Google search queries for documents
SEARCH_QUERIES = [
    "Jeffrey Epstein court documents PDF 2024 2025",
    "Epstein files DOJ disclosure documents filetype:pdf",
    "Epstein client list documents released",
    "Ghislaine Maxwell trial documents PDF",
    "Epstein flight logs documents",
]


async def main():
    console.print(Panel(
        "[bold]DOJ & Court Document Scraper[/bold]\n"
        f"Sources: {len(DOCUMENT_SOURCES)} direct + {len(SEARCH_QUERIES)} searches\n"
        f"Output: {OUTPUT_DIR}",
        title="📜 Epstein Document Downloader", border_style="yellow",
    ))

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(os.path.join(OUTPUT_DIR, "pdfs"), exist_ok=True)

    found_docs = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        ctx = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
            accept_downloads=True,
        )

        # 1) Scrape known document sources
        for url in DOCUMENT_SOURCES:
            agent_log("doj", f"Scraping: {url}", "fetch")
            try:
                docs = await scrape_document_page(ctx, url)
                found_docs.extend(docs)
                agent_log("doj", f"Found {len(docs)} document links", "info")
            except Exception as e:
                agent_log("doj", f"Failed: {e}", "warning")
            await asyncio.sleep(1)

        # 2) Google search for documents
        for query in SEARCH_QUERIES:
            agent_log("doj", f"Searching: '{query}'", "fetch")
            try:
                docs = await google_doc_search(ctx, query)
                found_docs.extend(docs)
                agent_log("doj", f"Search found {len(docs)} results", "info")
            except Exception as e:
                agent_log("doj", f"Search failed: {e}", "warning")
            await asyncio.sleep(2)

        await browser.close()

    # Deduplicate
    seen = set()
    unique_docs = []
    for doc in found_docs:
        url = doc.get("url", "")
        if url not in seen:
            seen.add(url)
            unique_docs.append(doc)

    agent_log("doj", f"Total unique documents found: {len(unique_docs)}", "info")

    # 3) Download PDFs and documents
    if AIOHTTP:
        agent_log("doj", "Downloading documents...", "fetch")
        downloaded = await download_documents(unique_docs)
        agent_log("doj", f"Downloaded {downloaded} documents", "success")

    # Save catalog
    with open(os.path.join(OUTPUT_DIR, "document_catalog.json"), "w", encoding="utf-8") as f:
        json.dump(unique_docs, f, indent=2, ensure_ascii=False)

    with open(os.path.join(OUTPUT_DIR, "document_catalog.md"), "w", encoding="utf-8") as f:
        f.write("# Epstein Document Catalog\n\n")
        for doc in unique_docs:
            f.write(f"- **{doc.get('title', 'Untitled')}**\n")
            f.write(f"  Source: {doc.get('source', '?')} | Type: {doc.get('type', '?')}\n")
            f.write(f"  URL: {doc.get('url', '')}\n\n")

    console.print(Panel(
        f"📂 {OUTPUT_DIR}\n"
        f"📄 {len(unique_docs)} documents cataloged",
        title="[bold green]Done[/bold green]", border_style="green",
    ))


async def scrape_document_page(ctx, url):
    """Scrape a page for document links (PDFs, DOCs, etc)."""
    docs = []
    page = await ctx.new_page()
    try:
        await page.goto(url, timeout=25000, wait_until="domcontentloaded")
        await asyncio.sleep(2)

        # Find all links to documents
        links = await page.evaluate("""
            () => {
                const docs = [];
                const docExts = ['.pdf', '.doc', '.docx', '.txt', '.csv', '.xls', '.xlsx'];
                
                document.querySelectorAll('a[href]').forEach(a => {
                    const href = a.href;
                    const text = a.innerText.trim();
                    const isPdfLink = docExts.some(ext => href.toLowerCase().includes(ext));
                    const isDocRef = /document|filing|exhibit|order|motion|transcript|deposition/i.test(text);
                    
                    if (isPdfLink || isDocRef) {
                        docs.push({
                            url: href,
                            title: text.substring(0, 200),
                            is_direct_doc: isPdfLink,
                        });
                    }
                });

                // Also check iframes (embedded PDFs)
                document.querySelectorAll('iframe[src]').forEach(frame => {
                    if (frame.src.includes('.pdf') || frame.src.includes('document')) {
                        docs.push({
                            url: frame.src,
                            title: 'Embedded document',
                            is_direct_doc: true,
                        });
                    }
                });

                return docs;
            }
        """)

        for link in (links or []):
            link["source"] = url
            link["type"] = "pdf" if ".pdf" in link.get("url", "").lower() else "link"
            docs.append(link)

        # Get page content as context
        content = await page.evaluate("""
            () => {
                const main = document.querySelector('main, article, .content, #content') || document.body;
                return main.innerText.trim().substring(0, 5000);
            }
        """)

        if content and len(content) > 200:
            docs.append({
                "url": url, "title": f"Page content: {url}",
                "type": "page_text", "content": content, "source": url,
            })

    except Exception as e:
        agent_log("doj", f"Scrape error for {url}: {e}", "warning")
    finally:
        await page.close()

    return docs


async def google_doc_search(ctx, query):
    """Search Google for documents."""
    from urllib.parse import quote_plus
    docs = []
    page = await ctx.new_page()
    try:
        url = f"https://www.google.com/search?q={quote_plus(query)}&num=15"
        await page.goto(url, timeout=15000, wait_until="domcontentloaded")
        await asyncio.sleep(2)

        results = await page.evaluate("""
            () => {
                const res = [];
                document.querySelectorAll('div.g a[href], a[data-jsarwt]').forEach(a => {
                    const href = a.href;
                    const text = a.innerText.trim();
                    if (href && href.startsWith('http') && !href.includes('google.com') && text.length > 10) {
                        res.push({ url: href, title: text.substring(0, 200) });
                    }
                });
                return [...new Map(res.map(r => [r.url, r])).values()];
            }
        """)

        for r in (results or []):
            r["source"] = "google_search"
            r["type"] = "pdf" if ".pdf" in r.get("url", "").lower() else "web"
            r["query"] = query
            docs.append(r)

    finally:
        await page.close()
    return docs


async def download_documents(docs):
    """Download PDF and document files."""
    pdf_dir = os.path.join(OUTPUT_DIR, "pdfs")
    downloaded = 0
    seen_hashes = set()

    connector = aiohttp.TCPConnector(limit=3)
    timeout = aiohttp.ClientTimeout(total=30)

    async with aiohttp.ClientSession(connector=connector, timeout=timeout) as session:
        for doc in docs:
            url = doc.get("url", "")
            if not url.startswith("http"):
                continue

            # Only download actual document files
            url_lower = url.lower()
            is_doc = any(ext in url_lower for ext in [".pdf", ".doc", ".docx", ".txt", ".csv"])
            if not is_doc:
                continue

            try:
                headers = {"User-Agent": "Mozilla/5.0"}
                async with session.get(url, headers=headers, allow_redirects=True) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        file_hash = hashlib.md5(data).hexdigest()[:12]
                        if file_hash in seen_hashes:
                            continue
                        seen_hashes.add(file_hash)

                        # Determine extension
                        ext = ".pdf"
                        for e in [".docx", ".doc", ".txt", ".csv"]:
                            if e in url_lower:
                                ext = e; break

                        # Use title for filename
                        title = doc.get("title", file_hash)
                        safe_name = re.sub(r'[<>:"/\\|?*]', '', title)[:80]
                        filepath = os.path.join(pdf_dir, f"{safe_name}_{file_hash}{ext}")

                        with open(filepath, "wb") as f:
                            f.write(data)

                        doc["downloaded"] = True
                        doc["filepath"] = filepath
                        doc["size_bytes"] = len(data)
                        downloaded += 1
                        agent_log("doj", f"📄 {safe_name}{ext} ({len(data)//1024}KB)", "success")
            except Exception as e:
                pass

    return downloaded


if __name__ == "__main__":
    asyncio.run(main())
