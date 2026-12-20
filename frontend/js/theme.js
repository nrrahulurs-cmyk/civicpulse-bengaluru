(() => {
    const root = document.documentElement;
    const system = window.matchMedia("(prefers-color-scheme: dark)");
    const storageKey = "civicpulse-theme";

    function preference() {
        try {
            const choice = localStorage.getItem(storageKey);
            return choice === "light" || choice === "dark" ? choice : null;
        } catch {
            return null;
        }
    }

    function apply(theme) {
        root.dataset.theme = theme;
        document.querySelector('meta[name="theme-color"]')?.setAttribute(
            "content", theme === "dark" ? "#071915" : "#0b3028",
        );
        for (const toggle of document.querySelectorAll("[data-theme-toggle]")) {
            toggle.setAttribute("aria-pressed", String(theme === "dark"));
            toggle.setAttribute("aria-label", theme === "dark" ? "Use light theme" : "Use dark theme");
            toggle.title = toggle.getAttribute("aria-label");
        }
    }

    function sync() {
        apply(preference() || (system.matches ? "dark" : "light"));
    }

    sync();
    system.addEventListener("change", sync);
    window.addEventListener("storage", event => {
        if (event.key === storageKey || event.key === null) sync();
    });

    document.addEventListener("DOMContentLoaded", () => {
        sync();
        for (const toggle of document.querySelectorAll("[data-theme-toggle]")) {
            toggle.addEventListener("click", () => {
                const theme = root.dataset.theme === "dark" ? "light" : "dark";
                try {
                    localStorage.setItem(storageKey, theme);
                } catch {
                    // The change still applies to this page when persistent storage is unavailable.
                }
                apply(theme);
            });
        }

        const menu = document.querySelector("[data-menu-toggle]");
        const sidebar = document.querySelector(".civic-sidebar");
        const close = sidebar?.querySelector("[data-menu-close]");
        const backdrop = document.querySelector("[data-menu-backdrop]");
        if (menu && sidebar && close && backdrop) {
            const mobile = window.matchMedia("(max-width: 900px)");
            const main = document.querySelector("main");
            const header = document.querySelector(".civic-page-header");

            function setOpen(open, restoreFocus = false) {
                sidebar.classList.toggle("is-open", open);
                sidebar.inert = mobile.matches && !open;
                backdrop.hidden = !open;
                menu.setAttribute("aria-expanded", String(open));
                if (main) main.inert = open;
                if (header) header.inert = open;
                if (open) {
                    requestAnimationFrame(() => {
                        if (sidebar.classList.contains("is-open")) close.focus();
                    });
                }
                else if (restoreFocus && mobile.matches) menu.focus();
            }

            setOpen(false);
            mobile.addEventListener("change", () => setOpen(false));
            menu.addEventListener("click", () => setOpen(true));
            close.addEventListener("click", () => setOpen(false, true));
            backdrop.addEventListener("click", () => setOpen(false, true));
            sidebar.addEventListener("click", event => {
                if (mobile.matches && event.target.closest("a")) setOpen(false);
            });
            document.addEventListener("keydown", event => {
                if (menu.getAttribute("aria-expanded") !== "true") return;
                if (event.key === "Escape") setOpen(false, true);
                if (event.key === "Tab") {
                    const controls = sidebar.querySelectorAll("button:not([hidden]), a[href]:not([hidden])");
                    const first = controls[0];
                    const last = controls[controls.length - 1];
                    if (event.shiftKey && document.activeElement === first) {
                        event.preventDefault();
                        last.focus();
                    } else if (!event.shiftKey && document.activeElement === last) {
                        event.preventDefault();
                        first.focus();
                    }
                }
            });
        }

        for (const field of document.querySelectorAll('input[type="password"]')) {
            const wrapper = document.createElement("div");
            wrapper.className = "password-field";
            field.before(wrapper);
            wrapper.append(field);
            const reveal = document.createElement("button");
            reveal.type = "button";
            reveal.className = "password-reveal";
            reveal.textContent = "Show";
            reveal.setAttribute("aria-label", "Show password");
            reveal.setAttribute("aria-controls", field.id);
            reveal.addEventListener("click", () => {
                const isHidden = field.type === "password";
                field.type = isHidden ? "text" : "password";
                reveal.textContent = isHidden ? "Hide" : "Show";
                reveal.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
            });
            wrapper.append(reveal);
        }
    });
})();
