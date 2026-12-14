"""Abstract CMS Connector interface and factory selector."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, Optional

from app.models.site import Site


class BaseCMSConnector(ABC):
    """Unified read/write/rollback contract for every CMS platform."""

    def __init__(self, site: Site) -> None:
        self.site = site
        self.credentials: Dict[str, Any] = site.cms_credentials or {}

    @abstractmethod
    async def fetch_resource_state(
        self,
        target_url: str,
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Captures current live metadata, content, alt tags, or schema before mutation."""

    @abstractmethod
    async def apply_action(
        self,
        action_type: str,
        target_url: str,
        payload: Dict[str, Any],
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Executes an approved or auto-pilot SEO change on the target CMS."""

    @abstractmethod
    async def restore_snapshot(
        self,
        target_url: str,
        state_before: Dict[str, Any],
        resource_type: str = "page",
        resource_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Restores the exact pre-change state during a 1-click Undo / Rollback."""


def get_cms_connector(site: Site) -> BaseCMSConnector:
    """Factory returning the matching CMS connector instance for a Site."""
    from app.connectors.wordpress_connector import WordPressConnector
    from app.connectors.shopify_connector import ShopifyConnector
    from app.connectors.webflow_connector import WebflowConnector
    from app.connectors.custom_html_connector import CustomHTMLConnector

    cms = (site.cms_type or "custom_html").lower().strip()
    if cms == "wordpress":
        return WordPressConnector(site)
    if cms == "shopify":
        return ShopifyConnector(site)
    if cms == "webflow":
        return WebflowConnector(site)
    return CustomHTMLConnector(site)
