import { useEffect, useState, type FormEvent } from "react";
import { CheckCircle2, UserCheck } from "lucide-react";
import { DEFAULT_EVENT_ID } from "../../shared/api/client";
import { listEvents, promoteGuestVolunteer } from "../../shared/api/endpoints";
import { useActiveEvent } from "../../shared/auth/EventContext";
import type { EventSummary, PromoteAccountResponse } from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { Input, Select } from "../../shared/ui/Input";
import { Modal } from "../../shared/ui/Modal";
import { useToast } from "../../shared/ui/ToastProvider";

export interface PromoteGuestModalProps {
  open: boolean;
  onClose: () => void;
  onPromoted: () => Promise<void>;
}

export function PromoteGuestModal({
  open,
  onClose,
  onPromoted,
}: PromoteGuestModalProps) {
  const { activeEventId } = useActiveEvent();
  const toast = useToast();

  const [events, setEvents] = useState<EventSummary[]>([]);
  const [eventId, setEventId] = useState(activeEventId || DEFAULT_EVENT_ID);
  const [volunteerId, setVolunteerId] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<PromoteAccountResponse | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setResult(null);
    setEventId(activeEventId || DEFAULT_EVENT_ID);
    setVolunteerId("");
    listEvents()
      .then((res) => setEvents(res.items))
      .catch(() => setEvents([]));
  }, [open, activeEventId]);

  const handleClose = () => {
    if (submitting) return;
    onClose();
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setResult(null);

    const trimmedEvent = eventId.trim();
    const trimmedVol = volunteerId.trim();
    if (!trimmedEvent || !trimmedVol) {
      setError("Both event ID and volunteer ID are required.");
      return;
    }

    setSubmitting(true);
    try {
      const res = await promoteGuestVolunteer(trimmedEvent, trimmedVol);
      setResult(res);
      toast.success(
        `Promoted guest volunteer ${trimmedVol} in ${trimmedEvent} to a platform account.`
      );
      await onPromoted();
    } catch (err) {
      setError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={handleClose}
      title="Promote Guest Roster Entry"
      subtitle="Upgrade an unlinked event volunteer into a full platform volunteer account (Variant A)."
      maxWidthClass="md:max-w-md"
      footer={
        <>
          <Button variant="ghost" disabled={submitting} onClick={handleClose}>
            Close
          </Button>
          <Button
            type="submit"
            form="promote-guest-form"
            variant="primary"
            loading={submitting}
            leftIcon={<UserCheck className="h-4 w-4" aria-hidden="true" />}
          >
            Promote to Account
          </Button>
        </>
      }
    >
      <form
        id="promote-guest-form"
        onSubmit={(e) => void handleSubmit(e)}
        className="space-y-4"
      >
        <ErrorBanner error={error} onDismiss={() => setError(null)} />

        {result && (
          <Card padding="sm" variant="subtle" className="space-y-1 text-sm">
            <p className="flex items-center gap-1.5 font-semibold text-[var(--text)]">
              <CheckCircle2
                className="h-4 w-4 text-[var(--success-fg)]"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <span>Account linked successfully</span>
            </p>
            <p className="text-xs text-[var(--text-muted)]">
              Account ID:{" "}
              <span className="font-mono font-semibold text-[var(--text)]">
                {result.account?.id ?? result.account_id ?? "created"}
              </span>
              {result.account?.username ? ` · Username: ${result.account.username}` : ""}
            </p>
          </Card>
        )}

        {events.length > 0 ? (
          <Select
            id="promote-event-id"
            label="Event *"
            value={eventId}
            onChange={(e) => setEventId(e.target.value)}
          >
            {events.map((ev) => (
              <option key={ev.id} value={ev.id}>
                {ev.title} ({ev.id})
              </option>
            ))}
          </Select>
        ) : (
          <Input
            id="promote-event-id-input"
            label="Event ID *"
            required
            value={eventId}
            onChange={(e) => setEventId(e.target.value)}
            placeholder="evt_default"
          />
        )}

        <Input
          id="promote-volunteer-id"
          label="Volunteer ID *"
          required
          value={volunteerId}
          onChange={(e) => setVolunteerId(e.target.value)}
          placeholder="e.g. v_010"
          hint="Enter the unlinked guest volunteer ID from that event's roster."
        />
      </form>
    </Modal>
  );
}
