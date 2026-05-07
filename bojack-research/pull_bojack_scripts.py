#!/usr/bin/env python3
"""
BoJack Horseman Episode Script Downloader v3 (Playwright)
Uses a headless browser to bypass 403 blocks.
Scrapes from springfieldspringfield.co.uk
"""

import os
import re
import time
import json
from playwright.sync_api import sync_playwright

OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "bojack_scripts")
BASE_URL = "https://www.springfieldspringfield.co.uk"

# All episodes with the URL slugs used by springfieldspringfield
EPISODES = {
    "Season_1": [
        ("S01E01 - BoJack Horseman Story Chapter One", "s01e01"),
        ("S01E02 - BoJack Hates the Troops", "s01e02"),
        ("S01E03 - Prickly Muffin", "s01e03"),
        ("S01E04 - Zoes and Zeldas", "s01e04"),
        ("S01E05 - Live Fast Diane Nguyen", "s01e05"),
        ("S01E06 - Our A-Story Is a D Story", "s01e06"),
        ("S01E07 - Say Anything", "s01e07"),
        ("S01E08 - The Telescope", "s01e08"),
        ("S01E09 - Horse Majeure", "s01e09"),
        ("S01E10 - One Trick Pony", "s01e10"),
        ("S01E11 - Downer Ending", "s01e11"),
        ("S01E12 - Later", "s01e12"),
    ],
    "Season_2": [
        ("S02E01 - Brand New Couch", "s02e01"),
        ("S02E02 - Yesterdayland", "s02e02"),
        ("S02E03 - Still Broken", "s02e03"),
        ("S02E04 - After the Party", "s02e04"),
        ("S02E05 - Chickens", "s02e05"),
        ("S02E06 - Higher Love", "s02e06"),
        ("S02E07 - Hank After Dark", "s02e07"),
        ("S02E08 - Lets Find Out", "s02e08"),
        ("S02E09 - The Shot", "s02e09"),
        ("S02E10 - Yes And", "s02e10"),
        ("S02E11 - Escape from LA", "s02e11"),
        ("S02E12 - Out to Sea", "s02e12"),
    ],
    "Season_3": [
        ("S03E01 - Start Spreading the News", "s03e01"),
        ("S03E02 - The BoJack Horseman Show", "s03e02"),
        ("S03E03 - BoJack Kills", "s03e03"),
        ("S03E04 - Fish Out of Water", "s03e04"),
        ("S03E05 - Love AndOr Marriage", "s03e05"),
        ("S03E06 - Brrap Brrap Pew Pew", "s03e06"),
        ("S03E07 - Stop the Presses", "s03e07"),
        ("S03E08 - Old Acquaintance", "s03e08"),
        ("S03E09 - Best Thing That Ever Happened", "s03e09"),
        ("S03E10 - Its You", "s03e10"),
        ("S03E11 - Thats Too Much Man", "s03e11"),
        ("S03E12 - That Went Well", "s03e12"),
    ],
    "Season_4": [
        ("S04E01 - See Mr Peanutbutter Run", "s04e01"),
        ("S04E02 - The Old Sugarman Place", "s04e02"),
        ("S04E03 - Hooray Todd Episode", "s04e03"),
        ("S04E04 - Commence Fracking", "s04e04"),
        ("S04E05 - Thoughts and Prayers", "s04e05"),
        ("S04E06 - Stupid Piece of Shit", "s04e06"),
        ("S04E07 - Underground", "s04e07"),
        ("S04E08 - The Judge", "s04e08"),
        ("S04E09 - Ruthie", "s04e09"),
        ("S04E10 - Loafin Around", "s04e10"),
        ("S04E11 - Times Arrow", "s04e11"),
        ("S04E12 - What Time Is It Right Now", "s04e12"),
    ],
    "Season_5": [
        ("S05E01 - The Light Bulb Scene", "s05e01"),
        ("S05E02 - The Dog Days Are Over", "s05e02"),
        ("S05E03 - Planned Obsolescence", "s05e03"),
        ("S05E04 - BoJack the Feminist", "s05e04"),
        ("S05E05 - The Amelia Earhart Story", "s05e05"),
        ("S05E06 - Free Churro", "s05e06"),
        ("S05E07 - INT SUB", "s05e07"),
        ("S05E08 - Mr Peanutbutters Boos", "s05e08"),
        ("S05E09 - Ancient History", "s05e09"),
        ("S05E10 - Head in the Clouds", "s05e10"),
        ("S05E11 - The Showstopper", "s05e11"),
        ("S05E12 - The Stopped Show", "s05e12"),
    ],
    "Season_6": [
        ("S06E01 - A Horse Walks into a Rehab", "s06e01"),
        ("S06E02 - The New Client", "s06e02"),
        ("S06E03 - Feel-Good Story", "s06e03"),
        ("S06E04 - Surprise", "s06e04"),
        ("S06E05 - A Little Uneven Is All", "s06e05"),
        ("S06E06 - The Whittleys", "s06e06"),
        ("S06E07 - The Face of Depression", "s06e07"),
        ("S06E08 - A Quick One While Hes Away", "s06e08"),
        ("S06E09 - Intermediate Scene Study with BoJack Horseman", "s06e09"),
        ("S06E10 - Good Damage", "s06e10"),
        ("S06E11 - Sunk Cost and All That", "s06e11"),
        ("S06E12 - Xerox of a Xerox", "s06e12"),
        ("S06E13 - The Kidney Stays in the Picture", "s06e13"),
        ("S06E14 - Angela", "s06e14"),
        ("S06E15 - The View from Halfway Down", "s06e15"),
        ("S06E16 - Nice While It Lasted", "s06e16"),
    ],
}


def sanitize_filename(name):
    return re.sub(r'[<>:"/\\|?*]', '', name)[:120]


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    total = 0
    failed = []

    print("BoJack Horseman Script Downloader v3 (Playwright)")
    print("=" * 60)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 720},
        )
        page = context.new_page()

        for season, episodes in sorted(EPISODES.items()):
            season_dir = os.path.join(OUTPUT_DIR, season)
            os.makedirs(season_dir, exist_ok=True)

            print(f"\n--- {season.replace('_', ' ')} ({len(episodes)} episodes) ---")

            for title, slug in episodes:
                safe_name = sanitize_filename(title)
                filepath = os.path.join(season_dir, f"{safe_name}.txt")

                if os.path.exists(filepath) and os.path.getsize(filepath) > 200:
                    print(f"  [SKIP] {title}")
                    total += 1
                    continue

                url = f"{BASE_URL}/view_episode_scripts.php?tv-show=bojack-horseman&episode={slug}"
                print(f"  [GET]  {title}")

                try:
                    page.goto(url, timeout=15000, wait_until="domcontentloaded")
                    time.sleep(1)

                    # Try to find transcript text
                    transcript = ""
                    
                    # Try multiple CSS selectors
                    for selector in [
                        ".scrolling-script-container",
                        ".movie_script",
                        "#episode_script",
                        ".episode_script",
                        "div.content",
                    ]:
                        try:
                            el = page.query_selector(selector)
                            if el:
                                transcript = el.inner_text()
                                break
                        except:
                            continue

                    if not transcript:
                        # Fallback: get all text from the main content area
                        try:
                            transcript = page.evaluate("""
                                () => {
                                    const scripts = document.querySelectorAll('script, style, nav, header, footer');
                                    scripts.forEach(s => s.remove());
                                    const main = document.querySelector('main') || document.querySelector('.main-content') || document.body;
                                    return main.innerText;
                                }
                            """)
                        except:
                            pass

                    if transcript and len(transcript.strip()) > 200:
                        with open(filepath, "w", encoding="utf-8") as f:
                            f.write(f"# {title}\n")
                            f.write(f"# Source: {url}\n\n")
                            f.write(transcript.strip())
                        print(f"         -> Saved ({len(transcript.strip()):,} chars)")
                        total += 1
                    else:
                        print(f"         -> No transcript found (got {len(transcript.strip()) if transcript else 0} chars)")
                        failed.append((title, url))

                except Exception as e:
                    print(f"         -> Error: {str(e)[:100]}")
                    failed.append((title, url))

                time.sleep(0.8)

        browser.close()

    print("\n" + "=" * 60)
    ep_count = sum(len(v) for v in EPISODES.values())
    print(f"Done. {total}/{ep_count} episodes saved to: {OUTPUT_DIR}")

    if failed:
        print(f"\nFailed ({len(failed)}):")
        for title, url in failed[:10]:
            print(f"  - {title}")
        if len(failed) > 10:
            print(f"  ... and {len(failed) - 10} more")
        
        # Save failed URLs for debugging
        with open(os.path.join(OUTPUT_DIR, "_failed.json"), "w") as f:
            json.dump([{"title": t, "url": u} for t, u in failed], f, indent=2)
        print(f"  (Full list saved to {OUTPUT_DIR}/_failed.json)")


if __name__ == "__main__":
    main()
