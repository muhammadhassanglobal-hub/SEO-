/* ==========================================================================
   APPROVAL MODE QUEUE & 1-CLICK BACKUP SNAPSHOT ROLLBACK RENDERER
   ========================================================================== */

(function () {
  window.SEOAgent = window.SEOAgent || {};

  function escapeHtml(val) {
    return String(val === undefined || val === null ? "" : val)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;");
  }

  function statusBadge(status) {
    const s = (status || "pending").toLowerCase();
    if (s === "applied") return `<span class="badge badge-emerald">Applied Live</span>`;
    if (s === "pending") return `<span class="badge badge-amber">Pending Approval</span>`;
    if (s === "rolled_back") return `<span class="badge badge-cyan">Rolled Back</span>`;
    if (s === "rejected") return `<span class="badge badge-rose">Rejected</span>`;
    return `<span class="badge badge-indigo">${escapeHtml(status)}</span>`;
  }

  function renderApprovalTable(tbodyId, actions) {
    const tbody = document.getElementById(tbodyId);
    if (!tbody) return;
    if (!actions || !actions.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="card-subtitle">No staged or applied SEO actions yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = actions
      .map(
        (a) => `
        <tr>
          <td><strong>#${a.id}</strong><br/><span class="badge badge-indigo">${escapeHtml(a.action_type)}</span></td>
          <td>
            <strong>${escapeHtml(a.title)}</strong>
            <div class="card-subtitle">${escapeHtml(a.target_url)}</div>
            <div class="card-subtitle" style="margin-top:3px;">${escapeHtml(a.reasoning || "")}</div>
          </td>
          <td><span class="badge badge-cyan">${escapeHtml((a.priority || "high").toUpperCase())}</span></td>
          <td>${statusBadge(a.status)}</td>
          <td>
            <button class="btn btn-secondary" data-inspect-action="${a.id}">Diff</button>
          </td>
          <td>
            ${
              a.status === "pending"
                ? `<div style="display:flex;gap:6px;flex-wrap:wrap;">
                     <button class="btn btn-primary" data-approve-action="${a.id}">Approve</button>
                     <button class="btn btn-danger" data-reject-action="${a.id}">Reject</button>
                   </div>`
                : `<span class="card-subtitle">${a.snapshot_id ? "Snapshot #" + a.snapshot_id : "Done"}</span>`
            }
          </td>
        </tr>
      `
      )
      .join("");
  }

  function renderSnapshotsTable(tbodyId, snapshots) {
    const tbody = document.getElementById(tbodyId);
    if (!tbody) return;
    if (!snapshots || !snapshots.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="card-subtitle">No CMS backup snapshots recorded yet.</td></tr>`;
      return;
    }

    tbody.innerHTML = snapshots
      .map(
        (snap) => `
        <tr>
          <td><strong>#${snap.id}</strong></td>
          <td><span class="badge badge-cyan">${escapeHtml(snap.cms_type)}</span></td>
          <td>${escapeHtml(snap.target_url)}</td>
          <td style="font-family:var(--font-mono);font-size:11.5px;">${escapeHtml(
            (snap.checksum_sha256 || "").slice(0, 14)
          )}...</td>
          <td>${
            snap.is_rolled_back
              ? `<span class="badge badge-amber">Restored</span>`
              : `<span class="badge badge-emerald">Backup Intact</span>`
          }</td>
          <td>
            <button class="btn btn-amber" data-rollback-snapshot="${snap.id}" ${
          snap.is_rolled_back ? "disabled" : ""
        }>
              ${snap.is_rolled_back ? "Rolled Back" : "1-Click Undo (Rollback)"}
            </button>
          </td>
        </tr>
      `
      )
      .join("");
  }

  window.SEOAgent.approvalsUI = {
    renderApprovalTable,
    renderSnapshotsTable,
  };
})();
