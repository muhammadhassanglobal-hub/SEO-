/* ==========================================================================
   ES6+ REST API CLIENT FOR FASTAPI BACKEND WITH OFFLINE FALLBACK STATE
   ========================================================================== */

(function () {
  window.SEOAgent = window.SEOAgent || {};

  function safeStorageGet(key, fallbackVal) {
    try {
      const v = window.localStorage.getItem(key);
      return v !== null ? v : fallbackVal;
    } catch (_e) {
      return fallbackVal;
    }
  }

  function safeStorageSet(key, val) {
    try {
      window.localStorage.setItem(key, val);
    } catch (_e) {
      /* storage restricted */
    }
  }

  class SEOApiClient {
    constructor() {
      const defaultBase =
        window.location.protocol.startsWith("http") && window.location.host
          ? ((window.Capacitor || window.location.hostname === "localhost" && !window.location.port) ? "http://192.168.100.34:8000" : window.location.origin)
          : "";
      this.baseUrl = safeStorageGet("seo_agent_api_base", defaultBase).replace(/\/$/, "");
      this.isBackendOnline = false;
    }

    setBaseUrl(newUrl) {
      this.baseUrl = (newUrl || "").trim().replace(/\/$/, "");
      safeStorageSet("seo_agent_api_base", this.baseUrl);
    }

    async request(path, options = {}) {
      const url = `${this.baseUrl}${path}`;
      const config = {
        method: options.method || "GET",
        headers: {
          "Content-Type": "application/json",
          ...(options.headers || {}),
        },
      };
      if (options.body !== undefined) {
        config.body = JSON.stringify(options.body);
      }

      const response = await fetch(url, config);
      if (!response.ok) {
        let errDetail = `HTTP ${response.status}`;
        try {
          const errJson = await response.json();
          errDetail = errJson.detail || JSON.stringify(errJson);
        } catch (_e) {
          /* ignore */
        }
        throw new Error(errDetail);
      }
      this.isBackendOnline = true;
      return response.json();
    }

    getHealth() {
      return this.request("/api/health");
    }

    listSites() {
      return this.request("/api/sites");
    }

    detectCMS(targetUrl) {
      return this.request(`/api/sites/detect-cms?url=${encodeURIComponent(targetUrl)}`, {
        method: "POST",
      });
    }

    createSite(payload) {
      return this.request("/api/sites", { method: "POST", body: payload });
    }

    toggleSiteMode(siteId, executionMode) {
      return this.request(`/api/sites/${siteId}/mode`, {
        method: "PATCH",
        body: { execution_mode: executionMode },
      });
    }

    switchLLMProvider(payload) {
      return this.request("/api/sites/llm/switch", { method: "POST", body: payload });
    }

    runTechnicalAudit(payload) {
      return this.request("/api/audit/run", { method: "POST", body: payload });
    }

    listSiteAudits(siteId) {
      return this.request(`/api/audit/site/${siteId}`);
    }

    generateSchema(payload) {
      return this.request("/api/audit/schema/generate", { method: "POST", body: payload });
    }

    syncRankings(siteId) {
      return this.request(`/api/rankings/sync/${siteId}`, { method: "POST" });
    }

    getSiteRankings(siteId) {
      return this.request(`/api/rankings/site/${siteId}`);
    }

    analyzeCompetitors(payload) {
      return this.request("/api/competitors/analyze", { method: "POST", body: payload });
    }

    generateContent(payload) {
      return this.request("/api/content/generate", { method: "POST", body: payload });
    }

    refreshContent(payload) {
      return this.request("/api/content/refresh", { method: "POST", body: payload });
    }

    generateMetaAB(payload) {
      return this.request("/api/content/meta-ab", { method: "POST", body: payload });
    }

    generateBacklinkOutreach(payload) {
      return this.request("/api/offpage/backlinks/outreach", { method: "POST", body: payload });
    }

    runLocalGBPAudit(payload) {
      return this.request("/api/offpage/local-gbp/audit", { method: "POST", body: payload });
    }

    optimizeVideoSEO(payload) {
      return this.request("/api/offpage/video-youtube/optimize", { method: "POST", body: payload });
    }

    listActions(siteId) {
      const q = siteId ? `?site_id=${siteId}` : "";
      return this.request(`/api/approvals/actions${q}`);
    }

    approveAction(actionId) {
      return this.request(`/api/approvals/actions/${actionId}/approve`, { method: "POST" });
    }

    rejectAction(actionId) {
      return this.request(`/api/approvals/actions/${actionId}/reject`, { method: "POST" });
    }

    listSnapshots(siteId) {
      const q = siteId ? `?site_id=${siteId}` : "";
      return this.request(`/api/approvals/snapshots${q}`);
    }

    rollbackSnapshot(snapshotId) {
      return this.request(`/api/approvals/snapshots/${snapshotId}/rollback`, { method: "POST" });
    }

    getDailyChecklist() {
      return this.request("/api/scheduler/daily-checklist");
    }

    triggerCronJob(jobId) {
      return this.request(`/api/scheduler/trigger/${jobId}`, { method: "POST" });
    }

    runAutonomousCycle(siteId) {
      return this.request(`/api/scheduler/autonomous-cycle/${siteId}`, { method: "POST" });
    }
  }

  window.SEOAgent.api = new SEOApiClient();
})();

