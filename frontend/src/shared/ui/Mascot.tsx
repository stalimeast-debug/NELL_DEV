import { useState } from "react";

export type MascotPose = "welcome" | "empty" | "success";
export type MascotSize = "sm" | "md" | "lg";

export interface MascotProps {
  pose: MascotPose;
  size?: MascotSize;
  alt?: string;
  interactive?: boolean;
  tips?: string[];
  tipAlign?: "center" | "left";
  className?: string;
}

const POSE_SRC: Record<MascotPose, string> = {
  welcome: "/mascot/mascot-welcome.jpg",
  empty: "/mascot/mascot-empty.jpg",
  success: "/mascot/mascot-success.jpg",
};

const POSE_ALT: Record<MascotPose, string> = {
  welcome: "Volunteer bee mascot waving with an event pass",
  empty: "Volunteer bee mascot holding a blank clipboard and pencil",
  success: "Volunteer bee mascot celebrating with a checkmark clipboard",
};

const DEFAULT_TIPS: Record<MascotPose, string[]> = {
  welcome: [
    "Ready to buzz through today's shifts!",
    "Pick a demo role below to explore the app.",
    "Teamwork makes every event run smoothly.",
    "Tip: Coordinators can check in volunteers in 1 tap.",
  ],
  empty: [
    "All clear here — ready for new shifts!",
    "Try adjusting filters to see more results.",
  ],
  success: [
    "Every shift is covered — great teamwork!",
    "The hive is running right on schedule.",
  ],
};

const SIZE_CLASSES: Record<MascotSize, string> = {
  sm: "h-16 w-16",
  md: "h-28 w-28",
  lg: "h-32 w-32 sm:h-36 sm:w-36",
};

export function Mascot({
  pose,
  size = "md",
  alt,
  interactive = false,
  tips,
  tipAlign = "center",
  className = "",
}: MascotProps) {
  const [buzzing, setBuzzing] = useState(false);
  const [tipIndex, setTipIndex] = useState<number | null>(null);

  const tipList = tips && tips.length > 0 ? tips : DEFAULT_TIPS[pose];

  const handleInteract = () => {
    setBuzzing(true);
    setTipIndex((prev) => (prev === null ? 0 : (prev + 1) % tipList.length));
    window.setTimeout(() => setBuzzing(false), 400);
  };

  if (!interactive) {
    return (
      <img
        src={POSE_SRC[pose]}
        alt={alt ?? POSE_ALT[pose]}
        loading="lazy"
        decoding="async"
        className={`animate-bee-float shrink-0 select-none rounded-[var(--radius-md)] bg-white object-contain ${SIZE_CLASSES[size]} ${className}`}
      />
    );
  }

  const activeTip = tipIndex !== null ? tipList[tipIndex] : null;
  const bubblePositionClass =
    tipAlign === "left"
      ? "left-0 text-left"
      : "left-1/2 -translate-x-1/2 text-center";

  return (
    <div className="relative inline-flex shrink-0 items-center justify-center">
      {activeTip && (
        <div
          key={tipIndex}
          role="status"
          style={{ boxShadow: "var(--shadow-elevated)" }}
          className={`animate-ui-in pointer-events-none absolute bottom-full z-30 mb-2.5 w-max max-w-[260px] rounded-[var(--radius-md)] border border-[var(--accent-border)] bg-[var(--accent-soft)] px-3 py-1.5 text-xs font-semibold leading-snug text-[var(--accent)] sm:max-w-[300px] ${bubblePositionClass}`}
        >
          {activeTip}
        </div>
      )}
      <button
        type="button"
        onClick={handleInteract}
        aria-label="Tap volunteer bee mascot for a quick tip"
        title="Tap me for a quick tip!"
        className="group relative inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-2xl border border-[var(--border)] bg-white p-1.5 transition-colors hover:border-[var(--accent-border)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--accent)] focus-visible:ring-offset-2"
      >
        <img
          src={POSE_SRC[pose]}
          alt={alt ?? POSE_ALT[pose]}
          loading="lazy"
          decoding="async"
          className={`shrink-0 select-none rounded-[var(--radius-md)] bg-white object-contain ${
            buzzing ? "animate-bee-buzz" : "animate-bee-float"
          } ${SIZE_CLASSES[size]} ${className}`}
        />
        <span className="pointer-events-none absolute -bottom-2 rounded-full border border-[var(--border)] bg-[var(--surface)] px-2 py-0.5 text-[10px] font-semibold text-[var(--text-muted)] opacity-95 transition-colors group-hover:border-[var(--accent-border)] group-hover:text-[var(--accent)]">
          Tap me
        </span>
      </button>
    </div>
  );
}
