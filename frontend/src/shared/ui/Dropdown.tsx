import { useEffect, useRef, useState, type ReactNode } from "react";
import { Check, ChevronDown } from "lucide-react";

export interface DropdownOption {
  value: string;
  label: string;
  hint?: string;
  icon?: ReactNode;
  danger?: boolean;
}

export interface DropdownProps {
  label: string;
  value: string;
  options: DropdownOption[];
  onChange: (value: string) => void;
  triggerContent?: ReactNode;
  tone?: "surface" | "masthead";
  align?: "left" | "right";
  className?: string;
  triggerClassName?: string;
}

export function Dropdown({
  label,
  value,
  options,
  onChange,
  triggerContent,
  tone = "surface",
  align = "right",
  className = "",
  triggerClassName = "",
}: DropdownProps) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const itemRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const selected = options.find((o) => o.value === value);

  useEffect(() => {
    if (!open) return;
    const activeIdx = Math.max(
      0,
      options.findIndex((o) => o.value === value)
    );
    window.requestAnimationFrame(() => itemRefs.current[activeIdx]?.focus());

    const handleClick = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setOpen(false);
        triggerRef.current?.focus();
      } else if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault();
        const focused = itemRefs.current.findIndex(
          (el) => el === document.activeElement
        );
        const dir = e.key === "ArrowDown" ? 1 : -1;
        const next = (focused + dir + options.length) % options.length;
        itemRefs.current[next]?.focus();
      } else if (e.key === "Home") {
        e.preventDefault();
        itemRefs.current[0]?.focus();
      } else if (e.key === "End") {
        e.preventDefault();
        itemRefs.current[options.length - 1]?.focus();
      }
    };
    document.addEventListener("mousedown", handleClick);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleClick);
      document.removeEventListener("keydown", handleKey);
    };
  }, [open, options, value]);

  const triggerTone =
    tone === "masthead"
      ? "min-h-[44px] border border-[var(--masthead-border)] bg-[var(--masthead-surface)] text-[var(--masthead-fg)] hover:bg-[var(--masthead-hover)] focus-visible:ring-[var(--focus-ring-hero)] focus-visible:ring-offset-1 focus-visible:ring-offset-[var(--masthead-bg)]"
      : "min-h-[44px] border border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)] focus-visible:ring-[var(--focus-ring)] focus-visible:ring-offset-2";

  return (
    <div ref={rootRef} className={`relative inline-block ${className}`}>
      <button
        ref={triggerRef}
        type="button"
        aria-label={label}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className={`inline-flex items-center justify-between gap-1.5 rounded-[var(--radius-sm)] px-3 text-sm font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 ${triggerTone} ${triggerClassName}`}
      >
        {triggerContent ?? (
          <>
            <span className="max-w-[140px] truncate">{selected?.label ?? label}</span>
            <ChevronDown
              className="h-4 w-4 shrink-0 opacity-75"
              strokeWidth={1.75}
              aria-hidden="true"
            />
          </>
        )}
      </button>

      {open && (
        <div
          role="menu"
          aria-label={label}
          style={{ boxShadow: "var(--shadow-float)" }}
          className={`animate-ui-in absolute z-[var(--z-dropdown)] mt-2 min-w-[248px] rounded-[var(--radius-md)] bg-[var(--surface)] p-1.5 text-[var(--text)] ${
            align === "right" ? "right-0" : "left-0"
          }`}
        >
          {options.map((opt, idx) => {
            const isSelected = opt.value === value;
            return (
              <button
                key={opt.value}
                ref={(el) => {
                  itemRefs.current[idx] = el;
                }}
                type="button"
                role="menuitem"
                onClick={() => {
                  onChange(opt.value);
                  setOpen(false);
                  triggerRef.current?.focus();
                }}
                className={`flex min-h-[44px] w-full items-center justify-between gap-2 rounded-[var(--radius-sm)] px-3 py-2 text-left text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] ${
                  opt.danger
                    ? "text-[var(--danger-fg)] hover:bg-[var(--danger-bg)]"
                    : isSelected
                    ? "bg-[var(--accent-soft)] font-semibold text-[var(--accent-soft-fg)]"
                    : "text-[var(--text)] hover:bg-[var(--surface-subtle)]"
                }`}
              >
                <span className="flex min-w-0 items-center gap-2.5">
                  {opt.icon && (
                    <span className="shrink-0 opacity-85" aria-hidden="true">
                      {opt.icon}
                    </span>
                  )}
                  <span className="min-w-0">
                    <span className="block truncate font-medium">{opt.label}</span>
                    {opt.hint && (
                      <span className="block truncate text-xs font-normal text-[var(--text-muted)]">
                        {opt.hint}
                      </span>
                    )}
                  </span>
                </span>
                {isSelected && (
                  <Check
                    className="h-4 w-4 shrink-0 text-[var(--accent)]"
                    strokeWidth={2}
                    aria-hidden="true"
                  />
                )}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
