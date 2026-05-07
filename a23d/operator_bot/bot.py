from __future__ import annotations

import base64
from io import BytesIO
from typing import Any, Dict, Optional

from telegram import Message, Update
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

from .config import Settings
from .db import AssetRef, StateStore
from .planner import IntentPlanner, Plan
from .workers import OpsRunner, WorkerClient


class TelegramMediaOperator:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.store = StateStore(settings.state_db_path)
        self.planner = IntentPlanner(settings)
        self.worker = WorkerClient(settings)
        self.ops = OpsRunner(settings)

    def build_app(self) -> Application:
        app = Application.builder().token(self.settings.telegram_bot_token).post_init(self.post_init).build()
        app.add_handler(CommandHandler("start", self.start))
        app.add_handler(CommandHandler("help", self.help))
        app.add_handler(CommandHandler("status", self.status))
        app.add_handler(CommandHandler("memory", self.memory))
        app.add_handler(CommandHandler("lockface", self.lockface))
        app.add_handler(CommandHandler("unlockface", self.unlockface))
        app.add_handler(CommandHandler("reset", self.reset))
        app.add_handler(MessageHandler(filters.PHOTO | filters.Document.ALL, self.handle_asset))
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self.handle_text))
        return app

    async def post_init(self, app: Application) -> None:
        await app.bot.set_my_commands(
            [
                ("status", "Show current bot state"),
                ("memory", "Show saved chat preferences"),
                ("lockface", "Lock the last uploaded face for future generations"),
                ("unlockface", "Clear the current face lock"),
                ("reset", "Reset this chat state"),
            ]
        )

    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.effective_message.reply_text(
            "Telegram Media Operator is live.\n"
            "Send plain-English generation requests, edits, video prompts, or worker ops."
        )

    async def help(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await update.effective_message.reply_text(
            "Examples:\n"
            "- make a moody fashion portrait\n"
            "- same but 4 variations\n"
            "- turn the last image into a 5 second video\n"
            "- upload a face photo, then /lockface\n"
            "- /unlockface to clear character lock\n"
            "- remember: default to 9:16 and cinematic noir\n"
            "- restart the image worker\n"
            "- pull the latest workflows"
        )

    async def status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        state = self.store.get_state(update.effective_chat.id)
        await update.effective_message.reply_text(self._format_state(state))

    async def memory(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        state = self.store.get_state(update.effective_chat.id)
        preferences = state.get("preferences", [])
        if not preferences:
            await update.effective_message.reply_text("No durable preferences stored for this chat yet.")
            return
        await update.effective_message.reply_text("Memory:\n- " + "\n- ".join(preferences[-12:]))

    async def lockface(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        state = self.store.get_state(update.effective_chat.id)
        last_asset = state.get("last_asset")
        if not last_asset or last_asset.get("kind") != "image":
            await update.effective_message.reply_text("Upload a face image first, then run /lockface.")
            return
        face_profile = await self._analyze_face_asset(context, last_asset["file_id"])
        state["face_lock"] = {
            "file_id": last_asset["file_id"],
            "file_unique_id": last_asset["file_unique_id"],
            "caption": last_asset.get("caption", ""),
            "profile": face_profile,
            "enabled": True,
        }
        self.store.save_state(update.effective_chat.id, state)
        summary = face_profile.get("summary", "Identity profile captured.")
        await update.effective_message.reply_text(
            "Face lock is now active for this chat.\n"
            f"Profile: {summary}\n"
            "Future image generations will try to preserve the same face until you use /unlockface or /reset."
        )

    async def unlockface(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        state = self.store.get_state(update.effective_chat.id)
        if state.get("face_lock"):
            state["face_lock"] = None
            self.store.save_state(update.effective_chat.id, state)
        await update.effective_message.reply_text("Face lock cleared for this chat.")

    async def reset(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        if not self._is_admin(update):
            await update.effective_message.reply_text("Admin only.")
            return
        self.store.reset_chat(update.effective_chat.id)
        await update.effective_message.reply_text("This chat state and memory were reset.")

    async def handle_asset(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        message = update.effective_message
        asset = self._extract_asset(message)
        if not asset:
            return
        self.store.add_asset(update.effective_chat.id, asset)
        self.store.add_message(update.effective_chat.id, "user", asset.caption or "[asset uploaded]", {"asset_kind": asset.kind})
        await message.reply_text(f"Stored your last {asset.kind}. You can now say things like 'edit this' or 'animate this'.")

    async def handle_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        chat_id = update.effective_chat.id
        text = update.effective_message.text.strip()
        self.store.add_message(chat_id, "user", text)
        state = self.store.get_state(chat_id)
        plan = self.planner.plan(text, state, self.store.recent_messages(chat_id))
        reply = await self._execute_plan(update, plan, state)
        self.store.add_message(chat_id, "assistant", reply, {"action": plan.action})

    async def _execute_plan(self, update: Update, plan: Plan, state: Dict[str, Any]) -> str:
        chat_id = update.effective_chat.id
        message = update.effective_message

        if plan.action == "remember":
            state.setdefault("preferences", []).append(plan.prompt)
            self._apply_default_updates(plan.prompt, state)
            self.store.save_state(chat_id, state)
            await message.reply_text(plan.reply)
            return plan.reply

        if plan.action.startswith("ops_"):
            if not self._is_admin(update):
                reply = "Admin only."
                await message.reply_text(reply)
                return reply
            mapping = {
                "ops_status": "status",
                "ops_update": "update",
                "ops_restart_image": "restart_image",
                "ops_restart_video": "restart_video",
                "ops_pull_workflows": "pull_workflows",
            }
            result = self.ops.run(mapping[plan.action])
            await message.reply_text(f"{plan.reply}\n\n{result}")
            return f"{plan.reply}\n\n{result}"

        if plan.action == "chat":
            await message.reply_text(plan.reply)
            return plan.reply

        params = dict(plan.params)
        recent_messages = self.store.recent_messages(chat_id)
        plan.prompt = self._resolve_prompt_against_state(plan.prompt, state)
        plan.prompt = self.planner.enhance_prompt(plan, state, recent_messages)
        if state.get("preferences"):
            params["style_memory"] = state["preferences"][-6:]
        if state.get("last_asset"):
            params["reference_image"] = state["last_asset"]["file_id"]
        if state.get("face_lock", {}).get("enabled"):
            params["face_lock"] = state["face_lock"]
            plan.prompt = self._apply_face_lock_to_prompt(plan.prompt, state["face_lock"])

        submissions = None
        if plan.action == "image_generate":
            submissions = self.worker.submit_image_burst(plan.prompt, params)
            state["last_kind"] = "image"
        elif plan.action == "image_edit":
            if not state.get("last_asset"):
                reply = "I need an uploaded image or video first so I know what to edit."
                await message.reply_text(reply)
                return reply
            submissions = [self.worker.submit_edit(plan.prompt, params)]
            state["last_kind"] = "image_edit"
        elif plan.action == "video_generate":
            submissions = [self.worker.submit_video(plan.prompt, params)]
            state["last_kind"] = "video"

        assert submissions is not None
        state["last_prompt"] = plan.prompt
        self.store.save_state(chat_id, state)
        for submission in submissions:
            self.store.add_job(
                chat_id=chat_id,
                kind=plan.action,
                prompt=plan.prompt,
                status=submission.status,
                remote_job_id=submission.remote_job_id,
                params=params,
                result=submission.raw,
            )

        reply = self._format_burst_reply(plan.reply, submissions)
        await message.reply_text(reply)
        for submission in submissions:
            await self._send_outputs_if_any(message, submission)
        return reply

    async def _send_outputs_if_any(self, message: Message, submission) -> None:
        for output in submission.outputs[:4]:
            if isinstance(output, dict) and output.get("base64"):
                blob = base64.b64decode(output["base64"])
                mime_type = output.get("mime_type", "image/jpeg")
                media = BytesIO(blob)
                media.name = "output.mp4" if mime_type.startswith("video/") else "output.jpg"
                if mime_type.startswith("video/"):
                    await message.reply_video(media)
                else:
                    await message.reply_photo(media)
                continue
            if isinstance(output, str) and output.lower().endswith((".mp4", ".mov", ".webm")):
                await message.reply_video(output)
            elif isinstance(output, str):
                await message.reply_photo(output)

    def _extract_asset(self, message: Message) -> Optional[AssetRef]:
        if message.photo:
            photo = message.photo[-1]
            return AssetRef(
                file_id=photo.file_id,
                file_unique_id=photo.file_unique_id,
                kind="image",
                caption=message.caption or "",
            )
        if message.document and message.document.mime_type:
            kind = "video" if message.document.mime_type.startswith("video/") else "file"
            return AssetRef(
                file_id=message.document.file_id,
                file_unique_id=message.document.file_unique_id,
                kind=kind,
                caption=message.caption or message.document.file_name or "",
            )
        return None

    def _is_admin(self, update: Update) -> bool:
        user = update.effective_user
        return bool(user and user.id in self.settings.admin_user_ids)

    def _format_state(self, state: Dict[str, Any]) -> str:
        defaults = state.get("defaults", {})
        last_asset = state.get("last_asset")
        asset_text = f"{last_asset['kind']}:{last_asset['file_unique_id']}" if last_asset else "none"
        face_lock = state.get("face_lock")
        face_lock_text = "active" if face_lock and face_lock.get("enabled") else "off"
        face_profile = face_lock.get("profile", {}).get("summary", "") if face_lock else ""
        prefs = state.get("preferences", [])
        return (
            "State\n"
            f"- engine: {defaults.get('engine', 'auto')}\n"
            f"- aspect_ratio: {defaults.get('aspect_ratio', '1:1')}\n"
            f"- variations: {defaults.get('variations', 1)}\n"
            f"- duration_seconds: {defaults.get('duration_seconds', 5)}\n"
            f"- last_prompt: {state.get('last_prompt', '') or 'none'}\n"
            f"- last_asset: {asset_text}\n"
            f"- face_lock: {face_lock_text}\n"
            f"- face_profile: {face_profile or 'none'}\n"
            f"- memories: {len(prefs)}"
        )

    def _format_submission_reply(self, prefix: str, submission) -> str:
        if submission.status == "dry_run":
            return f"{prefix}\n\nNo worker URL is configured yet, so this was a dry run."
        if submission.status == "error":
            return f"{prefix}\n\nSubmission failed:\n{submission.raw.get('error', 'unknown error')}"
        if submission.outputs:
            return f"{prefix}\n\nCompleted and returning the first result set."
        if submission.remote_job_id:
            return f"{prefix}\n\nQueued as job `{submission.remote_job_id}`."
        return f"{prefix}\n\nSubmitted."

    def _format_burst_reply(self, prefix: str, submissions) -> str:
        if len(submissions) == 1:
            return self._format_submission_reply(prefix, submissions[0])
        completed = sum(1 for item in submissions if item.status in {"completed", "queued"})
        errors = [item.raw.get("error", "unknown error") for item in submissions if item.status == "error"]
        if errors and completed == 0:
            return f"{prefix}\n\nAll burst jobs failed.\nFirst error: {errors[0]}"
        if errors:
            return f"{prefix}\n\nBurst submitted: {completed}/{len(submissions)} succeeded."
        return f"{prefix}\n\nBurst submitted in parallel: {completed}/{len(submissions)} jobs accepted."

    def _apply_face_lock_to_prompt(self, prompt: str, face_lock: Dict[str, Any]) -> str:
        descriptor = face_lock.get("caption", "").strip()
        profile = face_lock.get("profile", {})
        summary = profile.get("summary", "").strip() if isinstance(profile, dict) else ""
        details = []
        if descriptor:
            details.append(f"caption: {descriptor}")
        if summary:
            details.append(f"profile: {summary}")
        notable_features = profile.get("notable_features") if isinstance(profile, dict) else None
        if notable_features:
            details.append("features: " + ", ".join(str(item) for item in notable_features[:6]))
        if details:
            return (
                f"{prompt}. Preserve the same identity and facial features as the locked reference image. "
                + " ".join(details)
            )
        return f"{prompt}. Preserve the same identity and facial features as the locked reference image for this chat."

    async def _analyze_face_asset(self, context: ContextTypes.DEFAULT_TYPE, file_id: str) -> Dict[str, Any]:
        try:
            file = await context.bot.get_file(file_id)
            data = await file.download_as_bytearray()
            return self.planner.analyze_reference_face(bytes(data))
        except Exception as exc:
            return {"summary": "Reference face locked, but image analysis failed.", "analysis_error": str(exc)}

    def _resolve_prompt_against_state(self, prompt: str, state: Dict[str, Any]) -> str:
        lowered = prompt.lower()
        last_prompt = state.get("last_prompt", "").strip()
        if not last_prompt:
            return prompt
        if lowered == "same":
            return last_prompt
        if lowered.startswith("same but "):
            return f"{last_prompt}. Modify it like this: {prompt[9:].strip()}"
        if lowered.startswith("same ") or "like before" in lowered or "as before" in lowered:
            return f"{last_prompt}. Additional instruction: {prompt}"
        return prompt

    def _apply_default_updates(self, prompt: str, state: Dict[str, Any]) -> None:
        defaults = state.setdefault("defaults", {})
        lowered = prompt.lower()
        if "9:16" in lowered:
            defaults["aspect_ratio"] = "9:16"
        elif "16:9" in lowered:
            defaults["aspect_ratio"] = "16:9"
        elif "4:5" in lowered:
            defaults["aspect_ratio"] = "4:5"
        elif "1:1" in lowered:
            defaults["aspect_ratio"] = "1:1"

        if "variations" in lowered or "versions" in lowered:
            for token in lowered.split():
                if token.isdigit():
                    defaults["variations"] = int(token)
                    break

        words = lowered.replace("-", " ").split()
        for idx, word in enumerate(words):
            if word.isdigit() and idx + 1 < len(words) and words[idx + 1] in {"second", "seconds", "sec", "s"}:
                defaults["duration_seconds"] = int(word)
                break
