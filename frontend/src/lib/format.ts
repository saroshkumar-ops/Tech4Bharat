export function shortHash(hash: string | null | undefined, chars = 10): string {
  if (!hash) return "—";
  if (hash.length <= chars + 4) return hash;
  return `${hash.slice(0, chars)}…${hash.slice(-4)}`;
}

export function formatDueLabel(isoDate: string | null): string {
  if (!isoDate) return "No due date";
  const target = new Date(isoDate);
  if (Number.isNaN(target.getTime())) return "Invalid date";
  const now = new Date();
  const diffDays = Math.ceil((target.getTime() - now.getTime()) / (1000 * 60 * 60 * 24));
  if (diffDays < 0) return `${Math.abs(diffDays)}d overdue`;
  if (diffDays === 0) return "Due today";
  if (diffDays === 1) return "Due tomorrow";
  return `${diffDays} days left`;
}

export function formatDateTime(isoDate: string | null): string {
  if (!isoDate) return "—";
  const d = new Date(isoDate);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}
