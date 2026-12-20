import { WorkspaceHeader } from "@civicpulse/design-tokens/workspace-header";
import WardMap from "./ward-map";

const PORTAL_HOME_URL =
  process.env.NEXT_PUBLIC_PORTAL_HOME_URL ?? "http://127.0.0.1:5500/index.html";
const LEGACY_OFFICER_URL =
  process.env.NEXT_PUBLIC_LEGACY_OFFICER_URL ?? "http://127.0.0.1:5500/pages/officer-login.html";

export default function GovPortalPage() {
  return (
    <main className="cp-shell city-explorer">
      <WorkspaceHeader />
      <div className="ward-heading">
        <div>
          <h1>Bengaluru ward explorer</h1>
          <p>Find a ward and its city corporation in the published boundary data.</p>
        </div>
        <div className="cp-cta-group">
          <a
            className="cp-theme"
            style={{ textDecoration: "none", display: "inline-flex", alignItems: "center" }}
            href={PORTAL_HOME_URL}
          >
            ← Portal home
          </a>
          <a className="cp-btn" href={LEGACY_OFFICER_URL}>
            Staff sign in
          </a>
        </div>
      </div>
      <WardMap />
    </main>
  );
}
