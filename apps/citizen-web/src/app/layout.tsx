import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "CivicPulse Bengaluru — Citizen Portal",
  description:
    "Bilingual civic grievance portal for Greater Bengaluru Authority and five City Corporations.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
