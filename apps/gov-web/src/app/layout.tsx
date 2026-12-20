import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: "CivicPulse Bengaluru — Government Operations Console",
  description:
    "Municipal operations, GBA executive analytics, and audit console for Bengaluru City Corporations.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
