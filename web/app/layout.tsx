import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "PROSPECT — research supervisor discovery",
  description:
    "Evidence-grounded supervisor discovery and outreach. Find the people behind the papers, see the evidence, and prepare an email you control.",
  metadataBase: new URL(process.env.AUTH_URL || "http://localhost:3000"),
  icons: { icon: "/favicon.svg" },
  openGraph: {
    title: "PROSPECT",
    description: "Find the people behind the papers.",
    type: "website",
  },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
