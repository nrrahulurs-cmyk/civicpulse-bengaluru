"use client";

import { useEffect } from "react";

const key = "civicpulse-theme";
const media = "(prefers-color-scheme: dark)";

export function WorkspaceHeader() {
  useEffect(() => {
    const system = window.matchMedia(media);
    function sync() {
      let choice: string | null = null;
      try {
        choice = localStorage.getItem(key);
      } catch {
        // Honor the system appearance when storage is unavailable.
      }
      document.documentElement.dataset.theme =
        choice === "dark" || choice === "light" ? choice : system.matches ? "dark" : "light";
    }
    sync();
    system.addEventListener("change", sync);
    window.addEventListener("storage", sync);
    return () => {
      system.removeEventListener("change", sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  function toggleTheme() {
    const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(key, theme);
    } catch {
      // Keep the selected theme for this page.
    }
  }

  return (
    <header className="cp-header">
      <span className="cp-brand">CivicPulse AI</span>
      <button type="button" className="cp-theme" onClick={toggleTheme}>
        <span className="cp-theme-dark">Use dark theme</span>
        <span className="cp-theme-light">Use light theme</span>
      </button>
    </header>
  );
}
