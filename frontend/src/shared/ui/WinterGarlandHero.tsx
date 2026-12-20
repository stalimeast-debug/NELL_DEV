import { useEffect, useRef, useState, type ReactNode } from "react";
import { Pause, Play } from "lucide-react";
import { useTheme } from "./ThemeContext";
import { PageContainer } from "./PageContainer";

export interface GarlandBeacon {
  label: string;
  x: number; // 0..1 normalized
  y: number; // 0..1 normalized
}

export interface WinterGarlandHeroProps {
  children: ReactNode;
  beacons?: GarlandBeacon[];
  compact?: boolean;
  fullBleed?: boolean;
  className?: string;
}

const DEFAULT_BEACONS: GarlandBeacon[] = [
  { label: "North Gate", x: 0.08, y: 0.16 },
  { label: "Cocoa Stand", x: 0.28, y: 0.22 },
  { label: "Info Cabin", x: 0.51, y: 0.14 },
  { label: "Main Stage", x: 0.74, y: 0.21 },
  { label: "First Aid", x: 0.92, y: 0.15 },
];

interface Snowflake {
  x: number;
  y: number;
  vx: number;
  vy: number;
  r: number;
  phase: number;
  star: boolean;
  warm: boolean;
  alpha: number;
}

/**
 * Authored Nordic Spruce Almanac showcase hero band.
 * - Renders ONLY on Persuade surfaces (/events, /schedule).
 * - Automatically hides snow & dark canvas inside [data-mode="standard"].
 * - Respects prefers-reduced-motion and global Pause snow toggle.
 */
export function WinterGarlandHero({
  children,
  beacons = DEFAULT_BEACONS,
  compact = false,
  fullBleed = false,
  className = "",
}: WinterGarlandHeroProps) {
  const { themeMode, snowPaused, setSnowPaused } = useTheme();
  const containerRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const pointerRef = useRef({ x: -999, y: -999, active: false });

  const isFestive = themeMode === "newyear";
  const [prefersReduced, setPrefersReduced] = useState<boolean>(() =>
    typeof window !== "undefined"
      ? window.matchMedia("(prefers-reduced-motion: reduce)").matches
      : false
  );

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setPrefersReduced(mq.matches);
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas || !isFestive) return;

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const shouldAnimate = !snowPaused && !prefersReduced;

    let width = 0;
    let height = 0;
    let flakes: Snowflake[] = [];
    let rafId: number | null = null;
    let lastTime = 0;

    // Read theme colors from CSS tokens so any new [data-mode="..."] recolors canvas automatically
    const styles = getComputedStyle(container);
    const beaconColor = styles.getPropertyValue("--hero-beacon").trim() || "#e8b25d";
    const snowPrimary = styles.getPropertyValue("--snow-primary").trim() || "#fff9ee";
    const snowSecondary = styles.getPropertyValue("--snow-secondary").trim() || "#c9dbd0";

    const buildScene = () => {
      const rect = container.getBoundingClientRect();
      if (rect.width === 0 || rect.height === 0) return;
      width = rect.width;
      height = rect.height;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const count = width < 640 ? 28 : compact ? 42 : 62;
      flakes = Array.from({ length: count }, () => ({
        x: Math.random() * width,
        y: Math.random() * height,
        vx: -5 + Math.random() * 10,
        vy: 10 + Math.random() * 16,
        r: 1.2 + Math.random() * 2.1,
        phase: Math.random() * Math.PI * 2,
        star: Math.random() > 0.78,
        warm: Math.random() > 0.35,
        alpha: 0.34 + Math.random() * 0.52,
      }));
    };

    const drawStar = (x: number, y: number, r: number) => {
      ctx.beginPath();
      ctx.moveTo(x - r, y);
      ctx.lineTo(x + r, y);
      ctx.moveTo(x, y - r);
      ctx.lineTo(x, y + r);
      const d = r * 0.7;
      ctx.moveTo(x - d, y - d);
      ctx.lineTo(x + d, y + d);
      ctx.moveTo(x + d, y - d);
      ctx.lineTo(x - d, y + d);
      ctx.stroke();
    };

    const draw = (dt: number, now: number) => {
      ctx.clearRect(0, 0, width, height);

      // Subtle festoon garland curve linking post beacons
      if (beacons.length >= 2) {
        ctx.save();
        ctx.strokeStyle = beaconColor;
        ctx.globalAlpha = 0.28;
        ctx.lineWidth = 1.25;
        ctx.beginPath();
        ctx.moveTo(beacons[0].x * width, beacons[0].y * height);
        for (let i = 0; i < beacons.length - 1; i++) {
          const a = beacons[i];
          const b = beacons[i + 1];
          const ax = a.x * width;
          const ay = a.y * height;
          const bx = b.x * width;
          const by = b.y * height;
          ctx.quadraticCurveTo(
            (ax + bx) / 2,
            Math.max(ay, by) + (compact ? 18 : 26),
            bx,
            by
          );
        }
        ctx.stroke();
        ctx.restore();
      }

      // Beacon lantern points reacting gently to cursor proximity
      const p = pointerRef.current;
      beacons.forEach((b) => {
        const bx = b.x * width;
        const by = b.y * height;
        const dist = p.active ? Math.hypot(p.x - bx, p.y - by) : 999;
        const boost = dist < 140 ? 1 - dist / 140 : 0;

        ctx.save();
        ctx.fillStyle = beaconColor;
        ctx.globalAlpha = 0.1 + boost * 0.16;
        ctx.beginPath();
        ctx.arc(bx, by, 13 + boost * 8, 0, Math.PI * 2);
        ctx.fill();

        ctx.fillStyle = snowPrimary;
        ctx.globalAlpha = 0.92;
        ctx.beginPath();
        ctx.arc(bx, by, 3.4 + boost * 1.1, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      });

      // Warm falling snow with subtle wake near cursor
      ctx.save();
      ctx.lineWidth = 1;
      flakes.forEach((f) => {
        if (dt > 0) {
          const dist = p.active ? Math.hypot(f.x - p.x, f.y - p.y) : 999;
          const speedScale = dist < 120 ? 0.52 : 1;
          f.x += (f.vx + Math.sin(now * 0.0009 + f.phase) * 7) * dt * speedScale;
          f.y += f.vy * dt * speedScale;

          if (p.active && dist < 105 && dist > 1) {
            const push = ((105 - dist) / 105) * 26 * dt;
            f.x += ((f.x - p.x) / dist) * push;
            f.y += ((f.y - p.y) / dist) * push * 0.4;
          }

          if (f.x > width + 10) f.x = -10;
          if (f.x < -10) f.x = width + 10;
          if (f.y > height + 10) f.y = -10;
        }

        const color = f.warm ? snowPrimary : snowSecondary;
        ctx.globalAlpha = f.warm ? f.alpha : f.alpha * 0.85;
        if (f.star) {
          ctx.strokeStyle = color;
          drawStar(f.x, f.y, f.r + 1.5);
        } else {
          ctx.fillStyle = color;
          ctx.beginPath();
          ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
          ctx.fill();
        }
      });
      ctx.restore();
    };

    const tick = (now: number) => {
      const dt = Math.min((now - (lastTime || now)) / 1000, 0.05);
      lastTime = now;
      draw(dt, now);
      rafId = requestAnimationFrame(tick);
    };

    buildScene();
    draw(0, 0);
    if (shouldAnimate) {
      rafId = requestAnimationFrame(tick);
    }

    const onResize = () => {
      buildScene();
      draw(0, 0);
    };
    const ro = new ResizeObserver(onResize);
    ro.observe(container);

    return () => {
      if (rafId !== null) cancelAnimationFrame(rafId);
      ro.disconnect();
    };
  }, [isFestive, snowPaused, prefersReduced, compact, beacons]);

  return (
    <section
      ref={containerRef}
      onMouseMove={(e) => {
        const r = e.currentTarget.getBoundingClientRect();
        pointerRef.current = {
          x: e.clientX - r.left,
          y: e.clientY - r.top,
          active: true,
        };
      }}
      onMouseLeave={() => {
        pointerRef.current = { x: -999, y: -999, active: false };
      }}
      className={`no-print relative overflow-hidden bg-[var(--hero-bg)] text-[var(--hero-fg)] ${
        fullBleed
          ? "w-full border-b border-[var(--hero-border)]"
          : `rounded-[var(--radius-lg)] ${!isFestive ? "border border-[var(--hero-border)]" : ""}`
      } ${
        compact ? "py-7 sm:py-9" : "py-10 sm:py-14"
      } ${className}`}
    >
      {isFestive && (
        <canvas
          ref={canvasRef}
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full"
        />
      )}

      {fullBleed ? (
        <PageContainer className="relative z-10">{children}</PageContainer>
      ) : (
        <div className="relative z-10 px-5 sm:px-10">{children}</div>
      )}

      {isFestive && (
        <div
          className={
            fullBleed
              ? "relative z-10 mx-auto mt-5 flex w-full max-w-[var(--container-max)] justify-end px-4 sm:mt-4 sm:px-6"
              : "relative z-10 mt-5 flex justify-end px-5 sm:px-10"
          }
        >
          <button
            type="button"
            disabled={prefersReduced}
            onClick={() => setSnowPaused(!snowPaused)}
            aria-pressed={snowPaused || prefersReduced}
            aria-label={
              prefersReduced
                ? "Snow animation paused by system reduced-motion setting"
                : snowPaused
                ? "Resume falling snow"
                : "Pause falling snow"
            }
            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-full border border-[var(--hero-border)] bg-[var(--hero-surface-soft)] px-3.5 text-xs font-medium text-[var(--hero-muted)] transition-colors hover:text-[var(--hero-fg)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring-hero)] disabled:cursor-not-allowed disabled:opacity-75 sm:min-h-[36px]"
          >
            {prefersReduced ? (
              <>
                <Pause className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                <span>Snow paused by system</span>
              </>
            ) : snowPaused ? (
              <>
                <Play className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                <span>Resume snow</span>
              </>
            ) : (
              <>
                <Pause className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                <span>Pause snow</span>
              </>
            )}
          </button>
        </div>
      )}
    </section>
  );
}
