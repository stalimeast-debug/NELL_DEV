import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import QRCode from "qrcode";
import {
  ArrowLeftRight,
  Award,
  Calendar,
  CalendarPlus,
  CheckCircle2,
  Download,
  FileBadge2,
  LogOut,
  MapPin,
  Plus,
  QrCode,
  RefreshCw,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  UserRound,
  Wrench,
  X,
  XCircle,
} from "lucide-react";
import { ApiError } from "../../shared/api/client";
import {
  confirmVolunteerShift,
  createSwapRequest,
  dropShift,
  getEvent,
  getMySchedule,
  getSkillsCatalog,
  getVolunteer,
  getVolunteerDossier,
  listOpenShifts,
  signupForShift,
  updateMyAvailability,
  updateMySocialLinks,
  updateMySkills,
  withdrawMyApplication,
} from "../../shared/api/endpoints";
import { useAuth } from "../../shared/auth/AuthContext";
import { useActiveEvent } from "../../shared/auth/EventContext";
import type {
  AvailabilitySlot,
  AvailabilityStatus,
  ConfirmationStatus,
  DayCode,
  MyScheduleResponse,
  MyScheduleShift,
  OpenShiftItem,
  SocialLinks,
  SkillCatalogItem,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { InlineAlert } from "../../shared/ui/InlineAlert";
import { Input, Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Mascot } from "../../shared/ui/Mascot";
import { MetricCard } from "../../shared/ui/MetricCard";
import { Modal } from "../../shared/ui/Modal";
import { PageContainer } from "../../shared/ui/PageContainer";
import { PageHeader } from "../../shared/ui/PageHeader";
import {
  SocialLinksEditor,
  normalizeSocialLinksPayload,
  validateSocialLinksMap,
} from "../../shared/ui/SocialLinksRow";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import { useToast } from "../../shared/ui/ToastProvider";
import {
  ALL_DAY_CODES,
  formatAvailabilitySlot,
  formatDayShort,
  formatHours,
  formatTime,
} from "../../shared/utils/format";
import { encodeVolunteerQr } from "../../shared/utils/qrPayload";

const PRESET_SLOTS: Array<{ label: string; slot: AvailabilitySlot }> = [
  { label: "Sat 09–13", slot: { day: "sat", start_time: "09:00", end_time: "13:00" } },
  { label: "Sat 13–18", slot: { day: "sat", start_time: "13:00", end_time: "18:00" } },
  { label: "Sun 09–13", slot: { day: "sun", start_time: "09:00", end_time: "13:00" } },
  { label: "Sun 13–18", slot: { day: "sun", start_time: "13:00", end_time: "18:00" } },
];

function getImpactBadge(workedHours: number): {
  title: string;
  subtitle: string;
} {
  if (workedHours >= 8) {
    return {
      title: "Event Hero Bee",
      subtitle: "8+ hours logged — leading the hive!",
    };
  }
  if (workedHours >= 4) {
    return {
      title: "Busy Bee",
      subtitle: "4+ hours logged — awesome impact!",
    };
  }
  if (workedHours > 0) {
    return {
      title: "Active Helper",
      subtitle: "First hours logged — keep it up!",
    };
  }
  return {
    title: "Ready to Help",
    subtitle: "Show your pass at check-in to start logging hours.",
  };
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error("Could not load image"));
    img.src = src;
  });
}

const CONFIRMATION_LABELS: Record<ConfirmationStatus, string> = {
  invited: "Invited",
  unconfirmed: "Unconfirmed",
  confirmed: "Confirmed",
  declined: "Declined",
};

const CONFIRMATION_STYLES: Record<ConfirmationStatus, string> = {
  invited:
    "border-[var(--info-border)] bg-[var(--info-bg)] text-[var(--info-fg)]",
  unconfirmed:
    "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning-fg)]",
  confirmed:
    "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success-fg)]",
  declined:
    "border-[var(--danger-border)] bg-[var(--danger-bg)] text-[var(--danger-fg)]",
};

function readConflictingShiftIds(details: Record<string, unknown>): string[] {
  const raw = details.conflicting_shift_ids ?? details.shift_ids;
  return Array.isArray(raw) ? raw.map((x) => String(x)) : [];
}

const MAX_VOLUNTEER_SKILLS = 10;

function normalizeSkillClientKey(raw: string): string {
  return raw
    .trim()
    .toLowerCase()
    .replace(/[șş]/g, "s")
    .replace(/[țţ]/g, "t")
    .replace(/[ăâ]/g, "a")
    .replace(/î/g, "i")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

export function MySchedulePage() {
  const { clearLocalSession } = useAuth();
  const { activeEventId } = useActiveEvent();
  const navigate = useNavigate();
  const location = useLocation();
  const toast = useToast();

  const [data, setData] = useState<MyScheduleResponse | null>(null);
  const [openShifts, setOpenShifts] = useState<OpenShiftItem[]>([]);
  const [eventEndDate, setEventEndDate] = useState<string | null>(null);
  const [availabilitySlots, setAvailabilitySlots] = useState<AvailabilitySlot[]>(
    []
  );
  const [availabilityStatus, setAvailabilityStatus] =
    useState<AvailabilityStatus | null>(null);
  const [qrDataUrl, setQrDataUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [savingPass, setSavingPass] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [selectedDay, setSelectedDay] = useState<DayCode | "">("");

  // Self-signup, confirmation, swap request & drop
  const [signingUpId, setSigningUpId] = useState<string | null>(null);
  const [confirmingKey, setConfirmingKey] = useState<string | null>(null);
  const [swapTarget, setSwapTarget] = useState<MyScheduleShift | null>(null);
  const [swapReason, setSwapReason] = useState("");
  const [requestingSwap, setRequestingSwap] = useState(false);
  const [swapError, setSwapError] = useState<unknown>(null);
  const [dropTarget, setDropTarget] = useState<MyScheduleShift | null>(null);
  const [dropReason, setDropReason] = useState("");
  const [dropping, setDropping] = useState(false);
  const [dropError, setDropError] = useState<unknown>(null);

  const [declineInviteTarget, setDeclineInviteTarget] =
    useState<MyScheduleShift | null>(null);
  const [declineInviteReason, setDeclineInviteReason] = useState("");
  const [decliningInvite, setDecliningInvite] = useState(false);
  const [declineInviteError, setDeclineInviteError] = useState<unknown>(null);

  // Availability editor modal
  const [availModalOpen, setAvailModalOpen] = useState(false);
  const [draftSlots, setDraftSlots] = useState<AvailabilitySlot[]>([]);
  const [savingAvail, setSavingAvail] = useState(false);
  const [availError, setAvailError] = useState<unknown>(null);
  const [availConflictIds, setAvailConflictIds] = useState<string[]>([]);

  // Private social links editor
  const [socialLinks, setSocialLinks] = useState<SocialLinks>({});
  const [savingSocial, setSavingSocial] = useState(false);
  const [socialError, setSocialError] = useState<unknown>(null);

  // Self-service volunteer skills (V5 Stretch)
  const [skillsCatalog, setSkillsCatalog] = useState<SkillCatalogItem[]>([]);
  const [savedSkills, setSavedSkills] = useState<string[]>([]);
  const [draftSkills, setDraftSkills] = useState<string[]>([]);
  const [customSkillInput, setCustomSkillInput] = useState("");
  const [savingSkills, setSavingSkills] = useState(false);
  const [skillsError, setSkillsError] = useState<unknown>(null);

  // Withdraw application modal
  const [withdrawOpen, setWithdrawOpen] = useState(false);
  const [withdrawConfirmed, setWithdrawConfirmed] = useState(false);
  const [withdrawing, setWithdrawing] = useState(false);
  const [withdrawError, setWithdrawError] = useState<unknown>(null);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    else setRefreshing(true);
    if (!silent) setError(null);
    try {
      const [scheduleRes, openRes, activeEventDetail, catalogRes] = await Promise.all([
        getMySchedule(),
        listOpenShifts().catch(() => ({ volunteer_id: "", items: [] })),
        getEvent(activeEventId).catch(() => null),
        getSkillsCatalog().catch(() => ({ items: [] })),
      ]);
      setData(scheduleRes);
      setOpenShifts(openRes.items);
      setEventEndDate(activeEventDetail?.end_date ?? null);
      setSkillsCatalog(catalogRes.items);

      try {
        const detail = await getVolunteer(scheduleRes.volunteer_id);
        setAvailabilitySlots(detail.availability_slots);
        setAvailabilityStatus(detail.availability_status);
        const nextSkills = detail.skills ?? [];
        setSavedSkills(nextSkills);
        setDraftSkills(nextSkills);
      } catch {
        // Availability preview falls back cleanly if unavailable.
      }

      try {
        const myDossier = await getVolunteerDossier("me");
        if (myDossier.social_links) {
          setSocialLinks(myDossier.social_links);
        }
      } catch {
        // Social links editor falls back cleanly when volunteer is unlinked.
      }
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [activeEventId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (loading || location.hash !== "#open-shifts") return;
    const el = document.getElementById("open-shifts");
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [loading, location.hash]);

  const isEventEnded = useMemo(() => {
    if (!eventEndDate || !/^\d{4}-\d{2}-\d{2}$/.test(eventEndDate)) return false;
    const now = new Date();
    const yyyy = now.getFullYear();
    const mm = String(now.getMonth() + 1).padStart(2, "0");
    const dd = String(now.getDate()).padStart(2, "0");
    const todayIso = `${yyyy}-${mm}-${dd}`;
    return eventEndDate < todayIso;
  }, [eventEndDate]);

  const qrPayload = useMemo(
    () => (data ? encodeVolunteerQr(data.volunteer_id) : ""),
    [data]
  );

  useEffect(() => {
    if (!qrPayload) {
      setQrDataUrl(null);
      return;
    }
    let active = true;
    QRCode.toDataURL(qrPayload, {
      width: 260,
      margin: 2,
      color: { dark: "#0f3d36", light: "#ffffff" },
    })
      .then((url) => {
        if (active) setQrDataUrl(url);
      })
      .catch(() => {
        if (active) setQrDataUrl(null);
      });
    return () => {
      active = false;
    };
  }, [qrPayload]);

  const handleSavePassPng = async () => {
    if (!data || !qrDataUrl) return;
    setSavingPass(true);
    try {
      const canvas = document.createElement("canvas");
      canvas.width = 640;
      canvas.height = 840;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      // Background card
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);

      // Header band
      ctx.fillStyle = "#0f3d36";
      ctx.fillRect(0, 0, canvas.width, 112);

      ctx.fillStyle = "#ffffff";
      ctx.font = "700 22px system-ui, sans-serif";
      ctx.fillText("VOLUNTEER CHECK-IN PASS", 36, 66);

      ctx.fillStyle = "#e7f3f0";
      ctx.font = "600 18px monospace";
      ctx.textAlign = "right";
      ctx.fillText(data.volunteer_id, 604, 65);
      ctx.textAlign = "left";

      // Bee mascot emblem (best-effort)
      try {
        const beeImg = await loadImage("/mascot/mascot-welcome.jpg");
        ctx.drawImage(beeImg, 250, 134, 140, 140);
      } catch {
        // Proceed cleanly even if mascot image fails to draw.
      }

      // Volunteer name & shift count
      ctx.textAlign = "center";
      ctx.fillStyle = "#161817";
      ctx.font = "700 32px system-ui, sans-serif";
      ctx.fillText(data.full_name, 320, 320);

      ctx.fillStyle = "#525754";
      ctx.font = "500 18px system-ui, sans-serif";
      ctx.fillText(
        `${data.shifts.length} shifts · ${formatHours(
          data.total_worked_hours
        )} worked / ${formatHours(data.total_planned_hours)} planned`,
        320,
        356
      );

      // Dashed divider
      ctx.strokeStyle = "#cfccc1";
      ctx.lineWidth = 2;
      ctx.setLineDash([8, 8]);
      ctx.beginPath();
      ctx.moveTo(48, 392);
      ctx.lineTo(592, 392);
      ctx.stroke();
      ctx.setLineDash([]);

      // QR Code
      const qrImg = await loadImage(qrDataUrl);
      ctx.drawImage(qrImg, 190, 424, 260, 260);

      // Payload text & privacy footer
      ctx.fillStyle = "#0f3d36";
      ctx.font = "600 22px monospace";
      ctx.fillText(qrPayload, 320, 728);

      ctx.fillStyle = "#747a76";
      ctx.font = "500 15px system-ui, sans-serif";
      ctx.fillText(
        "ID-only pass · Present at shift check-in · Contains no personal contact data",
        320,
        782
      );

      // Border frame
      ctx.strokeStyle = "#e4e2da";
      ctx.lineWidth = 4;
      ctx.strokeRect(2, 2, canvas.width - 4, canvas.height - 4);

      const url = canvas.toDataURL("image/png");
      const link = document.createElement("a");
      link.href = url;
      link.download = `volunteer-pass-${data.volunteer_id}.png`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      toast.success(
        `Saved volunteer-pass-${data.volunteer_id}.png for offline check-in.`
      );
    } catch {
      toast.error("Could not generate pass image. Please try again.");
    } finally {
      setSavingPass(false);
    }
  };

  const handleSignup = async (shift: OpenShiftItem) => {
    setError(null);
    setSigningUpId(shift.id);
    try {
      await signupForShift(shift.id);
      toast.success(`Signed up for shift ${shift.id} (${shift.post_name}).`);
      await load(true);
    } catch (err) {
      if (
        err instanceof ApiError &&
        err.status === 409 &&
        err.code === "SHIFT_FULL"
      ) {
        const msg = `Shift ${shift.id} is already full. Open shifts were refreshed.`;
        setError(msg);
        toast.error(msg);
        await load(true);
      } else if (
        err instanceof ApiError &&
        (err.status === 404 || err.status === 409)
      ) {
        setError(err);
        toast.error(extractErrorMessage(err));
        await load(true);
      } else {
        setError(err);
        toast.error(extractErrorMessage(err));
      }
    } finally {
      setSigningUpId(null);
    }
  };

  const handleConfirmShift = async (
    shift: MyScheduleShift,
    status: "confirmed" | "declined"
  ) => {
    const key = `${shift.id}:${status}`;
    setError(null);
    setConfirmingKey(key);
    try {
      const res = await confirmVolunteerShift(shift.id, { status });
      setData((prev) =>
        prev
          ? {
              ...prev,
              shifts: prev.shifts.map((s) =>
                s.id === shift.id
                  ? {
                      ...s,
                      confirmation_status: res.confirmation_status,
                      confirmed_at: res.confirmed_at,
                    }
                  : s
              ),
            }
          : prev
      );
      toast.success(
        status === "confirmed"
          ? `Shift ${shift.id} confirmed.`
          : `Marked shift ${shift.id} as declined — staff were alerted.`
      );
    } catch (err) {
      if (
        err instanceof ApiError &&
        err.status === 409 &&
        err.code === "CONFIRMATION_LOCKED"
      ) {
        setError(
          `CONFIRMATION_LOCKED: Shift ${shift.id} can no longer be confirmed or declined because check-in has already started.`
        );
        await load(true);
      } else {
        setError(err);
      }
      toast.error(extractErrorMessage(err));
    } finally {
      setConfirmingKey(null);
    }
  };

  const handleConfirmDeclineInvite = async () => {
    if (!declineInviteTarget) return;
    setDeclineInviteError(null);
    setDecliningInvite(true);
    try {
      await confirmVolunteerShift(declineInviteTarget.id, {
        status: "declined",
        reason: declineInviteReason.trim() || undefined,
        release_slot: true,
      });
      toast.info(
        `Declined invitation for shift ${declineInviteTarget.id} and released the spot.`
      );
      setDeclineInviteTarget(null);
      setDeclineInviteReason("");
      await load(true);
    } catch (err) {
      setDeclineInviteError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setDecliningInvite(false);
    }
  };

  const handleCreateSwapRequest = async () => {
    if (!swapTarget) return;
    setSwapError(null);
    setRequestingSwap(true);
    try {
      await createSwapRequest(swapTarget.id, {
        reason: swapReason.trim() || null,
      });
      toast.success(
        `Swap request posted for shift ${swapTarget.id}. Check the Swap Board for updates.`
      );
      setSwapTarget(null);
      setSwapReason("");
    } catch (err) {
      if (err instanceof ApiError && err.code === "CHECKIN_LOCKED") {
        setSwapError(
          "CHECKIN_LOCKED: Cannot request a replacement after check-in has started."
        );
        await load(true);
      } else if (
        err instanceof ApiError &&
        err.code === "SWAP_REQUEST_EXISTS"
      ) {
        setSwapError(
          "SWAP_REQUEST_EXISTS: You already have an open replacement request for this shift."
        );
      } else {
        setSwapError(err);
      }
      toast.error(extractErrorMessage(err));
    } finally {
      setRequestingSwap(false);
    }
  };

  const handleConfirmDrop = async () => {
    if (!dropTarget) return;
    setDropError(null);
    setDropping(true);
    try {
      await dropShift(dropTarget.id, {
        reason: dropReason.trim() || undefined,
      });
      toast.info(`Released shift ${dropTarget.id}.`);
      setDropTarget(null);
      setDropReason("");
      await load(true);
    } catch (err) {
      if (
        err instanceof ApiError &&
        err.status === 409 &&
        err.code === "CHECKIN_LOCKED"
      ) {
        setDropError(
          "This shift can no longer be released because check-in has already started."
        );
        await load(true);
      } else {
        setDropError(err);
      }
      toast.error(extractErrorMessage(err));
    } finally {
      setDropping(false);
    }
  };

  const openAvailabilityModal = () => {
    setDraftSlots(availabilitySlots.map((s) => ({ ...s })));
    setAvailError(null);
    setAvailConflictIds([]);
    setAvailModalOpen(true);
  };

  const addDraftSlot = (preset?: AvailabilitySlot) => {
    if (draftSlots.length >= 28) return;
    const next = preset ?? {
      day: "sat" as DayCode,
      start_time: "09:00",
      end_time: "13:00",
    };
    const exists = draftSlots.some(
      (s) =>
        s.day === next.day &&
        s.start_time === next.start_time &&
        s.end_time === next.end_time
    );
    if (preset && exists) return;
    setDraftSlots((prev) => [...prev, next]);
  };

  const updateDraftSlot = (index: number, patch: Partial<AvailabilitySlot>) => {
    setDraftSlots((prev) =>
      prev.map((slot, idx) => (idx === index ? { ...slot, ...patch } : slot))
    );
  };

  const removeDraftSlot = (index: number) => {
    setDraftSlots((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleSaveAvailability = async () => {
    setAvailError(null);
    setAvailConflictIds([]);
    setSavingAvail(true);
    try {
      const res = await updateMyAvailability({
        availability_slots: draftSlots,
      });
      setAvailabilitySlots(res.availability_slots);
      setAvailabilityStatus(res.availability_status);
      setAvailModalOpen(false);
      toast.success("Your availability was updated.");
      await load(true);
    } catch (err) {
      if (
        err instanceof ApiError &&
        err.status === 409 &&
        err.code === "ACTIVE_SHIFT_CONFLICT"
      ) {
        setAvailConflictIds(readConflictingShiftIds(err.details));
      }
      setAvailError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSavingAvail(false);
    }
  };

  const handleSaveSocialLinks = async () => {
    setSocialError(null);
    const validationMsg = validateSocialLinksMap(socialLinks);
    if (validationMsg) {
      setSocialError(validationMsg);
      return;
    }
    setSavingSocial(true);
    try {
      const res = await updateMySocialLinks(
        normalizeSocialLinksPayload(socialLinks)
      );
      setSocialLinks(res.social_links);
      toast.success("Your private social links were saved.");
    } catch (err) {
      setSocialError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSavingSocial(false);
    }
  };

  const catalogKeys = useMemo(
    () => new Set(skillsCatalog.map((item) => item.key)),
    [skillsCatalog]
  );

  const draftSkillKeys = useMemo(
    () => new Set(draftSkills.map((label) => normalizeSkillClientKey(label))),
    [draftSkills]
  );

  const customDraftSkills = useMemo(
    () =>
      draftSkills.filter(
        (label) => !catalogKeys.has(normalizeSkillClientKey(label))
      ),
    [draftSkills, catalogKeys]
  );

  const skillsDirty = useMemo(() => {
    if (draftSkills.length !== savedSkills.length) return true;
    const savedKeys = savedSkills.map((s) => normalizeSkillClientKey(s)).sort();
    const draftKeys = draftSkills.map((s) => normalizeSkillClientKey(s)).sort();
    return savedKeys.some((k, idx) => k !== draftKeys[idx]);
  }, [draftSkills, savedSkills]);

  const togglePresetSkill = (item: SkillCatalogItem) => {
    setSkillsError(null);
    setDraftSkills((prev) => {
      const exists = prev.some(
        (label) => normalizeSkillClientKey(label) === item.key
      );
      if (exists) {
        return prev.filter(
          (label) => normalizeSkillClientKey(label) !== item.key
        );
      }
      if (prev.length >= MAX_VOLUNTEER_SKILLS) {
        setSkillsError(
          `At most ${MAX_VOLUNTEER_SKILLS} skills are allowed per volunteer.`
        );
        return prev;
      }
      return [...prev, item.label];
    });
  };

  const handleAddCustomSkill = () => {
    setSkillsError(null);
    const trimmed = customSkillInput.trim();
    if (trimmed.length < 2 || trimmed.length > 40) {
      setSkillsError("Each skill must be between 2 and 40 characters.");
      return;
    }
    const key = normalizeSkillClientKey(trimmed);
    if (!key) {
      setSkillsError("Skill must contain at least one letter or digit.");
      return;
    }
    if (draftSkillKeys.has(key)) {
      setCustomSkillInput("");
      return;
    }
    if (draftSkills.length >= MAX_VOLUNTEER_SKILLS) {
      setSkillsError(
        `At most ${MAX_VOLUNTEER_SKILLS} skills are allowed per volunteer.`
      );
      return;
    }
    const catalogMatch = skillsCatalog.find((item) => item.key === key);
    setDraftSkills((prev) => [...prev, catalogMatch ? catalogMatch.label : trimmed]);
    setCustomSkillInput("");
  };

  const handleRemoveSkill = (labelToRemove: string) => {
    setSkillsError(null);
    const targetKey = normalizeSkillClientKey(labelToRemove);
    setDraftSkills((prev) =>
      prev.filter((label) => normalizeSkillClientKey(label) !== targetKey)
    );
  };

  const handleSaveSkills = async () => {
    setSkillsError(null);
    setSavingSkills(true);
    try {
      const res = await updateMySkills(draftSkills);
      setSavedSkills(res.skills);
      setDraftSkills(res.skills);
      toast.success("Your skills were updated.");
    } catch (err) {
      setSkillsError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setSavingSkills(false);
    }
  };

  const handleWithdraw = async () => {
    if (!withdrawConfirmed) return;
    setWithdrawError(null);
    setWithdrawing(true);
    try {
      await withdrawMyApplication();
      clearLocalSession();
      toast.success("Your volunteer application was withdrawn.");
      navigate("/login", { replace: true });
    } catch (err) {
      setWithdrawError(err);
      toast.error(extractErrorMessage(err));
    } finally {
      setWithdrawing(false);
    }
  };

  const { days, nextUpcoming } = useMemo(() => {
    const dayMap = new Map<DayCode, string>();
    let upcoming: MyScheduleShift | null = null;
    for (const shift of data?.shifts ?? []) {
      if (!dayMap.has(shift.day)) dayMap.set(shift.day, shift.day_label);
      if (!upcoming && shift.checkin_status === "pending") {
        upcoming = shift;
      }
    }
    return {
      days: Array.from(dayMap.entries()).map(([code, label]) => ({
        code,
        label,
      })),
      nextUpcoming: upcoming,
    };
  }, [data]);

  const groupedShifts = useMemo(() => {
    const list = (data?.shifts ?? []).filter(
      (s) => !selectedDay || s.day === selectedDay
    );
    const groups: Array<{
      day: DayCode;
      dayLabel: string;
      shifts: MyScheduleShift[];
    }> = [];
    const map = new Map<DayCode, number>();

    for (const shift of list) {
      const idx = map.get(shift.day);
      if (idx !== undefined) {
        groups[idx].shifts.push(shift);
      } else {
        map.set(shift.day, groups.length);
        groups.push({
          day: shift.day,
          dayLabel: shift.day_label,
          shifts: [shift],
        });
      }
    }
    return groups;
  }, [data, selectedDay]);

  if (loading) return <LoadingState label="Loading your shifts..." />;

  const hoursPct =
    data && data.total_planned_hours > 0
      ? Math.min(
          100,
          Math.round((data.total_worked_hours / data.total_planned_hours) * 100)
        )
      : 0;
  const impact = getImpactBadge(data?.total_worked_hours ?? 0);

  return (
    <PageContainer className="animate-ui-in space-y-5 py-6 sm:py-8">
      <PageHeader
        title="My Shifts"
        subtitle={
          data
            ? `Personal schedule, open shifts, availability, and pass for ${data.full_name}`
            : "Your assigned event shifts and check-in pass."
        }
        actions={
          <Button
            variant="secondary"
            size="sm"
            loading={refreshing}
            leftIcon={<RefreshCw className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
            onClick={() => void load(true)}
          >
            Refresh
          </Button>
        }
      />

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {/* Upcoming shift notification banner */}
      {nextUpcoming && (
        <InlineAlert
          tone="info"
          title={`Next upcoming shift: ${nextUpcoming.id} · ${nextUpcoming.post_name}`}
        >
          {nextUpcoming.day_label} ·{" "}
          <span className="font-mono font-medium">
            {nextUpcoming.start_time}–{nextUpcoming.end_time}
          </span>{" "}
          ({formatHours(nextUpcoming.duration_hours)}) · Present your Volunteer Pass below at check-in.
        </InlineAlert>
      )}

      {/* Volunteer Pass Badge + Hours Summary & Impact Milestone */}
      {data && (
        <div className="grid gap-4 md:grid-cols-12">
          {/* Festival / Event Volunteer Pass */}
          <Card
            variant="ticket"
            padding="none"
            className="overflow-hidden md:order-2 md:col-span-5"
          >
            <div className="flex items-center justify-between bg-[var(--accent)] px-4 py-3 text-[var(--accent-fg)]">
              <div className="flex items-center gap-2 text-xs font-semibold">
                <QrCode className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                <span>Volunteer Check-in Pass</span>
              </div>
              <span className="rounded bg-[var(--hero-chip-bg)] px-2 py-0.5 font-mono text-xs font-semibold">
                {data.volunteer_id}
              </span>
            </div>

            <div className="space-y-4 p-5 text-center sm:p-6">
              <div className="flex flex-col items-center gap-2">
                <Mascot
                  pose={data.total_worked_hours > 0 ? "success" : "welcome"}
                  size="sm"
                  interactive
                  tips={[
                    `${impact.title}: ${impact.subtitle}`,
                    "Save your pass PNG for instant offline check-in!",
                    "Thank you for volunteering with us!",
                  ]}
                />
                <div>
                  <p className="font-display text-xl font-semibold tracking-tight text-[var(--text)]">
                    {data.full_name}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">
                    {data.shifts.length} assigned shift
                    {data.shifts.length === 1 ? "" : "s"} ·{" "}
                    {formatHours(data.total_worked_hours)} logged
                  </p>
                </div>
              </div>

              <div className="ticket-divider pt-4">
                {qrDataUrl ? (
                  <img
                    src={qrDataUrl}
                    alt={`Check-in QR pass for ${data.full_name}`}
                    width={184}
                    height={184}
                    className="mx-auto rounded-[var(--radius-md)] border border-[var(--border)] bg-white p-2"
                  />
                ) : (
                  <div className="mx-auto flex h-[184px] w-[184px] items-center justify-center rounded-[var(--radius-md)] bg-[var(--surface-subtle)] text-xs text-[var(--text-muted)]">
                    Generating QR...
                  </div>
                )}
              </div>

              <div className="space-y-2.5">
                <p className="inline-block rounded-[var(--radius-sm)] bg-[var(--surface-subtle)] px-3 py-1 font-mono text-xs font-semibold text-[var(--text)]">
                  {qrPayload}
                </p>

                <Button
                  variant="secondary"
                  size="sm"
                  fullWidth
                  loading={savingPass}
                  disabled={!qrDataUrl}
                  leftIcon={<Download className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
                  onClick={() => void handleSavePassPng()}
                >
                  Save Pass PNG
                </Button>

                <p className="flex items-center justify-center gap-1 text-[11px] text-[var(--text-muted)]">
                  <ShieldCheck className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                  <span>ID-only QR pass · No personal contact data</span>
                </p>
              </div>
            </div>
          </Card>

          {/* Hours Summary, Impact & Self-Service Controls Column */}
          <div className="space-y-3 md:order-1 md:col-span-7">
            <div className="grid grid-cols-2 gap-3">
              <MetricCard
                label="Worked hours"
                value={formatHours(data.total_worked_hours)}
                tone="success"
                footer={
                  <div className="space-y-1">
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[var(--surface-subtle)]">
                      <div
                        className="h-full rounded-full bg-[var(--success-solid)] transition-all"
                        style={{ width: `${hoursPct}%` }}
                      />
                    </div>
                    <p className="text-[11px] font-medium tabular-nums text-[var(--text-muted)]">
                      {hoursPct}% completed
                    </p>
                  </div>
                }
              />
              <MetricCard
                label="Planned hours"
                value={formatHours(data.total_planned_hours)}
                hint={`${data.shifts.length} assigned shift${
                  data.shifts.length === 1 ? "" : "s"
                }`}
              />
            </div>

            <Card padding="md" variant="operate" className="space-y-3">
              <div className="flex items-center gap-3.5">
                <div
                  className="flex h-11 w-11 shrink-0 items-center justify-center rounded-[var(--radius-md)] border border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning-fg)]"
                  aria-hidden="true"
                >
                  <Award className="h-5 w-5" strokeWidth={1.75} />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-[var(--text-muted)]">
                    Volunteer Impact Rank
                  </p>
                  <p className="text-base font-bold text-[var(--text)]">
                    {impact.title}
                  </p>
                  <p className="text-xs text-[var(--text-muted)]">
                    {impact.subtitle}
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap gap-2 border-t border-[var(--border)] pt-3">
                <Link
                  to="/dossier/me"
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
                >
                  <UserRound className="h-4 w-4" aria-hidden="true" />
                  <span>My Dossier</span>
                </Link>
                <Link
                  to="/certificate"
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--accent-border)] bg-[var(--accent-soft)] px-3.5 text-sm font-semibold text-[var(--accent)] transition-colors hover:brightness-95"
                >
                  <FileBadge2 className="h-4 w-4" aria-hidden="true" />
                  <span>Hours Certificate</span>
                </Link>
                <Link
                  to="/community"
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
                >
                  <Sparkles className="h-4 w-4" aria-hidden="true" />
                  <span>Swap Board</span>
                </Link>
                <Link
                  to={`/events/${encodeURIComponent(activeEventId)}`}
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
                >
                  <MapPin className="h-4 w-4" aria-hidden="true" />
                  <span>Venue Map</span>
                </Link>
              </div>
            </Card>

            {/* Self-Service Availability Card */}
            <Card padding="md" className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <h2 className="text-sm font-bold text-[var(--text)]">
                    My Availability
                  </h2>
                  {availabilityStatus && (
                    <StatusBadge status={availabilityStatus} />
                  )}
                </div>
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={
                    <SlidersHorizontal className="h-4 w-4" aria-hidden="true" />
                  }
                  onClick={openAvailabilityModal}
                >
                  Edit Availability
                </Button>
              </div>
              {availabilitySlots.length === 0 ? (
                <p className="text-xs text-[var(--text-muted)]">
                  No time slots set yet. Add availability to see matching open shifts.
                </p>
              ) : (
                <div className="flex flex-wrap gap-1.5">
                  {availabilitySlots.map((slot, idx) => (
                    <span
                      key={idx}
                      className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--text)]"
                    >
                      {formatAvailabilitySlot(slot)}
                    </span>
                  ))}
                </div>
              )}
            </Card>

            {/* Self-Service Skills Card (V5 Stretch) */}
            <Card padding="md" variant="operate" className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Wrench
                    className="h-4 w-4 text-[var(--accent)]"
                    strokeWidth={1.75}
                    aria-hidden="true"
                  />
                  <h2 className="text-sm font-bold text-[var(--text)]">
                    My Skills
                  </h2>
                  <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-xs tabular-nums text-[var(--text-muted)]">
                    {draftSkills.length} / {MAX_VOLUNTEER_SKILLS}
                  </span>
                </div>
                <Button
                  variant="primary"
                  size="sm"
                  loading={savingSkills}
                  disabled={!skillsDirty || savingSkills}
                  onClick={() => void handleSaveSkills()}
                >
                  Save Skills
                </Button>
              </div>

              <ErrorBanner
                error={skillsError}
                onDismiss={() => setSkillsError(null)}
              />

              {skillsCatalog.length > 0 && (
                <div
                  className="flex flex-wrap gap-2"
                  role="group"
                  aria-label="Operational skill presets"
                >
                  {skillsCatalog.map((item) => {
                    const selected = draftSkillKeys.has(item.key);
                    const disabled =
                      !selected && draftSkills.length >= MAX_VOLUNTEER_SKILLS;
                    return (
                      <button
                        key={item.key}
                        type="button"
                        aria-pressed={selected}
                        disabled={disabled || savingSkills}
                        onClick={() => togglePresetSkill(item)}
                        className={`min-h-[44px] rounded-full border px-3.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] disabled:cursor-not-allowed disabled:opacity-50 ${
                          selected
                            ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                            : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-hover)]"
                        }`}
                      >
                        {item.label}
                      </button>
                    );
                  })}
                </div>
              )}

              {customDraftSkills.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {customDraftSkills.map((label) => (
                    <span
                      key={normalizeSkillClientKey(label)}
                      className="inline-flex min-h-[36px] items-center gap-1 rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] pl-3 pr-1.5 text-xs font-semibold text-[var(--accent-soft-fg)]"
                    >
                      <span>{label}</span>
                      <button
                        type="button"
                        disabled={savingSkills}
                        aria-label={`Remove skill ${label}`}
                        onClick={() => handleRemoveSkill(label)}
                        className="inline-flex h-6 w-6 items-center justify-center rounded-full hover:bg-[var(--surface)]"
                      >
                        <X className="h-3.5 w-3.5" strokeWidth={1.75} aria-hidden="true" />
                      </button>
                    </span>
                  ))}
                </div>
              )}

              <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
                <div className="min-w-0 flex-1">
                  <Input
                    id="my-skills-custom"
                    label="Add custom skill"
                    value={customSkillInput}
                    maxLength={40}
                    disabled={savingSkills}
                    onChange={(e) => setCustomSkillInput(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter") {
                        e.preventDefault();
                        handleAddCustomSkill();
                      }
                    }}
                    placeholder="Add custom skill (2–40 chars)..."
                  />
                </div>
                <Button
                  variant="secondary"
                  size="md"
                  className="min-h-[44px] shrink-0"
                  disabled={
                    savingSkills ||
                    !customSkillInput.trim() ||
                    draftSkills.length >= MAX_VOLUNTEER_SKILLS
                  }
                  leftIcon={<Plus className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />}
                  onClick={handleAddCustomSkill}
                >
                  Add
                </Button>
              </div>
            </Card>
          </div>
        </div>
      )}

      {/* Day filter pills */}
      {days.length > 1 && (
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => setSelectedDay("")}
            className={`min-h-[44px] rounded-[var(--radius-md)] border px-3.5 text-sm font-semibold transition-colors ${
              selectedDay === ""
                ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
            }`}
          >
            All days
          </button>
          {days.map((d) => (
            <button
              key={d.code}
              type="button"
              onClick={() => setSelectedDay(d.code)}
              className={`min-h-[44px] rounded-[var(--radius-md)] border px-3.5 text-sm font-semibold transition-colors ${
                selectedDay === d.code
                  ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                  : "border-[var(--border)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--text)]"
              }`}
            >
              {d.label}
            </button>
          ))}
        </div>
      )}

      {/* Shift Timeline */}
      {data && data.shifts.length === 0 ? (
        <EmptyState
          icon={<Calendar className="h-5 w-5" />}
          title="No shifts assigned yet"
          description="Pick an open shift below or wait for an organizer to assign you."
          action={
            <Link
              to="/schedule"
              className="inline-flex min-h-[44px] items-center rounded-[var(--radius-md)] bg-[var(--accent)] px-4 text-sm font-semibold text-[var(--accent-fg)]"
            >
              View Public Schedule
            </Link>
          }
        />
      ) : (
        <div className="space-y-6">
          {groupedShifts.map((group) => (
            <section key={group.day} className="space-y-3">
              <div className="flex items-center gap-3">
                <h2 className="shrink-0 font-display text-lg font-semibold text-[var(--text)]">
                  {group.dayLabel}
                </h2>
                <span className="shrink-0 rounded-full bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-xs tabular-nums text-[var(--text-muted)]">
                  {group.shifts.length}
                </span>
                <div
                  className="h-px flex-1 bg-[var(--border)]"
                  aria-hidden="true"
                />
              </div>

              <div className="space-y-3">
                {group.shifts.map((shift) => {
                  const checkedAt = formatTime(shift.checked_in_at);
                  const canAct =
                    shift.checkin_status === "pending" && !isEventEnded;
                  const confirmStatus: ConfirmationStatus =
                    shift.confirmation_status ?? "unconfirmed";
                  const isInvited = confirmStatus === "invited";
                  const isConfirmBusy =
                    confirmingKey === `${shift.id}:confirmed` ||
                    confirmingKey === `${shift.id}:declined` ||
                    (decliningInvite && declineInviteTarget?.id === shift.id);
                  return (
                    <Card
                      key={shift.id}
                      padding="md"
                      variant="operate"
                      className="space-y-3"
                    >
                      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="rounded-[var(--radius-sm)] bg-[var(--accent)] px-2 py-0.5 font-mono text-xs font-semibold tabular-nums text-[var(--accent-fg)]">
                              {shift.start_time}–{shift.end_time}
                            </span>
                            <span className="font-mono text-xs font-semibold text-[var(--text-muted)]">
                              {shift.id}
                            </span>
                            <span className="text-xs text-[var(--text-muted)]">
                              {formatHours(shift.duration_hours)} planned
                            </span>
                            {isInvited ? (
                              <StatusBadge tone="info">Invited</StatusBadge>
                            ) : (
                              <span
                                className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${CONFIRMATION_STYLES[confirmStatus]}`}
                              >
                                {CONFIRMATION_LABELS[confirmStatus]}
                              </span>
                            )}
                            {!canAct && (
                              <StatusBadge tone="neutral">
                                {isEventEnded ? "Event ended" : "Completed"}
                              </StatusBadge>
                            )}
                          </div>

                          <h3 className="mt-1.5 text-base font-bold text-[var(--text)]">
                            {shift.post_name}
                          </h3>

                          {(checkedAt || shift.late_minutes > 0) && (
                            <p className="mt-1 text-xs tabular-nums text-[var(--text-muted)]">
                              {checkedAt ? `Checked in at ${checkedAt}` : ""}
                              {checkedAt && shift.late_minutes > 0 ? " · " : ""}
                              {shift.late_minutes > 0
                                ? `Late by ${shift.late_minutes} min`
                                : ""}
                            </p>
                          )}
                        </div>

                        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] pt-2.5 sm:flex-col sm:items-end sm:border-t-0 sm:pt-0">
                          <StatusBadge status={shift.checkin_status} />
                          <span className="text-sm font-bold tabular-nums text-[var(--text)]">
                            {formatHours(shift.worked_hours)} worked
                          </span>
                          {canAct && (
                            <div className="flex flex-wrap items-center gap-2">
                              {!isInvited && (
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  disabled={dropping || requestingSwap}
                                  leftIcon={
                                    <ArrowLeftRight
                                      className="h-3.5 w-3.5"
                                      strokeWidth={1.75}
                                      aria-hidden="true"
                                    />
                                  }
                                  onClick={() => {
                                    setSwapError(null);
                                    setSwapReason("");
                                    setSwapTarget(shift);
                                  }}
                                >
                                  Find Replacement
                                </Button>
                              )}
                              {!isInvited && (
                                <Button
                                  variant="secondary"
                                  size="sm"
                                  disabled={dropping}
                                  title="Release this shift so another volunteer can take it"
                                  onClick={() => {
                                    setDropError(null);
                                    setDropReason("");
                                    setDropTarget(shift);
                                  }}
                                >
                                  Drop
                                </Button>
                              )}
                            </div>
                          )}
                        </div>
                      </div>

                      {/* Shift Confirmation / Invitation Controls */}
                      <div className="flex flex-col gap-2 border-t border-[var(--border)] pt-3 sm:flex-row sm:items-center sm:justify-between">
                        {canAct ? (
                          isInvited ? (
                            <>
                              <p className="text-xs text-[var(--text-secondary)]">
                                You have been invited to this shift. Accept to confirm your spot or decline to release it.
                              </p>
                              <div className="grid grid-cols-2 gap-2 sm:flex sm:items-center">
                                <Button
                                  variant="primary"
                                  size="md"
                                  className="min-h-[44px]"
                                  loading={
                                    confirmingKey === `${shift.id}:confirmed`
                                  }
                                  disabled={isConfirmBusy}
                                  leftIcon={
                                    <CheckCircle2
                                      className="h-4 w-4"
                                      strokeWidth={1.75}
                                      aria-hidden="true"
                                    />
                                  }
                                  onClick={() =>
                                    void handleConfirmShift(shift, "confirmed")
                                  }
                                >
                                  Accept Shift
                                </Button>
                                <Button
                                  variant="danger"
                                  size="md"
                                  className="min-h-[44px]"
                                  disabled={isConfirmBusy}
                                  leftIcon={
                                    <XCircle
                                      className="h-4 w-4"
                                      strokeWidth={1.75}
                                      aria-hidden="true"
                                    />
                                  }
                                  onClick={() => {
                                    setDeclineInviteError(null);
                                    setDeclineInviteReason("");
                                    setDeclineInviteTarget(shift);
                                  }}
                                >
                                  Decline
                                </Button>
                              </div>
                            </>
                          ) : (
                            <>
                              <p className="text-xs text-[var(--text-muted)]">
                                Please confirm your attendance for this shift.
                              </p>
                              <div className="grid grid-cols-2 gap-2 sm:flex sm:items-center">
                                <Button
                                  variant={
                                    confirmStatus === "confirmed"
                                      ? "primary"
                                      : "secondary"
                                  }
                                  size="md"
                                  className="min-h-[44px]"
                                  loading={
                                    confirmingKey === `${shift.id}:confirmed`
                                  }
                                  disabled={isConfirmBusy}
                                  leftIcon={
                                    <CheckCircle2
                                      className="h-4 w-4"
                                      strokeWidth={1.75}
                                      aria-hidden="true"
                                    />
                                  }
                                  onClick={() =>
                                    void handleConfirmShift(shift, "confirmed")
                                  }
                                >
                                  Confirm
                                </Button>
                                <Button
                                  variant="danger"
                                  size="md"
                                  className="min-h-[44px]"
                                  loading={
                                    confirmingKey === `${shift.id}:declined`
                                  }
                                  disabled={isConfirmBusy}
                                  leftIcon={
                                    <XCircle
                                      className="h-4 w-4"
                                      strokeWidth={1.75}
                                      aria-hidden="true"
                                    />
                                  }
                                  onClick={() =>
                                    void handleConfirmShift(shift, "declined")
                                  }
                                >
                                  Can&apos;t make it
                                </Button>
                              </div>
                            </>
                          )
                        ) : (
                          <p className="text-xs text-[var(--text-muted)]">
                            {isEventEnded
                              ? "This event has ended — shift actions are closed."
                              : "Shift check-in has started — shift actions are locked."}
                          </p>
                        )}
                      </div>
                    </Card>
                  );
                })}
              </div>
            </section>
          ))}
        </div>
      )}

      {/* Open Shifts Self-Signup Section */}
      <div id="open-shifts" className="scroll-mt-20">
      <Card padding="md" className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <CalendarPlus
              className="h-5 w-5 text-[var(--accent)]"
              aria-hidden="true"
            />
            <div>
              <h2 className="text-base font-bold text-[var(--text)]">
                Open Shifts ({openShifts.length})
              </h2>
              <p className="text-xs text-[var(--text-muted)]">
                Conflict-free shifts matching your availability. Tap Sign up to join instantly.
              </p>
            </div>
          </div>
        </div>

        {openShifts.length === 0 ? (
          <p className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] p-3.5 text-sm text-[var(--text-muted)]">
            No matching open shifts are currently available. Check back later or update your availability slots above.
          </p>
        ) : (
          <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)]">
            {openShifts.map((shift) => {
              const busy = signingUpId === shift.id;
              return (
                <div
                  key={shift.id}
                  className="flex flex-col gap-2.5 bg-[var(--surface)] p-3.5 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-[var(--text-muted)]">
                        {shift.id}
                      </span>
                      <span className="text-sm font-bold text-[var(--text)]">
                        {shift.post_name}
                      </span>
                      <StatusBadge status={shift.coverage_status} />
                    </div>
                    <p className="text-xs tabular-nums text-[var(--text-muted)]">
                      {shift.day_label} · {shift.start_time}–{shift.end_time} (
                      {formatHours(shift.duration_hours)}) · {shift.assigned_count}/
                      {shift.max_volunteers} filled
                    </p>
                  </div>
                  <Button
                    variant="primary"
                    size="sm"
                    loading={busy}
                    disabled={signingUpId !== null && !busy}
                    onClick={() => void handleSignup(shift)}
                    className="shrink-0"
                  >
                    Sign up
                  </Button>
                </div>
              );
            })}
          </div>
        )}
      </Card>
      </div>

      {/* Private Volunteer Social Links Card */}
      <Card padding="md" className="space-y-3">
        <div className="space-y-1">
          <h2 className="text-base font-bold text-[var(--text)]">
            My Social Links
          </h2>
          <p className="flex items-center gap-1.5 text-xs text-[var(--text-muted)]">
            <ShieldCheck className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>
              Visible only to you, your event organizers, and platform admins —
              never shown on the public schedule or to other volunteers.
            </span>
          </p>
        </div>
        <ErrorBanner error={socialError} onDismiss={() => setSocialError(null)} />
        <SocialLinksEditor
          idPrefix="my-social"
          value={socialLinks}
          onChange={setSocialLinks}
          disabled={savingSocial}
          helperText="Optional https:// links only. Leave blank to remove a link."
        />
        <div className="flex justify-end">
          <Button
            variant="secondary"
            size="sm"
            loading={savingSocial}
            onClick={() => void handleSaveSocialLinks()}
          >
            Save Social Links
          </Button>
        </div>
      </Card>

      {/* Withdraw Application Footer Card */}
      <Card padding="md" className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <p className="text-sm font-semibold text-[var(--text)]">
            Need to leave the event?
          </p>
          <p className="text-xs text-[var(--text-muted)]">
            You can withdraw your application if you have no check-in history yet.
          </p>
        </div>
        <Button
          variant="danger"
          size="sm"
          leftIcon={<LogOut className="h-4 w-4" aria-hidden="true" />}
          onClick={() => {
            setWithdrawError(null);
            setWithdrawConfirmed(false);
            setWithdrawOpen(true);
          }}
        >
          Withdraw Application
        </Button>
      </Card>

      {/* Find Replacement (P2P Swap Request) Modal */}
      <Modal
        open={swapTarget !== null}
        onClose={() => {
          if (!requestingSwap) setSwapTarget(null);
        }}
        title={
          swapTarget
            ? `Find Replacement · ${swapTarget.id}`
            : "Find Replacement"
        }
        subtitle={
          swapTarget
            ? `${swapTarget.post_name} (${swapTarget.day_label} ${swapTarget.start_time}–${swapTarget.end_time})`
            : undefined
        }
        maxWidthClass="md:max-w-md"
        footer={
          <>
            <Button
              variant="ghost"
              disabled={requestingSwap}
              onClick={() => setSwapTarget(null)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              loading={requestingSwap}
              onClick={() => void handleCreateSwapRequest()}
            >
              Post to Swap Board
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <ErrorBanner error={swapError} onDismiss={() => setSwapError(null)} />
          <p className="text-sm text-[var(--text-muted)]">
            Your shift stays assigned to you until another eligible volunteer
            picks it up from the Community Swap Board.
          </p>
          <Input
            id="swap-request-reason"
            label="Reason (optional)"
            disabled={requestingSwap}
            value={swapReason}
            onChange={(e) => setSwapReason(e.target.value)}
            placeholder="e.g. Need to cover a morning exam"
            maxLength={300}
          />
          <Link
            to="/community"
            className="inline-flex min-h-[44px] items-center gap-1.5 text-sm font-semibold text-[var(--accent)] hover:underline"
          >
            <ArrowLeftRight className="h-4 w-4" aria-hidden="true" />
            <span>Open Swap Board</span>
          </Link>
        </div>
      </Modal>

      {/* Decline Shift Invitation Modal */}
      <Modal
        open={declineInviteTarget !== null}
        onClose={() => {
          if (!decliningInvite) setDeclineInviteTarget(null);
        }}
        title={
          declineInviteTarget
            ? `Decline Invitation · ${declineInviteTarget.id}`
            : "Decline Invitation"
        }
        subtitle={
          declineInviteTarget
            ? `${declineInviteTarget.post_name} (${declineInviteTarget.day_label} ${declineInviteTarget.start_time}–${declineInviteTarget.end_time})`
            : undefined
        }
        maxWidthClass="md:max-w-md"
        footer={
          <>
            <Button
              variant="ghost"
              disabled={decliningInvite}
              onClick={() => setDeclineInviteTarget(null)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={decliningInvite}
              onClick={() => void handleConfirmDeclineInvite()}
            >
              Confirm Decline
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <ErrorBanner
            error={declineInviteError}
            onDismiss={() => setDeclineInviteError(null)}
          />
          <p className="text-sm text-[var(--text-muted)]">
            Declining releases this shift slot immediately so another volunteer can take it and notifies the organizer.
          </p>
          <Input
            id="decline-invite-reason"
            label="Reason (optional)"
            value={declineInviteReason}
            disabled={decliningInvite}
            onChange={(e) => setDeclineInviteReason(e.target.value)}
            placeholder="e.g. Time conflict came up"
            maxLength={250}
          />
        </div>
      </Modal>

      {/* Drop Shift Modal */}
      <Modal
        open={dropTarget !== null}
        onClose={() => {
          if (!dropping) setDropTarget(null);
        }}
        title={dropTarget ? `Drop Shift · ${dropTarget.id}` : "Drop Shift"}
        subtitle={
          dropTarget
            ? `${dropTarget.post_name} (${dropTarget.day_label} ${dropTarget.start_time}–${dropTarget.end_time})`
            : undefined
        }
        maxWidthClass="md:max-w-md"
        footer={
          <>
            <Button
              variant="ghost"
              disabled={dropping}
              onClick={() => setDropTarget(null)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              loading={dropping}
              onClick={() => void handleConfirmDrop()}
            >
              Confirm Drop
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <ErrorBanner error={dropError} onDismiss={() => setDropError(null)} />
          <p className="text-sm text-[var(--text-muted)]">
            This immediately releases your spot and notifies the organizer so another volunteer can take it.
          </p>
          <Input
            id="drop-shift-reason"
            label="Reason (optional)"
            value={dropReason}
            onChange={(e) => setDropReason(e.target.value)}
            placeholder="e.g. Schedule conflict came up"
            maxLength={200}
          />
        </div>
      </Modal>

      {/* Availability Editor Modal */}
      <Modal
        open={availModalOpen}
        onClose={() => {
          if (!savingAvail) setAvailModalOpen(false);
        }}
        title="Edit My Availability"
        subtitle="Changes are blocked if they leave any of your assigned shifts uncovered."
        maxWidthClass="md:max-w-lg"
        footer={
          <>
            <Button
              variant="ghost"
              disabled={savingAvail}
              onClick={() => setAvailModalOpen(false)}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              loading={savingAvail}
              onClick={() => void handleSaveAvailability()}
            >
              Save Availability
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <ErrorBanner
            error={availError}
            onDismiss={() => {
              setAvailError(null);
              setAvailConflictIds([]);
            }}
          />

          {availConflictIds.length > 0 && (
            <InlineAlert tone="warn" title="Conflicting assigned shift(s)">
              <strong>{availConflictIds.join(", ")}</strong>. Drop those shifts first before removing their time windows.
            </InlineAlert>
          )}

          <div className="flex flex-wrap gap-1.5">
            {PRESET_SLOTS.map((preset) => (
              <button
                key={preset.label}
                type="button"
                disabled={savingAvail}
                onClick={() => addDraftSlot(preset.slot)}
                className="min-h-[44px] rounded-[var(--radius-sm)] border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 text-xs font-medium text-[var(--text)] hover:bg-[var(--accent-soft)]"
              >
                + {preset.label}
              </button>
            ))}
          </div>

          {draftSlots.length === 0 ? (
            <p className="rounded-[var(--radius-sm)] border border-dashed border-[var(--border-strong)] p-3 text-xs text-[var(--text-muted)]">
              No availability slots selected.
            </p>
          ) : (
            <div className="space-y-2">
              {draftSlots.map((slot, index) => (
                <div
                  key={`my-avail-${index}`}
                  className="grid grid-cols-1 gap-2 rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] p-2.5 sm:grid-cols-12 sm:items-end"
                >
                  <div className="sm:col-span-4">
                    <Select
                      id={`my-avail-day-${index}`}
                      aria-label={`Slot ${index + 1} day`}
                      disabled={savingAvail}
                      value={slot.day}
                      onChange={(e) =>
                        updateDraftSlot(index, {
                          day: e.target.value as DayCode,
                        })
                      }
                    >
                      {ALL_DAY_CODES.map((day) => (
                        <option key={day} value={day}>
                          {formatDayShort(day)}
                        </option>
                      ))}
                    </Select>
                  </div>
                  <div className="grid grid-cols-2 gap-2 sm:col-span-6">
                    <Input
                      id={`my-avail-start-${index}`}
                      aria-label={`Slot ${index + 1} start time`}
                      type="time"
                      disabled={savingAvail}
                      value={slot.start_time}
                      onChange={(e) =>
                        updateDraftSlot(index, { start_time: e.target.value })
                      }
                    />
                    <Input
                      id={`my-avail-end-${index}`}
                      aria-label={`Slot ${index + 1} end time`}
                      type="time"
                      disabled={savingAvail}
                      value={slot.end_time}
                      onChange={(e) =>
                        updateDraftSlot(index, { end_time: e.target.value })
                      }
                    />
                  </div>
                  <div className="flex justify-end sm:col-span-2">
                    <Button
                      variant="ghost"
                      size="sm"
                      disabled={savingAvail}
                      aria-label={`Remove slot ${index + 1}`}
                      onClick={() => removeDraftSlot(index)}
                    >
                      <Trash2 className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  </div>
                </div>
              ))}
            </div>
          )}

          <Button
            variant="secondary"
            size="sm"
            disabled={savingAvail || draftSlots.length >= 28}
            leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
            onClick={() => addDraftSlot()}
          >
            Add slot
          </Button>
        </div>
      </Modal>

      {/* Withdraw Application Modal */}
      <Modal
        open={withdrawOpen}
        onClose={() => {
          if (!withdrawing) setWithdrawOpen(false);
        }}
        title="Withdraw Volunteer Application"
        subtitle="This removes your volunteer profile from the event and signs you out."
        maxWidthClass="md:max-w-md"
        footer={
          <>
            <Button
              variant="ghost"
              disabled={withdrawing}
              onClick={() => setWithdrawOpen(false)}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              disabled={!withdrawConfirmed}
              loading={withdrawing}
              onClick={() => void handleWithdraw()}
            >
              Confirm Withdrawal
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <ErrorBanner
            error={withdrawError}
            onDismiss={() => setWithdrawError(null)}
          />
          <p className="text-sm text-[var(--text-muted)]">
            If you already have recorded check-ins, withdrawal is blocked to preserve event attendance records.
          </p>
          <label className="flex min-h-[44px] cursor-pointer items-center gap-2.5 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] px-3 py-2 text-sm text-[var(--text)]">
            <input
              type="checkbox"
              checked={withdrawConfirmed}
              onChange={(e) => setWithdrawConfirmed(e.target.checked)}
              className="h-4 w-4 accent-[var(--accent)]"
            />
            <span>I confirm I want to withdraw my application.</span>
          </label>
        </div>
      </Modal>
    </PageContainer>
  );
}
