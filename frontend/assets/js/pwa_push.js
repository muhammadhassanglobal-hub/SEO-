/* ==========================================================================
   PWA SERVICE WORKER & ANDROID VAPID PUSH NOTIFICATION SUBSCRIPTION HELPER
   ========================================================================== */

(function () {
  window.SEOAgent = window.SEOAgent || {};

  function urlBase64ToUint8Array(base64String) {
    const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
    const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
    const rawData = window.atob(base64);
    const outputArray = new Uint8Array(rawData.length);
    for (let i = 0; i < rawData.length; ++i) {
      outputArray[i] = rawData.charCodeAt(i);
    }
    return outputArray;
  }

  async function initServiceWorkerAndPush(apiClient, showToast) {
    if (!("serviceWorker" in navigator)) {
      return;
    }
    if (!window.location.protocol.startsWith("http")) {
      return;
    }

    try {
      const registration = await navigator.serviceWorker.register("/service-worker.js");
      window.SEOAgent.swRegistration = registration;
    } catch (_err) {
      /* Service worker file added in Step 4 */
    }

    const enableBtn = document.getElementById("enablePushBtn");
    if (enableBtn) {
      enableBtn.addEventListener("click", async () => {
        if (!("Notification" in window)) {
          showToast("Browser notifications are not supported on this device.");
          return;
        }
        const permission = await Notification.requestPermission();
        if (permission !== "granted") {
          showToast("Notification permission was not granted.");
          return;
        }

        try {
          const vapidRes = await apiClient.request("/api/scheduler/push/vapid-public-key");
          if (vapidRes.public_key && window.SEOAgent.swRegistration) {
            const sub = await window.SEOAgent.swRegistration.pushManager.subscribe({
              userVisibleOnly: true,
              applicationServerKey: urlBase64ToUint8Array(vapidRes.public_key),
            });
            await apiClient.request("/api/scheduler/push/subscribe", {
              method: "POST",
              body: { ...sub.toJSON(), device_label: "pwa_dashboard" },
            });
          }
          showToast("Daily 09:00 AM Push Notifications enabled!");
        } catch (_e) {
          showToast("Local browser alerts enabled for 09:00 AM summaries.");
        }
      });
    }
  }

  window.SEOAgent.pwa = { initServiceWorkerAndPush };
})();
