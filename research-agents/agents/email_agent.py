"""
Email Research Agent
Downloads and parses emails via IMAP.
Supports Gmail and any IMAP-compatible email provider.
Searches for emails matching the research topic.
"""
from __future__ import annotations

import asyncio
import imaplib
import email
import os
import re
from email.header import decode_header
from datetime import datetime, timedelta
from agents.base_agent import BaseAgent
from utils.logger import agent_log


class EmailAgent(BaseAgent):
    name = "email"

    def __init__(self, config: dict, store):
        super().__init__(config, store)
        self.search_terms = config.get("email_search_terms", [self.topic])
        self.folders = config.get("email_folders", ["INBOX"])
        self.max_emails = config.get("max_emails", 50)
        self.days_back = config.get("email_days_back", 30)
        self.save_attachments = config.get("save_attachments", True)

    async def run(self) -> int:
        imap_server = os.getenv("EMAIL_IMAP_SERVER", "imap.gmail.com")
        imap_port = int(os.getenv("EMAIL_IMAP_PORT", "993"))
        email_addr = os.getenv("EMAIL_ADDRESS")
        email_pass = os.getenv("EMAIL_PASSWORD")

        if not email_addr or not email_pass:
            agent_log(self.name, "EMAIL_ADDRESS and EMAIL_PASSWORD must be set in .env", "error")
            return 0

        total = 0
        try:
            mail = await asyncio.to_thread(
                self._connect, imap_server, imap_port, email_addr, email_pass
            )
            agent_log(self.name, f"Connected to {imap_server} as {email_addr}", "success")

            for folder in self.folders:
                for search_term in self.search_terms:
                    count = await asyncio.to_thread(
                        self._search_folder, mail, folder, search_term
                    )
                    total += count

            await asyncio.to_thread(mail.logout)
        except Exception as e:
            agent_log(self.name, f"IMAP connection failed: {e}", "error")

        return total

    def _connect(self, server: str, port: int, addr: str, password: str):
        """Connect and authenticate to IMAP server."""
        mail = imaplib.IMAP4_SSL(server, port)
        mail.login(addr, password)
        return mail

    def _search_folder(self, mail, folder: str, search_term: str) -> int:
        """Search a specific folder for matching emails."""
        try:
            status, _ = mail.select(folder, readonly=True)
            if status != "OK":
                agent_log(self.name, f"Cannot select folder '{folder}'", "warning")
                return 0
        except Exception as e:
            agent_log(self.name, f"Folder '{folder}' error: {e}", "warning")
            return 0

        agent_log(self.name, f"Searching '{folder}' for: '{search_term}'", "fetch")

        # Build search criteria
        since_date = (datetime.now() - timedelta(days=self.days_back)).strftime("%d-%b-%Y")
        criteria = f'(SINCE "{since_date}" OR SUBJECT "{search_term}" BODY "{search_term}")'

        try:
            status, messages = mail.search(None, criteria)
            if status != "OK":
                return 0

            msg_ids = messages[0].split()
            if not msg_ids:
                agent_log(self.name, f"No emails found in '{folder}' for '{search_term}'", "info")
                return 0

            agent_log(self.name, f"Found {len(msg_ids)} emails, processing up to {self.max_emails}", "info")
            count = 0

            for msg_id in msg_ids[-self.max_emails:]:  # Most recent first
                try:
                    email_data = self._fetch_email(mail, msg_id)
                    if email_data:
                        self.save(email_data)
                        count += 1
                except Exception as e:
                    agent_log(self.name, f"Error parsing email {msg_id}: {e}", "warning")

            return count

        except Exception as e:
            agent_log(self.name, f"Search failed: {e}", "error")
            return 0

    def _fetch_email(self, mail, msg_id: bytes) -> dict | None:
        """Fetch and parse a single email."""
        status, data = mail.fetch(msg_id, "(RFC822)")
        if status != "OK":
            return None

        msg = email.message_from_bytes(data[0][1])

        # Decode subject
        subject = ""
        raw_subject = msg.get("Subject", "")
        if raw_subject:
            decoded_parts = decode_header(raw_subject)
            subject = ""
            for part, encoding in decoded_parts:
                if isinstance(part, bytes):
                    subject += part.decode(encoding or "utf-8", errors="replace")
                else:
                    subject += part

        # Decode from
        from_addr = msg.get("From", "")
        date_str = msg.get("Date", "")
        to_addr = msg.get("To", "")

        # Extract body
        body = ""
        attachments = []

        if msg.is_multipart():
            for part in msg.walk():
                content_type = part.get_content_type()
                content_disp = str(part.get("Content-Disposition", ""))

                if "attachment" in content_disp:
                    filename = part.get_filename()
                    if filename and self.save_attachments:
                        attachments.append({
                            "filename": filename,
                            "content_type": content_type,
                            "size": len(part.get_payload(decode=True) or b""),
                        })
                        # Save attachment to disk
                        self._save_attachment(part, filename)
                elif content_type == "text/plain":
                    payload = part.get_payload(decode=True)
                    if payload:
                        body = payload.decode("utf-8", errors="replace")
                elif content_type == "text/html" and not body:
                    payload = part.get_payload(decode=True)
                    if payload:
                        html_text = payload.decode("utf-8", errors="replace")
                        body = re.sub(r"<[^>]+>", " ", html_text)
                        body = re.sub(r"\s+", " ", body).strip()
        else:
            payload = msg.get_payload(decode=True)
            if payload:
                body = payload.decode("utf-8", errors="replace")

        return {
            "type": "email",
            "subject": subject,
            "from": from_addr,
            "to": to_addr,
            "date": date_str,
            "body": body[:8000],
            "body_length": len(body),
            "attachments": attachments,
            "has_attachments": len(attachments) > 0,
        }

    def _save_attachment(self, part, filename: str):
        """Save an email attachment to the agent's output dir."""
        try:
            attach_dir = os.path.join(self.store.agent_dir(self.name), "attachments")
            os.makedirs(attach_dir, exist_ok=True)
            filepath = os.path.join(attach_dir, filename)
            payload = part.get_payload(decode=True)
            if payload:
                with open(filepath, "wb") as f:
                    f.write(payload)
                agent_log(self.name, f"Saved attachment: {filename}", "success")
        except Exception as e:
            agent_log(self.name, f"Failed to save attachment {filename}: {e}", "warning")
