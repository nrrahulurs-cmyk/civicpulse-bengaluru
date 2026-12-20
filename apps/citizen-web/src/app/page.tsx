import { WorkspaceHeader } from "@civicpulse/design-tokens/workspace-header";
import { BENGALURU_CORPORATIONS } from "@civicpulse/contracts";

const LEGACY_PORTAL_URL =
  process.env.NEXT_PUBLIC_LEGACY_PORTAL_URL ?? "http://127.0.0.1:5500/pages/login.html";
const GOV_MAP_URL = process.env.NEXT_PUBLIC_GOV_WEB_URL ?? "http://127.0.0.1:3001";

export default function CitizenPortalPage() {
  const totalWards = BENGALURU_CORPORATIONS.reduce((sum, corp) => sum + corp.officialWardCount, 0);

  return (
    <main className="cp-shell">
      <WorkspaceHeader />
      <section className="cp-hero">
        <h1>Citizen Portal</h1>
        <p lang="kn">
          ಬೆಂಗಳೂರಿನ {BENGALURU_CORPORATIONS.length} ನಗರ ಪಾಲಿಕೆಗಳು ಮತ್ತು {totalWards} ವಾರ್ಡ್‌ಗಳಲ್ಲಿ ನಾಗರಿಕ
          ದೂರುಗಳನ್ನು ದಾಖಲಿಸಿ ಮತ್ತು ಟ್ರ್ಯಾಕ್ ಮಾಡಿ.
        </p>
        <p>
          Report and track grievances across {BENGALURU_CORPORATIONS.length} Bengaluru city
          corporations and {totalWards} delimited wards via Telegram or the web portal.
        </p>
        <div className="cp-cta-group">
          <a
            className="cp-btn"
            href="https://t.me/CivicHelpBengaluruBot"
            target="_blank"
            rel="noopener noreferrer"
          >
            Report via Telegram (@CivicHelpBengaluruBot)
          </a>
          <a className="cp-btn cp-btn-secondary" href={LEGACY_PORTAL_URL}>
            Citizen web login
          </a>
          <a className="cp-btn cp-btn-secondary" href={GOV_MAP_URL}>
            Explore 369-ward map
          </a>
        </div>
      </section>

      <section aria-labelledby="corp-heading">
        <h2 id="corp-heading">Five Bengaluru City Corporations</h2>
        <div className="cp-grid">
          {BENGALURU_CORPORATIONS.map((corp) => (
            <article className="cp-card" key={corp.code}>
              <h3>{corp.nameEn}</h3>
              <p lang="kn" className="cp-muted">
                {corp.nameKn}
              </p>
              <p>Delimited Wards: {corp.officialWardCount}</p>
            </article>
          ))}
        </div>
      </section>
    </main>
  );
}
