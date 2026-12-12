import type { Metadata, Viewport } from "next";
import {
  Hanken_Grotesk,
  Noto_Sans_Devanagari,
  Noto_Sans_Kannada,
  Noto_Sans_Telugu,
} from "next/font/google";
import "./globals.css";

const hanken = Hanken_Grotesk({
  subsets: ["latin"],
  weight: ["400", "600", "700"],
  variable: "--font-hanken",
});

const notoKn = Noto_Sans_Kannada({
  subsets: ["kannada"],
  weight: ["400", "600", "700"],
  variable: "--font-kn",
});

const notoHi = Noto_Sans_Devanagari({
  subsets: ["devanagari"],
  weight: ["400", "600", "700"],
  variable: "--font-hi",
});

const notoTe = Noto_Sans_Telugu({
  subsets: ["telugu"],
  weight: ["400", "600", "700"],
  variable: "--font-te",
});

export const metadata: Metadata = {
  title: "SwarnaSetu — Gold Custody & Karigar Trust Ledger",
  description:
    "Voice-first gold custody, wastage policy verification, and zero-drift settlement ledger for jewellers and karigars.",
};

export const viewport: Viewport = {
  themeColor: "#12142b",
  width: "device-width",
  initialScale: 1,
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${hanken.variable} ${notoKn.variable} ${notoHi.variable} ${notoTe.variable}`}
    >
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
