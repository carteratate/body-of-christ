import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "theoeval dashboard",
  description: "Local, read-only view of evaluation runs",
  robots: { index: false, follow: false },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="top">
          <Link href="/" className="brand">
            theoeval
          </Link>
          <span className="muted">local · read-only</span>
        </header>
        <main>{children}</main>
      </body>
    </html>
  );
}
