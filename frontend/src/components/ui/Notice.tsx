import { AlertCircle, CheckCircle2, Info } from "lucide-react";
import type { ReactNode } from "react";

type NoticeTone = "info" | "success" | "error" | "warning";

const TONE_STYLE: Record<NoticeTone, { box: string; Icon: typeof Info }> = {
  info: {
    box: "bg-white border-muslin-200 text-ink-900",
    Icon: Info,
  },
  success: {
    box: "bg-verdigris-100 border-verdigris-700/25 text-verdigris-700",
    Icon: CheckCircle2,
  },
  warning: {
    box: "bg-saffron-100 border-saffron-700/25 text-saffron-700",
    Icon: AlertCircle,
  },
  error: {
    box: "bg-madder-100 border-madder-700/25 text-madder-700",
    Icon: AlertCircle,
  },
};

export function Notice({
  tone = "info",
  title,
  children,
}: {
  tone?: NoticeTone;
  title?: string;
  children: ReactNode;
}) {
  const { box, Icon } = TONE_STYLE[tone];
  const role = tone === "error" || tone === "warning" ? "alert" : "status";

  return (
    <div role={role} className={`flex items-start gap-3 rounded-xl border px-4 py-3 text-sm ${box}`}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0 flex-1">
        {title && <p className="font-semibold">{title}</p>}
        <div className={title ? "mt-0.5" : ""}>{children}</div>
      </div>
    </div>
  );
}
