(() => {
    const API_BASE = typeof API_URL === "string" && API_URL ? API_URL : "http://127.0.0.1:8001";
    const citizenData = localStorage.getItem("citizen");

    if (citizenData) {
        try {
            const citizen = JSON.parse(citizenData);
            const initialElement = document.getElementById("citizenInitial");
            if (initialElement && citizen.name) {
                initialElement.textContent = citizen.name.charAt(0).toUpperCase();
            }
        } catch (error) {
            console.error("Unable to read citizen data:", error);
        }
    }

    const supportBtn = document.getElementById("openSupportAssistantBtn");
    if (supportBtn) {
        supportBtn.addEventListener("click", () => {
            const trigger = document.getElementById("civicAssistantTrigger");
            if (trigger) trigger.click();
        });
    }

    const noticeBtn = document.getElementById("privacyNoticeBtn");
    const exportBtn = document.getElementById("privacyExportBtn");
    const statusEl = document.getElementById("privacyStatus");

    if (noticeBtn && statusEl) {
        noticeBtn.addEventListener("click", async () => {
            statusEl.textContent = "Loading privacy notice…";
            try {
                const res = await fetch(`${API_BASE}/api/v1/privacy/notice`);
                if (!res.ok) throw new Error(`HTTP ${res.status}`);
                const data = await res.json();
                statusEl.textContent = `Policy ${data.policy_version}: ${data.notice_en}`;
            } catch {
                statusEl.textContent = "Unable to load privacy notice right now. Please try again.";
            }
        });
    }

    if (exportBtn && statusEl) {
        exportBtn.addEventListener("click", async () => {
            exportBtn.disabled = true;
            statusEl.textContent = "Preparing your DPDP data export…";
            try {
                const res = await fetch(`${API_BASE}/api/v1/privacy/export`, {
                    credentials: "include",
                });
                if (res.status === 401) {
                    statusEl.textContent = "Please sign in again to export your data.";
                    return;
                }
                if (!res.ok) throw new Error(`HTTP ${res.status}`);
                const payload = await res.json();
                const blob = new Blob([JSON.stringify(payload, null, 2)], {
                    type: "application/json",
                });
                const url = URL.createObjectURL(blob);
                const link = document.createElement("a");
                link.href = url;
                link.download = `civicpulse-data-export-${new Date().toISOString().slice(0, 10)}.json`;
                document.body.append(link);
                link.click();
                link.remove();
                URL.revokeObjectURL(url);
                statusEl.textContent = "Your personal data export JSON has been downloaded.";
            } catch {
                statusEl.textContent = "Data export failed. Please retry shortly.";
            } finally {
                exportBtn.disabled = false;
            }
        });
    }
})();
