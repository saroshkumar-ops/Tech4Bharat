import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Hammer,
  Scale,
  ShieldCheck,
} from "lucide-react";
import { assertNever } from "@/lib/assert";
import type { JobStatus } from "@/lib/types";

const STATUS_META: Record<
  JobStatus,
  { label: string; style: string; Icon: typeof Clock }
> = {
  PENDING_KARIGAR_SIGN: {
    label: "Awaiting Karigar Sign-Off",
    style: "bg-saffron-100 text-saffron-700 border-saffron-700/20",
    Icon: Clock,
  },
  IN_PROGRESS: {
    label: "In Workshop",
    style: "bg-muslin-50 text-ink-900 border-muslin-200",
    Icon: Hammer,
  },
  RETURN_SUBMITTED: {
    label: "Return Submitted",
    style: "bg-saffron-100 text-saffron-700 border-saffron-700/20",
    Icon: Scale,
  },
  PENDING_SETTLEMENT_APPROVAL: {
    label: "Awaiting Both Approvals",
    style: "bg-saffron-100 text-saffron-700 border-saffron-700/20",
    Icon: ShieldCheck,
  },
  SETTLED: {
    label: "Settled & Cleared",
    style: "bg-verdigris-100 text-verdigris-700 border-verdigris-700/20",
    Icon: CheckCircle2,
  },
  DISPUTE_FLAGGED: {
    label: "Dispute Flagged",
    style: "bg-madder-100 text-madder-700 border-madder-700/25",
    Icon: AlertTriangle,
  },
};

export function StatusPill({ status }: { status: JobStatus }) {
  switch (status) {
    case "PENDING_KARIGAR_SIGN":
    case "IN_PROGRESS":
    case "RETURN_SUBMITTED":
    case "PENDING_SETTLEMENT_APPROVAL":
    case "SETTLED":
    case "DISPUTE_FLAGGED": {
      const { label, style, Icon } = STATUS_META[status];
      return (
        <span
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${style}`}
        >
          <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span>{label}</span>
        </span>
      );
    }
    default:
      return assertNever(status);
  }
}
