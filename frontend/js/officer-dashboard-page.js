// The authenticated queue response supplies the role. Shortcuts only filter that queue.
const setStaffPortal = (() => {
  const byId = (id) => document.getElementById(id);
  const rail = byId("railToggle");
  const profile = byId("staffProfile");
  const links = [...document.querySelectorAll(".civic-sidebar nav a")];
  const status = byId("statusFilter");
  const routing = byId("routingFilter");
  const storageKey = "civicpulse-staff-rail";
  let currentRole;
  let isAdmin;

  function collapse(value) {
    document.body.classList.toggle("compact", value);
    rail.setAttribute("aria-expanded", String(!value));
    rail.title = value ? "Expand sidebar" : "Collapse sidebar";
    rail.setAttribute("aria-label", rail.title);
  }
  try {
    collapse(localStorage.getItem(storageKey) === "compact");
  } catch {
    collapse(false);
  }
  rail.onclick = () => {
    collapse(!document.body.classList.contains("compact"));
    try {
      localStorage.setItem(
        storageKey,
        document.body.classList.contains("compact") ? "compact" : "full",
      );
    } catch {
      /* Keep the current session usable without storage. */
    }
  };

  function dismiss() {
    profile.open = false;
    profile.querySelector("summary").focus();
  }
  document.addEventListener("keydown", (event) => {
    if (profile.open && event.key === "Escape") dismiss();
  });
  for (const event of ["click", "focusin"]) {
    document.addEventListener(event, (e) => {
      if (!profile.contains(e.target)) profile.open = false;
    });
  }

  const queues = { "#inProgress": "In Progress", "#verification": "Pending Verification" };
  function navigate(reset = true) {
    const current = links.find((link) => link.hash === location.hash && !link.hidden) || links[0];
    if (links.some((link) => link.hash === location.hash && link.hidden))
      history.replaceState(null, "", current.hash);
    for (const link of links) {
      if (link === current) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    const overview = current === links[0];
    byId("officerQueue").hidden =
      current.hasAttribute("data-admin") || current.hasAttribute("data-municipal");
    municipal.navigate(current.hash, Boolean(currentRole && !isAdmin));
    commandCentre.show(current.hash, isAdmin);
    byId("staffView").textContent = current.textContent;

    byId("officerOverview").hidden = !overview;
    document.title =
      current.textContent + " · " + byId("portalName").textContent + " | CivicPulse AI";
    if (reset) {
      byId("grievanceSearch").value =
        byId("sourceFilter").value =
        byId("priorityFilter").value =
          "";
      byId("slaFilter").value = "";
      for (const id of ["caseCategory", "caseWard", "caseEvidence"]) byId(id).value = "";
      byId("officerQueue").dispatchEvent(new Event("closecase"));
      routing.value = current.hash === "#triage" ? "unassigned_triage" : "";
      status.value = queues[current.hash] || "";
      status.dispatchEvent(new Event("change"));
      window.scrollTo(0, 0);
    }
  }
  window.addEventListener("hashchange", () => navigate());
  for (const link of [...links, byId("portalName"), document.querySelector(".civic-wordmark")]) {
    link.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      if (location.hash !== link.hash) history.pushState(null, "", link.hash);
      navigate();
      byId("staffView").focus({ preventScroll: true });
    });
  }
  for (const filter of [status, routing]) {
    filter.addEventListener("change", () => {
      if (
        (queues[location.hash] && status.value !== queues[location.hash]) ||
        (location.hash === "#triage" && !routing.value)
      ) {
        history.replaceState(null, "", "#officerQueue");
        navigate(false);
      }
    });
  }
  return (role) => {
    if (currentRole === role) return;
    currentRole = role;
    isAdmin = role === "gba_admin";
    document.body.classList.toggle("city", isAdmin);
    for (const el of document.querySelectorAll("[data-admin]")) el.hidden = !isAdmin;
    document.body.classList.toggle("municipal", Boolean(role && !isAdmin));
    byId("municipalFilters").hidden = !role || isAdmin;
    for (const el of document.querySelectorAll("[data-municipal]")) el.hidden = !role || isAdmin;
    byId("portalName").textContent = isAdmin ? "Admin Portal" : "Municipal Portal";
    links.find((link) => link.hash === "#triage").hidden = routing.hidden = !isAdmin;
    navigate();
  };
})();

document.getElementById("officerLogout").addEventListener("click", async (event) => {
  const button = event.currentTarget;
  button.disabled = true;
  try {
    const response = await fetch(API_URL + "/api/v1/auth/logout", {
      method: "POST",
      credentials: "include",
    });
    if (!response.ok && response.status !== 401) throw new Error();
    localStorage.removeItem("officer");
    sessionStorage.removeItem("cp_csrf");
    location.replace("officer-login.html");
  } catch {
    document.getElementById("logoutError").textContent = "Could not log out. Try again.";
    button.disabled = false;
  }
});
