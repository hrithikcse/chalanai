import { AlertTriangle, CheckCircle2, Loader2, XCircle } from "lucide-react";
import clsx from "clsx";

type BadgeStatus = "verified" | "needs_review" | "processing" | "failed";

const styles: Record<BadgeStatus, { label: string; className: string; Icon: typeof CheckCircle2 }> = {
  verified: { label: "Verified", className: "bg-emerald-50 text-emerald-700 ring-emerald-200", Icon: CheckCircle2 },
  needs_review: { label: "Needs Review", className: "bg-amber-50 text-amber-700 ring-amber-200", Icon: AlertTriangle },
  processing: { label: "Processing", className: "bg-slate-100 text-slate-600 ring-slate-200", Icon: Loader2 },
  failed: { label: "Failed", className: "bg-red-50 text-red-700 ring-red-200", Icon: XCircle },
};

export default function StatusBadge({ status, size = "md" }: { status: BadgeStatus; size?: "sm" | "md" }) {
  const { label, className, Icon } = styles[status];
  return (
    <span
      className={clsx(
        "inline-flex shrink-0 items-center gap-1 rounded-full font-medium ring-1 ring-inset",
        size === "sm" ? "px-2 py-0.5 text-[11px]" : "px-2.5 py-1 text-xs",
        className,
      )}
    >
      <Icon className={clsx(size === "sm" ? "h-3 w-3" : "h-3.5 w-3.5", status === "processing" && "animate-spin")} />
      {label}
    </span>
  );
}
