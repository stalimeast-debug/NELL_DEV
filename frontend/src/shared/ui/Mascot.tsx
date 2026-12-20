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
  welcome: "Winter bumblebee mascot in a cranberry scarf holding a brass lantern",
  empty: "Winter bumblebee mascot holding a folded schedule slip beside a spruce sprig",
  success: "Winter bumblebee mascot lifting a festival pass stamped with a checkmark",
};

const DEFAULT_TIPS: Record<MascotPose, string[]> = {
  welcome: [
    "Ready to help every shift run smoothly.",
    "New to volunteering? Look for the Beginner friendly badge on events.",
    "Switch between Winter Almanac and Standard Daylight anytime in the header.",
  ],
  empty: [
    "All clear here — ready for new shifts.",
    "Try adjusting filters to see more results.",
  ],
  success: [
    "Your shift pass is confirmed and ready for quick QR check-in.",
    "Thanks for helping keep every post warm and covered.",
  ],
};

const SIZE_CLASSES: Record<MascotSize, string> = {
  sm: "h-16 w-16",
  md: "h-28 w-28",
  lg: "h-36 w-36",
};

/**
 * Risograph winter bee mascot (Nordic Spruce Almanac).
 * Uses mix-blend-multiply so the warm-cotton ground blends seamlessly onto birch/cotton surfaces.
 * NEVER render inside /checkin* routes.
 */
export function Mascot({
  pose,
  size = "md",
  alt,
  interactive = false,
  tips,
  tipAlign = "center",
  className = "",
}: MascotProps) {
  const [bobbing, setBobbing] = useState(false);
  const [tipIndex, setTipIndex] = useState<number | null>(null);
  const tipList = tips && tips.length > 0 ? tips : DEFAULT_TIPS[pose];

  const handleTap = () => {
    setBobbing(true);
    setTipIndex((prev) => (prev === null ? 0 : (prev + 1) % tipList.length));
    window.setTimeout(() => setBobbing(false), 380);
  };

  if (!interactive) {
    return (
      <img
        src={POSE_SRC[pose]}
        alt={alt ?? POSE_ALT[pose]}
        loading="lazy"
        decoding="async"
        className={`animate-mascot-float shrink-0 select-none rounded-[var(--radius-md)] object-contain mix-blend-multiply ${SIZE_CLASSES[size]} ${className}`}
      />
    );
  }

  const activeTip = tipIndex !== null ? tipList[tipIndex] : null;
  const bubblePositionClass =
    tipAlign === "left"
      ? "left-0 text-left"
      : "left-1/2 -translate-x-1/2 text-center";

  return (
    <div className="relative inline-flex flex-col items-center">
      {activeTip && (
        <div
          key={tipIndex}
          role="status"
          style={{ boxShadow: "var(--shadow-float)" }}
          className={`animate-ui-in pointer-events-none absolute bottom-full z-20 mb-2 w-max max-w-[260px] rounded-[var(--radius-md)] bg-[var(--popover-bg)] px-3.5 py-2 text-xs font-medium leading-snug text-[var(--popover-fg)] ${bubblePositionClass}`}
        >
          {activeTip}
        </div>
      )}
      <button
        type="button"
        onClick={handleTap}
        aria-label="Tap winter bee mascot for a quick tip"
        className="group inline-flex flex-col items-center gap-1 rounded-[var(--radius-md)] p-1.5 transition-colors hover:bg-[var(--surface-subtle)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] focus-visible:ring-offset-2"
      >
        <img
          src={POSE_SRC[pose]}
          alt={alt ?? POSE_ALT[pose]}
          loading="lazy"
          decoding="async"
          className={`shrink-0 select-none rounded-[var(--radius-md)] object-contain mix-blend-multiply ${
            bobbing ? "animate-mascot-bob" : "animate-mascot-float"
          } ${SIZE_CLASSES[size]} ${className}`}
        />
        <span className="rounded-full bg-[var(--lantern-soft)] px-2.5 py-0.5 text-xs font-semibold text-[var(--lantern-soft-fg)] transition-colors group-hover:bg-[var(--accent-soft)] group-hover:text-[var(--accent-soft-fg)]">
          Tap for tip
        </span>
      </button>
    </div>
  );
}
