import { WorkspaceHeader } from "@civicpulse/design-tokens/workspace-header";

export default function NotFound() {
  return (
    <main className="cp-shell">
      <WorkspaceHeader />
      <section className="cp-not-found">
        <h1>Page not found</h1>
        <p>The address may have changed. Return to the portal to continue.</p>
        <a className="cp-btn" href="/">
          Back to the portal
        </a>
      </section>
    </main>
  );
}
