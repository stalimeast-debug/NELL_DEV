import { useEffect, useState } from "react";
import { ArrowLeft, ArrowRight, CheckCircle2 } from "lucide-react";
import { Button } from "./Button";
import { Mascot } from "./Mascot";
import { Modal } from "./Modal";

export const ONBOARDING_DISMISSED_KEY = "nell_v3_onboarding_dismissed";

export interface OnboardingGuideModalProps {
  open: boolean;
  onClose: () => void;
}

const GUIDE_STEPS = [
  {
    title: "Browse Events & Shifts",
    message:
      "Explore published events in the catalog, filter for beginner-friendly opportunities, and check venue maps with offline text directions and assembly points.",
    pose: "welcome" as const,
  },
  {
    title: "72h Confirmation & Swap Board",
    message:
      "Confirm your upcoming shifts right from My Shifts. If your plans change before check-in, use Find Replacement to post your slot on the Community Swap Board.",
    pose: "empty" as const,
  },
  {
    title: "Trainings & Hours Certificate",
    message:
      "Complete optional anonymous trainings at your own pace, opt in to dossier badges only if you want, and print your verified hours certificate anytime.",
    pose: "success" as const,
  },
];

export function OnboardingGuideModal({
  open,
  onClose,
}: OnboardingGuideModalProps) {
  const [step, setStep] = useState(0);

  useEffect(() => {
    if (open) setStep(0);
  }, [open]);

  const dismissForever = () => {
    try {
      localStorage.setItem(ONBOARDING_DISMISSED_KEY, "1");
    } catch {
      // Ignore storage errors.
    }
    onClose();
  };

  const current = GUIDE_STEPS[step];
  const isLast = step === GUIDE_STEPS.length - 1;

  return (
    <Modal
      open={open}
      onClose={dismissForever}
      title="Quick Volunteer Guide"
      subtitle={`Step ${step + 1} of ${GUIDE_STEPS.length}`}
      maxWidthClass="md:max-w-md"
      footer={
        <div className="flex w-full flex-wrap items-center justify-between gap-2">
          <Button variant="ghost" size="sm" onClick={dismissForever}>
            Skip / Don&apos;t show again
          </Button>
          <div className="flex items-center gap-2">
            {step > 0 && (
              <Button
                variant="secondary"
                size="sm"
                leftIcon={<ArrowLeft className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
                onClick={() => setStep((s) => Math.max(0, s - 1))}
              >
                Back
              </Button>
            )}
            <Button
              variant="primary"
              size="sm"
              leftIcon={
                isLast ? (
                  <CheckCircle2 className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                ) : undefined
              }
              rightIcon={
                !isLast ? (
                  <ArrowRight className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                ) : undefined
              }
              onClick={() => {
                if (isLast) {
                  dismissForever();
                } else {
                  setStep((s) => Math.min(GUIDE_STEPS.length - 1, s + 1));
                }
              }}
            >
              {isLast ? "Got it" : "Next"}
            </Button>
          </div>
        </div>
      }
    >
      <div className="flex flex-col items-center gap-4 text-center">
        <Mascot pose={current.pose} size="md" />
        <div className="space-y-1.5">
          <h3 className="font-display text-lg font-semibold text-[var(--text)]">
            {current.title}
          </h3>
          <p className="text-sm leading-relaxed text-[var(--text-muted)]">
            {current.message}
          </p>
        </div>
        <div className="flex items-center gap-1.5" aria-hidden="true">
          {GUIDE_STEPS.map((_, idx) => (
            <span
              key={idx}
              className={`h-2 rounded-full transition-all ${
                idx === step
                  ? "w-6 bg-[var(--accent)]"
                  : "w-2 bg-[var(--border-strong)]"
              }`}
            />
          ))}
        </div>
      </div>
    </Modal>
  );
}
