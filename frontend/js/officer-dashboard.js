(function () {

    const _OFFICER_HOST = window.location.hostname === "localhost" ? "localhost" : "127.0.0.1";
    const OFFICER_API_URL = `http://${_OFFICER_HOST}:8001`;

    let allGrievances = [];
    let listRequest = 0;
    let detailRequest = 0;
    let activeGrievance = null;
    let activeGrievanceVersion = null;
    let conversationBusy = false;
    const health = document.getElementById("telegramHealth");
    const routingReasons = {
        location_requires_review: "The location needs staff review.",
        responsibility_requires_review: "The responsible authority needs staff review.",
        category_requires_review: "The category needs staff review before assignment.",
        multiple_staff_options: "Several eligible officers were found. Select the responsible officer.",
        no_authorized_staff: "No authorized officer is configured for the proposed route.",
        organization_unavailable: "The proposed office is unavailable.",
    };

    function stamp(value) {
        return value ? new Date(value).toLocaleString() : "Time unavailable";
    }

    function timeline(items, render, empty) {
        return items?.length
            ? `<ol class="civic-timeline">${items.map(item => `<li>${render(item)}</li>`).join("")}</ol>`
            : `<p>${empty}</p>`;
    }

    // Dashboard elements
    const officerTotal = document.getElementById("officerTotal");
    const officerPending = document.getElementById("officerPending");
    const officerInProgress = document.getElementById("officerInProgress");
    const officerResolved = document.getElementById("officerResolved");

    const grievancesTable = document.getElementById("officerGrievances");
    const dashboardMessage = document.getElementById("officerDashboardMessage");

    const searchInput = document.getElementById("grievanceSearch");
    const statusFilter = document.getElementById("statusFilter");
    const priorityFilter = document.getElementById("priorityFilter");
    const sourceFilter = document.getElementById("sourceFilter");
    const routingFilter = document.getElementById("routingFilter");
    const refreshButton = document.getElementById("refreshGrievances");

    function formatSourceBadge(rawSource) {
        const src = String(rawSource || "web").toLowerCase();
        if (src === "telegram") {
            return '<span class="intake-source">Telegram</span>';
        }
        if (src === "whatsapp") {
            return '<span class="intake-source intake-source-whatsapp">WhatsApp</span>';
        }
        if (src === "field_pwa") {
            return '<span class="intake-source intake-source-field">Field PWA</span>';
        }
        return `<span style="display:inline-block;margin-left:6px;padding:2px 8px;border-radius:var(--radius-pill);font-size:0.75em;font-weight:600;background:var(--surface-2);color:var(--link);border:1px solid var(--line);">${escapeHTML(src === "web" ? "Web" : src)}</span>`;
    }

    // Modal elements
    const grievanceDetailsModal =
        document.getElementById("grievanceDetailsModal");

    const grievanceDetailsContent =
        document.getElementById("grievanceDetailsContent");

    const closeGrievanceModal =
        document.getElementById("closeGrievanceModal");


    // Safely display API data
    function escapeHTML(value) {
        return String(value ?? "")
            .replace(/&/g, "&amp;")
            .replace(/</g, "&lt;")
            .replace(/>/g, "&gt;")
            .replace(/"/g, "&quot;")
            .replace(/'/g, "&#039;");
    }


    // Get logged-in officer
    function getOfficer() {

        const officerData = localStorage.getItem("officer");

        if (!officerData) {
            window.location.href = "officer-login.html";
            return null;
        }

        try {
            const officer = JSON.parse(officerData);

            if (!officer.officer_id) {
                localStorage.removeItem("officer");
                window.location.href = "officer-login.html";
                return null;
            }

            return officer;

        } catch (error) {
            localStorage.removeItem("officer");
            window.location.href = "officer-login.html";
            return null;
        }
    }


    // Display statistics
    function displayStatistics(statistics) {

        officerTotal.textContent = statistics.total ?? 0;
        officerPending.textContent = statistics.pending ?? 0;
        officerInProgress.textContent = statistics.in_progress ?? 0;
        officerResolved.textContent = statistics.resolved ?? 0;

    }


    // Display grievances in the table
    function displayGrievances(grievances) {

        if (!grievances.length) {

            grievancesTable.innerHTML = `
                <tr>
                    <td colspan="6" class="officer-message">
                        No grievances found.
                    </td>
                </tr>
            `;

            return;
        }

        grievancesTable.innerHTML = grievances.map(grievance => {

            const title = escapeHTML(grievance.title || "Untitled");
            const citizen = escapeHTML(
                grievance.citizen_name || "Unknown Citizen"
            );

            const description = escapeHTML(grievance.description || "");
            const grievanceId = escapeHTML(grievance.grievance_id);
            const trackingRef = escapeHTML(
                grievance.tracking_code || `#${grievanceId}`
            );
            const sourceBadge = formatSourceBadge(grievance.source_channel);

            const category = escapeHTML(
                grievance.ai_category ||
                grievance.category ||
                "Unclassified"
            );

            const location = escapeHTML(
                grievance.location || "Not provided"
            );

            const priority = escapeHTML(
                grievance.priority || "Medium"
            );

            const status = escapeHTML(
                grievance.status || "Submitted"
            );

            return `
                <tr>

                    <td>
                        <strong class="case-title"><span>${trackingRef}</span> ${title}</strong> ${sourceBadge}
                        ${grievance.routing_disposition === "unassigned_triage"
                            ? '<small class="routing-review">Routing needs review</small>' : ""}
                        <br>
                        <small>${citizen}</small>
                        <br>
                        ${document.body.matches(".city, .municipal") ? "" : `<small>${description}</small>`}
                    </td>

                    <td>${category}</td>

                    <td>${location}</td>

                    <td>
                        <strong data-priority="${priority}">${priority}</strong>
                    </td>

                    <td>
                        <span class="officer-status" data-status="${status}">${status}</span>
                    </td>

                    <td>
                        <button
                            type="button"
                            class="view-details-btn"
                            data-grievance-id="${grievanceId}">
                            View Details
                        </button>
                    </td>

                </tr>
            `;

        }).join("");

    }


    // Search and filter grievances
    const categoryFilter = document.getElementById("caseCategory");
    const wardFilter = document.getElementById("caseWard");
    const evidenceFilter = document.getElementById("caseEvidence");
    const workspace = document.getElementById("caseWorkspace");
    const inspector = document.getElementById("caseInspector");
    const splitView = window.matchMedia("(min-width: 1280px)");

    function populateFilter(control, property) {
        const current = control.value;
        const choices = [...new Set(allGrievances.map(row => row[property]).filter(Boolean))].sort();
        control.length = 1;
        for (const value of choices) control.add(new Option(value, value));
        if (choices.includes(current)) control.value = current;
    }

    function filterGrievances() {

        const searchText = searchInput.value.toLowerCase().trim();
        const selectedStatus = statusFilter.value.toLowerCase();
        const selectedPriority = priorityFilter.value.toLowerCase();
        const selectedSource = sourceFilter ? sourceFilter.value.toLowerCase() : "";

        const filteredGrievances = allGrievances.filter(grievance => {

            const searchableText = [
                grievance.grievance_id,
                grievance.tracking_code,
                grievance.source_channel,
                grievance.title,
                grievance.description,
                grievance.citizen_name,
                grievance.location,
                grievance.category,
                grievance.ai_category
            ].join(" ").toLowerCase();

            const matchesSearch =
                searchableText.includes(searchText);

            const matchesStatus =
                !selectedStatus ||
                String(grievance.status || "").toLowerCase() === selectedStatus;

            const matchesPriority =
                !selectedPriority ||
                String(grievance.priority || "").toLowerCase() === selectedPriority;

            const matchesSource =
                !selectedSource ||
                String(grievance.source_channel || "web").toLowerCase() === selectedSource;

            const matchesRouting = !routingFilter?.value || grievance.routing_disposition === routingFilter.value;
            const deadline = document.getElementById("slaFilter").value;
            const evidence = evidenceFilter.value;
            const hasEvidence = !evidence || (evidence === "gps"
                ? grievance.latitude != null && grievance.longitude != null
                : evidence === "transcript" ? Boolean(grievance.voice_transcripts?.length)
                : Boolean(grievance.evidence_summary?.[evidence]));
            return (!categoryFilter.value || categoryFilter.value === grievance.category)
                && (!wardFilter.value || wardFilter.value === grievance.ward_name_en)
                && hasEvidence && matchesSearch && matchesStatus && matchesPriority && matchesSource && matchesRouting
                && (!deadline || municipal.deadline(grievance).key === deadline);

        });

        const count = filteredGrievances.length;
        document.getElementById("queueTitle").textContent =
            document.getElementById("officerOverview").hidden
                ? count + (count === 1 ? " grievance" : " grievances")
                : "Grievances";
        displayGrievances(commandCentre.page(filteredGrievances, filterGrievances));
        municipal.decorateQueue(grievancesTable, filteredGrievances);
        markSelectedCase();

    }


    // Load grievances from backend
    async function loadOfficerGrievances({ background = false } = {}) {

        const officer = getOfficer();

        if (!officer) return;

        const request = ++listRequest;
        if (!background) dashboardMessage.textContent = "Loading grievances...";

        try {

            const response = await fetch(
                `${OFFICER_API_URL}/grievances/officer/my-grievances`,
                {
                    method: "GET",
                    credentials: "include",
                    headers: {
                        "Accept": "application/json"
                    }
                }
            );

            const data = await response.json();
            if (request !== listRequest) return;

            if (response.status === 401) {

                localStorage.removeItem("officer");

                window.location.href = "officer-login.html";
                return;
            }

            if (!response.ok) {
                if (response.status === 403) {
                    setStaffPortal(null);
                    allGrievances = [];
                    displayStatistics({});
                    filterGrievances();
                    closeDetails();
                }
                throw new Error(data.detail || "Unable to load grievances.");
            }

            const updated = data.grievances || [];
            const changed = JSON.stringify(allGrievances) !== JSON.stringify(updated);
            allGrievances = updated;
            if (changed || !background) {
                populateFilter(categoryFilter, "category");
                populateFilter(wardFilter, "ward_name_en");
            }
            const openCase = updated.find(item => String(item.grievance_id) === activeGrievance);
            if (activeGrievance !== null && !openCase) {
                closeDetails();
                dashboardMessage.textContent = "The grievance moved outside your queue.";
            } else if (background && openCase && activeGrievanceVersion && openCase.updated_at !== activeGrievanceVersion) {
                const isEditing = grievanceDetailsContent.contains(document.activeElement)
                    || grievanceDetailsContent.querySelector("details[open]")
                    || hasCaseEdits() || conversationBusy;
                if (isEditing) {
                    document.getElementById("caseUpdateBanner").hidden = false;
                } else {
                    void viewGrievanceDetails(activeGrievance);
                }
            }

            setStaffPortal(data.role_code);
            if (changed || !background) commandCentre.update(allGrievances);
            document.getElementById("officerDepartment").textContent =
                data.role_code === "gba_admin" ? "Citywide oversight" :
                    (data.department_name || officer.department_name || "Assigned queue");

            document.getElementById("officerName").textContent =
                officer.name || "Officer";

            document.getElementById("officerInitial").textContent =
                (officer.name || "O").charAt(0).toUpperCase();

            displayStatistics(data.statistics || {});

            const deadlinesChanged = municipal.deadlinesChanged(allGrievances);
            if (changed || !background || deadlinesChanged) filterGrievances();
            if (!background || changed) {
                dashboardMessage.textContent = "";
            }

        } catch (error) {

            if (request !== listRequest) return;
            if (!background) dashboardMessage.textContent = error.message || "Unable to connect to server.";


        }

    }


    let detailTrigger = null;
    const dialog = grievanceDetailsModal.querySelector(".civic-dialog");

    function hasCaseEdits() {
        return [...grievanceDetailsContent.querySelectorAll("textarea, input:not([type=hidden]), #newGrievanceStatus")]
            .some(input => input.value);
    }

    document.getElementById("refreshCaseDetails").addEventListener("click", () => {
        if (!activeGrievance || conversationBusy) return;
        if (hasCaseEdits() && !window.confirm("Reload the grievance and discard unsaved changes?")) return;
        void viewGrievanceDetails(activeGrievance);
        closeGrievanceModal.focus({ preventScroll: true });
    });

    function markSelectedCase() {
        for (const button of grievancesTable.querySelectorAll("[data-grievance-id]")) {
            const selected = button.dataset.grievanceId === activeGrievance;
            button.closest("tr").classList.toggle("case-selected", selected);
            if (selected) button.setAttribute("aria-current", "true");
            else button.removeAttribute("aria-current");
        }
    }

    function positionInspector() {
        const inline = activeGrievance !== null && splitView.matches && !document.getElementById("officerQueue").hidden;
        workspace.classList.toggle("has-inspector", inline);
        const parent = inline ? inspector : document.body;
        if (grievanceDetailsModal.parentElement !== parent) parent.append(grievanceDetailsModal);
        if (inline) grievanceDetailsModal.removeAttribute("aria-modal");
        else grievanceDetailsModal.setAttribute("aria-modal", "true");
        const modal = !inline && activeGrievance !== null;
        document.body.classList.toggle("civic-dialog-open", modal);
        municipal.setDrawerInert(modal);
    }

    splitView.addEventListener("change", () => {
        if (activeGrievance !== null) {
            positionInspector();
            closeGrievanceModal.focus({ preventScroll: true });
        }
    });
    document.getElementById("officerQueue").addEventListener("closecase", closeDetails);

    // View grievance details
    async function viewGrievanceDetails(grievanceId) {

        const officer = getOfficer();

        if (!officer) return;

        const request = ++detailRequest;
        const opening = activeGrievance !== String(grievanceId);
        const scrollPosition = opening ? 0 : dialog.scrollTop;
        activeGrievance = String(grievanceId);
        grievanceDetailsModal.style.display = "flex";
        if (opening) detailTrigger = document.activeElement;
        positionInspector();
        markSelectedCase();
        if (opening) {
            closeGrievanceModal.focus({ preventScroll: true });
        }

        document.getElementById("caseUpdateBanner").hidden = true;
        grievanceDetailsContent.innerHTML =
            "<p>Loading grievance details...</p>";

        try {

            const response = await fetch(
                `${OFFICER_API_URL}/grievances/officer/grievances/${encodeURIComponent(grievanceId)}`,
                {
                    method: "GET",
                    credentials: "include",
                    headers: {
                        "Accept": "application/json"
                    }
                }
            );

            const data = await response.json();
            if (request !== detailRequest) return;

            if (response.status === 401) {

                localStorage.removeItem("officer");
                window.location.href = "officer-login.html";
                return;
            }

            if (!response.ok) {
                throw new Error(
                    data.detail || "Unable to retrieve grievance details."
                );
            }

            const grievance = data.grievance;
            activeGrievanceVersion = grievance.updated_at;

            const allowedStatuses = data.next_statuses || [];
            const hasConversation = ["telegram", "whatsapp"].includes(grievance.source_channel);
            grievanceDetailsContent.innerHTML = `

                <div class="officer-details">

                    <p>
                        <strong>Grievance ID:</strong>
                        #${escapeHTML(grievance.grievance_id)}
                    </p>

                    <p>
                        <strong>Tracking Reference:</strong>
                        ${escapeHTML(grievance.tracking_code || `#${grievance.grievance_id}`)}
                    </p>

                    <p>
                        <strong>Intake Source:</strong>
                        ${formatSourceBadge(grievance.source_channel)}
                    </p>

                    <p>
                        <strong>Title:</strong>
                        ${escapeHTML(grievance.title)}
                    </p>

                    <p>
                        <strong>Citizen:</strong>
                        ${escapeHTML(grievance.citizen_name)}
                    </p>

                    <p>
                        <strong>Description:</strong>
                        ${escapeHTML(grievance.description)}
                    </p>

                    <p>
                        <strong>Category:</strong>
                        ${escapeHTML(grievance.ai_category || grievance.category)}
                    </p>

                    <p>
                        <strong>Location:</strong>
                        ${escapeHTML(grievance.location)}
                    </p>

                    <p>
                        <strong>Priority:</strong>
                        ${escapeHTML(grievance.priority)}
                    </p>

                    <p>
                        <strong>Current Status:</strong>
                        ${escapeHTML(grievance.status)}
                    </p>

                    <p>
                        <strong>Created At:</strong>
                        ${escapeHTML(
                            grievance.created_at
                                ? new Intl.DateTimeFormat("en-IN", {
                                      timeZone: "Asia/Kolkata",
                                      dateStyle: "medium",
                                      timeStyle: "short",
                                  }).format(
                                      new Date(
                                          /Z$|[+-]\d\d:\d\d$/.test(String(grievance.created_at))
                                              ? grievance.created_at
                                              : `${grievance.created_at}Z`
                                      )
                                  ) + " IST"
                                : "Not recorded"
                        )}
                    </p>

                    <section class="officer-evidence">
                        <strong>Supporting evidence and transcripts</strong>
                        <div id="officerEvidenceContainer">
                            ${typeof window.buildGrievanceEvidenceHTML === "function"
                                ? window.buildGrievanceEvidenceHTML(grievance, OFFICER_API_URL)
                                : (grievance.image_path ? escapeHTML(grievance.image_path) : "No evidence uploaded")}
                        </div>
                    </section>

                    <i data-case-group="location"></i>
                    <p><strong>Reported location:</strong> ${escapeHTML(grievance.location || "Not provided")}</p>
                    <p><strong>Routing:</strong> ${grievance.routing_disposition === "unassigned_triage" ? "Unassigned triage" : "Office queue"}</p>
                    ${data.routing?.reason ? `<p><strong>Routing review:</strong> ${escapeHTML(routingReasons[data.routing.reason] || data.routing.reason)}</p>` : ""}
                    ${data.routing ? `
                        <p><strong>City corporation:</strong> ${escapeHTML(data.routing.city_corporation || "Pending review")}</p>
                        <p><strong>Ward:</strong> ${escapeHTML(grievance.ward_name_en || "Pending review")}</p>
                        <p><strong>Responsible office:</strong> ${escapeHTML(data.routing.responsible_office || "Pending review")}</p>
                        <p><strong>Service department:</strong> ${escapeHTML(data.routing.department)}</p>
                        <p><strong>Assigned officer ID:</strong> ${escapeHTML(data.routing.assigned_officer_id || "Unassigned")}</p>
                        <p><strong>SLA deadline:</strong> ${escapeHTML(grievance.sla_due_at ? new Date(grievance.sla_due_at).toLocaleString() : "No configured deadline")}</p>
                    ` : ""}
                    <p id="routingSaveStatus" role="status"></p>
                    ${data.can_correct_routing && !["Resolved", "Rejected"].includes(grievance.status) ? `
                        <details><summary>Correct routing</summary>
                            <form id="routingCorrection">
                                <label>Find a ward <input name="wardQuery" maxlength="100"></label>
                                <button type="button" data-find-ward>Find wards</button>
                                <label>Ward <select name="ward"><option value="">Needs location review</option></select></label>
                                <label>Office <select name="office"><option value="GBA">Unassigned triage</option></select></label>
                                <label>Officer <select name="officer"><option value="">Unassigned</option></select></label>
                                <label>Reason <textarea name="reason" minlength="15" maxlength="500" required></textarea></label>
                                <button type="submit">Save routing</button>
                                <p role="status"></p>
                            </form>
                        </details>` : ""}
                    <i data-case-group="history"></i>
                    ${data.ai_suggestion ? `
                        <h3>AI Recommendations</h3>
                        <p><strong>Suggested category:</strong> ${escapeHTML(data.ai_suggestion.category)}</p>
                        <p><strong>Suggested priority:</strong> ${escapeHTML(data.ai_suggestion.priority || grievance.priority)}</p>
                        ${data.ai_suggestion.reason ? `<p>${escapeHTML(data.ai_suggestion.reason)}</p>` : ""}
                        <p><small>${escapeHTML(data.ai_suggestion.model)}${grievance.ai_needs_review ? " · Needs review" : ""}</small></p>
                    ` : ""}
                    <h3>Complaint Timeline</h3>
                    ${timeline(data.status_history, item =>
                        `<strong>${escapeHTML(item.status)}</strong> · ${escapeHTML(stamp(item.at))}
                        ${item.remark ? `<p>${escapeHTML(item.remark)}</p>` : ""}`, "No status history.")}
                    <h3>Citizen Satisfaction</h3>
                    <p>${grievance.satisfaction_rating
                        ? `<strong>${escapeHTML(grievance.satisfaction_rating)} / 5</strong>${grievance.satisfaction_comment ? ` — ${escapeHTML(grievance.satisfaction_comment)}` : ""}`
                        : (grievance.status === "Resolved"
                            ? "Not rated by citizen (non-response is never treated as satisfied)."
                            : "Available after resolution.")}</p>
                    <i data-case-group="work"></i>
                    <h3>Field Work Orders</h3>
                    ${timeline(data.work_orders, item =>
                        `<strong>#${escapeHTML(item.work_order_id)} · ${escapeHTML(item.title)}</strong> · ${escapeHTML(item.status)} · officer #${escapeHTML(item.assigned_field_officer_id)}
                        ${item.completion_notes ? `<p>${escapeHTML(item.completion_notes)}</p>` : ""}
                        ${data.can_manage_work_orders && !["completed", "cancelled"].includes(item.status) ? `
                            <div>
                                ${item.status !== "in_progress" ? `<button type="button" data-wo-update="${escapeHTML(item.work_order_id)}" data-wo-status="in_progress">Start work</button>` : ""}
                                <button type="button" data-wo-update="${escapeHTML(item.work_order_id)}" data-wo-status="completed">Mark completed</button>
                            </div>` : ""}`, "No work orders dispatched.")}
                    ${data.can_manage_work_orders && (data.eligible_field_officers || []).length ? `<details>
                        <summary>Dispatch work order</summary>
                        <form id="workOrderForm">
                            <label>Field officer <select name="assigned_field_officer_id" required>
                                ${(data.eligible_field_officers || []).map(o => `<option value="${escapeHTML(o.id)}">${escapeHTML(o.name)} (${escapeHTML(o.role_code)})</option>`).join("")}
                            </select></label>
                            <label>Title <input name="title" minlength="3" maxlength="200" required></label>
                            <label>Instructions <textarea name="instructions" minlength="5" maxlength="1000" required></textarea></label>
                            <button type="submit">Dispatch work order</button>
                            <p role="status"></p>
                        </form>
                    </details>` : ""}
                    <i data-case-group="decisions"></i>
                    <h3>Appeals &amp; Escalations</h3>
                    ${timeline(data.appeals, item =>
                        `<strong>Appeal #${escapeHTML(item.appeal_id)} (${escapeHTML(item.appeal_type)})</strong> · ${escapeHTML(item.status)} · ${escapeHTML(stamp(item.created_at))}
                        <p>${escapeHTML(item.reason)}</p>
                        ${item.resolution_notes ? `<p><strong>Decision note:</strong> ${escapeHTML(item.resolution_notes)}</p>` : ""}
                        ${data.can_review_appeals && ["open", "under_review"].includes(item.status) ? `<details>
                            <summary>Review appeal #${escapeHTML(item.appeal_id)}</summary>
                            <form class="appeal-review-form" data-appeal-id="${escapeHTML(item.appeal_id)}">
                                <label>Decision <select name="status" required>
                                    <option value="under_review">Under review</option>
                                    <option value="upheld">Upheld</option>
                                    <option value="dismissed">Dismissed</option>
                                </select></label>
                                <label>Outcome notes <textarea name="resolution_notes" minlength="10" maxlength="500" required></textarea></label>
                                <button type="submit">Save appeal decision</button>
                                <p role="status"></p>
                            </form>
                        </details>` : ""}`, "No appeals or escalations.")}
                    <h3>Assignment and Transfer History</h3>
                    ${timeline(data.assignment_history, item =>
                        `${escapeHTML(item.office)} · officer #${escapeHTML(item.officer_id)}
                        · ${escapeHTML(stamp(item.assigned_at))}
                        ${item.active ? "(current)" : `· ended ${escapeHTML(stamp(item.unassigned_at))}`}`, "No officer assignments.")}
                    ${timeline(data.transfer_history, item =>
                        `Office #${escapeHTML(item.from_office_id)} → #${escapeHTML(item.to_office_id)}
                        · ${escapeHTML(stamp(item.at))}<p>${escapeHTML(item.reason)}</p>`, "No transfers.")}
                    <i data-case-group="messages"></i>
                    ${hasConversation ? `<section id="grievanceConversation">
                        <h3>Communication History</h3>
                        <div data-conversation-summary></div>
                        <div data-conversation-messages></div>
                        <button type="button" data-older-messages hidden>Load older messages</button>
                        <form data-citizen-reply hidden>
                            <label>Reply to citizen <textarea name="text" required maxlength="4096"></textarea></label>
                            <button type="submit">Send reply</button>
                        </form>
                        <p data-conversation-status role="status"></p>
                    </section>` : ""}
                    <i data-case-group="resolution"></i>
                    ${data.can_approve_resolution_evidence ? `<details>
                        <summary>Approve resolution evidence</summary>
                        <form id="resolutionEvidence">
                            <label>English summary <textarea name="summary_en" required maxlength="250"></textarea></label>
                            <label>Kannada summary <textarea name="summary_kn" required maxlength="250"></textarea></label>
                            <label>Resolution photograph <input type="file" name="photo" accept="image/jpeg,image/png" required></label>
                            <button type="submit">Approve photo</button>
                            <p role="status"></p>
                        </form>
                    </details>` : ""}
                    ${allowedStatuses.length ? `
                        <h3>Update Grievance Status</h3>
                        <label for="newGrievanceStatus">New status</label>
                        <select id="newGrievanceStatus">
                            <option value="">Select status</option>
                            ${allowedStatuses.map(value => `<option value="${escapeHTML(value)}">${escapeHTML(value)}</option>`).join("")}
                        </select>
                        <label for="grievanceRemark">Status note</label>
                        <textarea id="grievanceRemark" maxlength="500"></textarea>
                        <button type="button" id="saveGrievanceStatus" data-grievance-id="${escapeHTML(grievance.grievance_id)}">Update Status</button>
                    ` : ""}
                    <p id="statusUpdateMessage" role="status"></p>

                </div>

            `;

            municipal.organizeCase(grievanceDetailsContent, grievance, data, opening);
            const form = grievanceDetailsContent.querySelector("#routingCorrection");
            if (form) setupRoutingCorrection(form, grievance);
            const conversation = grievanceDetailsContent.querySelector("#grievanceConversation");
            if (conversation) setupConversation(conversation, grievanceId);
            const resolution = grievanceDetailsContent.querySelector("#resolutionEvidence");
            if (resolution) setupResolution(resolution, grievanceId);
            const workOrderForm = grievanceDetailsContent.querySelector("#workOrderForm");
            if (workOrderForm) setupWorkOrderForm(workOrderForm, grievanceId);
            setupLifecycleActions(grievanceDetailsContent, grievanceId);
            dialog.scrollTop = scrollPosition;

        } catch (error) {

            if (request !== detailRequest) return;
            grievanceDetailsContent.innerHTML = `
                <p class="civic-error">
                    ${escapeHTML(error.message)}
                </p>
            `;

        }

    }


    async function refreshHealth() {
        try {
            const response = await fetch(`${OFFICER_API_URL}/grievances/officer/messaging/health`);
            if (!response.ok) throw new Error();
            const data = await response.json();
            const status = data.telegram?.state || "unknown";
            const failed = (data.failed_updates || 0) + (data.failed_replies || 0);
            health.parentElement.title = health.textContent = `Telegram: ${status}${failed ? ` · ${failed} item(s) need attention` : ""}`;
        } catch {
            health.parentElement.title = health.textContent = "Telegram health unavailable";
        }
    }

    function setupConversation(section, grievanceId) {
        const endpoint = `${OFFICER_API_URL}/grievances/officer/grievances/${encodeURIComponent(grievanceId)}/conversation`;
        const summary = section.querySelector("[data-conversation-summary]");
        const messages = section.querySelector("[data-conversation-messages]");
        const older = section.querySelector("[data-older-messages]");
        const form = section.querySelector("[data-citizen-reply]");
        const status = section.querySelector("[data-conversation-status]");
        let loaded = [];
        let latest = [];
        let before = null;
        let viewingOlder = false;
        let fetching = false;
        let pendingReply = null;

        async function refresh(earlier = false) {
            if (fetching || (earlier && !before)) return;
            fetching = true;
            try {
                const response = await fetch(earlier ? `${endpoint}?before=${encodeURIComponent(before)}` : endpoint);
                if (response.status === 403 || response.status === 404) {
                    if (section.isConnected) closeDetails();
                    return;
                }
                if (!response.ok) throw new Error("Communication history unavailable.");
                const data = await response.json();
                if (!section.isConnected) return;
                if (earlier) {
                    viewingOlder = true;
                    loaded = loaded.concat(data.messages || []);
                } else {
                    latest = data.messages || [];
                }
                if (earlier || !viewingOlder) before = data.next_before;
                older.hidden = !before;
                form.hidden = !data.can_reply;
                summary.innerHTML = `
                    <p><strong>Masked identity:</strong> ${escapeHTML(data.masked_phone || "Telegram citizen")}</p>
                    ${data.original_message ? `<p><strong>${data.original_is_transcript ? "Original voice transcript" : "Original citizen message"}:</strong> ${escapeHTML(data.original_message)}</p>` : ""}
                    ${data.reply_block ? `<p>${escapeHTML(data.reply_block)}</p>` : ""}
                `;
                const merged = new Map([...loaded, ...latest].map(item => [item.id, item]));
                messages.innerHTML = timeline([...merged.values()].sort((a, b) => b.id - a.id), item =>
                    `<strong>${item.direction === "inbound" ? "Citizen" : "CivicHelp"}</strong> · ${escapeHTML(stamp(item.created_at))}
                    ${item.direction === "outbound" ? `· ${escapeHTML(item.status)}` : ""}
                    <p>${escapeHTML(item.body || item.kind)}</p>
                    ${item.notice ? `<small>${escapeHTML(item.notice)}</small>` : ""}`, "No linked messages.");
            } catch (error) {
                status.textContent = error.message;
            } finally {
                fetching = false;
            }
        }

        older.addEventListener("click", () => refresh(true));
        form.addEventListener("submit", async event => {
            event.preventDefault();
            const input = form.elements.text;
            const text = input.value.trim();
            if (!text || conversationBusy) return;
            const button = form.querySelector("button");
            conversationBusy = button.disabled = true;
            try {
                if (pendingReply?.text !== text) pendingReply = { text, request_id: crypto.randomUUID() };
                const response = await fetch(`${endpoint}/replies`, {
                    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(pendingReply),
                });
                const data = await response.json();
                if (!response.ok) throw new Error(data.detail || "Reply failed.");
                input.value = "";
                pendingReply = null;
                status.textContent = `Reply ${data.status}.`;
                await refresh();
            } catch (error) {
                status.textContent = error.message;
            } finally {
                conversationBusy = button.disabled = false;
            }
        });
        section.refreshConversation = refresh;
        refresh();
    }

    function setupResolution(form, grievanceId) {
        form.addEventListener("submit", async event => {
            event.preventDefault();
            const status = form.querySelector("[role=status]");
            const button = form.querySelector("button");
            button.disabled = true;
            try {
                const response = await fetch(
                    `${OFFICER_API_URL}/grievances/officer/grievances/${encodeURIComponent(grievanceId)}/resolution-evidence`,
                    { method: "POST", body: new FormData(form) }
                );
                const data = await response.json();
                if (!response.ok) throw new Error(data.detail || "Could not approve evidence.");
                await viewGrievanceDetails(grievanceId);
                grievanceDetailsContent.querySelector("#statusUpdateMessage").textContent = "Resolution evidence approved.";
            } catch (error) {
                status.textContent = error.message;
            } finally {
                button.disabled = false;
            }
        });
    }

    function setupWorkOrderForm(form, grievanceId) {
        form.addEventListener("submit", async event => {
            event.preventDefault();
            const statusEl = form.querySelector("[role=status]");
            const button = form.querySelector("button[type=submit]");
            button.disabled = true;
            try {
                const response = await fetch(
                    `${OFFICER_API_URL}/grievances/officer/grievances/${encodeURIComponent(grievanceId)}/work-orders`,
                    {
                        method: "POST",
                        credentials: "include",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({
                            assigned_field_officer_id: Number(form.elements.assigned_field_officer_id.value),
                            title: form.elements.title.value,
                            instructions: form.elements.instructions.value,
                        }),
                    }
                );
                const data = await response.json();
                if (!response.ok) throw new Error(data.detail || "Could not dispatch work order.");
                await loadOfficerGrievances();
                await viewGrievanceDetails(grievanceId);
                municipal.refreshBoard();
            } catch (error) {
                statusEl.textContent = error.message;
            } finally {
                button.disabled = false;
            }
        });
    }

    function setupLifecycleActions(container, grievanceId) {
        container.querySelectorAll("[data-wo-update]").forEach(btn => {
            btn.addEventListener("click", async () => {
                btn.disabled = true;
                try {
                    const woId = btn.dataset.woUpdate;
                    const nextStatus = btn.dataset.woStatus;
                    const response = await fetch(
                        `${OFFICER_API_URL}/grievances/officer/work-orders/${encodeURIComponent(woId)}`,
                        {
                            method: "PUT",
                            credentials: "include",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({ status: nextStatus, completion_notes: "" }),
                        }
                    );
                    if (!response.ok) {
                        const err = await response.json();
                        throw new Error(err.detail || "Could not update work order.");
                    }
                    await loadOfficerGrievances();
                    await viewGrievanceDetails(grievanceId);
                    municipal.refreshBoard();
                } catch (error) {
                    const msg = container.querySelector("#statusUpdateMessage");
                    if (msg) msg.textContent = error.message;
                    btn.disabled = false;
                }
            });
        });
        container.querySelectorAll(".appeal-review-form").forEach(form => {
            form.addEventListener("submit", async event => {
                event.preventDefault();
                const statusEl = form.querySelector("[role=status]");
                const button = form.querySelector("button[type=submit]");
                button.disabled = true;
                try {
                    const appealId = form.dataset.appealId;
                    const response = await fetch(
                        `${OFFICER_API_URL}/grievances/officer/appeals/${encodeURIComponent(appealId)}/review`,
                        {
                            method: "POST",
                            credentials: "include",
                            headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({
                                status: form.elements.status.value,
                                resolution_notes: form.elements.resolution_notes.value,
                            }),
                        }
                    );
                    const data = await response.json();
                    if (!response.ok) throw new Error(data.detail || "Could not save appeal decision.");
                    await loadOfficerGrievances();
                    await viewGrievanceDetails(grievanceId);
                } catch (error) {
                    statusEl.textContent = error.message;
                } finally {
                    button.disabled = false;
                }
            });
        });
    }

    // Update grievance status
    function setupRoutingCorrection(form, grievance) {
        const input = form.elements;
        const message = form.querySelector('[role="status"]');
        let offices = [];
        let lookup = 0;
        const request = async (path, options = {}) => {
            const response = await fetch(`${OFFICER_API_URL}${path}`, { credentials: "include", ...options });
            const data = await response.json();
            if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Routing request failed.");
            return data;
        };
        const showOfficers = () => {
            const selected = offices.find(office => office.code === input.office.value);
            input.officer.replaceChildren(new Option("Unassigned", ""));
            for (const officer of selected?.officers || []) {
                input.officer.add(new Option(officer.name, officer.id));
            }
            input.officer.required = input.office.value !== "GBA";
        };
        const loadOffices = async () => {
            const id = ++lookup;
            input.office.replaceChildren(new Option("Unassigned triage", "GBA"));
            offices = [];
            showOfficers();
            if (!input.ward.value) return;
            try {
                const result = await request(`/grievances/officer/routing-options?ward_id=${encodeURIComponent(input.ward.value)}`);
                if (id !== lookup) return;
                offices = result.organizations;
                for (const office of offices) input.office.add(new Option(office.name, office.code));
                message.textContent = offices.length ? "" : "No authorized officer is configured for this ward.";
            } catch (error) {
                if (id === lookup) message.textContent = error.message;
            }
        };
        if (grievance.ward_id) {
            input.ward.add(new Option(grievance.ward_name_en || "Current ward", grievance.ward_id, true, true));
            void loadOffices();
        }
        const find = form.querySelector("[data-find-ward]");
        find.addEventListener("click", async () => {
            const search = input.wardQuery.value.trim();
            if (!search) return;
            find.disabled = input.ward.disabled = true;
            try {
                const result = await request(`/api/v1/jurisdictions/wards?q=${encodeURIComponent(search)}&limit=50`);
                input.ward.replaceChildren(new Option("Needs location review", ""));
                for (const ward of result.items) {
                    input.ward.add(new Option(`${ward.name_en} · ${ward.corporation_code} · ${ward.ward_number}`, ward.ward_id));
                }
                await loadOffices();
                message.textContent = result.items.length ? "Select the matching ward." : "No ward found. You can keep the report in triage.";
            } catch (error) {
                message.textContent = error.message;
            } finally {
                find.disabled = input.ward.disabled = false;
            }
        });
        input.ward.addEventListener("change", loadOffices);
        input.office.addEventListener("change", showOfficers);
        form.addEventListener("submit", async event => {
            event.preventDefault();
            const submit = form.querySelector('[type="submit"]');
            submit.disabled = true;
            try {
                await request(`/grievances/officer/grievances/${encodeURIComponent(grievance.grievance_id)}/routing`, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({
                        expected_org_id: grievance.department_id,
                        ward_id: input.ward.value ? Number(input.ward.value) : null,
                        organization_code: input.office.value,
                        officer_id: input.officer.value ? Number(input.officer.value) : null,
                        reason: input.reason.value,
                    }),
                });
                await loadOfficerGrievances();
                await viewGrievanceDetails(grievance.grievance_id);
                const updated = grievanceDetailsContent.querySelector("#routingSaveStatus");
                if (updated) updated.textContent = "Routing saved.";
            } catch (error) {
                message.textContent = error.message;
            } finally {
                submit.disabled = false;
            }
        });
    }

    async function updateGrievanceStatus(grievanceId, newStatus) {

        const officer = getOfficer();

        if (!officer) return;

        const saveButton =
            document.getElementById("saveGrievanceStatus");

        const message =
            document.getElementById("statusUpdateMessage");

        saveButton.disabled = true;
        saveButton.textContent = "Updating...";

        message.textContent = "Saving new status...";
        message.style.color = "var(--link)";

        try {

            const response = await fetch(
                `${OFFICER_API_URL}/grievances/officer/grievances/${encodeURIComponent(grievanceId)}/status`,
                {
                    method: "PUT",
                    credentials: "include",
                    headers: {
                        "Accept": "application/json",
                        "Content-Type": "application/json"
                    },

                    body: JSON.stringify({
                        status: newStatus,
                        remark: document.getElementById("grievanceRemark").value
                    })
                }
            );

            const data = await response.json();

            if (response.status === 401) {

                localStorage.removeItem("officer");

                window.location.href = "officer-login.html";
                return;
            }

            if (!response.ok) {
                throw new Error(
                    data.detail || "Unable to update grievance status."
                );
            }

            // Reload the dashboard table and statistics
            await loadOfficerGrievances();

            // Reload the modal with the updated status
            await viewGrievanceDetails(grievanceId);

            const updatedMessage =
                document.getElementById("statusUpdateMessage");

            if (updatedMessage) {
                updatedMessage.textContent =
                    "Status updated successfully!";

                updatedMessage.style.color = "var(--success)";
            }

        } catch (error) {

            console.error("Status update error:", error);

            message.textContent =
                error.message || "Could not update status.";

            message.style.color = "var(--danger)";

            saveButton.disabled = false;
            saveButton.textContent = "Update Status";

        }

    }


    // Handle View Details button clicks
    grievancesTable.addEventListener("click", function (event) {

        const button = event.target.closest(".view-details-btn");

        if (!button) return;

        const grievanceId = button.dataset.grievanceId;

        viewGrievanceDetails(grievanceId);

    });


    // Handle Update Status button clicks
    grievanceDetailsContent.addEventListener("click", function (event) {

        const button = event.target.closest("#saveGrievanceStatus");

        if (!button) return;

        const grievanceId = button.dataset.grievanceId;

        const statusDropdown =
            document.getElementById("newGrievanceStatus");

        const newStatus = statusDropdown.value;

        if (!newStatus) {
            alert("Please select a new status first.");
            return;
        }

        updateGrievanceStatus(grievanceId, newStatus);

    });


    function closeDetails() {
        if (activeGrievance === null) return;
        const previous = activeGrievance;
        activeGrievance = null;
        activeGrievanceVersion = null;
        detailRequest++;
        grievanceDetailsModal.style.display = "none";
        grievanceDetailsContent.replaceChildren();
        positionInspector();
        markSelectedCase();
        const target = detailTrigger?.isConnected
            ? detailTrigger
            : document.querySelector('[data-board-case="' + Number(previous) + '"], [data-grievance-id="' + Number(previous) + '"]');
        (target?.getClientRects().length ? target : document.getElementById("staffView"))
            .focus({ preventScroll: true });
        detailTrigger = null;
    }

    closeGrievanceModal.addEventListener("click", closeDetails);
    grievanceDetailsModal.addEventListener("click", event => {
        if (event.target === grievanceDetailsModal) closeDetails();
    });
    document.addEventListener("keydown", event => {
        if (activeGrievance === null) return;
        if (event.key === "Escape") {
            closeDetails();
        } else if (event.key === "Tab" && grievanceDetailsModal.hasAttribute("aria-modal")) {
            const controls = [...dialog.querySelectorAll(
                'button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), a[href], summary'
            )].filter(control => control.getClientRects().length);
            const first = controls[0];
            const last = controls[controls.length - 1];
            if (event.shiftKey && document.activeElement === first) {
                event.preventDefault();
                last.focus();
            } else if (!event.shiftKey && (document.activeElement === last || !dialog.contains(document.activeElement))) {
                event.preventDefault();
                first.focus();
            }
        }
    });

    const advancedFilters = [categoryFilter, wardFilter, evidenceFilter];
    for (const filter of advancedFilters) filter.addEventListener("change", filterGrievances);
    document.getElementById("clearAdvancedCases").onclick = () => {
        for (const filter of advancedFilters) filter.value = "";
        filterGrievances();
    };
    // Search
    searchInput.addEventListener("input", filterGrievances);

    // Status filter
    statusFilter.addEventListener("change", filterGrievances);

    // Priority filter
    priorityFilter.addEventListener("change", filterGrievances);

    // Source filter
    routingFilter?.addEventListener("change", filterGrievances);

    if (sourceFilter) {
        sourceFilter.addEventListener("change", filterGrievances);
    }

    document.getElementById("slaFilter").addEventListener("change", filterGrievances);
    document.getElementById("resetMunicipalFilters").addEventListener("click", () => {
        for (const field of [searchInput, statusFilter, sourceFilter, priorityFilter, document.getElementById("slaFilter"), ...advancedFilters]) field.value = "";
        statusFilter.dispatchEvent(new Event("change"));
    });
    document.getElementById("municipalBoard").addEventListener("click", event => {
        const caseButton = event.target.closest("[data-board-case]");
        if (caseButton) void viewGrievanceDetails(caseButton.dataset.boardCase);
    });
    // Refresh
    refreshButton.addEventListener("click", () => {
        loadOfficerGrievances();
        refreshHealth();
    });


    // Load dashboard when page opens
    loadOfficerGrievances();
    refreshHealth();
    window.setInterval(() => {
        if (document.visibilityState !== "visible") return;
        loadOfficerGrievances({ background: true });
        refreshHealth();
        const section = grievanceDetailsContent.querySelector("#grievanceConversation");
        if (!conversationBusy) section?.refreshConversation?.();
    }, 10000);
    document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible") loadOfficerGrievances({ background: true });
    });
})();
