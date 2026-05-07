"""
YouTube Research Agent
Discovers videos from creator profiles, identifies relevant videos,
downloads transcripts, and builds creator-intelligence summaries.
"""
import asyncio
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict

from agents.base_agent import BaseAgent
from utils.logger import agent_log

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from claw_memory import MemoryStore

try:
    import scrapetube

    SCRAPETUBE_AVAILABLE = True
except ImportError:
    SCRAPETUBE_AVAILABLE = False

try:
    from youtube_transcript_api import YouTubeTranscriptApi

    YTAPI_AVAILABLE = True
except ImportError:
    YTAPI_AVAILABLE = False


class YouTubeAgent(BaseAgent):
    name = "youtube"

    def __init__(self, config, store):
        super().__init__(config, store)
        self.channels = config.get("youtube_channels", [])
        self.creator_seeds = config.get("youtube_creator_seeds", [])
        self.video_urls = config.get("youtube_videos", [])
        self.max_per_channel = config.get("max_videos_per_channel", 30)
        self.keywords = config.get("youtube_keywords", [])
        self.sub_lang = config.get("youtube_sub_lang", "en")
        self.resolve_profiles_from_videos = config.get("youtube_resolve_profiles_from_videos", True)
        self.analyze_creators = config.get("youtube_analyze_creators", True)
        self.memory = MemoryStore()

    async def run(self):
        total = 0
        out = self.store.agent_dir(self.name)
        os.makedirs(out, exist_ok=True)

        all_vids = []
        creator_catalog = defaultdict(list)
        creator_inputs = set(self.channels + self.creator_seeds)

        if self.resolve_profiles_from_videos:
            for url in self.video_urls:
                creator_profile = await asyncio.to_thread(self._resolve_creator_profile_from_video, url)
                if creator_profile:
                    creator_inputs.add(creator_profile)

        for creator in sorted(creator_inputs):
            agent_log(self.name, f"Scanning creator: {creator}", "fetch")
            try:
                vids = await asyncio.to_thread(self._list_channel, creator)
                agent_log(self.name, f"Found {len(vids)} videos", "info")
                all_vids.extend(vids)
            except Exception as exc:
                agent_log(self.name, f"Creator scan failed: {exc}", "error")

        for url in self.video_urls:
            metadata = await asyncio.to_thread(self._fetch_video_metadata, url)
            vid_id = self._extract_id(url)
            if metadata:
                all_vids.append(metadata)
            elif vid_id:
                all_vids.append(
                    {
                        "video_id": vid_id,
                        "title": vid_id,
                        "description": "",
                        "url": url,
                        "channel": "direct_input",
                        "channel_url": "",
                    }
                )

        all_vids = self._dedupe_videos(all_vids)

        if self.keywords:
            lowered = [keyword.lower() for keyword in self.keywords]
            all_vids = [
                video
                for video in all_vids
                if any(
                    keyword in f"{video.get('title', '')} {video.get('description', '')}".lower()
                    for keyword in lowered
                )
            ]
            agent_log(self.name, f"After keyword filter: {len(all_vids)} videos", "info")

        for video in all_vids:
            vid_id = video["video_id"]
            title = video.get("title", vid_id)
            creator_key = self._creator_key(video)
            agent_log(self.name, f"Downloading: {title}", "fetch")
            text = None
            method = None

            if YTAPI_AVAILABLE:
                text, method = await asyncio.to_thread(self._dl_api, vid_id)
            if not text:
                text, method = await asyncio.to_thread(self._dl_ytdlp, vid_id, out)

            record = {
                "type": "youtube_video",
                "video_id": vid_id,
                "title": title,
                "url": video.get("url", f"https://youtube.com/watch?v={vid_id}"),
                "description": video.get("description", ""),
                "channel": video.get("channel", ""),
                "channel_url": video.get("channel_url", ""),
                "published": video.get("published", ""),
                "views": video.get("views", ""),
                "view_count": video.get("view_count"),
                "duration": video.get("duration"),
                "tags": video.get("tags", []),
            }

            if text:
                safe = re.sub(r'[<>:"/\\|?*]', "", title)[:80]
                path = os.path.join(out, f"{safe}.txt")
                with open(path, "w", encoding="utf-8") as file:
                    file.write(
                        f"# {title}\n"
                        f"# ID: {vid_id}\n"
                        f"# URL: {record['url']}\n"
                        f"# CHANNEL: {record['channel']}\n\n"
                        f"{text}"
                    )

                record.update(
                    {
                        "type": "youtube_transcript",
                        "chars": len(text),
                        "file": path,
                        "method": method,
                        "preview": text[:400],
                        "transcript_word_count": len(text.split()),
                    }
                )
                total += 1
                agent_log(self.name, f"✓ {title} ({len(text):,} chars)", "success")
            else:
                record.update({"type": "youtube_video_metadata", "method": "metadata-only"})
                agent_log(self.name, f"✗ No transcript: {title}", "warning")

            self.save(record)
            creator_catalog[creator_key].append(record)
            await asyncio.sleep(0.5)

        if self.analyze_creators and creator_catalog:
            total += self._write_creator_intel(out, creator_catalog)

        return total

    def _list_channel(self, creator_input):
        if not SCRAPETUBE_AVAILABLE:
            return self._list_ytdlp(creator_input)

        videos = []
        try:
            url = creator_input if "youtube.com" in creator_input else f"https://www.youtube.com/{creator_input}"
            for video in scrapetube.get_channel(channel_url=url, limit=self.max_per_channel, sort_by="newest"):
                vid_id = video.get("videoId", "")
                title_runs = video.get("title", {}).get("runs", [{}])
                title = title_runs[0].get("text", vid_id) if title_runs else vid_id
                desc_runs = video.get("descriptionSnippet", {}).get("runs", [])
                description = " ".join(run.get("text", "") for run in desc_runs)
                byline_runs = video.get("longBylineText", {}).get("runs", [{}])
                channel = byline_runs[0].get("text", "") if byline_runs else creator_input
                channel_url = ""
                if byline_runs and isinstance(byline_runs[0], dict):
                    channel_url = (
                        byline_runs[0]
                        .get("navigationEndpoint", {})
                        .get("commandMetadata", {})
                        .get("webCommandMetadata", {})
                        .get("url", "")
                    )
                    if channel_url.startswith("/"):
                        channel_url = f"https://www.youtube.com{channel_url}"
                videos.append(
                    {
                        "video_id": vid_id,
                        "title": title,
                        "description": description,
                        "url": f"https://youtube.com/watch?v={vid_id}",
                        "channel": channel,
                        "channel_url": channel_url or url,
                        "views": video.get("viewCountText", {}).get("simpleText", ""),
                        "published": video.get("publishedTimeText", {}).get("simpleText", ""),
                    }
                )
        except Exception:
            return self._list_ytdlp(creator_input)
        return videos

    def _list_ytdlp(self, creator_input):
        videos = []
        try:
            url = creator_input if "youtube.com" in creator_input else f"https://www.youtube.com/{creator_input}"
            result = subprocess.run(
                [
                    "yt-dlp",
                    "--flat-playlist",
                    "--dump-single-json",
                    "--playlist-end",
                    str(self.max_per_channel),
                    f"{url}/videos",
                ],
                capture_output=True,
                text=True,
                timeout=90,
            )
            payload = json.loads(result.stdout or "{}")
            for entry in payload.get("entries", [])[: self.max_per_channel]:
                vid_id = entry.get("id")
                if not vid_id:
                    continue
                videos.append(
                    {
                        "video_id": vid_id,
                        "title": entry.get("title", vid_id),
                        "description": entry.get("description", "") or "",
                        "url": f"https://youtube.com/watch?v={vid_id}",
                        "channel": entry.get("channel") or entry.get("uploader") or creator_input,
                        "channel_url": entry.get("channel_url") or entry.get("uploader_url") or url,
                        "published": entry.get("upload_date", ""),
                        "view_count": entry.get("view_count"),
                    }
                )
        except Exception as exc:
            agent_log(self.name, f"yt-dlp listing failed: {exc}", "error")
        return videos

    def _fetch_video_metadata(self, url_or_id):
        url = url_or_id if "youtube.com" in url_or_id or "youtu.be" in url_or_id else f"https://youtube.com/watch?v={url_or_id}"
        vid_id = self._extract_id(url_or_id)
        if not vid_id:
            return None
        try:
            result = subprocess.run(
                ["yt-dlp", "--dump-single-json", "--skip-download", url],
                capture_output=True,
                text=True,
                timeout=90,
            )
            payload = json.loads(result.stdout or "{}")
            return {
                "video_id": vid_id,
                "title": payload.get("title", vid_id),
                "description": payload.get("description", "") or "",
                "url": payload.get("webpage_url", url),
                "channel": payload.get("channel") or payload.get("uploader") or "",
                "channel_url": payload.get("channel_url") or payload.get("uploader_url") or "",
                "published": payload.get("upload_date", ""),
                "views": payload.get("view_count"),
                "view_count": payload.get("view_count"),
                "duration": payload.get("duration"),
                "tags": payload.get("tags") or [],
            }
        except Exception as exc:
            agent_log(self.name, f"Metadata fetch failed for {url}: {exc}", "warning")
            return None

    def _resolve_creator_profile_from_video(self, url):
        metadata = self._fetch_video_metadata(url)
        if not metadata:
            return None
        return metadata.get("channel_url") or metadata.get("channel")

    def _write_creator_intel(self, out_dir, creator_catalog):
        intel_dir = os.path.join(out_dir, "creator_intel")
        os.makedirs(intel_dir, exist_ok=True)
        created = 0
        creator_index = []

        for creator_key, videos in creator_catalog.items():
            clean_key = re.sub(r"[^a-zA-Z0-9_-]+", "_", creator_key).strip("_")[:80] or "creator"
            title_counter = Counter()
            phrase_counter = Counter()
            tag_counter = Counter()
            description_tokens = Counter()
            transcript_hooks = []
            total_title_chars = 0
            title_question_count = 0
            title_number_count = 0
            title_colon_count = 0
            title_caps_count = 0
            transcript_word_counts = []

            for video in videos:
                title = video.get("title", "")
                description = video.get("description", "")
                total_title_chars += len(title)
                if "?" in title:
                    title_question_count += 1
                if ":" in title:
                    title_colon_count += 1
                if re.search(r"\d", title):
                    title_number_count += 1
                if title.isupper() and title:
                    title_caps_count += 1

                words = [word for word in re.findall(r"[A-Za-z0-9']+", title.lower()) if len(word) > 2]
                for size in (1, 2, 3):
                    for index in range(0, max(0, len(words) - size + 1)):
                        phrase = " ".join(words[index : index + size])
                        if size == 1:
                            title_counter[phrase] += 1
                        else:
                            phrase_counter[phrase] += 1

                for token in re.findall(r"[A-Za-z0-9']+", description.lower()):
                    if len(token) > 3:
                        description_tokens[token] += 1

                for tag in video.get("tags", []) or []:
                    if tag:
                        tag_counter[tag.lower()] += 1

                preview = video.get("preview", "")
                if preview:
                    transcript_hooks.append(preview[:220].replace("\n", " "))
                if video.get("transcript_word_count"):
                    transcript_word_counts.append(video["transcript_word_count"])

            report = {
                "creator": creator_key,
                "videos_analyzed": len(videos),
                "transcript_count": sum(1 for video in videos if video.get("type") == "youtube_transcript"),
                "avg_title_length": round(total_title_chars / len(videos), 1) if videos else 0,
                "question_title_ratio": round(title_question_count / len(videos), 2) if videos else 0,
                "number_title_ratio": round(title_number_count / len(videos), 2) if videos else 0,
                "colon_title_ratio": round(title_colon_count / len(videos), 2) if videos else 0,
                "all_caps_title_ratio": round(title_caps_count / len(videos), 2) if videos else 0,
                "avg_transcript_words": round(sum(transcript_word_counts) / len(transcript_word_counts), 1)
                if transcript_word_counts
                else 0,
                "top_title_words": title_counter.most_common(20),
                "top_title_phrases": phrase_counter.most_common(20),
                "top_description_tokens": description_tokens.most_common(20),
                "top_tags": tag_counter.most_common(20),
                "sample_hooks": transcript_hooks[:8],
                "videos": videos,
            }

            json_path = os.path.join(intel_dir, f"{clean_key}.json")
            md_path = os.path.join(intel_dir, f"{clean_key}.md")
            with open(json_path, "w", encoding="utf-8") as file:
                json.dump(report, file, indent=2, ensure_ascii=False)
            with open(md_path, "w", encoding="utf-8") as file:
                file.write(self._creator_markdown(report))

            creator_index.append(
                {
                    "creator": creator_key,
                    "json": json_path,
                    "markdown": md_path,
                    "videos_analyzed": report["videos_analyzed"],
                    "transcript_count": report["transcript_count"],
                }
            )
            self.save(
                {
                    "type": "creator_profile",
                    "creator": creator_key,
                    "videos_analyzed": report["videos_analyzed"],
                    "transcript_count": report["transcript_count"],
                    "json": json_path,
                    "markdown": md_path,
                }
            )
            self.memory.upsert_creator_profile(
                {
                    "id": clean_key,
                    "creator": creator_key,
                    "videos_analyzed": report["videos_analyzed"],
                    "transcript_count": report["transcript_count"],
                    "avg_title_length": report["avg_title_length"],
                    "question_title_ratio": report["question_title_ratio"],
                    "number_title_ratio": report["number_title_ratio"],
                    "colon_title_ratio": report["colon_title_ratio"],
                    "all_caps_title_ratio": report["all_caps_title_ratio"],
                    "avg_transcript_words": report["avg_transcript_words"],
                    "top_title_words": report["top_title_words"],
                    "top_title_phrases": report["top_title_phrases"],
                    "top_description_tokens": report["top_description_tokens"],
                    "top_tags": report["top_tags"],
                    "sample_hooks": report["sample_hooks"],
                    "json": json_path,
                    "markdown": md_path,
                }
            )
            created += 1

        index_path = os.path.join(intel_dir, "index.json")
        with open(index_path, "w", encoding="utf-8") as file:
            json.dump(creator_index, file, indent=2, ensure_ascii=False)

        return created

    @staticmethod
    def _creator_markdown(report):
        lines = [
            f"# Creator Intel: {report['creator']}",
            "",
            f"- Videos analyzed: {report['videos_analyzed']}",
            f"- Transcripts captured: {report['transcript_count']}",
            f"- Avg title length: {report['avg_title_length']}",
            f"- Question title ratio: {report['question_title_ratio']}",
            f"- Number title ratio: {report['number_title_ratio']}",
            f"- Colon title ratio: {report['colon_title_ratio']}",
            f"- Avg transcript words: {report['avg_transcript_words']}",
            "",
            "## Top Title Words",
        ]
        lines.extend([f"- {word}: {count}" for word, count in report["top_title_words"][:10]])
        lines.append("")
        lines.append("## Top Title Phrases")
        lines.extend([f"- {phrase}: {count}" for phrase, count in report["top_title_phrases"][:10]])
        lines.append("")
        lines.append("## Top Description Tokens")
        lines.extend([f"- {token}: {count}" for token, count in report["top_description_tokens"][:10]])
        lines.append("")
        lines.append("## Hook Samples")
        lines.extend([f"- {hook}" for hook in report["sample_hooks"][:6]])
        return "\n".join(lines) + "\n"

    @staticmethod
    def _dedupe_videos(videos):
        deduped = {}
        for video in videos:
            vid_id = video.get("video_id")
            if not vid_id:
                continue
            deduped[vid_id] = {**deduped.get(vid_id, {}), **video}
        return list(deduped.values())

    @staticmethod
    def _creator_key(video):
        return video.get("channel_url") or video.get("channel") or "unknown_creator"

    def _dl_api(self, vid_id):
        try:
            transcript_list = YouTubeTranscriptApi.list_transcripts(vid_id)
            transcript = None
            for method_name in ["find_manually_created_transcript", "find_generated_transcript"]:
                try:
                    transcript = getattr(transcript_list, method_name)([self.sub_lang])
                    break
                except Exception:
                    continue
            if not transcript:
                for candidate in transcript_list:
                    transcript = candidate.translate(self.sub_lang)
                    break
            if transcript:
                entries = transcript.fetch()
                return "\n".join(entry.get("text", "") for entry in entries), "transcript-api"
        except Exception:
            pass
        return None, None

    def _dl_ytdlp(self, vid_id, out):
        try:
            tmp = os.path.join(out, f"_tmp_{vid_id}")
            subprocess.run(
                [
                    "yt-dlp",
                    "--skip-download",
                    "--write-auto-sub",
                    "--write-sub",
                    "--sub-lang",
                    self.sub_lang,
                    "--sub-format",
                    "srt",
                    "--convert-subs",
                    "srt",
                    "-o",
                    f"{tmp}.%(ext)s",
                    f"https://youtube.com/watch?v={vid_id}",
                ],
                capture_output=True,
                text=True,
                timeout=60,
            )
            for filename in os.listdir(out):
                if filename.startswith(f"_tmp_{vid_id}") and filename.endswith(".srt"):
                    path = os.path.join(out, filename)
                    text = self._srt2txt(path)
                    os.remove(path)
                    return text, "yt-dlp"
        except Exception:
            pass
        return None, None

    @staticmethod
    def _srt2txt(path):
        lines = []
        with open(path, "r", encoding="utf-8") as file:
            for line in file:
                line = line.strip()
                if not line or re.match(r"^\d+$", line) or re.match(r"\d{2}:\d{2}:\d{2}", line):
                    continue
                line = re.sub(r"<[^>]+>", "", line)
                if line:
                    lines.append(line)
        return "\n".join(lines)

    @staticmethod
    def _extract_id(url):
        match = re.search(r"(?:youtube\.com/watch\?v=|youtu\.be/)([a-zA-Z0-9_-]{11})", url)
        if match:
            return match.group(1)
        if re.match(r"^[a-zA-Z0-9_-]{11}$", url):
            return url
        return None
