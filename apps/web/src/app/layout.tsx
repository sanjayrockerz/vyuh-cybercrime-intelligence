import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import { AppShell } from "@/components/AppShell";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
  display: "swap",
});

export const metadata: Metadata = {
  title: "VYUH | Tamil Nadu Police — Cybercrime Evidence Intelligence Workspace",
  description:
    "Federated Temporal Evidence Intelligence (FTEI) prototype for Tamil Nadu Police.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className={inter.variable}>
      <body className="font-sans antialiased bg-vyuh-bg text-vyuh-navy">
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
