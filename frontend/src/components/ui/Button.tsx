import type { ButtonHTMLAttributes, ReactNode } from "react";
import { Spinner } from "./Spinner";

type Variant = "primary" | "secondary" | "confirm" | "danger";
type Size = "md" | "xl";

const VARIANT_CLASSES: Record<Variant, string> = {
  primary: "bg-velvet-950 text-white hover:bg-velvet-900 border border-velvet-950",
  secondary: "bg-white text-ink-900 hover:bg-muslin-50 border border-muslin-200",
  confirm: "bg-verdigris-700 text-white hover:opacity-95 border border-verdigris-700",
  danger: "bg-madder-700 text-white hover:opacity-95 border border-madder-700",
};

const SIZE_CLASSES: Record<Size, string> = {
  md: "min-h-12 px-5 text-sm font-semibold rounded-xl",
  xl: "min-h-16 px-6 text-lg font-semibold rounded-2xl",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  loading?: boolean;
  icon?: ReactNode;
}

export function Button({
  variant = "primary",
  size = "md",
  loading = false,
  disabled,
  icon,
  children,
  className = "",
  type = "button",
  ...rest
}: ButtonProps) {
  const isDisabled = Boolean(disabled || loading);
  return (
    <button
      type={type}
      disabled={isDisabled}
      aria-busy={loading || undefined}
      className={`inline-flex items-center justify-center gap-2.5 transition-colors cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${VARIANT_CLASSES[variant]} ${SIZE_CLASSES[size]} ${className}`}
      {...rest}
    >
      {loading ? <Spinner className="h-5 w-5" /> : icon}
      <span>{children}</span>
    </button>
  );
}
