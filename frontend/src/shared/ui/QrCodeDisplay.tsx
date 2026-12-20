import { useEffect, useRef } from "react";
import QRCode from "qrcode";

export interface QrCodeDisplayProps {
  payload: string;
  size?: number;
  className?: string;
}

export function QrCodeDisplay({
  payload,
  size = 176,
  className = "",
}: QrCodeDisplayProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    void QRCode.toCanvas(canvas, payload, {
      width: size,
      margin: 2,
      color: {
        dark: "#132620",
        light: "#FFFDF9",
      },
    });
  }, [payload, size]);

  return (
    <canvas
      ref={canvasRef}
      width={size}
      height={size}
      aria-label={`QR code for ${payload}`}
      className={`rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface)] ${className}`}
    />
  );
}
