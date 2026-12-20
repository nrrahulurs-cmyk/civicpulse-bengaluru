const municipal = (() => {
  const board = document.getElementById("municipalBoard");
  const onMunicipal = () => document.body.classList.contains("municipal");
  const escape = (value) => {
    const text = document.createElement("span");
    text.textContent = value ?? "";
    return text.innerHTML.replaceAll('"', "&quot;");
  };
  const ist = new Intl.DateTimeFormat("en-IN", {
    timeZone: "Asia/Kolkata",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
  const completed = new Set(["completed", "cancelled"]);
  const statuses = {
    pending: "Pending",
    dispatched: "Dispatched",
    in_progress: "In progress",
    completed: "Completed",
    cancelled: "Cancelled",
  };
  let view;
  let request = 0;
  let deadlineSnapshot = "";
  let selectedPanel = "case";

  function deadline(grievance) {
    if (["Resolved", "Rejected"].includes(grievance.status))
      return { key: "closed", label: "Closed" };
    if (grievance.sla_paused) return { key: "paused", label: "Paused" };
    const due = Date.parse(grievance.sla_due_at);
    if (!Number.isFinite(due)) return { key: "none", label: "No deadline" };
    const remaining = due - Date.now();
    return {
      key: remaining < 0 ? "overdue" : remaining < 86400000 ? "soon" : "scheduled",
      label: remaining < 0 ? "Overdue" : remaining < 86400000 ? "Due within 24h" : "Scheduled",
      date: ist.format(due) + " IST",
    };
  }

  function deadlinesChanged(grievances) {
    if (!onMunicipal()) return false;
    const current = grievances.map((grievance) => deadline(grievance).key).join("|");
    if (current === deadlineSnapshot) return false;
    deadlineSnapshot = current;
    return true;
  }

  function decorateQueue(body, grievances) {
    if (!onMunicipal()) return;
    const filtered = new Map(grievances.map((g) => [String(g.grievance_id), g]));
    for (const button of body.querySelectorAll("[data-grievance-id]")) {
      const grievance = filtered.get(button.dataset.grievanceId);
      const due = deadline(grievance);
      const chip = document.createElement("small");
      chip.className = "deadline";
      chip.dataset.deadline = due.key;
      chip.textContent = due.label;
      if (due.date) chip.title = due.date;
      button.closest("tr").cells[4].append(chip);
      button.textContent = "Open case";
      button.setAttribute(
        "aria-label",
        "Open case " + (grievance.tracking_code || grievance.grievance_id),
      );
    }
  }

  function setDrawerInert(value) {
    for (const element of document.querySelectorAll(
      "body > aside, body > header, body > main, .civic-skip",
    )) {
      element.inert =
        value ||
        (element.matches(".civic-sidebar") &&
          matchMedia("(max-width: 900px)").matches &&
          !element.classList.contains("is-open"));
    }
  }

  function organizeCase(content, grievance, data, opening) {
    const wrapper = content.querySelector(".officer-details");
    const hero = document.createElement("div");
    hero.className = "case-hero";
    const title = document.createElement("h3");
    title.textContent = grievance.title;
    const meta = document.createElement("p");
    meta.textContent = [
      grievance.tracking_code || "#" + grievance.grievance_id,
      grievance.status,
      grievance.priority + " priority",
    ].join(" · ");
    hero.append(meta, title);

    const sections = new Map();
    let section;
    function addPanel(name) {
      section = document.createElement("section");
      section.dataset.municipalPanel = name;
      sections.set(name, section);
    }
    addPanel("case");
    for (const node of [...wrapper.children]) {
      if (node.dataset.caseGroup) addPanel(node.dataset.caseGroup);
      else section.append(node);
    }

    const caseSection = sections.get("case");
    const work = sections.get("work");
    const evidence = sections.get("resolution");
    const status = document.createElement("section");
    status.className = "case-update";
    const statusTitle = evidence.querySelector("h3");
    if (statusTitle) {
      for (let node = statusTitle; node;) {
        const next = node.nextElementSibling;
        status.append(node);
        node = next;
      }
      caseSection.prepend(status);
    } else {
      caseSection.prepend(evidence.querySelector("#statusUpdateMessage"));
    }

    // Keep reference and status in the drawer heading and group the remaining facts.
    for (const p of [...caseSection.children].filter((node) => node.tagName === "P")) {
      const key = p.querySelector("strong")?.textContent;
      if (["Tracking Reference:", "Title:", "Current Status:"].includes(key)) p.remove();
    }
    const supporting = caseSection.querySelector(".officer-evidence");
    if (supporting) {
      const pinCard = supporting.querySelector('[data-evidence-section="location"]');
      if (pinCard) sections.get("location").prepend(pinCard);
      evidence.prepend(supporting);
      addComparison(supporting);
    }
    // Keep the assignment and transfer history with field work orders.
    const decisions = sections.get("decisions");
    const assignment = [...decisions.querySelectorAll("h3")].find(
      (h) => h.textContent === "Assignment and Transfer History",
    );
    if (assignment) {
      for (let node = assignment; node;) {
        const next = node.nextElementSibling;
        work.append(node);
        node = next;
      }
    }

    const nav = document.createElement("div");
    nav.className = "case-nav";
    nav.setAttribute("role", "group");
    nav.setAttribute("aria-label", "Case sections");
    const groups = {
      case: "Overview",
      location: "Location",
      work: "Assignments",
      resolution: "Evidence",
      history: "History",
      messages: "Messages",
      decisions: "Appeals",
    };
    const select = (key) => {
      selectedPanel = key;
      for (const [name, panel] of sections) panel.hidden = name !== key;
      for (const button of nav.children)
        button.setAttribute("aria-pressed", String(button.dataset.panel === key));
      content.closest(".civic-dialog").scrollTop = 0;
    };
    for (const [name, label] of Object.entries(groups)) {
      if (!sections.get(name)?.children.length) continue;
      const button = document.createElement("button");
      button.type = "button";
      button.dataset.panel = name;
      button.textContent = label;
      button.onclick = () => select(name);
      nav.append(button);
    }
    const feedback =
      wrapper.querySelector("#statusUpdateMessage") ||
      caseSection.querySelector("#statusUpdateMessage");
    wrapper.replaceChildren(hero, nav, ...sections.values(), feedback);
    if (opening || !sections.get(selectedPanel)?.children.length)
      selectedPanel = opening && !board.hidden ? "work" : "case";
    select(selectedPanel);
    const due = document.createElement("small");
    const current = deadline({ ...grievance, sla_paused: data.sla_paused });
    due.className = "deadline";
    due.dataset.deadline = current.key;
    due.textContent = current.date ? current.label + " · " + current.date : current.label;
    hero.append(due);
  }

  function addComparison(evidence) {
    const photos = [...evidence.querySelectorAll('[data-evidence-kind="image"]')];
    const before = photos.find(
      (card) => card.querySelector("h4")?.textContent === "Attached Photograph",
    );
    const after = photos.find(
      (card) => card.querySelector("h4")?.textContent === "Approved Resolution Photograph",
    );
    if (!before || !after) return;
    const comparison = document.createElement("details");
    comparison.className = "evidence-comparison";
    comparison.innerHTML =
      '<summary>Compare intake and resolution photos</summary><div class="comparison-stage"></div><label>Reveal resolution photo <input type="range" min="0" max="100" value="50"></label>';
    const stage = comparison.querySelector(".comparison-stage");
    for (const [card, label] of [
      [before, "Intake photo"],
      [after, "Approved resolution photo"],
    ]) {
      const image = document.createElement("img");
      image.src = card.querySelector("img").src;
      image.alt = label;
      image.loading = "lazy";
      stage.append(image);
    }
    const slider = comparison.querySelector("input");
    slider.oninput = () => stage.style.setProperty("--reveal", slider.value + "%");
    evidence.prepend(comparison);
  }

  function renderBoard(orders) {
    const workers = view === "#fieldWorkers";
    board.innerHTML =
      '<div class="municipal-board-head"><div><h2></h2><p></p></div><button type="button" data-board-refresh>Refresh</button></div><div class="municipal-board-controls"><input type="search" aria-label="Search field operations" placeholder="Search name, order or reference…"><select aria-label="Filter work order status"><option value="">All statuses</option></select></div><div data-board-results></div>';
    board.querySelector("h2").textContent = workers ? "Field workers" : "Work orders";
    board.querySelector("p").textContent = workers
      ? "Assignees on work orders in your authorized queue"
      : "Dispatch and track field work from its grievance";
    const search = board.querySelector("input");
    const filter = board.querySelector("select");
    for (const [code, label] of Object.entries(statuses)) filter.add(new Option(label, code));
    function render() {
      const query = search.value.trim().toLowerCase();
      const matching = orders.filter(
        (order) =>
          (!filter.value || order.status === filter.value) &&
          [order.title, order.reference, order.assignee].some((value) =>
            String(value ?? "")
              .toLowerCase()
              .includes(query),
          ),
      );
      const caseButton = (order) =>
        '<button class="work-open" type="button" data-board-case="' +
        Number(order.case_id) +
        '">' +
        escape(order.reference) +
        "</button>";
      let headers;
      let rows;
      if (workers) {
        const grouped = new Map();
        for (const order of matching.filter((o) => o.assignee_id !== null)) {
          const group = grouped.get(order.assignee_id) || [];
          group.push(order);
          grouped.set(order.assignee_id, group);
        }
        headers = ["Assignee", "Open orders", "Completed", "Cases"];
        rows = [...grouped.values()].map((group) => [
          escape(group[0].assignee),
          group.filter((o) => !completed.has(o.status)).length,
          group.filter((o) => o.status === "completed").length,
          "<details><summary>View cases</summary>" +
            [...new Map(group.map((o) => [o.case_id, o])).values()].map(caseButton).join(" ") +
            "</details>",
        ]);
      } else {
        headers = ["Work order", "Assignee", "Status", "Case"];
        rows = matching.map((o) => [
          escape(o.title) + " <small>#" + Number(o.id) + "</small>",
          escape(o.assignee || "Unavailable"),
          escape(statuses[o.status] || o.status),
          caseButton(o),
        ]);
      }
      board.querySelector("[data-board-results]").innerHTML = rows.length
        ? "<table><thead><tr>" +
          headers.map((h) => "<th scope=col>" + h + "</th>").join("") +
          "</tr></thead><tbody>" +
          rows
            .map(
              (row) =>
                "<tr>" +
                row
                  .map((cell, i) => '<td data-label="' + headers[i] + '">' + cell + "</td>")
                  .join("") +
                "</tr>",
            )
            .join("") +
          "</tbody></table>"
        : '<p role="status">No matching ' +
          (workers ? "assignees" : "work orders") +
          " in your queue.</p>";
    }
    search.oninput = filter.onchange = render;
    render();
  }

  async function refreshBoard() {
    if (board.hidden) return;
    const id = ++request;
    board.innerHTML = '<p role="status">Loading field operations…</p>';
    try {
      const response = await fetch(API_URL + "/grievances/officer/work-board", {
        cache: "no-store",
      });
      if (!response.ok) throw new Error();
      const { orders } = await response.json();
      if (request === id) renderBoard(orders);
    } catch {
      if (request === id)
        board.innerHTML =
          '<p role="alert">Field operations are unavailable.</p><button type="button" data-board-refresh>Retry</button>';
    }
  }

  board.addEventListener("click", (e) => {
    if (e.target.closest("[data-board-refresh]")) void refreshBoard();
  });
  function navigate(hash, enabled) {
    if (view === hash && enabled && !board.hidden) return;
    view = hash;
    request++;
    board.hidden = !enabled || !["#workOrders", "#fieldWorkers"].includes(hash);
    if (!board.hidden) void refreshBoard();
    else board.replaceChildren();
  }

  return {
    deadline,
    deadlinesChanged,
    decorateQueue,
    setDrawerInert,
    organizeCase,
    navigate,
    refreshBoard,
  };
})();
