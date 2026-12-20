/**
 * Non-intrusive, contextual, collapsible CivicPulse AI Assistant Dock.
 * Connects strictly to real local backend endpoints (zero fabricated AI):
 *  - Citizen routes: POST /classify-grievance (bilingual advisory classifier)
 *  - Staff routes: scoped live queue & SLA triage assistant
 */
(() => {
    const API_BASE =
        typeof API_URL === "string" && API_URL
            ? API_URL
            : "http://127.0.0.1:8001";

    function mountAssistant() {
        if (document.getElementById("civicAssistantDock")) return;
        const isStaff = document.body.classList.contains("staff");
        const isSubmit = Boolean(document.getElementById("grievanceForm"));

        const dock = document.createElement("aside");
        dock.id = "civicAssistantDock";
        dock.className = "civic-assistant-dock";
        dock.setAttribute("aria-label", isStaff ? "Triage assistant" : "Civic help assistant");

        const panel = document.createElement("section");
        panel.id = "civicAssistantPanel";
        panel.className = "civic-assistant-panel";
        panel.hidden = true;
        panel.setAttribute("aria-labelledby", "civicAssistantTitle");

        const head = document.createElement("div");
        head.className = "civic-assistant-head";

        const heading = document.createElement("h2");
        heading.id = "civicAssistantTitle";
        const headDot = document.createElement("span");
        headDot.className = "civic-assistant-dot";
        headDot.setAttribute("aria-hidden", "true");
        heading.append(headDot, document.createTextNode(isStaff ? "Triage assistant" : "CivicPulse assistant"));

        const closeBtn = document.createElement("button");
        closeBtn.type = "button";
        closeBtn.className = "civic-assistant-close";
        closeBtn.setAttribute("aria-label", "Collapse assistant");
        closeBtn.innerHTML =
            '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="m6 6 12 12M6 18 18 6"/></svg>';

        head.append(heading, closeBtn);

        const body = document.createElement("div");
        body.className = "civic-assistant-body";

        if (isStaff) {
            buildStaffAssistantBody(body);
        } else {
            buildCitizenAssistantBody(body, isSubmit);
        }

        panel.append(head, body);

        const trigger = document.createElement("button");
        trigger.type = "button";
        trigger.id = "civicAssistantTrigger";
        trigger.className = "civic-assistant-trigger";
        trigger.setAttribute("aria-expanded", "false");
        trigger.setAttribute("aria-controls", "civicAssistantPanel");
        trigger.setAttribute("aria-label", isStaff ? "Open Triage AI assistant" : "Open Civic AI assistant");
        const triggerDot = document.createElement("span");
        triggerDot.className = "civic-assistant-dot";
        triggerDot.setAttribute("aria-hidden", "true");
        const triggerLabel = document.createElement("span");
        triggerLabel.className = "civic-assistant-trigger-label";
        triggerLabel.textContent = isStaff ? "Triage AI" : "Ask AI";
        trigger.append(triggerDot, triggerLabel);

        function setOpen(open) {
            panel.hidden = !open;
            trigger.setAttribute("aria-expanded", String(open));
            if (open) {
                if (isStaff) refreshStaffSnapshot(body);
                const firstInput = panel.querySelector("textarea, button.civic-assistant-btn");
                if (firstInput) requestAnimationFrame(() => firstInput.focus());
            } else {
                trigger.focus();
            }
        }

        trigger.addEventListener("click", () => setOpen(panel.hidden));
        closeBtn.addEventListener("click", () => setOpen(false));
        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && !panel.hidden) {
                setOpen(false);
            }
        });

        // Inject desktop breadcrumb on Citizen pages so header never duplicates sidebar logo
        if (!isStaff) {
            const header = document.querySelector(".civic-page-header");
            if (header && !header.querySelector(".civic-page-crumb")) {
                const activeNav = document.querySelector('.civic-sidebar nav a[aria-current="page"] span');
                const sectionTitle = activeNav ? activeNav.textContent.trim() : "Overview";
                const crumb = document.createElement("nav");
                crumb.className = "civic-page-crumb";
                crumb.setAttribute("aria-label", "Breadcrumb");
                const homeLink = document.createElement("a");
                homeLink.href = "dashboard.html";
                homeLink.textContent = "Citizen Portal";
                const sep = document.createElement("span");
                sep.setAttribute("aria-hidden", "true");
                sep.textContent = "/";
                const cur = document.createElement("strong");
                cur.textContent = sectionTitle;
                crumb.append(homeLink, sep, cur);
                const actionsHost = header.querySelector(".civic-header-actions");
                if (actionsHost) {
                    header.insertBefore(crumb, actionsHost);
                } else {
                    header.append(crumb);
                }
            }
        }

        // Mount trigger cleanly inside the top header bar so it NEVER floats over cards or tables
        const headerSlot = document.querySelector(".civic-header-actions, .staff-tools");
        if (headerSlot) {
            headerSlot.insertBefore(trigger, headerSlot.firstChild);
            dock.append(panel);
        } else {
            dock.append(panel, trigger);
        }
        document.body.append(dock);
    }

    function buildCitizenAssistantBody(container, isSubmit) {
        const intro = document.createElement("p");
        intro.textContent =
            "Check how Bengaluru civic services classify your issue in English or Kannada. Suggestions are advisory — you always review before submitting.";

        const form = document.createElement("form");
        form.className = "civic-assistant-form";

        const label = document.createElement("label");
        label.htmlFor = "assistantDraftInput";
        label.className = "sr-only";
        label.textContent = "Describe the Bengaluru civic problem";

        const textarea = document.createElement("textarea");
        textarea.id = "assistantDraftInput";
        textarea.placeholder = "Describe the issue (e.g., ರಸ್ತೆಯಲ್ಲಿ ದೊಡ್ಡ ಗುಂಡಿ ಇದೆ or broken streetlight near Indiranagar)…";

        const actions = document.createElement("div");
        actions.className = "civic-assistant-actions";

        const analyzeBtn = document.createElement("button");
        analyzeBtn.type = "submit";
        analyzeBtn.className = "civic-assistant-btn primary";
        analyzeBtn.textContent = "Check category & priority";

        actions.append(analyzeBtn);

        if (isSubmit) {
            const pullBtn = document.createElement("button");
            pullBtn.type = "button";
            pullBtn.className = "civic-assistant-btn";
            pullBtn.textContent = "Use current form text";
            pullBtn.addEventListener("click", () => {
                const title = document.getElementById("grievanceTitle")?.value?.trim() || "";
                const desc = document.getElementById("grievanceDescription")?.value?.trim() || "";
                textarea.value = [title, desc].filter(Boolean).join(". ");
                textarea.focus();
            });
            actions.append(pullBtn);
        }

        const output = document.createElement("div");
        output.className = "civic-assistant-output";
        output.setAttribute("role", "status");
        output.setAttribute("aria-live", "polite");

        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            const text = textarea.value.trim();
            if (text.length < 6) {
                output.replaceChildren();
                const err = document.createElement("p");
                err.textContent = "Enter at least a short sentence describing the problem.";
                output.append(err);
                return;
            }
            analyzeBtn.disabled = true;
            output.replaceChildren();
            const loading = document.createElement("p");
            loading.textContent = "Checking local bilingual classifier…";
            output.append(loading);

            try {
                const res = await fetch(`${API_BASE}/api/v1/ai/classify`, {
                    method: "POST",
                    credentials: "include",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ complaint_text: text }),
                });
                if (!res.ok) throw new Error(`HTTP ${res.status}`);
                const body = await res.json();
                const data = body.result || body;
                output.replaceChildren();

                const meta = document.createElement("div");
                meta.className = "civic-assistant-meta";
                const modePill = document.createElement("span");
                modePill.className = "ai-mode-pill live";
                modePill.textContent = "Local ML · Advisory";
                meta.append(modePill);

                const confPct =
                    typeof data.confidence_percentage === "number"
                        ? Math.round(data.confidence_percentage)
                        : data.confidence
                          ? Math.round(Number(data.confidence) * 100)
                          : null;
                if (data.needs_review || (confPct !== null && confPct < 60)) {
                    const reviewPill = document.createElement("span");
                    reviewPill.className = "review-flag-tag";
                    reviewPill.textContent = "Staff review recommended";
                    meta.append(reviewPill);
                }

                const categoryLabel =
                    data.category_name ||
                    String(data.predicted_category || "General").replaceAll("_", " ");
                const summary = document.createElement("p");
                summary.style.color = "var(--ink)";
                summary.textContent =
                    `Suggested category: ${categoryLabel}` +
                    (confPct !== null ? ` (${confPct}% confidence)` : "");

                output.append(meta, summary);

                if (isSubmit) {
                    const applyBtn = document.createElement("button");
                    applyBtn.type = "button";
                    applyBtn.className = "civic-assistant-btn";
                    applyBtn.textContent = "Copy into report description";
                    applyBtn.addEventListener("click", () => {
                        const descEl = document.getElementById("grievanceDescription");
                        if (descEl && !descEl.value.trim()) {
                            descEl.value = text;
                            descEl.dispatchEvent(new Event("input", { bubbles: true }));
                        }
                        applyBtn.textContent = "Copied to draft";
                    });
                    output.append(applyBtn);
                }
            } catch {
                output.replaceChildren();
                const fail = document.createElement("p");
                fail.textContent =
                    "Classifier unavailable right now. You can still submit your report normally — staff will verify the category.";
                output.append(fail);
            } finally {
                analyzeBtn.disabled = false;
            }
        });

        form.append(label, textarea, actions);

        const tgLink = document.createElement("a");
        tgLink.className = "civic-assistant-btn";
        tgLink.href = "https://t.me/CivicHelpBengaluruBot";
        tgLink.target = "_blank";
        tgLink.rel = "noopener noreferrer";
        tgLink.textContent = "Report via Telegram (@CivicHelpBengaluruBot)";

        const helplines = document.createElement("div");
        helplines.className = "civic-assistant-helplines";
        helplines.setAttribute("aria-label", "Verified Bengaluru helplines");
        [
            ["112", "Emergency / Police"],
            ["1533", "GBA Civic Helpline"],
            ["1916", "BWSSB Water"],
            ["1912", "BESCOM Power"],
        ].forEach(([num, name]) => {
            const cell = document.createElement("div");
            const strong = document.createElement("strong");
            strong.textContent = num;
            const span = document.createElement("span");
            span.textContent = name;
            cell.append(strong, span);
            helplines.append(cell);
        });

        container.append(intro, form, output, tgLink, helplines);
    }

    function buildStaffAssistantBody(container) {
        const intro = document.createElement("p");
        intro.textContent =
            "Contextual queue summary from your authorized scope. AI recommendations remain advisory and subject to officer verification.";

        const output = document.createElement("div");
        output.className = "civic-assistant-output";
        output.id = "staffAssistantSummary";

        const quickActions = document.createElement("div");
        quickActions.className = "civic-assistant-actions";

        const jumps = [
            ["Unassigned triage", "#triage"],
            ["In progress", "#inProgress"],
            ["Pending verification", "#verification"],
            ["City analytics", "#analytics"],
        ];
        jumps.forEach(([labelText, hash]) => {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "civic-assistant-btn";
            btn.textContent = labelText;
            btn.addEventListener("click", () => {
                const navLink = document.querySelector(`.civic-sidebar nav a[href="${hash}"]:not([hidden])`);
                if (navLink) navLink.click();
            });
            quickActions.append(btn);
        });

        const policy = document.createElement("p");
        policy.textContent =
            "Privacy guardrail: never request Aadhaar numbers, PAN cards, or financial credentials in citizen replies.";

        container.append(intro, output, quickActions, policy);
    }

    function refreshStaffSnapshot(container) {
        const out = container.querySelector("#staffAssistantSummary");
        if (!out) return;
        const total = document.getElementById("officerTotal")?.textContent?.trim() || "—";
        const pending = document.getElementById("officerPending")?.textContent?.trim() || "—";
        const active = document.getElementById("officerInProgress")?.textContent?.trim() || "—";
        const resolved = document.getElementById("officerResolved")?.textContent?.trim() || "—";
        const tg = document.getElementById("telegramHealth")?.textContent?.trim() || "Checking…";

        out.replaceChildren();
        const meta = document.createElement("div");
        meta.className = "civic-assistant-meta";
        const pill = document.createElement("span");
        pill.className = /connected/i.test(tg) ? "ai-mode-pill live" : "ai-mode-pill fallback";
        pill.textContent = tg;
        meta.append(pill);

        const stats = document.createElement("p");
        stats.style.color = "var(--ink)";
        stats.textContent = `Scoped queue: ${total} total · ${pending} pending · ${active} active · ${resolved} resolved.`;
        out.append(meta, stats);
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", mountAssistant);
    } else {
        mountAssistant();
    }
})();
