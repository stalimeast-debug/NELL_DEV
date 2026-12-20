import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type ChangeEvent,
  type FormEvent,
} from "react";
import jsQR from "jsqr";
import { Camera, ImagePlus, Keyboard, QrCode } from "lucide-react";
import type { Assignment, ShiftWithAssignments } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { Input } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import { decodeVolunteerQr } from "../../shared/utils/qrPayload";

type ScannerTab = "camera" | "photo" | "manual";

export interface QrCheckinModalProps {
  open: boolean;
  shift: ShiftWithAssignments;
  onClose: () => void;
  onMatchVolunteer: (assignment: Assignment) => Promise<void>;
}

export function QrCheckinModal({
  open,
  shift,
  onClose,
  onMatchVolunteer,
}: QrCheckinModalProps) {
  const supportsCamera =
    typeof navigator !== "undefined" &&
    Boolean(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);

  const [tab, setTab] = useState<ScannerTab>(supportsCamera ? "camera" : "photo");
  const [manualCode, setManualCode] = useState("");
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [scanError, setScanError] = useState<string | null>(null);
  const [processing, setProcessing] = useState(false);

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);
  const handlingScanRef = useRef(false);

  const stopCamera = useCallback(() => {
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
  }, []);

  const processDecodedText = useCallback(
    async (raw: string) => {
      if (handlingScanRef.current) return;
      handlingScanRef.current = true;
      setScanError(null);
      setProcessing(true);

      try {
        const decoded = decodeVolunteerQr(raw);
        if (!decoded) {
          setScanError(
            "Invalid QR code format. Expected volcheck:v1:<volunteer_id> or a volunteer ID like v_001."
          );
          return;
        }

        const assignment = shift.assignments.find(
          (a) => a.volunteer_id === decoded.volunteerId
        );
        if (!assignment) {
          setScanError(
            `This volunteer is not assigned to shift ${shift.id}.`
          );
          return;
        }

        stopCamera();
        await onMatchVolunteer(assignment);
        setManualCode("");
        onClose();
      } finally {
        setProcessing(false);
        handlingScanRef.current = false;
      }
    },
    [shift, stopCamera, onMatchVolunteer, onClose]
  );

  // Start/stop live camera when modal is open on camera tab
  useEffect(() => {
    if (!open) {
      stopCamera();
      setScanError(null);
      setCameraError(null);
      setManualCode("");
      return;
    }

    if (tab !== "camera") {
      stopCamera();
      return;
    }

    if (!supportsCamera) {
      setCameraError(
        "Live camera requires HTTPS or localhost. Use Take / Upload QR Photo or Manual Code below."
      );
      return;
    }

    let cancelled = false;
    setCameraError(null);

    const startCamera = async () => {
      try {
        const stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: "environment" } },
          audio: false,
        });
        if (cancelled) {
          for (const track of stream.getTracks()) track.stop();
          return;
        }
        streamRef.current = stream;
        const video = videoRef.current;
        if (!video) return;
        video.srcObject = stream;
        await video.play();

        const scanFrame = () => {
          if (cancelled) return;
          const v = videoRef.current;
          const c = canvasRef.current;
          if (
            v &&
            c &&
            v.readyState === v.HAVE_ENOUGH_DATA &&
            v.videoWidth > 0 &&
            v.videoHeight > 0 &&
            !handlingScanRef.current
          ) {
            c.width = v.videoWidth;
            c.height = v.videoHeight;
            const ctx = c.getContext("2d", { willReadFrequently: true });
            if (ctx) {
              ctx.drawImage(v, 0, 0, c.width, c.height);
              const imageData = ctx.getImageData(0, 0, c.width, c.height);
              const code = jsQR(
                imageData.data,
                imageData.width,
                imageData.height,
                { inversionAttempts: "dontInvert" }
              );
              if (code?.data) {
                void processDecodedText(code.data);
                return;
              }
            }
          }
          rafRef.current = window.requestAnimationFrame(scanFrame);
        };

        rafRef.current = window.requestAnimationFrame(scanFrame);
      } catch {
        if (!cancelled) {
          setCameraError(
            "Camera access is unavailable or was denied. Switch to Photo or Manual Code to check in."
          );
        }
      }
    };

    void startCamera();

    return () => {
      cancelled = true;
      stopCamera();
    };
  }, [open, tab, supportsCamera, stopCamera, processDecodedText]);

  const handlePhotoChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;

    setScanError(null);
    setProcessing(true);

    try {
      const bitmapUrl = URL.createObjectURL(file);
      try {
        const img = await new Promise<HTMLImageElement>((resolve, reject) => {
          const el = new Image();
          el.onload = () => resolve(el);
          el.onerror = () => reject(new Error("Could not read image file."));
          el.src = bitmapUrl;
        });

        const canvas = document.createElement("canvas");
        const maxSide = 1280;
        const scale = Math.min(
          1,
          maxSide / Math.max(img.naturalWidth || 1, img.naturalHeight || 1)
        );
        canvas.width = Math.max(1, Math.round(img.naturalWidth * scale));
        canvas.height = Math.max(1, Math.round(img.naturalHeight * scale));

        const ctx = canvas.getContext("2d");
        if (!ctx) {
          setScanError("Could not process image in this browser.");
          return;
        }
        ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
        const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
        const code = jsQR(imageData.data, imageData.width, imageData.height);

        if (!code?.data) {
          setScanError(
            "No QR code found in this photo. Please try a clearer photo or enter the code manually."
          );
          return;
        }

        await processDecodedText(code.data);
      } finally {
        URL.revokeObjectURL(bitmapUrl);
      }
    } catch {
      setScanError("Could not decode the selected image. Please try again.");
    } finally {
      setProcessing(false);
    }
  };

  const handleManualSubmit = (event: FormEvent) => {
    event.preventDefault();
    void processDecodedText(manualCode);
  };

  return (
    <Modal
      open={open}
      operateHeading
      onClose={onClose}
      title={`QR Check-in · ${shift.id}`}
      subtitle={`${shift.post_name} (${shift.start_time}–${shift.end_time})`}
      maxWidthClass="md:max-w-lg"
      footer={
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      }
    >
      <div className="space-y-4">
        {/* Mode Switcher */}
        <div
          role="tablist"
          aria-label="QR check-in mode"
          className="grid grid-cols-3 gap-2"
        >
          {(
            [
              { id: "camera", label: "Camera", icon: Camera },
              { id: "photo", label: "Photo", icon: ImagePlus },
              { id: "manual", label: "Code", icon: Keyboard },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => {
                  setScanError(null);
                  setTab(item.id);
                }}
                className={`inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-[var(--radius-md)] border px-2 text-sm font-medium transition-colors ${
                  active
                    ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                    : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-subtle)]"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" strokeWidth={1.75} aria-hidden="true" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </div>

        <ErrorBanner error={scanError} onDismiss={() => setScanError(null)} />

        {tab === "camera" && (
          <div className="space-y-3">
            {cameraError ? (
              <div className="space-y-3 rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] p-4 text-sm text-[var(--text)]">
                <p>{cameraError}</p>
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={() => setTab("photo")}
                  >
                    Use Photo Capture
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => setTab("manual")}
                  >
                    Enter Code Manually
                  </Button>
                </div>
              </div>
            ) : (
              <div className="overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)] bg-black">
                <video
                  ref={videoRef}
                  playsInline
                  muted
                  className="aspect-square w-full object-cover"
                />
                <canvas ref={canvasRef} className="hidden" />
              </div>
            )}
            <p className="text-center text-xs text-[var(--text-muted)]">
              Point the camera at the volunteer&apos;s QR pass to mark them Present automatically.
            </p>
          </div>
        )}

        {tab === "photo" && (
          <div className="space-y-3 rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] bg-[var(--surface-subtle)] p-5 text-center">
            <QrCode
              className="mx-auto h-8 w-8 text-[var(--text-muted)]"
              strokeWidth={1.75}
              aria-hidden="true"
            />
            <div className="space-y-1">
              <p className="text-sm font-semibold text-[var(--text)]">
                Take or upload a QR pass photo
              </p>
              <p className="text-xs text-[var(--text-muted)]">
                Works on mobile over local Wi-Fi even without HTTPS camera permissions.
              </p>
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              capture="environment"
              onChange={(e) => void handlePhotoChange(e)}
              className="sr-only"
            />
            <Button
              variant="primary"
              size="lg"
              fullWidth
              loading={processing}
              leftIcon={<ImagePlus className="h-4 w-4" aria-hidden="true" />}
              onClick={() => fileInputRef.current?.click()}
            >
              Take / Upload QR Photo
            </Button>
          </div>
        )}

        {tab === "manual" && (
          <form onSubmit={handleManualSubmit} className="space-y-3">
            <Input
              id="manual-qr-code"
              label="Volunteer QR code or ID"
              value={manualCode}
              onChange={(e) => setManualCode(e.target.value)}
              placeholder="volcheck:v1:v_001 or v_001"
              hint="Paste a full pass payload or type the volunteer ID shown under the QR code."
              autoFocus
            />
            <Button
              type="submit"
              variant="primary"
              size="lg"
              fullWidth
              loading={processing}
              disabled={!manualCode.trim()}
            >
              Check in as Present
            </Button>
          </form>
        )}
      </div>
    </Modal>
  );
}
