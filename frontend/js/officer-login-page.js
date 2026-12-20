const _HOST = window.location.hostname === "localhost" ? "localhost" : "127.0.0.1";
const API_URL = `http://${_HOST}:8001`;

const form = document.getElementById("officerLoginForm");
const message = document.getElementById("message");
const mfaChallengeSection = document.getElementById("mfaChallengeSection");
const mfaEnrollSection = document.getElementById("mfaEnrollSection");
const staffRecoverySection = document.getElementById("staffRecoverySection");

// Local development only: autofill & quick-role selector (DESIGN.md §5.1; disabled outside localhost + development)
(function initLocalDevStaffAutofill() {
    const isLocalHost =
        window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost";
    const emailInput = document.getElementById("email");
    const passInput = document.getElementById("password");
    if (!isLocalHost || !emailInput || !passInput || !form) return;

    const DEV_ROLES = [
        { label: "GBA Admin (Citywide)", email: "admin@civicpulse.local", pass: "NammaGba#2026!", mfaLocalStorageKey: "cp_dev_totp_secret" },
        { label: "South Corp", email: "south.officer@civicpulse.local", pass: "NammaBlr#2026!" },
        { label: "North Corp", email: "north.officer@civicpulse.local", pass: "NammaBlr#2026!" },
        { label: "East Corp", email: "east.officer@civicpulse.local", pass: "NammaBlr#2026!" },
        { label: "West Corp", email: "west.officer@civicpulse.local", pass: "NammaBlr#2026!" },
        { label: "Central Corp", email: "central.officer@civicpulse.local", pass: "NammaBlr#2026!" },
        { label: "BWSSB Water", email: "bwssb.officer@civicpulse.local", pass: "NammaBlr#2026!" },
        { label: "BESCOM Power", email: "bescom.officer@civicpulse.local", pass: "NammaBlr#2026!" },
    ];

    async function computeDevTotp(base32Secret) {
        const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
        const clean = base32Secret.toUpperCase().replace(/[^A-Z2-7]/g, "");
        let bits = 0;
        let value = 0;
        const bytes = [];
        for (const ch of clean) {
            value = (value << 5) | alphabet.indexOf(ch);
            bits += 5;
            if (bits >= 8) {
                bytes.push((value >>> (bits - 8)) & 0xff);
                bits -= 8;
            }
        }
        const key = await crypto.subtle.importKey(
            "raw",
            new Uint8Array(bytes),
            { name: "HMAC", hash: "SHA-1" },
            false,
            ["sign"]
        );
        const counter = Math.floor(Date.now() / 1000 / 30);
        const msg = new Uint8Array(8);
        let c = counter;
        for (let i = 7; i >= 0; i--) {
            msg[i] = c & 0xff;
            c = Math.floor(c / 256);
        }
        const sig = new Uint8Array(await crypto.subtle.sign("HMAC", key, msg));
        const offset = sig[sig.length - 1] & 0x0f;
        const bin =
            ((sig[offset] & 0x7f) << 24) |
            ((sig[offset + 1] & 0xff) << 16) |
            ((sig[offset + 2] & 0xff) << 8) |
            (sig[offset + 3] & 0xff);
        return String(bin % 1000000).padStart(6, "0");
    }

    window.__civicDevFillMfa = async function (emailVal) {
        const match = DEV_ROLES.find((r) => r.email === String(emailVal || "").trim().toLowerCase() && r.mfaLocalStorageKey);
        const mfaInput = document.getElementById("mfaChallengeCode");
        if (!match || !mfaInput || !window.crypto || !window.crypto.subtle) return;
        const secret = localStorage.getItem(match.mfaLocalStorageKey);
        if (!secret) return;
        try {
            mfaInput.value = await computeDevTotp(secret);
        } catch {
            /* ignore */
        }
    };

    fetch(`${API_URL}/healthz`, { cache: "no-store" })
        .then((r) => (r.ok ? r.json() : null))
        .then((health) => {
            if (!health || health.environment !== "development") return;

            const box = document.createElement("div");
            box.className = "dev-quick-roles";
            box.setAttribute("aria-label", "Local development quick-role selector");

            const title = document.createElement("span");
            title.className = "dev-quick-label";
            title.textContent = "Dev quick-role autofill (localhost only)";
            box.append(title);

            const chipWrap = document.createElement("div");
            chipWrap.className = "dev-quick-chips";

            const buttons = DEV_ROLES.map((role, idx) => {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "dev-quick-chip";
                btn.textContent = role.label;
                btn.setAttribute("aria-pressed", idx === 0 ? "true" : "false");
                btn.addEventListener("click", () => {
                    emailInput.value = role.email;
                    passInput.value = role.pass;
                    buttons.forEach((b) => b.setAttribute("aria-pressed", String(b === btn)));
                    if (message) {
                        message.textContent = `Autofilled ${role.label} (${role.email})`;
                        message.style.color = "var(--muted)";
                    }
                });
                chipWrap.append(btn);
                return btn;
            });

            if (!emailInput.value && !passInput.value) {
                emailInput.value = DEV_ROLES[0].email;
                passInput.value = DEV_ROLES[0].pass;
            }

            box.append(chipWrap);
            form.parentElement.insertBefore(box, form);
        })
        .catch(() => {});
})();

let pendingChallengeToken = "";

function readCsrfCookie() {
    const parts = document.cookie ? document.cookie.split(";") : [];
    for (const part of parts) {
        const t = part.trim();
        if (t.startsWith("cp_csrf=")) return decodeURIComponent(t.slice("cp_csrf=".length));
    }
    return sessionStorage.getItem("cp_csrf") || "";
}

function persistSafeStaffProfile(data) {
    if (data.csrf_token) {
        sessionStorage.setItem("cp_csrf", data.csrf_token);
    }
    localStorage.setItem("officer", JSON.stringify({
        officer_id: data.officer_id,
        user_id: data.user_id || data.officer_id,
        name: data.name,
        email: data.email,
        role_code: data.role_code,
        department_id: data.department_id,
        department_name: data.department_name,
        is_admin: Boolean(data.is_admin),
        mfa_verified: Boolean(data.mfa_verified)
    }));
}

async function startMfaEnrollment(data) {
    persistSafeStaffProfile(data);
    mfaEnrollSection.style.display = "block";
    message.textContent = "Administrator MFA enrollment required before accessing operations.";
    message.style.color = "var(--warning-ink)";

    const resp = await fetch(`${API_URL}/api/v1/auth/mfa/enroll`, {
        method: "POST",
        credentials: "include",
        headers: { "X-CSRF-Token": readCsrfCookie() }
    });
    const enrollData = await resp.json();
    if (!resp.ok) {
        message.textContent = enrollData.detail || "Unable to initiate MFA enrollment.";
        message.style.color = "var(--danger)";
        return;
    }
    document.getElementById("mfaSecretDisplay").textContent =
        `TOTP Secret: ${enrollData.secret_base32}\nURI: ${enrollData.otpauth_uri}`;
    document.getElementById("mfaRecoveryDisplay").textContent =
        `Backup Codes (save safely): ${(enrollData.recovery_codes || []).join(", ")}`;
}

form.addEventListener("submit", async function(event) {
    event.preventDefault();
    message.textContent = "Authenticating...";
    message.style.color = "var(--link)";
    mfaChallengeSection.style.display = "none";
    mfaEnrollSection.style.display = "none";

    const email = document.getElementById("email").value;
    const password = document.getElementById("password").value;

    try {
        const response = await fetch(`${API_URL}/auth/officer-login`, {
            method: "POST",
            credentials: "include",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password })
        });

        const data = await response.json();

        if (response.status === 403 && data.mfa_required && data.challenge_token) {
            pendingChallengeToken = data.challenge_token;
            mfaChallengeSection.style.display = "block";
            message.textContent = "Enter your TOTP MFA verification code (autofilled on localhost dev).";
            message.style.color = "var(--warning-ink)";
            if (typeof window.__civicDevFillMfa === "function") {
                await window.__civicDevFillMfa(email);
            }
            return;
        }

        if (!response.ok) {
            message.textContent = data.detail || "Officer login failed.";
            message.style.color = "var(--danger)";
            return;
        }

        if (data.mfa_enrollment_required) {
            await startMfaEnrollment(data);
            return;
        }

        persistSafeStaffProfile(data);
        message.textContent = "Login successful!";
        message.style.color = "var(--success)";
        setTimeout(() => { window.location.href = "officer-dashboard.html"; }, 500);
    } catch (error) {
        console.error("Officer login error:", error);
        message.textContent = "Cannot connect to server.";
        message.style.color = "var(--danger)";
    }
});

document.getElementById("submitMfaChallenge").addEventListener("click", async () => {
    const code = document.getElementById("mfaChallengeCode").value.trim();
    const resp = await fetch(`${API_URL}/api/v1/auth/mfa/challenge`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ challenge_token: pendingChallengeToken, totp_code: code })
    });
    const data = await resp.json();
    if (!resp.ok) {
        message.textContent = data.detail || "Invalid MFA code.";
        message.style.color = "var(--danger)";
        return;
    }
    persistSafeStaffProfile(data);
    message.textContent = "MFA verified!";
    message.style.color = "var(--success)";
    setTimeout(() => { window.location.href = "officer-dashboard.html"; }, 400);
});

document.getElementById("submitMfaEnroll").addEventListener("click", async () => {
    const code = document.getElementById("mfaEnrollCode").value.trim();
    const resp = await fetch(`${API_URL}/api/v1/auth/mfa/verify-enrollment`, {
        method: "POST",
        credentials: "include",
        headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": readCsrfCookie()
        },
        body: JSON.stringify({ totp_code: code })
    });
    const data = await resp.json();
    if (!resp.ok) {
        message.textContent = data.detail || "MFA enrollment verification failed.";
        message.style.color = "var(--danger)";
        return;
    }
    if (data.csrf_token) sessionStorage.setItem("cp_csrf", data.csrf_token);
    const stored = JSON.parse(localStorage.getItem("officer") || "{}");
    stored.mfa_verified = true;
    localStorage.setItem("officer", JSON.stringify(stored));
    message.textContent = "MFA enabled! Redirecting...";
    message.style.color = "var(--success)";
    setTimeout(() => { window.location.href = "officer-dashboard.html"; }, 400);
});

document.getElementById("toggleRecoveryBtn").addEventListener("click", () => {
    staffRecoverySection.style.display =
        staffRecoverySection.style.display === "block" ? "none" : "block";
});

document.getElementById("requestStaffRecovery").addEventListener("click", async () => {
    const email = document.getElementById("recoveryEmail").value.trim();
    const resp = await fetch(`${API_URL}/api/v1/auth/recovery/request`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, subject_type: "officer" })
    });
    const data = await resp.json();
    message.textContent = data.message || "Recovery request submitted.";
    message.style.color = "var(--link)";
});

document.getElementById("confirmStaffRecovery").addEventListener("click", async () => {
    const token = document.getElementById("recoveryToken").value.trim();
    const newPassword = document.getElementById("recoveryNewPassword").value;
    const resp = await fetch(`${API_URL}/api/v1/auth/recovery/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token, new_password: newPassword })
    });
    const data = await resp.json();
    message.textContent = data.detail || data.message;
    message.style.color = resp.ok ? "var(--success)" : "var(--danger)";
});
