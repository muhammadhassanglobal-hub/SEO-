/* ==========================================================================
   LIVE WEBSOCKET LOG STREAMER (/ws/logs) WITH AUTO-RECONNECT & FILTERING
   ========================================================================== */

(function () {
  window.SEOAgent = window.SEOAgent || {};

  class LiveLogController {
    constructor() {
      this.logs = [];
      this.filterLevel = "ALL";
      this.paused = false;
      this.ws = null;
      this.pingTimer = null;
      this.reconnectTimer = null;
      this.onNotification = null;
      this.onCronUpdate = null;
    }

    connect(apiBaseUrl) {
      this.disconnect();
      let wsBase = apiBaseUrl;
      if (!wsBase && window.location.protocol.startsWith("http")) {
        wsBase = window.location.origin;
      }
      if (!wsBase) {
        this.setConnectionIndicator(false, "Interactive Local Mode");
        return;
      }

      const wsUrl = wsBase.replace(/^http/i, "ws").replace(/\/$/, "") + "/ws/logs";
      try {
        this.ws = new WebSocket(wsUrl);
      } catch (_err) {
        this.setConnectionIndicator(false, "Preview Mode");
        return;
      }

      this.ws.onopen = () => {
        this.setConnectionIndicator(true, "WebSocket Live Connected");
        this.pingTimer = window.setInterval(() => {
          if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            this.ws.send("ping");
          }
        }, 25000);
      };

      this.ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.type === "agent_log") {
            this.pushLog(msg);
          } else if (msg.type === "push_notification" && typeof this.onNotification === "function") {
            this.onNotification(msg.data);
          } else if (msg.type === "cron_status_updated" && typeof this.onCronUpdate === "function") {
            this.onCronUpdate(msg.data);
          }
        } catch (_e) {
          /* ignore malformed frame */
        }
      };

      this.ws.onclose = () => {
        this.setConnectionIndicator(false, "Reconnecting WS...");
        if (this.pingTimer) {
          clearInterval(this.pingTimer);
          this.pingTimer = null;
        }
        this.reconnectTimer = window.setTimeout(() => this.connect(apiBaseUrl), 5000);
      };
    }

    disconnect() {
      if (this.pingTimer) {
        clearInterval(this.pingTimer);
        this.pingTimer = null;
      }
      if (this.reconnectTimer) {
        clearTimeout(this.reconnectTimer);
        this.reconnectTimer = null;
      }
      if (this.ws) {
        this.ws.onclose = null;
        this.ws.close();
        this.ws = null;
      }
    }

    setConnectionIndicator(online, text) {
      const dot = document.getElementById("wsStatusDot");
      const label = document.getElementById("wsStatusLabel");
      if (dot) {
        dot.className = online ? "status-dot" : "status-dot offline";
      }
      if (label) {
        label.textContent = text;
      }
    }

    pushLog(entry) {
      const normalized = {
        timestamp: entry.timestamp || new Date().toISOString(),
        level: (entry.level || "INFO").toUpperCase(),
        module: entry.module || "agent_core",
        message: entry.message || "",
      };
      this.logs.push(normalized);
      if (this.logs.length > 250) {
        this.logs.shift();
      }
      if (!this.paused) {
        this.render();
      }
    }

    setFilter(level) {
      this.filterLevel = level;
      this.render();
    }

    togglePause() {
      this.paused = !this.paused;
      if (!this.paused) {
        this.render();
      }
      return this.paused;
    }

    clear() {
      this.logs = [];
      this.render();
    }

    render() {
      const container = document.getElementById("liveTerminal");
      if (!container) return;

      const filtered = this.logs.filter(
        (item) => this.filterLevel === "ALL" || item.level === this.filterLevel
      );

      container.innerHTML = filtered
        .map((item) => {
          const timePart = item.timestamp.slice(11, 19);
          return (
            `<div class="log-line">` +
            `<span class="log-ts">[${timePart}]</span>` +
            `<span class="log-lvl log-lvl-${this.escape(item.level)}">${this.escape(item.level)}</span>` +
            `<span class="log-mod">(${this.escape(item.module)})</span>` +
            `<span>${this.escape(item.message)}</span>` +
            `</div>`
          );
        })
        .join("");

      container.scrollTop = container.scrollHeight;
    }

    escape(str) {
      return String(str)
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;");
    }
  }

  window.SEOAgent.logger = new LiveLogController();
})();
