import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  FileBadge2,
  GitMerge,
  Mail,
  Pencil,
  Phone,
  Plus,
  Search,
  Users,
} from "lucide-react";
import {
  getSkillsCatalog,
  getVolunteer,
  listVolunteers,
} from "../../shared/api/endpoints";
import type {
  AvailabilityStatus,
  DayCode,
  SkillCatalogItem,
  Volunteer,
  VolunteerDetail,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { EmptyState } from "../../shared/ui/EmptyState";
import { Input, Select } from "../../shared/ui/Input";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Modal } from "../../shared/ui/Modal";
import { StatusBadge } from "../../shared/ui/StatusBadge";
import {
  ALL_DAY_CODES,
  formatAvailabilitySlot,
  formatDayShort,
  formatHours,
  formatTime,
} from "../../shared/utils/format";

export interface VolunteersDirectoryProps {
  volunteers: Volunteer[];
  total: number;
  loading: boolean;
  search: string;
  availabilityStatus: AvailabilityStatus | "";
  selectedDay: DayCode | "";
  onSearchChange: (value: string) => void;
  onStatusChange: (value: AvailabilityStatus | "") => void;
  onDayChange: (value: DayCode | "") => void;
  onResetFilters: () => void;
  onError: (err: unknown) => void;
  onAddVolunteer?: () => void;
  onEditVolunteer?: (detail: VolunteerDetail) => void;
  onMergeFromVolunteer?: (volunteerId: string) => void;
  onOpenMerge?: () => void;
}

const AVAILABILITY_OPTIONS: Array<{
  value: AvailabilityStatus | "";
  label: string;
}> = [
  { value: "", label: "All availability statuses" },
  { value: "valid", label: "Valid" },
  { value: "unknown", label: "Unknown" },
  { value: "out_of_event", label: "Out of event" },
  { value: "empty", label: "Empty" },
];

export function VolunteersDirectory({
  volunteers,
  total,
  loading,
  search,
  availabilityStatus,
  selectedDay,
  onSearchChange,
  onStatusChange,
  onDayChange,
  onResetFilters,
  onError,
  onAddVolunteer,
  onEditVolunteer,
  onMergeFromVolunteer,
  onOpenMerge,
}: VolunteersDirectoryProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<VolunteerDetail | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // V5 Stretch: Operational skill filter (self-contained so ImportPage stays untouched)
  const [skillsCatalog, setSkillsCatalog] = useState<SkillCatalogItem[]>([]);
  const [selectedSkill, setSelectedSkill] = useState("");
  const [customSkill, setCustomSkill] = useState("");
  const [debouncedCustomSkill, setDebouncedCustomSkill] = useState("");
  const [skillResult, setSkillResult] = useState<{
    items: Volunteer[];
    total: number;
  } | null>(null);
  const [loadingSkill, setLoadingSkill] = useState(false);

  useEffect(() => {
    let active = true;
    void getSkillsCatalog()
      .then((res) => {
        if (active) setSkillsCatalog(res.items);
      })
      .catch(() => {
        if (active) setSkillsCatalog([]);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedCustomSkill(customSkill.trim());
    }, 200);
    return () => window.clearTimeout(timer);
  }, [customSkill]);

  const effectiveSkill =
    selectedSkill === "__custom__" ? debouncedCustomSkill : selectedSkill;

  useEffect(() => {
    if (!effectiveSkill) {
      setSkillResult(null);
      setLoadingSkill(false);
      return;
    }
    let active = true;
    setLoadingSkill(true);
    void listVolunteers({
      search: search.trim() || undefined,
      availability_status: availabilityStatus || undefined,
      day: selectedDay || undefined,
      skill: effectiveSkill,
    })
      .then((res) => {
        if (active) {
          setSkillResult({ items: res.items, total: res.total });
        }
      })
      .catch((err) => {
        if (active) onError(err);
      })
      .finally(() => {
        if (active) setLoadingSkill(false);
      });
    return () => {
      active = false;
    };
  }, [effectiveSkill, search, availabilityStatus, selectedDay, volunteers, onError]);

  const displayedVolunteers = effectiveSkill
    ? skillResult?.items ?? []
    : volunteers;
  const displayedTotal = effectiveSkill ? skillResult?.total ?? 0 : total;
  const isLoadingList = loading || (Boolean(effectiveSkill) && loadingSkill);

  const hasFilters = Boolean(
    search.trim() ||
      availabilityStatus ||
      selectedDay ||
      selectedSkill ||
      customSkill.trim()
  );

  const handleClearAllFilters = () => {
    setSelectedSkill("");
    setCustomSkill("");
    setDebouncedCustomSkill("");
    setSkillResult(null);
    onResetFilters();
  };

  const openProfile = async (volunteer: Volunteer) => {
    setSelectedId(volunteer.id);
    setDetail(null);
    setLoadingDetail(true);
    try {
      const full = await getVolunteer(volunteer.id);
      setDetail(full);
    } catch (err) {
      onError(err);
      setSelectedId(null);
    } finally {
      setLoadingDetail(false);
    }
  };

  const closeProfile = () => {
    setSelectedId(null);
    setDetail(null);
  };

  return (
    <Card padding="md" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-semibold text-[var(--text)]">
            Volunteers directory ({displayedTotal})
          </h2>
          <p className="text-sm text-[var(--text-muted)]">
            Search by name or contact details and tap any volunteer to inspect, edit, or merge profiles.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {hasFilters && (
            <Button variant="ghost" size="sm" onClick={handleClearAllFilters}>
              Clear filters
            </Button>
          )}
          {onOpenMerge && (
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<GitMerge className="h-4 w-4" aria-hidden="true" />}
              onClick={onOpenMerge}
            >
              Merge
            </Button>
          )}
          {onAddVolunteer && (
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
              onClick={onAddVolunteer}
            >
              Add Volunteer
            </Button>
          )}
        </div>
      </div>

      <div className="space-y-3">
        <div className="grid gap-3 md:grid-cols-12">
          <div className="md:col-span-4">
            <Input
              id="volunteers-search"
              type="search"
              value={search}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder="Search name, email, or phone..."
              aria-label="Search volunteers"
              leftIcon={<Search className="h-4 w-4" strokeWidth={1.75} />}
            />
          </div>
          <div className="md:col-span-3">
            <Select
              id="volunteers-skill-filter"
              aria-label="Filter by skill"
              value={selectedSkill}
              onChange={(e) => {
                const next = e.target.value;
                setSelectedSkill(next);
                if (next !== "__custom__") {
                  setCustomSkill("");
                  setDebouncedCustomSkill("");
                }
              }}
            >
              <option value="">All skills</option>
              {skillsCatalog.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.label}
                </option>
              ))}
              <option value="__custom__">Custom skill...</option>
            </Select>
          </div>
          <div className="md:col-span-3">
            <Select
              id="volunteers-status-filter"
              aria-label="Filter by availability status"
              value={availabilityStatus}
              onChange={(e) =>
                onStatusChange(e.target.value as AvailabilityStatus | "")
              }
            >
              {AVAILABILITY_OPTIONS.map((opt) => (
                <option key={opt.label} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </Select>
          </div>
          <div className="md:col-span-2">
            <Select
              id="volunteers-day-filter"
              aria-label="Filter by available day"
              value={selectedDay}
              onChange={(e) => onDayChange(e.target.value as DayCode | "")}
            >
              <option value="">All days</option>
              {ALL_DAY_CODES.map((code) => (
                <option key={code} value={code}>
                  {formatDayShort(code)}
                </option>
              ))}
            </Select>
          </div>
        </div>

        {selectedSkill === "__custom__" && (
          <div className="max-w-sm">
            <Input
              id="volunteers-custom-skill"
              type="search"
              label="Custom skill"
              value={customSkill}
              onChange={(e) => setCustomSkill(e.target.value)}
              placeholder="Type custom skill tag..."
              aria-label="Filter by custom skill"
            />
          </div>
        )}
      </div>

      {isLoadingList ? (
        <LoadingState label="Loading volunteers..." />
      ) : displayedVolunteers.length === 0 ? (
        <EmptyState
          icon={<Users className="h-5 w-5" strokeWidth={1.75} />}
          title="No volunteers found"
          description="Try adjusting your search query, skill filter, availability status, or day filter."
          action={
            hasFilters ? (
              <Button variant="secondary" onClick={handleClearAllFilters}>
                Reset filters
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="divide-y divide-[var(--border)] overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)]">
          {displayedVolunteers.map((v) => {
            const volSkills = v.skills ?? [];
            const visibleSkills = volSkills.slice(0, 4);
            const overflowSkills = Math.max(0, volSkills.length - 4);
            return (
            <div
              key={v.id}
              className="flex min-h-[64px] w-full flex-col gap-2 bg-[var(--surface)] p-3.5 transition-colors hover:bg-[var(--surface-subtle)] sm:flex-row sm:items-start sm:justify-between sm:p-4"
            >
              <button
                type="button"
                onClick={() => void openProfile(v)}
                className="min-w-0 flex-1 space-y-1.5 text-left"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-base font-semibold text-[var(--text)]">
                    {v.full_name}
                  </span>
                  <span className="font-mono text-xs text-[var(--text-muted)]">
                    {v.id}
                  </span>
                  <StatusBadge status={v.availability_status} />
                  {v.is_minor === true && (
                    <span className="rounded-full border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2 py-0.5 text-xs font-semibold text-[var(--warning-fg)]">
                      &lt; 18
                    </span>
                  )}
                  {v.account_link_status === "linked" && (
                    <span className="rounded-full border border-[var(--success-border)] bg-[var(--success-bg)] px-2 py-0.5 text-xs font-medium text-[var(--success-fg)]">
                      Linked
                    </span>
                  )}
                  {v.account_link_status === "unlinked" && (
                    <span className="rounded-full border border-[var(--neutral-border)] bg-[var(--neutral-bg)] px-2 py-0.5 text-xs font-medium text-[var(--neutral-fg)]">
                      Guest (unlinked)
                    </span>
                  )}
                  {v.merged_count > 1 && (
                    <span className="rounded-full border border-[var(--info-border)] bg-[var(--info-bg)] px-2 py-0.5 text-xs font-medium text-[var(--info-fg)]">
                      Merged ×{v.merged_count}
                    </span>
                  )}
                </div>

                {/* Organizer PII — rendered strictly only when present on server response */}
                {v.pii && (v.pii.email || v.pii.phone || v.pii.age !== null) && (
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[var(--text-muted)]">
                    {v.pii.email && (
                      <span className="inline-flex items-center gap-1 break-all">
                        <Mail className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>{v.pii.email}</span>
                      </span>
                    )}
                    {v.pii.phone && (
                      <span className="inline-flex items-center gap-1">
                        <Phone className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>{v.pii.phone}</span>
                      </span>
                    )}
                    {v.pii.age !== null && <span>Age: {v.pii.age}</span>}
                  </div>
                )}

                {v.availability_raw && (
                  <p className="text-xs text-[var(--text-muted)]">
                    Raw availability:{" "}
                    <span className="text-[var(--text)]">
                      {v.availability_raw}
                    </span>
                  </p>
                )}

                <div className="flex flex-wrap items-center gap-1.5">
                  {v.preferred_post && (
                    <span className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-0.5 text-xs font-medium text-[var(--text)]">
                      Pref: {v.preferred_post}
                    </span>
                  )}
                  {visibleSkills.map((skill) => (
                    <span
                      key={skill}
                      className="rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2 py-0.5 text-xs font-medium text-[var(--accent-soft-fg)]"
                    >
                      {skill}
                    </span>
                  ))}
                  {overflowSkills > 0 && (
                    <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-xs text-[var(--text-muted)]">
                      +{overflowSkills}
                    </span>
                  )}
                  {v.availability_slots.map((slot, idx) => (
                    <span
                      key={idx}
                      className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface)] px-2 py-0.5 text-xs text-[var(--text-muted)]"
                    >
                      {formatAvailabilitySlot(slot)}
                    </span>
                  ))}
                </div>
              </button>

              <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] pt-2 text-xs sm:flex-col sm:items-end sm:border-t-0 sm:pt-0">
                <div className="flex items-center gap-3 sm:flex-col sm:items-end sm:gap-0.5">
                  <span className="text-sm font-semibold text-[var(--text)]">
                    {v.assigned_shift_ids.length} shift
                    {v.assigned_shift_ids.length === 1 ? "" : "s"}
                  </span>
                  <span className="text-[var(--text-muted)]">
                    {formatHours(v.total_worked_hours)} worked
                  </span>
                </div>
                <Link
                  to={`/dossier/${encodeURIComponent(v.id)}`}
                  className="inline-flex min-h-[44px] items-center gap-1 rounded-[var(--radius-sm)] border border-[var(--border-strong)] bg-[var(--surface)] px-2.5 text-xs font-semibold text-[var(--text)] transition-colors hover:bg-[var(--accent-soft)] hover:text-[var(--accent)]"
                >
                  <FileBadge2 className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Dossier</span>
                </Link>
              </div>
            </div>
            );
          })}
        </div>
      )}

      <Modal
        open={selectedId !== null}
        onClose={closeProfile}
        title={detail ? detail.full_name : "Volunteer details"}
        subtitle={
          detail
            ? `ID: ${detail.id}${detail.merged_count > 1 ? ` · Merged ×${detail.merged_count}` : ""}`
            : undefined
        }
        footer={
          detail && (onEditVolunteer || onMergeFromVolunteer) ? (
            <>
              {onMergeFromVolunteer && (
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={<GitMerge className="h-4 w-4" aria-hidden="true" />}
                  onClick={() => {
                    const id = detail.id;
                    closeProfile();
                    onMergeFromVolunteer(id);
                  }}
                >
                  Merge with...
                </Button>
              )}
              {onEditVolunteer && (
                <Button
                  variant="primary"
                  size="sm"
                  leftIcon={<Pencil className="h-4 w-4" aria-hidden="true" />}
                  onClick={() => {
                    const snapshot = detail;
                    closeProfile();
                    onEditVolunteer(snapshot);
                  }}
                >
                  Edit Volunteer
                </Button>
              )}
            </>
          ) : undefined
        }
      >
        {loadingDetail || !detail ? (
          <LoadingState label="Loading volunteer details..." />
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-2">
              <StatusBadge status={detail.availability_status} />
              {detail.is_minor === true && (
                <span className="rounded-full border border-[var(--warning-border)] bg-[var(--warning-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--warning-fg)]">
                  &lt; 18
                </span>
              )}
              {detail.account_link_status === "linked" && (
                <span className="rounded-full border border-[var(--success-border)] bg-[var(--success-bg)] px-2.5 py-0.5 text-xs font-medium text-[var(--success-fg)]">
                  Linked account
                </span>
              )}
              {detail.account_link_status === "unlinked" && (
                <span className="rounded-full border border-[var(--neutral-border)] bg-[var(--neutral-bg)] px-2.5 py-0.5 text-xs font-medium text-[var(--neutral-fg)]">
                  Guest (unlinked)
                </span>
              )}
              {detail.preferred_post && (
                <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-0.5 text-xs font-medium text-[var(--text)]">
                  Preferred: {detail.preferred_post}
                </span>
              )}
              <span className="ml-auto text-sm font-semibold text-[var(--text)]">
                Total worked: {formatHours(detail.total_worked_hours)}
              </span>
            </div>

            {detail.skills && detail.skills.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-xs font-semibold text-[var(--text-muted)]">
                  Skills:
                </span>
                {detail.skills.map((skill) => (
                  <span
                    key={skill}
                    className="rounded-full border border-[var(--accent-border)] bg-[var(--accent-soft)] px-2.5 py-0.5 text-xs font-medium text-[var(--accent-soft-fg)]"
                  >
                    {skill}
                  </span>
                ))}
              </div>
            )}

            {detail.pii && (
              <div className="rounded-[var(--radius-md)] border border-[var(--info-border)] bg-[var(--info-bg)] p-3.5 text-sm">
                <p className="text-xs font-semibold text-[var(--info-fg)]">
                  Contact information (Organizer only)
                </p>
                <dl className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <div>
                    <dt className="text-xs text-[var(--text-muted)]">Email</dt>
                    <dd className="break-all font-medium text-[var(--text)]">
                      {detail.pii.email ?? "Not provided"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-[var(--text-muted)]">Phone</dt>
                    <dd className="font-medium text-[var(--text)]">
                      {detail.pii.phone ?? "Not provided"}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-[var(--text-muted)]">Age</dt>
                    <dd className="font-medium text-[var(--text)]">
                      {detail.pii.age ?? "Not provided"}
                    </dd>
                  </div>
                  {detail.pii.all_emails.length > 1 && (
                    <div>
                      <dt className="text-xs text-[var(--text-muted)]">
                        Merged emails
                      </dt>
                      <dd className="break-all font-medium text-[var(--text)]">
                        {detail.pii.all_emails.join(", ")}
                      </dd>
                    </div>
                  )}
                </dl>
              </div>
            )}

            <div className="space-y-2 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-3.5 text-sm">
              <div className="flex flex-wrap justify-between gap-2">
                <span className="text-[var(--text-muted)]">Raw availability</span>
                <span className="font-medium text-[var(--text)]">
                  {detail.availability_raw ?? "Empty"}
                </span>
              </div>

              {detail.availability_slots.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {detail.availability_slots.map((slot, idx) => (
                    <span
                      key={idx}
                      className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs font-medium text-[var(--text)]"
                    >
                      {formatAvailabilitySlot(slot)}
                    </span>
                  ))}
                </div>
              )}

              {detail.notes.length > 0 && (
                <div className="border-t border-[var(--border)] pt-2">
                  <p className="text-xs font-semibold text-[var(--text-muted)]">
                    Notes
                  </p>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs text-[var(--text)]">
                    {detail.notes.map((note, idx) => (
                      <li key={idx}>{note}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            <div className="space-y-2">
              <h3 className="text-xs font-semibold text-[var(--text-muted)]">
                Assigned shifts ({detail.assignments.length})
              </h3>
              {detail.assignments.length === 0 ? (
                <p className="rounded-[var(--radius-md)] border border-[var(--border)] p-3.5 text-sm text-[var(--text-muted)]">
                  Not assigned to any shifts yet.
                </p>
              ) : (
                <div className="space-y-2">
                  {detail.assignments.map((a) => {
                    const time = formatTime(a.checked_in_at);
                    return (
                      <div
                        key={a.shift_id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--radius-md)] border border-[var(--border)] p-3 text-sm"
                      >
                        <div>
                          <p className="font-semibold text-[var(--text)]">
                            Shift {a.shift_id}
                          </p>
                          <p className="text-xs text-[var(--text-muted)]">
                            Worked: {formatHours(a.worked_hours)}
                            {a.late_minutes > 0
                              ? ` · Late ${a.late_minutes} min`
                              : ""}
                            {time ? ` · Checked in ${time}` : ""}
                          </p>
                        </div>
                        <StatusBadge status={a.checkin_status} />
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        )}
      </Modal>
    </Card>
  );
}
