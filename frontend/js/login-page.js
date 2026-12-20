(function () {
    const oidcBtn = document.getElementById("oidcLoginBtn");
    const recToggle = document.getElementById("showRecoveryToggle");
    const recBox = document.getElementById("citizenRecoveryBox");
    const recMsg = document.getElementById("recoveryStatusMsg");
    if (oidcBtn) {
        oidcBtn.addEventListener("click", async () => {
            const resp = await fetch(`${API_URL}/api/v1/auth/oidc/login?portal=citizen`);
            const data = await resp.json();
            if (resp.ok && data.authorization_url) {
                recMsg.textContent = `OIDC PKCE S256 ready (state ${data.state.slice(0, 8)}...)`;
                recBox.style.display = "block";
            }
        });
    }
    if (recToggle) {
        recToggle.addEventListener("click", (e) => {
            e.preventDefault();
            recBox.style.display = recBox.style.display === "block" ? "none" : "block";
        });
    }
    const reqBtn = document.getElementById("requestCitizenRecoveryBtn");
    const confBtn = document.getElementById("confirmCitizenRecoveryBtn");
    if (reqBtn) {
        reqBtn.addEventListener("click", async () => {
            const email = document.getElementById("citizenRecoveryEmail").value.trim();
            const r = await fetch(`${API_URL}/api/v1/auth/recovery/request`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ email, subject_type: "citizen" })
            });
            const d = await r.json();
            recMsg.textContent = d.message || d.detail;
        });
    }
    if (confBtn) {
        confBtn.addEventListener("click", async () => {
            const token = document.getElementById("citizenRecoveryToken").value.trim();
            const newPassword = document.getElementById("citizenRecoveryPassword").value;
            const r = await fetch(`${API_URL}/api/v1/auth/recovery/confirm`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ token, new_password: newPassword })
            });
            const d = await r.json();
            recMsg.textContent = d.detail || d.message;
        });
    }

    // Local development only: autofill citizen dev account & offer one-click quick-fill (never active in production)
    const isLocalHost =
        window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost";
    const emailEl = document.getElementById("loginEmail");
    const passEl = document.getElementById("loginPassword");
    const loginFormEl = document.getElementById("loginForm");
    if (isLocalHost && emailEl && passEl && loginFormEl) {
        fetch(`${API_URL}/healthz`, { cache: "no-store" })
            .then((r) => (r.ok ? r.json() : null))
            .then((health) => {
                if (!health || health.environment !== "development") return;
                const fillCitizen = () => {
                    emailEl.value = "citizen@civicpulse.local";
                    passEl.value = "Bengaluru#2026!";
                };
                if (!emailEl.value && !passEl.value) {
                    fillCitizen();
                }
                const box = document.createElement("div");
                box.className = "dev-quick-roles";
                box.setAttribute("aria-label", "Local development quick autofill");
                const label = document.createElement("span");
                label.className = "dev-quick-label";
                label.textContent = "Dev quick-fill (localhost only)";
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "dev-quick-chip";
                btn.setAttribute("aria-pressed", "true");
                btn.textContent = "Citizen · Ananya Rao";
                btn.addEventListener("click", fillCitizen);
                box.append(label, btn);
                loginFormEl.parentElement.insertBefore(box, loginFormEl);
            })
            .catch(() => {});
    }
})();
