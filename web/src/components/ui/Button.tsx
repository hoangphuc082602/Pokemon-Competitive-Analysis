import type { ButtonHTMLAttributes } from "react";

export type ButtonVariant = "primary" | "secondary" | "ghost";

const VARIANT: Record<ButtonVariant, string> = {
  primary: "bg-primary text-on-primary border-primary",
  secondary: "bg-surface text-text border-border hover:bg-surface-2",
  ghost: "bg-transparent text-primary border-transparent hover:bg-primary-soft",
};

/** M2 button: 40 px target, 8 px radius, visible focus (app.css), disabled dimmed. */
export function Button({ variant = "secondary", className = "", type = "button", ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant }) {
  return (
    <button type={type}
      className={`min-h-10 rounded-r2 border px-3.5 py-2 text-table font-semibold cursor-pointer disabled:cursor-not-allowed disabled:opacity-50 ${VARIANT[variant]} ${className}`}
      {...rest} />
  );
}
