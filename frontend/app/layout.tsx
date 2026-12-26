import type { Metadata } from "next";
import Navbar from "@/components/Navbar";
import "./globals.css";

export const metadata: Metadata = {
  title: "ChalanAI — Bengali & English Invoice Extraction",
  description: "Extract, verify and export data from Bengali and English receipts, invoices and cash memos.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        <link
          rel="stylesheet"
          href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Noto+Sans+Bengali:wght@400;500;600&display=swap"
        />
      </head>
      <body className="min-h-screen font-sans">
        <Navbar />
        <main className="mx-auto max-w-[1440px] px-4 pb-16 pt-6 sm:px-6">{children}</main>
      </body>
    </html>
  );
}
