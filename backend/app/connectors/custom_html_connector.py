"""Custom HTML / PHP Connector (Local Filesystem & SFTP Remote DOM Patcher + Byte-Exact Rollback)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlparse
from bs4 import BeautifulSoup
import httpx

from app.config import settings
from app.connectors.base_connector import BaseCMSConnector


class CustomHTMLConnector(BaseCMSConnector):
    """Patches <title>, <meta>, <link rel=canonical>, <img alt>, and JSON-LD in HTML/PHP files."""

    def _resolve_relative_path(self, target_url: str) -> str:
        parsed = urlparse(target_url)
        clean_path = parsed.path.strip("/")
        if not clean_path:
            return "index.html"
        if "." not in clean_path.split("/")[-1]:
            return f"{clean_path}/index.html"
        return clean_path

    def _open_sftp_session(self):
        try:
            import paramiko
        except ImportError as exc:
            raise RuntimeError("Install 'paramiko' to use SFTP transport in CustomHTMLConnector.") from exc

        host = self.credentials["sftp_host"]
        port = int(self.credentials.get("sftp_port", 22))
        user = self.credentials["sftp_user"]
        password = self.credentials.get("sftp_password")
        key_path = self.credentials.get("sftp_private_key_path")

        transport = paramiko.Transport((host, port))
        if key_path:
            pkey = paramiko.RSAKey.from_private_key_file(str(key_path))
            transport.connect(username=user, pkey=pkey)
        else:
            transport.connect(username=user, password=password)

        sftp = paramiko.SFTPClient.from_transport(transport)
        return transport, sftp

    def _read_sftp_text(self, remote_file: str) -> str:
        transport, sftp = self._open_sftp_session()
        try:
            with sftp.open(remote_file, "r") as fh:
                raw = fh.read()
                return raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)
        finally:
            sftp.close()
            transport.close()

    def _write_sftp_text(self, remote_file: str, content: str) -> None:
        transport, sftp = self._open_sftp_session()
        try:
            with sftp.open(remote_file, "w") as fh:
                fh.write(content)
        finally:
            sftp.close()
            transport.close()

    async def _read_file_source(self, target_url: str, resource_id: Optional[str]) -> tuple[str, str, str]:
        rel = resource_id or self._resolve_relative_path(target_url)

        if self.credentials.get("local_root"):
            root = Path(str(self.credentials["local_root"])).resolve()
            file_path = (root / rel).resolve()
            if not str(file_path).startswith(str(root)):
                raise PermissionError("Path traversal blocked in CustomHTMLConnector.")
            if not file_path.exists() and file_path.suffix == ".html":
                php_candidate = file_path.with_suffix(".php")
                if php_candidate.exists():
                    file_path = php_candidate
            return "local", str(file_path), file_path.read_text(encoding="utf-8")

        if self.credentials.get("sftp_host"):
            remote_root = str(self.credentials.get("sftp_root", "/var/www/html")).rstrip("/")
            remote_path = f"{remote_root}/{rel.lstrip('/')}"
            text = await asyncio.to_thread(self._read_sftp_text, remote_path)
            return "sftp", remote_path, text

        async with httpx.AsyncClient(timeout=settings.http_timeout_seconds, follow_redirects=True) as client:
            resp = await client.get(target_url)
            return "http_readonly", target_url, resp.text

    async def _write_file_source(self, transport_mode: str, resolved_path: str, html_content: str) -> None:
        if transport_mode == "local":
            Path(resolved_path).write_text(html_content, encoding="utf-8")
            return
        if transport_mode == "sftp":
            await asyncio.to_thread(self._write_sftp_text, resolved_path, html_content)
            return
        raise ValueError(
            "Custom HTML write requires 'local_root' or 'sftp_host' credentials in site.cms_credentials."
        )

    async def fetch_resource_state(
        self,
        target_url: str,
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        mode, resolved_path, raw_source = await self._read_file_source(target_url, resource_id)
        return {
            "transport_mode": mode,
            "resolved_path": resolved_path,
            "raw_source": raw_source,
        }

    @staticmethod
    def _mutate_dom(html_source: str, action_type: str, payload: Dict[str, Any]) -> str:
        soup = BeautifulSoup(html_source, "lxml")
        if not soup.head:
            head_tag = soup.new_tag("head")
            if soup.html:
                soup.html.insert(0, head_tag)
            else:
                soup.insert(0, head_tag)

        if action_type == "update_meta":
            if payload.get("meta_title"):
                if soup.head.title:
                    soup.head.title.string = payload["meta_title"]
                else:
                    t_tag = soup.new_tag("title")
                    t_tag.string = payload["meta_title"]
                    soup.head.insert(0, t_tag)

            if payload.get("meta_description"):
                desc_tag = soup.head.find(
                    "meta", attrs={"name": lambda v: v and v.lower() == "description"}
                )
                if desc_tag:
                    desc_tag["content"] = payload["meta_description"]
                else:
                    new_meta = soup.new_tag(
                        "meta", attrs={"name": "description", "content": payload["meta_description"]}
                    )
                    soup.head.append(new_meta)

            if payload.get("canonical_url"):
                can_tag = soup.head.find("link", attrs={"rel": "canonical"})
                if can_tag:
                    can_tag["href"] = payload["canonical_url"]
                else:
                    soup.head.append(
                        soup.new_tag("link", attrs={"rel": "canonical", "href": payload["canonical_url"]})
                    )

        elif action_type == "inject_schema":
            existing = soup.head.find("script", attrs={"id": "autonomous-seo-jsonld"})
            if existing:
                existing.decompose()
            script_tag = soup.new_tag(
                "script", attrs={"type": "application/ld+json", "id": "autonomous-seo-jsonld"}
            )
            script_tag.string = "\n" + json.dumps(payload["schema_json_ld"], ensure_ascii=False, indent=2) + "\n"
            soup.head.append(script_tag)

        elif action_type == "fix_alt_text":
            target_src = payload.get("image_src", "")
            updated = False
            for img in soup.find_all("img"):
                if (target_src and target_src in (img.get("src") or "")) or not (img.get("alt") or "").strip():
                    img["alt"] = payload["alt_text"]
                    updated = True
                    if target_src:
                        break
            if not updated:
                raise LookupError("No matching <img> element found to update alt attribute.")

        elif action_type == "update_content":
            container = soup.find("article") or soup.find("main") or soup.body
            if not container:
                raise LookupError("Could not locate <article>, <main>, or <body> container in HTML.")
            fragment = BeautifulSoup(payload["content_html"], "lxml")
            container.clear()
            body_nodes = fragment.body.contents if fragment.body else fragment.contents
            for node in list(body_nodes):
                container.append(node)
        else:
            raise ValueError(f"Unsupported Custom HTML action_type: {action_type}")

        return str(soup)

    async def apply_action(
        self,
        action_type: str,
        target_url: str,
        payload: Dict[str, Any],
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        mode, resolved_path, raw_source = await self._read_file_source(target_url, resource_id)

        if action_type == "create_redirect":
            if mode != "local":
                raise ValueError("Automatic .htaccess redirect writing currently requires local_root access.")
            htaccess_path = Path(str(self.credentials["local_root"])).resolve() / ".htaccess"
            existing = htaccess_path.read_text(encoding="utf-8") if htaccess_path.exists() else ""
            rule = f"\nRedirect {int(payload.get('status_code', 301))} {payload['source_path']} {payload['target_url']}\n"
            htaccess_path.write_text(existing + rule, encoding="utf-8")
            return {"status": "applied", "cms": "custom_html", "resolved_path": str(htaccess_path)}

        mutated_html = self._mutate_dom(raw_source, action_type, payload)
        await self._write_file_source(mode, resolved_path, mutated_html)
        return {"status": "applied", "cms": "custom_html", "resolved_path": resolved_path}

    async def restore_snapshot(
        self,
        target_url: str,
        state_before: Dict[str, Any],
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        mode = state_before.get("transport_mode", "")
        resolved_path = state_before.get("resolved_path", "")
        raw_source = state_before.get("raw_source")
        if raw_source is None or not resolved_path:
            raise ValueError("Invalid CustomHTML backup snapshot: missing raw_source or resolved_path.")

        await self._write_file_source(mode, resolved_path, raw_source)
        return {"status": "rolled_back", "cms": "custom_html", "resolved_path": resolved_path}
