const _CIVIC_HOST = window.location.hostname === "localhost" ? "localhost" : "127.0.0.1";
const API_URL = `http://${_CIVIC_HOST}:8001`;

function getCivicCsrfToken() {
    const pairs = document.cookie ? document.cookie.split(";") : [];
    for (const part of pairs) {
        const trimmed = part.trim();
        if (trimmed.startsWith("cp_csrf=")) {
            return decodeURIComponent(trimmed.slice("cp_csrf=".length));
        }
    }
    return sessionStorage.getItem("cp_csrf") || "";
}

(function installCookieAndCsrfFetchShim() {
    const nativeFetch = window.fetch.bind(window);
    window.fetch = function civicAuthFetch(resource, init = {}) {
        const url = typeof resource === "string" ? resource : (resource && resource.url) || "";
        if (!url.startsWith(API_URL)) {
            return nativeFetch(resource, init);
        }
        const nextInit = { ...init, credentials: "include" };
        const method = String(nextInit.method || "GET").toUpperCase();
        if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
            const headers = new Headers(nextInit.headers || {});
            const csrf = getCivicCsrfToken();
            if (csrf && !headers.has("X-CSRF-Token")) {
                headers.set("X-CSRF-Token", csrf);
            }
            nextInit.headers = headers;
        }
        return nativeFetch(resource, nextInit);
    };
})();
// Display an uploaded grievance photo
// ========================================
// PROFESSIONAL GRIEVANCE PHOTO PREVIEW
// ========================================

function escapeCivicHTML(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;")
        .replace(/'/g, "&#39;");
}

function buildProtectedMediaUrl(rawPath, apiBaseUrl) {
    const cleanPath = String(rawPath || "")
        .replace(/^\/?uploads\//, "")
        .replace(/^\/+/, "");
    const safeSegments = cleanPath
        .split("/")
        .filter(Boolean)
        .map(seg => encodeURIComponent(seg))
        .join("/");
    return `${apiBaseUrl || API_URL}/uploads/${safeSegments}`;
}

function formatEvidenceBytes(bytes) {
    const num = Number(bytes || 0);
    if (!Number.isFinite(num) || num <= 0) return "";
    if (num < 1024) return `${num} B`;
    if (num < 1024 * 1024) return `${(num / 1024).toFixed(1)} KB`;
    return `${(num / (1024 * 1024)).toFixed(2)} MB`;
}

const CIVIC_SVG_ICONS = {
    pin: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s-6-5.2-6-10a6 6 0 1 1 12 0c0 4.8-6 10-6 10Z"/><circle cx="12" cy="11" r="2.2"/></svg>',
    camera: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h3l2-2h6l2 2h3v12H4z"/><circle cx="12" cy="13" r="3.5"/></svg>',
    mic: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3m-3 0h6"/></svg>',
    video: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="6" width="14" height="12" rx="2"/><path d="m17 10 4-2v8l-4-2z"/></svg>',
    file: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5"/></svg>',
    clip: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m21.44 11.05-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg>',
    bell: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 16h12l-2-3V9a4 4 0 0 0-8 0v4zm4 4h4"/></svg>',
    check: '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12 5 5L20 7"/></svg>',
};

document.addEventListener(
    "error",
    (event) => {
        const target = event.target;
        if (target && target.matches && target.matches(".grievance-photo-preview img[data-hide-card-on-error]")) {
            const card = target.closest(".grievance-photo-card");
            if (card) card.style.display = "none";
        }
    },
    true
);

function buildGrievanceEvidenceHTML(grievance, apiBaseUrl) {
    const base = apiBaseUrl || API_URL;
    const parts = [];

    const hasLat = grievance && grievance.latitude !== null && grievance.latitude !== undefined;
    const hasLon = grievance && grievance.longitude !== null && grievance.longitude !== undefined;
    if (hasLat && hasLon || (grievance && grievance.ward_name_en)) {
        const latNum = Number(grievance.latitude);
        const lonNum = Number(grievance.longitude);
        const coordsOk = hasLat && hasLon && Number.isFinite(latNum) && Number.isFinite(lonNum);
        const wardLabel = grievance.ward_name_en
            ? `Ward ${escapeCivicHTML(grievance.ward_number || "")}: ${escapeCivicHTML(grievance.ward_name_en)}${grievance.ward_name_kn ? ` (${escapeCivicHTML(grievance.ward_name_kn)})` : ""}`
            : "";
        const mapHref = coordsOk
            ? `https://www.openstreetmap.org/?mlat=${encodeURIComponent(latNum.toFixed(6))}&mlon=${encodeURIComponent(lonNum.toFixed(6))}#map=17/${encodeURIComponent(latNum.toFixed(6))}/${encodeURIComponent(lonNum.toFixed(6))}`
            : "";

        parts.push(`
            <section class="grievance-photo-card" data-evidence-section="location">
                <div class="grievance-photo-header">
                    <div class="grievance-photo-icon">${CIVIC_SVG_ICONS.pin}</div>
                    <div class="grievance-photo-heading">
                        <h4>${coordsOk ? "Shared GPS pin" : "Recorded ward"}</h4>
                        <p>${wardLabel || "Ward match pending review"}</p>
                    </div>
                </div>
                <div style="padding:10px 14px;font-size:0.92rem;color:var(--ink);background:var(--surface-2);border-radius:var(--radius-sm);border:1px solid var(--line);display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;">
                    <span>
                        <strong>Location:</strong> ${escapeCivicHTML(grievance.location || "Bengaluru")}
                        ${coordsOk ? `<br><small style="color:var(--muted);">GPS: ${escapeCivicHTML(latNum.toFixed(5))}, ${escapeCivicHTML(lonNum.toFixed(5))}</small>` : ""}
                    </span>
                    ${coordsOk ? `<a href="${mapHref}" target="_blank" rel="noopener noreferrer" style="padding:6px 10px;border-radius:var(--radius-sm);background:var(--forest-deep);color:var(--on-forest);text-decoration:none;font-size:0.82rem;font-weight:600;">Open Map Pin ↗</a>` : ""}
                </div>
            </section>
        `);
    }

    const rawAttachments = Array.isArray(grievance && grievance.attachments)
        ? grievance.attachments
        : [];
    const attachments = rawAttachments.length > 0
        ? rawAttachments
        : (grievance && grievance.image_path
            ? [{
                media_kind: "image",
                storage_path: grievance.image_path,
                mime_type: "image/png",
                exif_stripped: true,
            }]
            : []);

    for (const att of attachments) {
        const kind = String(att.media_kind || "document").toLowerCase();
        const url = buildProtectedMediaUrl(att.storage_path || att.media_url, base);
        const fileName = escapeCivicHTML(att.original_filename || String(att.storage_path || "attachment").split("/").pop());
        const sizeLabel = formatEvidenceBytes(att.byte_size);
        const metaChips = [
            att.mime_type ? escapeCivicHTML(att.mime_type) : "",
            sizeLabel,
            att.exif_stripped ? "EXIF PII Stripped" : "",
        ].filter(Boolean).join(" · ");

        if (kind === "image") {
            const previewUrl = att.thumbnail_url ? `${url}?thumbnail=true` : url;
            parts.push(`
                <section class="grievance-photo-card" data-evidence-kind="image">
                    <div class="grievance-photo-header">
                        <div class="grievance-photo-icon">${CIVIC_SVG_ICONS.camera}</div>
                        <div class="grievance-photo-heading">
                            <h4>${att.stage === "approved_resolution" ? "Approved Resolution Photograph" : "Attached Photograph"}</h4>
                            <p>${metaChips || "Submitted photo evidence"}</p>
                        </div>
                    </div>
                    <button
                        type="button"
                        class="grievance-photo-preview"
                        data-photo-url="${escapeCivicHTML(url)}"
                        aria-label="Enlarge attached grievance photo"
                    >
                        <img src="${escapeCivicHTML(previewUrl)}" alt="Photo evidence: ${fileName}" loading="lazy">
                        <span class="grievance-photo-overlay">
                            <span class="grievance-photo-zoom-icon">⤢</span>
                            <span>Click to enlarge</span>
                        </span>
                    </button>
                    <div class="grievance-photo-footer">
                        <span class="btn-icon">${CIVIC_SVG_ICONS.clip}<span>${fileName}</span></span>
                        <a href="${escapeCivicHTML(url)}" target="_blank" rel="noopener noreferrer" class="grievance-photo-view-label">Open full image ↗</a>
                    </div>
                </section>
            `);
        } else if (kind === "audio") {
            const langBadge = att.transcript_lang
                ? `<span style="display:inline-block;padding:2px 8px;border-radius:var(--radius-pill);font-size:0.75rem;font-weight:600;background:var(--success-bg);color:var(--success-ink);border:1px solid var(--line);">${escapeCivicHTML(String(att.transcript_lang).toUpperCase())}</span>`
                : "";
            const engineBadge = att.transcript_engine
                ? `<span style="display:inline-block;margin-left:6px;padding:2px 8px;border-radius:var(--radius-pill);font-size:0.75rem;background:var(--surface-2);color:var(--link);">${escapeCivicHTML(att.transcript_engine)}</span>`
                : "";
            const transcriptBlock = att.transcript_text
                ? `<div style="margin-top:10px;padding:10px 12px;background:var(--surface-2);border-left:3px solid var(--line);border-radius:var(--radius-sm);font-size:0.92rem;color:var(--ink);">
                        <div style="margin-bottom:4px;font-size:0.78rem;font-weight:600;color:var(--muted);">
                            Voice Transcript ${langBadge}${engineBadge}
                        </div>
                        <div class="wa-voice-transcript-text">${escapeCivicHTML(att.transcript_text)}</div>
                   </div>`
                : `<p style="margin-top:8px;font-size:0.85rem;color:var(--muted);">No spoken transcript captured for this audio file.</p>`;

            parts.push(`
                <section class="grievance-photo-card" data-evidence-kind="audio">
                    <div class="grievance-photo-header">
                        <div class="grievance-photo-icon">${CIVIC_SVG_ICONS.mic}</div>
                        <div class="grievance-photo-heading">
                            <h4>Voice Note Evidence</h4>
                            <p>${metaChips || "Audio voice recording"}</p>
                        </div>
                    </div>
                    <audio controls preload="metadata" style="width:100%;margin-top:6px;" src="${escapeCivicHTML(url)}"></audio>
                    ${transcriptBlock}
                </section>
            `);
        } else if (kind === "video") {
            const videoTranscript = att.transcript_text
                ? `<div style="margin-top:10px;padding:10px 12px;background:var(--surface-2);border-left:3px solid var(--line);border-radius:var(--radius-sm);font-size:0.9rem;">
                        <strong>Video Audio Transcript:</strong> ${escapeCivicHTML(att.transcript_text)}
                   </div>`
                : "";
            parts.push(`
                <section class="grievance-photo-card" data-evidence-kind="video">
                    <div class="grievance-photo-header">
                        <div class="grievance-photo-icon">${CIVIC_SVG_ICONS.video}</div>
                        <div class="grievance-photo-heading">
                            <h4>Video Evidence</h4>
                            <p>${metaChips || "Submitted civic video"}</p>
                        </div>
                    </div>
                    <video controls preload="metadata" style="width:100%;max-height:320px;border-radius:var(--radius-sm);background:var(--forest-deep);margin-top:6px;" src="${escapeCivicHTML(url)}"></video>
                    ${videoTranscript}
                    <div class="grievance-photo-footer" style="margin-top:8px;">
                        <span class="btn-icon">${CIVIC_SVG_ICONS.video}<span>${fileName}</span></span>
                        <a href="${escapeCivicHTML(url)}" target="_blank" rel="noopener noreferrer" class="grievance-photo-view-label">Download video ↗</a>
                    </div>
                </section>
            `);
        } else {
            parts.push(`
                <section class="grievance-photo-card" data-evidence-kind="document">
                    <div class="grievance-photo-header">
                        <div class="grievance-photo-icon">${CIVIC_SVG_ICONS.file}</div>
                        <div class="grievance-photo-heading">
                            <h4>Supporting Document</h4>
                            <p>${metaChips || "Uploaded supporting document"}</p>
                        </div>
                    </div>
                    <div class="grievance-photo-footer">
                        <span class="btn-icon">${CIVIC_SVG_ICONS.clip}<span>${fileName}</span></span>
                        <a href="${escapeCivicHTML(url)}" target="_blank" rel="noopener noreferrer" class="grievance-photo-view-label">View / Download ↗</a>
                    </div>
                </section>
            `);
        }
    }

    if (parts.length === 0) {
        return `<p style="color:var(--muted);font-size:0.9rem;">No photographs, voice notes, videos, or documents attached.</p>`;
    }
    return `<div class="grievance-evidence-stack" style="display:flex;flex-direction:column;gap:14px;">${parts.join("")}</div>`;
}

window.buildGrievanceEvidenceHTML = buildGrievanceEvidenceHTML;

function grievanceImageHTML(imagePath) {
    if (!imagePath) {
        return "";
    }

    const imageURL = buildProtectedMediaUrl(imagePath, API_URL);
    const safeUrl = escapeCivicHTML(imageURL);

    return `
        <section class="grievance-photo-card">
            <div class="grievance-photo-header">
                <div class="grievance-photo-icon">${CIVIC_SVG_ICONS.camera}</div>

                <div class="grievance-photo-heading">
                    <h4>Attached Photo</h4>
                    <p>Photo submitted with this grievance</p>
                </div>
            </div>

            <button
                type="button"
                class="grievance-photo-preview"
                data-photo-url="${safeUrl}"
                aria-label="Enlarge attached grievance photo"
            >
                <img
                    src="${safeUrl}"
                    alt="Photo attached to grievance"
                    loading="lazy"
                    data-hide-card-on-error="true"
                >

                <span class="grievance-photo-overlay">
                    <span class="grievance-photo-zoom-icon">⤢</span>
                    <span>Click to enlarge</span>
                </span>
            </button>

            <div class="grievance-photo-footer">
                <span class="btn-icon">${CIVIC_SVG_ICONS.clip}<span>Grievance attachment</span></span>
                <span class="grievance-photo-view-label">View photo ↗</span>
            </div>
        </section>
    `;
}
// ========================================

// CITIZEN REGISTRATION

// ========================================



const registerForm =

    document.getElementById("registerForm");





if (registerForm) {



    registerForm.addEventListener(

        "submit",

        async function (event) {



            // IMPORTANT:

            // Stop the browser from refreshing

            // the registration page.



            event.preventDefault();





            // Get form values



            const name =

                document.getElementById(

                    "registerName"

                ).value.trim();





            const email =

                document.getElementById(

                    "registerEmail"

                ).value.trim();





            const phone =

                document.getElementById(

                    "registerPhone"

                ).value.trim();





            const password =

                document.getElementById(

                    "registerPassword"

                ).value;





            const message =

                document.getElementById(

                    "registerMessage"

                );





            // Show message



            message.textContent =

                "Creating your account...";



            message.style.color =

                "var(--link)";





            try {



                // Send registration request

                // to FastAPI backend



                const response =

                    await fetch(

                        `${API_URL}/auth/register`,

                        {

                            method: "POST",



                            headers: {

                                "Content-Type":

                                    "application/json"

                            },



                            body: JSON.stringify({



                                name: name,



                                email: email,



                                phone: phone,



                                password: password



                            })



                        }

                    );





                const data =

                    await response.json();





                // Successful registration



                if (response.ok) {




                    message.textContent =

                        "Registration successful! Redirecting to login...";



                    message.style.color =

                        "var(--success)";





                    // Clear form



                    registerForm.reset();





                    // Send citizen to login page



                    setTimeout(

                        function () {



                            window.location.href =

                                "login.html";



                        },

                        1500

                    );





                } else {



                    // Backend returned an error



                    message.textContent =

                        data.detail ||

                        "Registration failed.";



                    message.style.color =

                        "var(--danger)";



                }





            } catch (error) {



                console.error(

                    "Registration error:",

                    error

                );





                message.textContent =

                    "Cannot connect to server.";



                message.style.color =

                    "var(--danger)";



            }



        }

    );



}





// ========================================

// LOGIN

// ========================================



const loginForm = document.getElementById("loginForm");



if (loginForm) {



    loginForm.addEventListener("submit", async function (event) {



        event.preventDefault();



        const email =

            document.getElementById("loginEmail").value;



        const password =

            document.getElementById("loginPassword").value;



        const message =

            document.getElementById("loginMessage");



        message.textContent = "Logging in...";



        try {



            const response = await fetch(

                `${API_URL}/auth/login`,

                {

                    method: "POST",



                    headers: {

                        "Content-Type": "application/json"

                    },



                    body: JSON.stringify({

                        email: email,

                        password: password

                    })

                }

            );



            const data = await response.json();



            if (response.ok) {

                message.textContent = "Login successful!";
                if (data.csrf_token) {
                    sessionStorage.setItem("cp_csrf", data.csrf_token);
                }

                localStorage.setItem(
                    "citizen",
                    JSON.stringify({
                        citizen_id: data.citizen_id,
                        user_id: data.user_id,
                        name: data.name,
                        email: data.email,
                        phone: data.phone,
                        role_code: data.role_code || "citizen"
                    })
                );

                setTimeout(function () {

                    window.location.href =

                        "dashboard.html";

                }, 1000);

            } else {



                message.textContent =

                    data.detail ||

                    "Invalid email or password.";



            }



        } catch (error) {



            console.error(error);



            message.textContent =

                "Cannot connect to server.";



        }



    });



}





// ========================================

// CITIZEN DASHBOARD / NAVIGATION

// ========================================



const logoutButton =
    document.getElementById("logoutButton");

// Enforce real session guard on authenticated Citizen Portal pages
(function enforceCitizenAuthGuard() {
    const isCitizenPage =
        document.body &&
        document.body.classList.contains("civic-workspace") &&
        !document.body.classList.contains("staff");
    if (!isCitizenPage) return;

    const stored = localStorage.getItem("citizen");
    if (!stored) {
        window.location.replace("login.html");
        return;
    }

    // Verify live cookie session in background so expired cookies redirect cleanly
    fetch(`${API_URL}/api/v1/auth/me`, { cache: "no-store" })
        .then(async (res) => {
            if (res.status === 401 || res.status === 403) {
                localStorage.removeItem("citizen");
                sessionStorage.removeItem("cp_csrf");
                window.location.replace("login.html");
                return;
            }
            if (res.ok) {
                const me = await res.json();
                if (me && me.user_id && me.subject_type === "citizen") {
                    const merged = {
                        ...JSON.parse(stored),
                        citizen_id: me.user_id,
                        user_id: me.user_id,
                        name: me.name || JSON.parse(stored).name,
                        email: me.email || JSON.parse(stored).email,
                    };
                    localStorage.setItem("citizen", JSON.stringify(merged));
                }
            }
        })
        .catch(() => {
            // Keep UI responsive during transient network disconnects
        });
})();



if (logoutButton) {



    const citizenData =

        localStorage.getItem("citizen");



    if (citizenData) {



        const citizen =

            JSON.parse(citizenData);



        const welcomeName =

            document.getElementById("welcomeName");



        if (welcomeName) {



            const name =

                citizen.name ||

                citizen.full_name ||

                citizen.email ||

                "Citizen";



            welcomeName.textContent =

                "Welcome, " + name;



        }



    }





    logoutButton.addEventListener(

        "click",

        async function () {

            try {
                await fetch(`${API_URL}/api/v1/auth/logout`, { method: "POST" });
            } catch (_err) {
                // Best-effort server revocation even when offline
            }

            localStorage.removeItem("citizen");
            sessionStorage.removeItem("cp_csrf");

            window.location.href =

                "login.html";

        }

    );



}





// ========================================

// SUBMIT GRIEVANCE
// ========================================

const grievanceForm = document.getElementById("grievanceForm");

const titleInput = document.getElementById("grievanceTitle");
const descriptionInput = document.getElementById("grievanceDescription");
const reportAssistant = document.getElementById("reportAssistant");
const assistantState = document.getElementById("assistantState");
const assistantResult = document.getElementById("assistantResult");
let assistantTimer;
let assistantRequest;
let categorySuggestion;

async function classifyReport(title, description, signal) {
    const response = await fetch(API_URL + "/ai/classify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ complaint_text: title + "\n" + description }),
        signal,
    });
    if (!response.ok) throw new Error("Category suggestion unavailable");
    const body = await response.json();
    const result = body.result || body;
    if (!result.predicted_category) throw new Error("Category suggestion unavailable");
    return result;
}

async function reviewReportDraft() {
    assistantRequest?.abort();
    const title = titleInput.value.trim();
    const description = descriptionInput.value.trim();
    if (!title || !description) {
        assistantState.textContent = "Needs details";
        assistantResult.textContent = "Add a title and description to get a suggestion.";
        return;
    }
    const controller = new AbortController();
    assistantRequest = controller;
    assistantState.textContent = "Checking";
    assistantResult.textContent = "Checking the category…";
    try {
        const result = await classifyReport(title, description, controller.signal);
        if (controller.signal.aborted) return;
        categorySuggestion = { title, description, category: result.predicted_category };
        assistantState.textContent = "Suggestion ready";
        assistantResult.textContent = "Suggested category · " +
            (result.category_name || result.predicted_category.replaceAll("_", " "));
    } catch {
        if (controller.signal.aborted) return;
        assistantState.textContent = "Unavailable";
        assistantResult.textContent = "Category suggestions are unavailable. You can continue and staff can review the category.";
    }
}

if (reportAssistant) {
    document.getElementById("reviewReportDraft").addEventListener("click", () => {
        clearTimeout(assistantTimer);
        void reviewReportDraft();
    });
    for (const field of [titleInput, descriptionInput]) {
        field.addEventListener("input", () => {
            assistantRequest?.abort();
            clearTimeout(assistantTimer);
            categorySuggestion = null;
            assistantState.textContent = "Optional";
            assistantResult.textContent = "";
            if (reportAssistant.open) assistantTimer = setTimeout(reviewReportDraft, 650);
        });
    }
    reportAssistant.addEventListener("toggle", () => {
        clearTimeout(assistantTimer);
        if (!reportAssistant.open) {
            assistantRequest?.abort();
            if (assistantState.textContent === "Checking") {
                assistantState.textContent = "Optional";
                assistantResult.textContent = "";
            }
        }
    });
}

if (grievanceForm) {
    grievanceForm.addEventListener("submit", async function (event) {
        event.preventDefault();

        const title = document.getElementById("grievanceTitle").value.trim();
        let category = "";
        const location = document.getElementById("grievanceLocation").value.trim();
        const description = document.getElementById("grievanceDescription").value.trim();
        const message = document.getElementById("grievanceMessage");
        const citizenData = localStorage.getItem("citizen");

        if (!citizenData) {
            message.textContent = "Please login before submitting a grievance.";
            message.style.color = "var(--danger)";
            return;
        }

        const citizen = JSON.parse(citizenData);
        
        // Reuse a suggestion only when it matches the current report.
        if (categorySuggestion?.title === title && categorySuggestion.description === description) {
            category = categorySuggestion.category;
        } else {
            message.textContent = "Checking the category…";
            try {
                category = (await classifyReport(title, description)).predicted_category;
            } catch {
                category = "other";
            }
        }

        const formData = new FormData();
        formData.append("citizen_id", String(citizen.citizen_id));
        formData.append("title", title);
        formData.append("category", category);
        formData.append("location", location);
        formData.append("description", description);

        const selectedImage = document.getElementById("grievanceImage")?.files?.[0];
        if (selectedImage) {
            formData.append("image", selectedImage);
        }

        message.textContent = "Submitting grievance...";
        message.style.color = "inherit";

        try {
            const response = await fetch(`${API_URL}/grievances/submit`, {
                method: "POST",
                body: formData
            });

            const data = await response.json();

           if (response.ok) {
    const priority = data.priority || "Pending";
    const reason = data.priority_reason || "Priority assessment completed.";

    message.innerHTML = `
        <strong>Grievance submitted successfully!</strong><br>
        Grievance ID: ${data.grievance_id}<br><br>
        Your Complaint Priority:
        <strong>${priority.toUpperCase()}</strong><br>
        ${reason}
    `;

    message.style.color = "var(--success)";
    grievanceForm.reset();

    const previewContainer = document.getElementById("imagePreviewContainer");
    if (previewContainer) previewContainer.style.display = "none";

} else {
    message.textContent = data.detail || "Failed to submit grievance.";
    message.style.color = "var(--danger)";
}
        } catch (error) {
            console.error("Error submitting grievance:", error);
            message.textContent = "Cannot connect to server.";
            message.style.color = "var(--danger)";
        }
    });
}


// MY GRIEVANCES

// ========================================



const grievancesContainer =

    document.getElementById(

        "grievancesContainer"

    );





if (grievancesContainer) {



    loadMyGrievances();



}





async function loadMyGrievances() {



    const loadingMessage =

        document.getElementById(

            "grievancesLoading"

        );



    const noGrievances =

        document.getElementById(

            "noGrievances"

        );





    // Get logged-in citizen



    const citizenData =

        localStorage.getItem("citizen");





    if (!citizenData) {



        loadingMessage.textContent =

            "Please login to view your grievances.";



        return;



    }





    const citizen =

        JSON.parse(citizenData);





    try {



        const response = await fetch(

            `${API_URL}/grievances/my/${citizen.citizen_id}`

        );





        const data =

            await response.json();





        if (!response.ok) {



            loadingMessage.textContent =

                data.detail ||

                "Unable to load grievances.";



            return;



        }





        // Hide loading message



        loadingMessage.style.display =

            "none";





        // If there are no grievances



        if (

            !data.grievances ||

            data.grievances.length === 0

        ) {



            noGrievances.style.display =

                "block";



            return;



        }





        // Display every grievance



        data.grievances.forEach(

            function (grievance) {



                const card =

                    document.createElement("div");



                card.className =

                    "grievance-card";





                // Format date



                const date =

                    grievance.created_at

                        ? new Date(

                            grievance.created_at

                          ).toLocaleDateString(

                            "en-IN",

                            {

                                day: "2-digit",

                                month: "short",

                                year: "numeric"

                            }

                          )

                        : "Not available";





                card.innerHTML = `



                    <div class="grievance-card-header">



                        <div>



                            <h3>

                                ${grievance.title}

                            </h3>



                            <span class="grievance-id">

                                Grievance ID:

                                #${grievance.grievance_id}

                            </span>



                        </div>





                        <span class="status-badge" data-status="${escapeCivicHTML(grievance.status || "Submitted")}">

                            ${grievance.status || "Submitted"}

                        </span>



                    </div>





                    <div class="grievance-info">



                        <div class="info-item">



                            <span class="info-label">

                                Category

                            </span>



                            <span class="info-value">

                                ${grievance.category || "Not specified"}

                            </span>



                        </div>





                        <div class="info-item">



                            <span class="info-label">

                                Location

                            </span>



                            <span class="info-value">

                                ${grievance.location || "Not specified"}

                            </span>



                        </div>





                        <div class="info-item">



                            <span class="info-label">

                                Submitted On

                            </span>



                            <span class="info-value">

                                ${date}

                            </span>



                        </div>



                    </div>




                  ${grievanceImageHTML(grievance.image_path)}
                    <div class="grievance-description">



                        <strong>

                            Description

                        </strong>



                        ${grievance.description}



                    </div>

                    <a

                     href="track-grievance.html?id=${grievance.grievance_id}"

                     class="track-button"

                    >

                     Track Status →

                    </a>



                `;





                grievancesContainer.appendChild(

                    card

                );



            }

        );



    } catch (error) {



        console.error(

            "Error loading grievances:",

            error

        );



        loadingMessage.textContent =

            "Unable to connect to the server.";



    }



}

// ========================================

// CITIZEN DASHBOARD STATISTICS

// ========================================



const totalGrievancesElement =

    document.getElementById("totalGrievances");



const pendingGrievancesElement =

    document.getElementById("pendingGrievances");



const resolvedGrievancesElement =

    document.getElementById("resolvedGrievances");



const notificationsElement =

    document.getElementById("notifications");





// Only run this code on the dashboard page



if (

    totalGrievancesElement &&

    pendingGrievancesElement &&

    resolvedGrievancesElement &&

    notificationsElement

) {



    loadDashboardStats();



}





async function loadDashboardStats() {



    // Get logged-in citizen



    const citizenData =

        localStorage.getItem("citizen");





    if (!citizenData) {



        console.log(

            "No logged-in citizen found."

        );



        return;



    }





    const citizen =

        JSON.parse(citizenData);





    try {



        // Call backend dashboard API



        const response = await fetch(

            `${API_URL}/grievances/stats/${citizen.citizen_id}`

        );





        const data =

            await response.json();





        // Check whether API request was successful



        if (!response.ok) {



            console.error(

                "Unable to load dashboard statistics:",

                data.detail

            );



            return;



        }





        // Update Total Grievances



        totalGrievancesElement.textContent =

            data.total_grievances;





        // Update Pending Grievances



        pendingGrievancesElement.textContent =

            data.pending;





        // Update Resolved Grievances



        resolvedGrievancesElement.textContent =

            data.resolved;





        // Update Notifications



        notificationsElement.textContent =

            data.notifications;





    } catch (error) {



        console.error(

            "Error loading dashboard statistics:",

            error

        );



    }



}

// ========================================

// RECENT GRIEVANCES ON DASHBOARD

// ========================================



const recentGrievancesContainer =

    document.getElementById(

        "recentGrievancesContainer"

    );



const recentGrievancesLoading =

    document.getElementById(

        "recentGrievancesLoading"

    );



const recentNoGrievances =

    document.getElementById(

        "recentNoGrievances"

    );





// Only run on dashboard page



if (

    recentGrievancesContainer &&

    recentGrievancesLoading &&

    recentNoGrievances

) {



    loadRecentGrievances();



}





async function loadRecentGrievances() {



    const citizenData =

        localStorage.getItem("citizen");





    // Check whether citizen is logged in



    if (!citizenData) {



        recentGrievancesLoading.textContent =

            "Please login to view your grievances.";



        return;



    }





    const citizen =

        JSON.parse(citizenData);





    try {



        // Get citizen's grievances



        const response = await fetch(

            `${API_URL}/grievances/my/${citizen.citizen_id}`

        );





        const data =

            await response.json();





        if (!response.ok) {



            recentGrievancesLoading.textContent =

                data.detail ||

                "Unable to load recent grievances.";



            return;



        }





        // Hide loading message



        recentGrievancesLoading.style.display =

            "none";





        const grievances =

            data.grievances || [];





        // If there are no grievances



        if (grievances.length === 0) {



            recentNoGrievances.style.display =

                "block";



            return;



        }





        // Show only the latest 3 grievances



        const recentGrievances =

            grievances.slice(0, 3);





        recentGrievances.forEach(

            function (grievance) {



                const card =

                    document.createElement("div");



                card.className =

                    "recent-grievance-card";





                // Format date



                const date =

                    grievance.created_at

                        ? new Date(

                            grievance.created_at

                          ).toLocaleDateString(

                            "en-IN",

                            {

                                day: "2-digit",

                                month: "short",

                                year: "numeric"

                            }

                          )

                        : "Not available";





                card.innerHTML = `



                    <div class="recent-grievance-header">



                        <div>



                            <h3>

                                ${grievance.title}

                            </h3>



                            <span class="recent-grievance-id">

                                Grievance ID:

                                #${grievance.grievance_id}

                            </span>



                        </div>





                        <span class="recent-status" data-status="${escapeCivicHTML(grievance.status || "Submitted")}">

                            ${grievance.status || "Submitted"}

                        </span>



                    </div>





                    <div class="recent-grievance-details">



                        <div>



                            <span class="recent-label">

                                Category

                            </span>



                            <span class="recent-value">

                                ${grievance.category || "Not specified"}

                            </span>



                        </div>





                        <div>



                            <span class="recent-label">

                                Location

                            </span>



                            <span class="recent-value">

                                ${grievance.location || "Not specified"}

                            </span>



                        </div>





                        <div>



                            <span class="recent-label">

                                Submitted

                            </span>



                            <span class="recent-value">

                                ${date}

                            </span>



                        </div>



                    </div>





                    <div class="recent-description">



                        ${grievance.description}



                    </div>





                    <a 

                      href="track-grievance.html?id=${grievance.grievance_id}" 

                     class="recent-track-link" 

>

                        Track Status →

                    </a>



                `;





                recentGrievancesContainer.appendChild(

                    card

                );



            }

        );





    } catch (error) {



        console.error(

            "Error loading recent grievances:",

            error

        );



        recentGrievancesLoading.textContent =

            "Unable to connect to the server.";



    }



}

// ========================================

// TRACK GRIEVANCE PAGE

// ========================================



const trackingContent =

    document.getElementById("trackingContent");



const trackingLoading =

    document.getElementById("trackingLoading");



const trackingError =

    document.getElementById("trackingError");





if (

    trackingContent &&

    trackingLoading &&

    trackingError

) {



    loadTrackedGrievance();



}





async function loadTrackedGrievance() {



    // Get logged-in citizen



    const citizenData =

        localStorage.getItem("citizen");





    if (!citizenData) {



        trackingLoading.style.display =

            "none";



        trackingError.textContent =

            "Please login to track your grievance.";



        trackingError.style.display =

            "block";



        return;



    }





    const citizen =

        JSON.parse(citizenData);









    const urlParams = new URLSearchParams(window.location.search);
    let grievanceId = urlParams.get("id");
    const lookupForm = document.getElementById("trackingLookupForm");
    const lookupInput = document.getElementById("trackingLookupInput");
    const quickList = document.getElementById("trackingQuickList");

    let citizenGrievances = [];
    try {
        const listRes = await fetch(`${API_URL}/api/v1/grievances`);
        if (listRes.ok) {
            const listJson = await listRes.json();
            citizenGrievances = Array.isArray(listJson)
                ? listJson
                : (listJson.grievances || listJson.items || []);
        }
    } catch (_err) {
        citizenGrievances = [];
    }

    if (quickList && citizenGrievances.length > 0) {
        quickList.replaceChildren();
        citizenGrievances.slice(0, 8).forEach((item) => {
            const pill = document.createElement("a");
            pill.className = "tracking-quick-pill";
            pill.href = `track-grievance.html?id=${encodeURIComponent(item.grievance_id)}`;
            const code = item.tracking_code || `#${item.grievance_id}`;
            const titleShort = String(item.title || "").slice(0, 34);
            pill.textContent = `${code} · ${titleShort}${String(item.title || "").length > 34 ? "…" : ""}`;
            if (grievanceId && String(item.grievance_id) === String(grievanceId)) {
                pill.setAttribute("aria-current", "true");
            }
            quickList.append(pill);
        });
    }

    if (lookupForm && lookupInput) {
        lookupForm.addEventListener("submit", (event) => {
            event.preventDefault();
            const raw = lookupInput.value.trim();
            if (!raw) return;
            const upper = raw.toUpperCase();
            const matched = citizenGrievances.find(
                (item) =>
                    String(item.grievance_id) === raw.replace(/^#/, "") ||
                    String(item.tracking_code || "").toUpperCase() === upper
            );
            const targetId = matched
                ? matched.grievance_id
                : raw.replace(/^#/, "").replace(/^CP-BLR-\d{4}-0*/i, "");
            if (targetId && /^\d+$/.test(String(targetId))) {
                window.location.href = `track-grievance.html?id=${encodeURIComponent(targetId)}`;
            } else {
                trackingError.textContent = `No grievance matched "${raw}". Enter a numeric ID or select one above.`;
                trackingError.style.display = "block";
            }
        });
    }

    if (!grievanceId) {
        if (citizenGrievances.length > 0) {
            grievanceId = String(citizenGrievances[0].grievance_id);
            const activePill = quickList && quickList.firstElementChild;
            if (activePill) activePill.setAttribute("aria-current", "true");
        } else {
            trackingLoading.style.display = "none";
            trackingError.style.display = "none";
            trackingContent.style.display = "none";
            const emptyMsg = document.createElement("div");
            emptyMsg.className = "tracking-message";
            emptyMsg.innerHTML =
                'You have not submitted any grievances yet. <a href="submit-grievance.html" style="font-weight:700;margin-left:6px;">Submit your first grievance →</a>';
            trackingLoading.parentElement.insertBefore(emptyMsg, trackingLoading.nextSibling);
            return;
        }
    }

    if (lookupInput && grievanceId) {
        lookupInput.value = grievanceId;
    }





    try {



        const response = await fetch(

            `${API_URL}/grievances/track/${grievanceId}`

        );





        const grievance =

            await response.json();





        if (!response.ok) {



            trackingLoading.style.display =

                "none";



            trackingError.textContent =

                grievance.detail ||

                "Unable to load grievance.";



            trackingError.style.display =

                "block";



            return;



        }





        // Security check:

        // Make sure this grievance belongs

        // to the logged-in citizen.



        if (

            grievance.citizen_id !==

            citizen.citizen_id

        ) {



            trackingLoading.style.display =

                "none";



            trackingError.textContent =

                "You are not authorized to view this grievance.";



            trackingError.style.display =

                "block";



            return;



        }





        // Hide loading



        trackingLoading.style.display =

            "none";





        // Show content



        trackingContent.style.display =

            "block";





        // Fill grievance details



        document.getElementById(

            "trackingTitle"

        ).textContent =

            grievance.title;





        document.getElementById(

            "trackingId"

        ).textContent =

            grievance.tracking_code
                ? `${grievance.tracking_code} (#${grievance.grievance_id})`
                : ("#" + grievance.grievance_id);





        document.getElementById(

            "trackingCategory"

        ).textContent =

            grievance.category ||

            "Not specified";





        document.getElementById(

            "trackingLocation"

        ).textContent =

            grievance.location ||

            "Not specified";





        document.getElementById(

            "trackingPriority"

        ).textContent =

            grievance.priority ||

            "Medium";





        document.getElementById(

            "trackingDescription"

        ).textContent =

            grievance.description;
            // Display the attached grievance photo
const trackingPhotoContainer = document.getElementById(
    "trackingPhotoContainer"
);

if (trackingPhotoContainer) {
    trackingPhotoContainer.innerHTML = buildGrievanceEvidenceHTML(
        grievance,
        API_URL
    );
}





        const trackingStatus = document.getElementById("trackingStatus");
        trackingStatus.dataset.status = grievance.status || "Submitted";
        trackingStatus.textContent = trackingStatus.dataset.status;

        // Update timeline



        updateTimeline(

            grievance.status ||

            "Submitted"

        );





    } catch (error) {



        console.error(

            "Error loading tracked grievance:",

            error

        );





        trackingLoading.style.display =

            "none";





        trackingError.textContent =

            "Unable to connect to the server.";





        trackingError.style.display =

            "block";



    }



}





// ========================================

// UPDATE STATUS TIMELINE

// ========================================
function updateTimeline(currentStatus) {

    const steps = document.querySelectorAll(".timeline-step");
    const lines = document.querySelectorAll(".timeline-line");

    const statuses = [
        "Submitted",
        "Under Review",
        "Assigned",
        "In Progress",
        "Resolved"
    ];

    const rejected = currentStatus === "Rejected";

    // Find the current timeline position
    let currentIndex = statuses.indexOf(currentStatus);

    if (rejected) {
        currentIndex = 3;
    }

    if (currentIndex === -1) {
        currentIndex = 0;
    }

    // Update timeline steps
    steps.forEach(function (step, index) {

        step.classList.remove("active", "completed");

        // Hide Resolved when the grievance is Rejected
        if (rejected && step.dataset.status === "Resolved") {
            step.style.display = "none";
        } else {
            step.style.display = "flex";
        }

        if (rejected && index <= 3) {
            step.classList.add("completed");
        } else if (!rejected && index < currentIndex) {
            step.classList.add("completed");
        } else if (!rejected && index === currentIndex) {
            step.classList.add("active");
        }

    });

    // Update timeline connecting lines
    lines.forEach(function (line, index) {

        line.classList.remove("completed");

        if (rejected && index === 3) {
            line.style.display = "none";
        } else {
            line.style.display = "block";
        }

        if (index < currentIndex) {
            line.classList.add("completed");
        }

    });

    // Display rejection message
    const timelineCard = document.querySelector(".timeline-card");

    let rejectionMessage =
        document.getElementById("trackingRejectionMessage");

    if (rejected) {

        if (!rejectionMessage) {

            rejectionMessage = document.createElement("p");

            rejectionMessage.id = "trackingRejectionMessage";

            rejectionMessage.style.color = "var(--danger-ink)";
            rejectionMessage.style.fontWeight = "600";
            rejectionMessage.style.marginTop = "15px";

            timelineCard.appendChild(rejectionMessage);

        }

        rejectionMessage.textContent =
            "This grievance has been rejected. Please contact the concerned department for further information.";

    } else if (rejectionMessage) {

        rejectionMessage.remove();

    }

}



// ========================================

// NOTIFICATIONS PAGE

// ========================================



const notificationsContainer =

    document.getElementById("notificationsContainer");



const notificationsLoading =

    document.getElementById("notificationsLoading");



const noNotifications =

    document.getElementById("noNotifications");





// Only run this code on Notifications page



if (

    notificationsContainer &&

    notificationsLoading &&

    noNotifications

) {



    loadNotifications();



}





async function loadNotifications() {



    const citizenData =

        localStorage.getItem("citizen");





    if (!citizenData) {



        notificationsLoading.textContent =

            "Please login to view notifications.";



        return;



    }





    const citizen =

        JSON.parse(citizenData);





    try {



        const response =

            await fetch(

                `${API_URL}/grievances/notifications/${citizen.citizen_id}`

            );





        const data =

            await response.json();





        notificationsLoading.style.display =

            "none";





        if (!response.ok) {



            notificationsLoading.style.display =

                "block";



            notificationsLoading.textContent =

                data.detail ||

                "Unable to load notifications.";



            return;



        }





        if (

            !data.notifications ||

            data.notifications.length === 0

        ) {



            noNotifications.style.display =

                "block";



            return;



        }





        // Clear old notifications



        notificationsContainer.innerHTML = "";





        // Display notifications



        data.notifications.forEach(

            function (notification) {



                const notificationCard =

                    document.createElement("div");





                notificationCard.className =

                    "notification-card";





                // Add unread class



                if (

                    Number(notification.is_read) === 0

                ) {



                    notificationCard.classList.add(

                        "unread"

                    );



                }





                notificationCard.innerHTML = `



                    <div class="notification-icon">

                        ${

                            Number(notification.is_read) === 0

                                ? CIVIC_SVG_ICONS.bell

                                : CIVIC_SVG_ICONS.check

                        }

                    </div>



                    <div class="notification-content">



                        <h3>

                            ${notification.title}

                        </h3>



                        <p>

                            ${notification.message}

                        </p>



                        <span class="notification-date">

                            ${new Date(

                                notification.created_at

                            ).toLocaleString()}

                        </span>



                        ${

                            Number(notification.is_read) === 0

                                ? `

                                    <span class="notification-status">

                                        Unread

                                    </span>

                                  `

                                : `

                                    <span class="notification-status read">

                                        Read

                                    </span>

                                  `

                        }



                    </div>



                `;





                // Clicking unread notification



                notificationCard.addEventListener(

                    "click",

                    function () {



                        if (

                            Number(notification.is_read) === 1

                        ) {



                            return;



                        }





                        markNotificationAsRead(

                            notification.notification_id,

                            notificationCard,

                            notification

                        );



                    }

                );





                notificationsContainer.appendChild(

                    notificationCard

                );



            }

        );





    } catch (error) {



        console.error(

            "Error loading notifications:",

            error

        );





        notificationsLoading.style.display =

            "block";





        notificationsLoading.textContent =

            "Unable to connect to the server.";



    }



}





// ========================================

// MARK NOTIFICATION AS READ

// ========================================



async function markNotificationAsRead(

    notificationId,

    notificationCard,

    notification

) {



    try {



        const response =

            await fetch(

                `${API_URL}/grievances/notifications/read/${notificationId}`,

                {

                    method: "PUT"

                }

            );





        const data =

            await response.json();





        if (!response.ok) {



            console.error(

                "Unable to mark notification as read:",

                data

            );



            return;



        }





        // Update notification locally



        notification.is_read = 1;





        // Remove unread styling



        notificationCard.classList.remove(

            "unread"

        );





        // Change icon



        const icon =

            notificationCard.querySelector(

                ".notification-icon"

            );





        if (icon) {



            icon.textContent = "✓";



        }





        // Change status



        const status =

            notificationCard.querySelector(

                ".notification-status"

            );





        if (status) {



            status.textContent = "Read";



            status.classList.add("read");



        }





        // Update dashboard notification count



        updateDashboardNotificationCount();





    } catch (error) {



        console.error(

            "Error marking notification as read:",

            error

        );



    }



}





// ========================================

// UPDATE DASHBOARD NOTIFICATION COUNT

// ========================================



async function updateDashboardNotificationCount() {



    const dashboardNotificationElement =

        document.getElementById(

            "notifications"

        );





    if (!dashboardNotificationElement) {



        return;



    }





    const citizenData =

        localStorage.getItem("citizen");





    if (!citizenData) {



        return;



    }





    const citizen =

        JSON.parse(citizenData);





    try {



        const response =

            await fetch(

                `${API_URL}/grievances/notifications/${citizen.citizen_id}`

            );





        const data =

            await response.json();





        if (!response.ok) {



            return;



        }





        // Count unread notifications



        const unreadCount =

            data.notifications.filter(

                function (notification) {



                    return Number(

                        notification.is_read

                    ) === 0;



                }

            ).length;





        dashboardNotificationElement.textContent =

            unreadCount;





    } catch (error) {



        console.error(

            "Error updating notification count:",

            error

        );



    }



}



// =========================================================

// PHOTO GPS / EXIF LOCATION DETECTION

// =========================================================



const grievanceImage =

    document.getElementById("grievanceImage");



const imagePreviewContainer =

    document.getElementById("imagePreviewContainer");



const imagePreview =

    document.getElementById("imagePreview");



const removeImageButton =

    document.getElementById("removeImageButton");



const grievanceLocation =

    document.getElementById("grievanceLocation");



const locationMessage =

    document.getElementById("locationMessage");





if (grievanceImage) {



    grievanceImage.addEventListener(

        "change",

        async function () {



            const file =

                grievanceImage.files[0];



            if (!file) {

                return;

            }





            // =============================================

            // SHOW PHOTO PREVIEW

            // =============================================



            const imageURL =

                URL.createObjectURL(file);



            if (imagePreview) {



                imagePreview.src =

                    imageURL;



            }



            if (imagePreviewContainer) {



                imagePreviewContainer.style.display =

                    "block";



            }





            // =============================================

            // SHOW INITIAL MESSAGE

            // =============================================



            if (locationMessage) {



                locationMessage.textContent =

                    "Checking photo for GPS location…";



                locationMessage.style.color =

                    "var(--muted)";



            }





            // =============================================

            // CHECK EXIF LIBRARY

            // =============================================



            if (

                typeof exifr ===

                "undefined"

            ) {



                console.error(

                    "EXIF library not loaded."

                );



                if (locationMessage) {



                    locationMessage.textContent =

                        "Photo location detection is unavailable.";



                    locationMessage.style.color =

                        "var(--warning-ink)";



                }



                return;



            }





            try {



                console.log(

                    "Checking photo:",

                    file.name

                );





                // =============================================

                // READ GPS

                // =============================================



                const gps =

                    await exifr.gps(file);





                console.log(

                    "GPS RESULT:",

                    gps

                );





                // =============================================

                // GPS FOUND

                // =============================================



                if (

                    gps &&

                    gps.latitude !== undefined &&

                    gps.longitude !== undefined

                ) {



                    const latitude =

                        gps.latitude;



                    const longitude =

                        gps.longitude;





                    console.log(

                        "Latitude:",

                        latitude

                    );



                    console.log(

                        "Longitude:",

                        longitude

                    );





                    if (locationMessage) {



                        locationMessage.innerHTML =

                            "✓ GPS location found in photo. Finding address...";



                        locationMessage.style.color =

                            "var(--success-ink)";



                    }





                    await convertCoordinatesToAddress(

                        latitude,

                        longitude

                    );



                }





                // =============================================

                // GPS NOT FOUND

                // =============================================



                else {



                    console.log(

                        "No GPS metadata found in this photo."

                    );





                    if (locationMessage) {



                        locationMessage.innerHTML =

                            "ⓘ This photo does not contain GPS information. You can use <strong>Use My Location</strong> or enter the location manually.";



                        locationMessage.style.color =

                            "var(--muted)";



                    }



                }





            } catch (_error) {
                // PNG or stripped images legitimately carry no EXIF GPS block.





                if (locationMessage) {



                    locationMessage.innerHTML =

                        "ⓘ GPS information could not be read from this photo.";



                    locationMessage.style.color =

                        "var(--muted)";



                }



            }



        }

    );



}





// =========================================================

// CONVERT GPS COORDINATES TO ADDRESS

// =========================================================



async function convertCoordinatesToAddress(

    latitude,

    longitude

) {



    try {



        const response =

            await fetch(

                `https\://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${latitude}&lon=${longitude}`

            );





        if (!response.ok) {



            throw new Error(

                "Reverse geocoding failed."

            );



        }





        const data =

            await response.json();





        console.log(

            "ADDRESS RESULT:",

            data

        );





        if (

            data &&

            data.display_name

        ) {



            if (grievanceLocation) {



                grievanceLocation.value =

                    data.display_name;



            }





            if (locationMessage) {



                locationMessage.innerHTML =

                    "✓ Location automatically detected from photo";



                locationMessage.style.color =

                    "var(--success-ink)";



            }



        }



    } catch (error) {



        console.error(

            "Address lookup failed:",

            error

        );





        // Keep coordinates if address lookup fails



        if (grievanceLocation) {



            grievanceLocation.value =

                `${latitude}, ${longitude}`;



        }





        if (locationMessage) {



            locationMessage.innerHTML =

                "✓ GPS location detected from photo";



            locationMessage.style.color =

                "var(--success-ink)";



        }



    }



}





// =========================================================

// REMOVE PHOTO

// =========================================================



if (removeImageButton) {



    removeImageButton.addEventListener(

        "click",

        function () {



            grievanceImage.value =

                "";



            imagePreview.src =

                "";



            imagePreviewContainer.style.display =

                "none";





            if (locationMessage) {



                locationMessage.innerHTML =

                    "";



            }



        }

    );



}





// =========================================================

// PHOTO SELECTED

// =========================================================



if (grievanceImage) {



    grievanceImage.addEventListener(

        "change",

        async function () {



            const file =

                grievanceImage.files[0];





            // No file selected



            if (!file) {



                return;



            }





            // =================================================

            // SHOW IMAGE PREVIEW

            // =================================================



            const imageURL =

                URL.createObjectURL(file);





            imagePreview.src =

                imageURL;





            imagePreviewContainer.style.display =

                "block";





            // =================================================

            // SHOW GPS CHECKING MESSAGE

            // =================================================



            if (locationMessage) {



                locationMessage.textContent =

                    "Checking photo for location information…";



                locationMessage.style.color =

                    "var(--muted)";



            }





            // =================================================

            // CHECK WHETHER EXIF LIBRARY IS AVAILABLE

            // =================================================



            if (

                typeof exifr ===

                "undefined"

            ) {



                console.error(

                    "EXIF library could not be loaded."

                );





                if (locationMessage) {



                    locationMessage.textContent =

                        "Photo selected. Location information could not be checked.";



                }



                return;



            }





            try {



                // =================================================

                // READ GPS DATA FROM PHOTO

                // =================================================



                const gps =

                    await exifr.gps(file);





                console.log(

                    "Photo GPS information:",

                    gps

                );





                // =================================================

                // GPS FOUND

                // =================================================



                if (

                    gps &&

                    gps.latitude !== undefined &&

                    gps.longitude !== undefined

                ) {



                    const latitude =

                        gps.latitude;



                    const longitude =

                        gps.longitude;





                    console.log(

                        "Latitude:",

                        latitude

                    );



                    console.log(

                        "Longitude:",

                        longitude

                    );





                    // =================================================

                    // SHOW COORDINATES IN LOCATION FIELD

                    // =================================================



                    if (grievanceLocation) {



                        grievanceLocation.value =

                            `${latitude}, ${longitude}`;



                    }





                    // =================================================

                    // SHOW SUCCESS MESSAGE

                    // =================================================



                    if (locationMessage) {



                        locationMessage.innerHTML =

                            "✓ Location detected from photo";



                        locationMessage.style.color =

                            "var(--success-ink)";



                    }





                    // =================================================

                    // GET READABLE ADDRESS

                    // =================================================



                    await convertCoordinatesToAddress(

                        latitude,

                        longitude

                    );





                }



                // =================================================

                // NO GPS FOUND

                // =================================================



                else {



                    console.log(

                        "No GPS information found in photo."

                    );





                    if (locationMessage) {



                        locationMessage.innerHTML =

                            "ⓘ This photo does not contain GPS information. You can use <strong>Use My Location</strong> or enter the location manually.";



                        locationMessage.style.color =

                            "var(--muted)";



                    }



                }





            } catch (_error) {
                // Non-EXIF images (such as PNG) gracefully skip automatic GPS extraction.





                if (locationMessage) {



                    locationMessage.textContent =

                        "ⓘ This photo does not contain readable GPS information.";



                    locationMessage.style.color =

                        "var(--muted)";



                }



            }



        }

    );



}





// =========================================================

// CONVERT GPS COORDINATES TO ADDRESS

// =========================================================



async function convertCoordinatesToAddress(

    latitude,

    longitude

) {



    if (!grievanceLocation) {



        return;



    }





    try {



        /*

            We use OpenStreetMap's

            Nominatim reverse-geocoding service.



            Coordinates

                ↓

            Readable address

        */



        const response =

            await fetch(

                `https\://nominatim.openstreetmap.org/reverse?format=jsonv2&lat=${latitude}&lon=${longitude}`

            );





        if (!response.ok) {



            throw new Error(

                "Unable to find address."

            );



        }





        const data =

            await response.json();





        console.log(

            "Address information:",

            data

        );





        if (

            data &&

            data.display_name

        ) {



            grievanceLocation.value =

                data.display_name;





            if (locationMessage) {



                locationMessage.innerHTML =

                    "✓ Location automatically detected from photo";



                locationMessage.style.color =

                    "var(--success-ink)";



            }



        }





    } catch (error) {



        console.error(

            "Reverse geocoding error:",

            error

        );





        /*

            GPS was found, but address conversion

            failed.



            Keep the coordinates instead.

        */



        grievanceLocation.value =

            `${latitude}, ${longitude}`;





        if (locationMessage) {



            locationMessage.innerHTML =

                "✓ GPS location detected from photo";



            locationMessage.style.color =

                "var(--success-ink)";



        }



    }



}





// =========================================================

// REMOVE PHOTO

// =========================================================



if (removeImageButton) {



    removeImageButton.addEventListener(

        "click",

        function () {



            // Clear selected file



            grievanceImage.value =

                "";





            // Remove preview



            imagePreview.src =

                "";





            imagePreviewContainer.style.display =

                "none";





            // Clear location message



            if (locationMessage) {



                locationMessage.textContent =

                    "";



            }



        }

    );
}
// ========================================
// USE MY LOCATION BUTTON
// ========================================

const locationButton = document.getElementById("locationButton");

if (locationButton) {
    locationButton.addEventListener("click", function () {

        // Check whether the browser supports GPS location
        if (!navigator.geolocation) {
            if (locationMessage) {
                locationMessage.textContent =
                    "Your browser does not support location detection.";
                locationMessage.style.color = "var(--danger)";
            }
            return;
        }

        // Show a loading message
        locationButton.disabled = true;
        locationButton.innerHTML = `${CIVIC_SVG_ICONS.pin}<span>Detecting Location…</span>`;

        if (locationMessage) {
            locationMessage.textContent =
                "Please allow location access when your browser asks.";
            locationMessage.style.color = "var(--muted)";
        }

        // Request the user's current location
        navigator.geolocation.getCurrentPosition(
            async function (position) {

                const latitude = position.coords.latitude;
                const longitude = position.coords.longitude;

                // Convert coordinates into a readable address
                await convertCoordinatesToAddress(latitude, longitude);

                locationButton.disabled = false;
                locationButton.innerHTML = `${CIVIC_SVG_ICONS.pin}<span>Use My Location</span>`;

            },

            function (error) {

                let errorMessage =
                    "Unable to detect your location. Please enter it manually.";

                if (error.code === error.PERMISSION_DENIED) {
                    errorMessage =
                        "Location permission was denied. Allow location access in your browser settings.";
                } else if (error.code === error.POSITION_UNAVAILABLE) {
                    errorMessage =
                        "Your location is currently unavailable. Please try again.";
                } else if (error.code === error.TIMEOUT) {
                    errorMessage =
                        "Location detection timed out. Please try again.";
                }

                if (locationMessage) {
                    locationMessage.textContent = errorMessage;
                    locationMessage.style.color = "var(--danger-ink)";
                }

                locationButton.disabled = false;
                locationButton.innerHTML = `${CIVIC_SVG_ICONS.pin}<span>Use My Location</span>`;

            },

            {
                enableHighAccuracy: true,
                timeout: 15000,
                maximumAge: 0
            }
        );
    });
}
// ========================================
// GRIEVANCE PHOTO LIGHTBOX
// ========================================

let photoPreviewTrigger = null;

function openGrievancePhoto(imageURL, preview) {
    photoPreviewTrigger = preview;
    // Create the lightbox only when a photo is opened.
    let lightbox = document.getElementById("grievancePhotoLightbox");

    if (!lightbox) {
        lightbox = document.createElement("div");
        lightbox.id = "grievancePhotoLightbox";
        lightbox.className = "grievance-photo-lightbox";
        lightbox.setAttribute("role", "dialog");
        lightbox.setAttribute("aria-modal", "true");
        lightbox.setAttribute("aria-label", "Enlarged grievance photo");

        lightbox.innerHTML = `
            <button
                type="button"
                class="grievance-lightbox-close"
                aria-label="Close enlarged photo"
            >
                &times;
            </button>

            <div class="grievance-lightbox-content">
                <img
                    class="grievance-lightbox-image"
                    alt="Enlarged grievance attachment"
                >

                <p class="grievance-lightbox-caption">
                    Grievance attachment
                </p>
            </div>
        `;

        document.body.appendChild(lightbox);

        // Close using the close button.
        lightbox
            .querySelector(".grievance-lightbox-close")
            .addEventListener("click", closeGrievancePhoto);

        // Close by clicking the dark background.
        lightbox.addEventListener("click", function (event) {
            if (event.target === lightbox) {
                closeGrievancePhoto();
            }
        });
    }

    // Display the selected image.
    const enlargedImage = lightbox.querySelector(
        ".grievance-lightbox-image"
    );

    enlargedImage.src = imageURL;

    lightbox.classList.add("active");
    document.body.classList.add("photo-lightbox-open");

    lightbox.querySelector(".grievance-lightbox-close").focus();
}

function closeGrievancePhoto() {
    const lightbox = document.getElementById(
        "grievancePhotoLightbox"
    );

    if (!lightbox?.classList.contains("active")) return;
    lightbox.classList.remove("active");
    document.body.classList.remove("photo-lightbox-open");
    photoPreviewTrigger?.focus();
    photoPreviewTrigger = null;
}

// Listen for clicks on photo previews.
// This works even when grievance cards are added dynamically.
document.addEventListener("click", function (event) {
    const preview = event.target.closest(
        ".grievance-photo-preview"
    );

    if (!preview) {
        return;
    }

    const imageURL = preview.dataset.photoUrl;

    if (imageURL) {
        openGrievancePhoto(imageURL, preview);
    }
});

// Close the enlarged photo using the Escape key.
document.addEventListener("keydown", function (event) {
    if (!document.body.classList.contains("photo-lightbox-open")) return;
    if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        closeGrievancePhoto();
    } else if (event.key === "Tab") {
        event.preventDefault();
    }
}, true);