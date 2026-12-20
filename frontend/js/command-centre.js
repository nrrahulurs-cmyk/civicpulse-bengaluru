// The server authorizes each resource. All charts use the current, scoped grievance list.
const commandCentre = (() => {
  const $ = (id) => document.getElementById(id);
  const content = $("cityContent");
  const adminPages = ["#users", "#departments", "#workers", "#audit", "#settings"];
  let view = "",
    rows = [],
    request = 0,
    pageNo = 0,
    lastFilter = "",
    enabled = false;
  const esc = (value) =>
    String(value ?? "").replace(
      /[&<>"']/g,
      (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c],
    );
  const human = (value) =>
    String(value || "Unknown")
      .toLowerCase()
      .replaceAll("_", " ")
      .replace(/^./, (c) => c.toUpperCase());
  const fmt = new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    dateStyle: "medium",
    timeStyle: "short",
  });
  const terminal = new Set(["Resolved", "Closed", "Rejected"]);
  const btn = (text, action, id = "") =>
    `<button type="button" data-action="${action}" data-id="${esc(id)}">${esc(text)}</button>`;
  const options = (list) =>
    list.map((v) => `<option value="${esc(v)}">${esc(human(v))}</option>`).join("");
  const preferences = { size: 10, density: "comfortable" };
  try {
    const saved = JSON.parse(localStorage.getItem("city-display"));
    if ([10, 25, 50].includes(saved?.size)) preferences.size = saved.size;
    if (saved?.density === "compact") preferences.density = "compact";
  } catch {
    /* Use defaults. */
  }
  async function api(path, method = "GET", body) {
    const response = await fetch(API_URL + "/api/v1/" + path, {
      method,
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (response.status === 401) {
      location.replace("officer-login.html");
      throw Error("Session expired.");
    }
    if (!response.ok)
      throw Error(
        response.status === 403
          ? "Access denied."
          : response.status === 409
            ? "This record changed. Refresh to review it."
            : "Request failed. Please retry.",
      );
    return response.json();
  }
  function countBy(items, key) {
    const groups = new Map();
    for (const row of items) {
      const label = key(row) || "Unspecified";
      groups.set(label, (groups.get(label) || 0) + 1);
    }
    return [...groups].sort((a, b) => b[1] - a[1]);
  }
  function chartTable(label, values) {
    return (
      '<details class="chart-data"><summary>View data</summary><table><thead><tr><th scope="col">' +
      esc(label) +
      '</th><th scope="col">Reports</th></tr></thead><tbody>' +
      values
        .map(
          ([name, count]) =>
            '<tr><th scope="row">' + esc(name) + "</th><td>" + count + "</td></tr>",
        )
        .join("") +
      "</tbody></table></details>"
    );
  }
  const chartColors = [
    "var(--chart-1)",
    "var(--chart-2)",
    "var(--chart-3)",
    "var(--chart-4)",
    "var(--chart-5)",
    "var(--chart-6)",
    "var(--chart-7)",
  ];
  function bars(title, items, key, limit = 6) {
    const groups = countBy(items, key);
    const total = Math.max(1, items.length);
    const peak = groups.length ? groups[0][1] : 1;
    return `<section><h3>${esc(title)} <small>${items.length} total</small></h3>${
      groups.length
        ? `<div class="cp-bar-list">${groups
            .slice(0, limit)
            .map(([name, n], idx) => {
              const widthPct = Math.max(4, Math.round((n / peak) * 100));
              const sharePct = Math.round((n / total) * 100);
              const fill = chartColors[idx % chartColors.length];
              return `<div class="metric" title="${esc(name)}: ${n} (${sharePct}%)"><span class="metric-label" title="${esc(name)}">${esc(name)}</span><div class="cp-bar-track" aria-hidden="true"><div class="cp-bar-fill" style="width:${widthPct}%;background:${fill}"></div></div><b>${n} <small class="metric-pct">${sharePct}%</small></b></div>`;
            })
            .join("")}</div>`
        : "<p>No grievances in this period.</p>"
    }${groups.length ? chartTable(title, groups) : ""}</section>`;
  }
  function donut(title, items, key) {
    const groups = countBy(items, key);
    const total = items.length;
    if (!total) {
      return `<section><h3>${esc(title)}</h3><p>No grievances in this period.</p></section>`;
    }
    const radius = 52;
    const circumference = 2 * Math.PI * radius;
    let offset = 0;
    const slices = groups.slice(0, 6);
    const segments = slices
      .map(([name, n], idx) => {
        const frac = n / total;
        const dash = frac * circumference;
        const seg = `<circle cx="72" cy="72" r="${radius}" fill="none" stroke="${chartColors[idx % chartColors.length]}" stroke-width="18" stroke-dasharray="${dash.toFixed(2)} ${(circumference - dash).toFixed(2)}" stroke-dashoffset="${(-offset).toFixed(2)}" transform="rotate(-90 72 72)"><title>${esc(name)}: ${n}</title></circle>`;
        offset += dash;
        return seg;
      })
      .join("");
    const legend = slices
      .map(([name, n], idx) => {
        const pct = Math.round((n / total) * 100);
        return `<li><span class="cp-legend-dot" style="background:${chartColors[idx % chartColors.length]}"></span><span class="cp-legend-name">${esc(name)}</span><b>${n} (${pct}%)</b></li>`;
      })
      .join("");
    return `<section><h3>${esc(title)} <small>${total} total</small></h3>
      <div class="cp-donut-wrap">
        <svg class="cp-donut-svg" viewBox="0 0 144 144" role="img" aria-label="${esc(title + ": " + slices.map(([k, v]) => k + " " + v).join(", "))}">
          <circle cx="72" cy="72" r="${radius}" fill="none" stroke="var(--surface-2)" stroke-width="18"/>
          ${segments}
          <text x="72" y="68" text-anchor="middle" class="cp-donut-num">${total}</text>
          <text x="72" y="85" text-anchor="middle" class="cp-donut-sub">reports</text>
        </svg>
        <ul class="cp-donut-legend">${legend}</ul>
      </div>
      ${chartTable(title, groups)}</section>`;
  }
  const IST_OFFSET_MS = 330 * 60 * 1000;
  const dateKey = (date) => new Date(+date + IST_OFFSET_MS).toISOString().slice(0, 10);
  function trend(days, items = rows) {
    const now = Date.now();
    const dates = Array.from({ length: days }, (_, i) => dateKey(now - (days - 1 - i) * 86400000));
    const counts = new Map(countBy(items, (row) => dateKey(new Date(row.created_at))));
    const values = dates.map((d) => counts.get(d) || 0);
    const max = Math.max(1, ...values);
    return `<section class="trend"><h3>Daily intake <small>Last ${days} days · IST (peak ${max})</small></h3>
 <div class="plot" role="img" aria-label="${esc(dates.map((d, i) => d + " " + values[i]).join(", "))}">${dates.map((d, i) => `<div title="${d} · ${values[i]} grievances"><b>${values[i] || ""}</b><svg viewBox="0 0 20 100" preserveAspectRatio="none" aria-hidden="true"><rect x="0" y="${100 - (96 * values[i]) / max}" width="20" height="${Math.max(2, (96 * values[i]) / max)}" rx="3" class="${values[i] ? "volume" : "baseline"}"/></svg><small>${d.slice(-2)}</small></div>`).join("")}</div>${chartTable(
   "Date · IST",
   dates.map((date, index) => [date, values[index]]),
 )}</section>`;
  }
  function charts() {
    const overview = view === "#officerOverview";
    const days = Number($("range")?.value || 14);
    const since = dateKey(Date.now() - (days - 1) * 86400000);
    const selected = rows.filter((r) => dateKey(new Date(r.created_at)) >= since);
    const items = overview ? rows : selected;
    const grid = overview
      ? trend(14) + donut("Status mix · all time", rows, (x) => x.status)
      : trend(days, items) +
        donut("Lifecycle status", items, (x) => x.status) +
        bars("Categories", items, (x) => x.category, 10) +
        bars("Wards by volume", items, (x) => x.ward_name_en || "Ward pending", 10) +
        bars("Intake channels", items, (x) => human(x.source_channel)) +
        bars("Priority breakdown", items, (x) => x.priority);
    if (!overview && !$("range"))
      content.innerHTML =
        '<div class="city-top"><h2>City intelligence &amp; analytics</h2><div class="city-tools"><a class="city-map-link" href="http://127.0.0.1:3001" target="_blank" rel="noopener noreferrer">Open 369-ward GIS map ↗</a><select id="range" aria-label="Reporting period"><option value="7">Last 7 days</option><option value="14" selected>Last 14 days</option><option value="30">Last 30 days</option></select></div></div><p id="periodSummary"></p><div id="charts"></div>';
    if (overview) content.innerHTML = '<div id="charts"></div>';
    else {
      $("range").onchange = charts;
      $("periodSummary").textContent =
        selected.length +
        (selected.length === 1 ? " grievance" : " grievances") +
        " received · " +
        selected.filter((x) => !terminal.has(x.status)).length +
        " still open · " +
        selected.filter((x) => x.routing_disposition === "unassigned_triage").length +
        " awaiting routing";
    }
    $("charts").innerHTML = grid;
  }
  function page(items, render) {
    if (!enabled) return items;
    const filter = [
      view,
      ...Array.from(
        document.querySelectorAll(".officer-filters input, .officer-filters select"),
        (e) => e.value,
      ),
    ].join("|");
    if (filter !== lastFilter) {
      pageNo = 0;
      lastFilter = filter;
    }
    const size = preferences.size;
    pageNo = Math.min(pageNo, Math.max(0, Math.ceil(items.length / size) - 1));
    const start = pageNo * size;
    const pager = $("cityPages");
    pager.hidden = items.length <= size;
    if (!pager.hidden) {
      pager.innerHTML = `<span>${start + 1}–${Math.min(start + size, items.length)} of ${items.length}</span>${btn("Previous", "prev")}${btn("Next", "next")}`;
      const [prev, next] = pager.querySelectorAll("button");
      prev.disabled = !pageNo;
      next.disabled = start + size >= items.length;
      for (const b of [prev, next])
        b.onclick = () => {
          pageNo += b === prev ? -1 : 1;
          render();
          $("officerQueue").scrollIntoView();
        };
    }
    return items.slice(start, start + size);
  }
  function directory(headers, body, empty = "No matching records.") {
    return `<div class="directory"><table><thead><tr>${headers.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${body.map((cells) => `<tr>${cells.map((v, i) => `<td data-label="${headers[i]}">${v}</td>`).join("")}</tr>`).join("")}</tbody></table>${body.length ? "" : `<p>${empty}</p>`}</div>`;
  }
  const badge = (active) =>
    `<span class="city-state" data-active="${active}">${active ? "Active" : "Inactive"}</span>`;
  const label = (main, sub) => `<b>${esc(main)}</b><small>${esc(sub)}</small>`;
  function renderList(title, headers, records, extra = "", empty) {
    content.innerHTML = `<div class="city-top"><h2>${title}</h2>${btn("Refresh", "reload")}</div>${extra}<div class="city-top"><input id="citySearch" type="search" placeholder="Search ${title.toLowerCase()}…" aria-label="Search ${title}"><span id="matches"></span></div><div id="directory"></div><p id="cityNotice" role="status"></p>`;
    const search = $("citySearch");
    search.oninput = () => {
      const query = search.value.toLowerCase().trim();
      const found = records.filter((r) => r.text.toLowerCase().includes(query));
      $("matches").textContent = found.length + " of " + records.length;
      $("directory").innerHTML = directory(
        headers,
        found.map((r) => r.cells),
        query ? undefined : empty,
      );
    };
    search.oninput();
  }
  function showOperations(data, officers, requests) {
    const orgName = (id) => data.organizations.find((o) => o.id === id)?.name || "Unassigned";
    const worker = view === "#workers";
    if (view === "#departments") {
      const totals = new Map(countBy(rows, (r) => r.department_id));
      const open = new Map(
        countBy(
          rows.filter((r) => !terminal.has(r.status)),
          (r) => r.department_id,
        ),
      );
      const staff = new Map(
        countBy(
          officers.filter((r) => r.is_active),
          (r) => r.org_id,
        ),
      );
      renderList(
        "Departments",
        ["Organization", "Type", "Active staff", "Open", "Total", "Status"],
        data.organizations.map((o) => ({
          text: [o.name, o.code, human(o.type)].join(" "),
          cells: [
            `<details><summary>${esc(o.name)}</summary><small>${esc(o.code)}</small>${
              officers
                .filter((person) => person.org_id === o.id && person.is_active)
                .map((person) => `<p>${esc(person.name)} · ${esc(human(person.role_code))}</p>`)
                .join("") || "<p>No active staff</p>"
            }</details>`,
            esc(human(o.type)),
            staff.get(o.id) || 0,
            open.get(o.id) || 0,
            totals.get(o.id) || 0,
            badge(o.active),
          ],
        })),
      );
      return;
    }
    const people = officers.filter((o) => !worker || o.role_code === "field_worker");
    const pending = requests.filter((r) => r.status === "pending");
    const review = pending.length
      ? `<details><summary>Access requests · ${pending.length} pending</summary>${directory(
          ["Applicant", "Requested access", "Justification", "Review"],
          pending.map((r) => [
            label(r.name, r.email),
            label(
              human(r.requested_role_code),
              orgName(r.requested_org_id) +
                " · Ward " +
                (r.requested_ward_id ?? "—") +
                " · Jurisdiction " +
                (r.requested_jurisdiction_id ?? "—"),
            ),
            esc(r.justification),
            btn("Review", "review", r.request_id),
          ]),
        )}</details>`
      : "";
    renderList(
      worker ? "Field workers" : "Staff users",
      worker
        ? ["Worker", "Organization", "Open orders", "Completed", "Status"]
        : ["Staff member", "Role", "Organization", "MFA", "Status", "Access"],
      people.map((o) => {
        const orders = data.workload.filter((w) => w.worker === o.officer_id);
        const total = (states) =>
          orders.reduce((n, w) => n + (states.includes(w.status) ? w.count : 0), 0);
        const org = orgName(o.org_id);
        return {
          text: [o.name, o.email, org, o.org_code, human(o.role_code)].join(" "),
          cells: worker
            ? [
                label(o.name, o.org_code),
                esc(org),
                `<details><summary>${total(["pending", "dispatched", "in_progress"])} open</summary>${["pending", "dispatched", "in_progress"].map((state) => `<small>${esc(human(state))} · ${total([state])}</small>`).join("")}</details>`,
                total(["completed"]),
                badge(o.is_active),
              ]
            : [
                label(o.name, o.email),
                esc(human(o.role_code).replace(/^Gba /, "GBA ")),
                esc(org),
                o.mfa_enabled ? "Enabled" : "Off",
                badge(o.is_active),
                o.officer_id === data.viewer ? "You" : btn("Manage", "manage", o.officer_id),
              ],
        };
      }),
      review,
      worker ? "No field workers are registered." : "No staff accounts found.",
    );
    content.onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      const id = Number(b.dataset.id);
      if (b.dataset.action === "reload") load();
      if (b.dataset.action === "manage") manage(officers.find((o) => o.officer_id === id));
      if (b.dataset.action === "review")
        manage(
          pending.find((r) => r.request_id === id),
          true,
        );
    };
  }
  function manage(person, review = false) {
    const dialog = document.createElement("dialog");
    dialog.className = "city-dialog";
    dialog.setAttribute("aria-labelledby", "manageTitle");
    const roles = [
      "field_worker",
      "ward_officer",
      "dept_officer",
      "supervisor",
      "corp_admin",
      "gba_admin",
      "auditor",
    ];
    dialog.innerHTML = `<form><h2 id="manageTitle">${esc(person.name)}</h2><p>${esc(person.email)}</p>${review ? `<label>Decision<select name="decision"><option value="approve">Approve</option><option value="reject">Reject</option></select></label><label>Review notes<textarea required maxlength="600" name="notes"></textarea></label>` : `<label>Action<select name="decision"><option value="role">Change role</option><option value="revoke">Revoke all sessions</option></select></label><label>Role<select name="role">${options(roles)}</select></label><p>Saving signs this user out. A role change replaces all existing scopes with the primary organization, jurisdiction and ward.</p>`}<label><input type="checkbox" required> I confirm this change</label><p role="alert"></p><div>${btn("Cancel", "cancel")}<button type="submit">Save</button></div></form>`;
    document.body.append(dialog);
    dialog.onclose = () => dialog.remove();
    dialog.querySelector("[data-action=cancel]").onclick = () => dialog.close();
    dialog.querySelector("form").onchange = (event) => {
      if (event.target.tagName === "SELECT") dialog.querySelector("input").checked = false;
    };
    const form = dialog.querySelector("form"),
      fields = form.elements;
    if (!review) {
      fields.role.value = person.role_code;
      fields.decision.onchange = () =>
        (fields.role.parentElement.hidden = fields.decision.value === "revoke");
    }
    form.onsubmit = async (e) => {
      e.preventDefault();
      const action = fields.decision.value;
      const error = form.querySelector("[role=alert]");
      if (action === "role" && fields.role.value === person.role_code) {
        error.textContent = "Select a different role.";
        return;
      }
      const path = review
        ? "admin/officer-onboarding/" + person.request_id + "/" + action
        : action === "role"
          ? "admin/officers/" + person.officer_id + "/permissions"
          : "admin/users/officer/" + person.officer_id + "/revoke-sessions";
      const payload = review
        ? { review_notes: fields.notes.value }
        : action === "role"
          ? {
              role_code: fields.role.value,
              org_id: person.org_id,
              jurisdiction_id: person.jurisdiction_id,
              ward_id: person.ward_id,
            }
          : undefined;
      const save = form.querySelector("[type=submit]");
      save.disabled = true;
      try {
        await api(path, action === "role" ? "PATCH" : "POST", payload);
        dialog.close();
        if (view === "#users") await load("Change saved.");
      } catch (err) {
        error.textContent = err.message;
        save.disabled = false;
      }
    };
    dialog.showModal();
  }
  function settings(data) {
    content.innerHTML = `<div class="city-top"><h2>Settings</h2>${btn("Refresh", "reload")}</div>
 <section><h3>Workspace preferences</h3><p>Saved in this browser.</p>
 <label>Table spacing<select id="density">${options(["comfortable", "compact"])}</select></label>
 <label>Grievances per page<select id="pageSize">${options([10, 25, 50])}</select></label>
 <label>Appearance<select id="appearance">${options(["light", "dark"])}</select></label><p role="status" id="cityNotice"></p></section>
 <section><h3>System health</h3>${directory(["Service", "Current value"], [["Environment", esc(data.environment)], ["Free-only messaging", data.free_only ? "Enabled" : "Disabled"], ["Telegram", esc(data.telegram_mode)], ...Object.entries(data.queues).map(([k, v]) => [esc(human(k)), esc(v)])])}</section>`;
    $("density").value = preferences.density;
    $("pageSize").value = preferences.size;
    $("appearance").value = document.documentElement.dataset.theme;
    content.onchange = () => {
      preferences.size = Number($("pageSize").value);
      preferences.density = $("density").value;
      document.body.dataset.density = preferences.density;
      if ($("appearance").value !== document.documentElement.dataset.theme)
        document.querySelector("[data-theme-toggle]").click();
      try {
        localStorage.setItem("city-display", JSON.stringify(preferences));
        $("cityNotice").textContent = "Preferences saved.";
      } catch {
        $("cityNotice").textContent = "Browser storage unavailable. Changes apply to this session.";
      }
    };
  }
  document.querySelector("[data-theme-toggle]").addEventListener("click", () =>
    queueMicrotask(() => {
      if ($("appearance")) $("appearance").value = document.documentElement.dataset.theme;
    }),
  );
  function audit(logs, history) {
    const more = logs.length > 50;
    renderList(
      "Audit logs",
      ["Time · IST", "Event", "Actor", "Target", "Integrity"],
      logs.slice(0, 50).map((l) => ({
        text: [
          human(l.event_type),
          l.actor_type,
          l.actor_id,
          l.target_type,
          /session/i.test(l.target_type) ? "" : l.target_id,
          l.request_id,
          l.audit_id,
        ].join(" "),
        cells: [
          fmt.format(new Date(l.created_at)),
          label(human(l.event_type), "#" + l.audit_id),
          label(human(l.actor_type), l.actor_id ?? "System"),
          label(human(l.target_type), /session/i.test(l.target_type) ? "Session" : l.target_id),
          `<details><summary>Hash</summary><code>${esc(l.entry_hash)}</code></details>`,
        ],
      })),
      `<div class="city-tools">${btn("Verify chain", "verify")}${history.length ? btn("Newer", "newer") : ""}${more ? btn("Older", "older") : ""}<span role="status" id="integrity"></span></div>`,
    );
    $("citySearch").placeholder = "Search this page…";
    content.onclick = async (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      switch (b.dataset.action) {
        case "reload":
          return load();
        case "older":
          return load("", [...history, logs[49].audit_id]);
        case "newer":
          return load("", history.slice(0, -1));
        case "verify": {
          const result = $("integrity");
          b.disabled = true;
          result.textContent = "Checking…";
          try {
            const check = await api("audit/verify");
            result.textContent = check.valid
              ? "Verified " + check.checked + " events."
              : "Integrity failure at #" + check.first_invalid_audit_id;
          } catch (err) {
            result.textContent = err.message;
          } finally {
            b.disabled = false;
          }
        }
      }
    };
  }
  async function load(message = "", history = []) {
    const current = ++request;
    content.onchange = null;
    content.onclick = (e) => {
      if (e.target.closest('[data-action="reload"]')) load();
    };
    content.innerHTML = '<p role="status">Loading…</p>';
    try {
      if (view === "#audit") {
        const data = await api(
          "audit/logs?limit=51" + (history.length ? "&before=" + history.at(-1) : ""),
        );
        if (request === current) audit(data.logs, history);
      } else if (view === "#settings") {
        const data = await api("admin/monitoring/summary");
        if (request === current) settings(data);
      } else {
        const [data, staff, pending] = await Promise.all([
          api("admin/operations"),
          api("admin/officers"),
          view === "#users" ? api("admin/officer-onboarding?status=pending") : { requests: [] },
        ]);
        if (request === current) showOperations(data, staff.officers, pending.requests);
      }
      if (current === request && message && $("cityNotice")) $("cityNotice").textContent = message;
    } catch (err) {
      if (request === current)
        content.innerHTML = `<p role="alert">${esc(err.message)}</p>${btn("Retry", "reload")}`;
    }
  }
  function clear() {
    ++request;
    rows = [];
    view = "";
    enabled = false;
    content.replaceChildren();
    content.hidden = true;
    $("cityHeading").hidden = $("cityPages").hidden = true;
    document.querySelector(".city-dialog")?.close();
    content.onchange = content.onclick = null;
  }
  function show(hash, authorized) {
    const saved = rows;
    clear();
    if (!authorized) return;
    rows = saved;
    view = hash;
    enabled = true;
    document.body.dataset.density = preferences.density;
    const overview = view === "#officerOverview";
    $("cityHeading").hidden = !overview;
    content.hidden = !overview && !adminPages.includes(view) && view !== "#analytics";
    if (adminPages.includes(view)) load();
    else if (!content.hidden) charts();
  }
  function update(data) {
    if (!enabled) return;
    rows = data;
    if (view === "#analytics" || view === "#officerOverview") charts();
  }
  return { show, clear, update, page };
})();
