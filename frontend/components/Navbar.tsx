"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { History, ReceiptText, Upload } from "lucide-react";
import clsx from "clsx";

const links = [
  { href: "/", label: "Extract", icon: Upload },
  { href: "/history", label: "History", icon: History },
];

export default function Navbar() {
  const pathname = usePathname();
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/90 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-[1440px] items-center justify-between px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
            <ReceiptText className="h-4 w-4" />
          </span>
          <span className="text-base font-semibold tracking-tight">
            Chalan<span className="text-brand-500">AI</span>
          </span>
          <span className="hidden text-xs text-slate-400 sm:inline">চালান · রসিদ · ক্যাশ মেমো</span>
        </Link>
        <nav className="flex items-center gap-1">
          {links.map(({ href, label, icon: Icon }) => {
            const active = href === "/" ? pathname === "/" : pathname.startsWith(href) || (href === "/history" && pathname.startsWith("/invoices"));
            return (
              <Link
                key={href}
                href={href}
                className={clsx(
                  "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition",
                  active ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100",
                )}
              >
                <Icon className="h-4 w-4" />
                {label}
              </Link>
            );
          })}
        </nav>
      </div>
    </header>
  );
}
