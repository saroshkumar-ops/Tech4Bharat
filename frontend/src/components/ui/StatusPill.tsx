import { assertNever } from "@/lib/assert";
import type { JobStatus } from "@/lib/types";

const STATUS_META: Record<JobStatus, { label: string; dot: string; text: string }> = {
  PENDING_KARIGAR_SIGN: {
    label: "Awaiting sign-off",
    dot: "bg-saffron-700",
    text: "text-saffron-700",
  },
  IN_PROGRESS: {
    label: "At bench",
    dot: "bg-ink-900",
    text: "text-ink-900",
  },
  RETURN_SUBMITTED: {
    label: "Return logged",
    dot: "bg-saffron-700",
    text: "text-saffron-700",
  },
  PENDING_SETTLEMENT_APPROVAL: {
    label: "Awaiting approval",
    dot: "bg-saffron-700",
    text: "text-saffron-700",
  },
  SETTLED: {
    label: "Settled",
    dot: "bg-verdigris-700",
    text: "text-verdigris-700",
  },
  DISPUTE_FLAGGED: {
    label: "Dispute flagged",
    dot: "bg-madder-700",
    text: "text-madder-700",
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
      const { label, dot, text } = STATUS_META[status];
      return (
        <span className={`inline-flex items-center gap-1.5 text-xs font-semibold ${text}`}>
          <span className={`h-2 w-2 rounded-full ${dot}`} aria-hidden="true" />
          <span>{label}</span>
        </span>
      );
    }
    default:
      return assertNever(status);
  }
}
