import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ExternalLink,
  MapPin,
  Navigation,
  Pencil,
  RefreshCw,
  UserRound,
} from "lucide-react";
import { getEventMap } from "../../shared/api/endpoints";
import type {
  EventMapResponse,
  EventPostMapItem,
  EventStaffMember,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { PostLocationModal } from "./PostLocationModal";

export interface EventMapSectionProps {
  eventId: string;
  canEditPosts: boolean;
  staffOptions: EventStaffMember[];
}

export function EventMapSection({
  eventId,
  canEditPosts,
  staffOptions,
}: EventMapSectionProps) {
  const [data, setData] = useState<EventMapResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const [selectedPostKey, setSelectedPostKey] = useState<string>("");
  const [showVenueIframe, setShowVenueIframe] = useState(false);
  const [showPostIframe, setShowPostIframe] = useState(false);
  const [editingPost, setEditingPost] = useState<EventPostMapItem | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getEventMap(eventId);
      setData(res);
      setSelectedPostKey((prev) => {
        if (prev && res.posts.some((p) => p.post_key === prev)) return prev;
        return res.posts[0]?.post_key ?? "";
      });
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [eventId]);

  useEffect(() => {
    void load();
  }, [load]);

  const activePost =
    data?.posts.find((p) => p.post_key === selectedPostKey) ?? null;
  const venue = data?.venue ?? null;

  const postUsesFallback =
    activePost !== null && !activePost.embed_url && Boolean(venue?.embed_url);
  const effectivePostEmbedUrl =
    activePost?.embed_url ?? venue?.embed_url ?? null;
  const effectivePostOpenUrl = activePost?.open_url ?? venue?.open_url ?? null;

  return (
    <Card padding="md" className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <MapPin
            className="h-5 w-5 text-[var(--accent)]"
            aria-hidden="true"
          />
          <div>
            <h2 className="text-base font-bold text-[var(--text)]">
              Venue &amp; Post Maps
            </h2>
            <p className="text-xs text-[var(--text-muted)]">
              Always-available offline text directions with optional zero-key
              Google Maps preview.
            </p>
          </div>
        </div>
        <Button
          variant="secondary"
          size="sm"
          loading={loading}
          leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
          onClick={() => void load()}
        >
          Refresh Map
        </Button>
      </div>

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {loading && !data ? (
        <LoadingState label="Loading venue and post locations..." variant="inline" />
      ) : data && venue ? (
        <div className="space-y-4">
          {/* Main Venue Card */}
          <div className="space-y-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)] p-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0 space-y-1 text-sm">
                <p className="text-xs font-bold uppercase tracking-wide text-[var(--text-subtle)]">
                  Main Venue
                </p>
                <p className="font-semibold text-[var(--text)]">
                  {venue.location_name || "Location name not set yet"}
                </p>
                {venue.address && (
                  <p className="text-[var(--text-muted)]">{venue.address}</p>
                )}
                {venue.assembly_point && (
                  <p className="text-xs text-[var(--text)]">
                    <strong>Assembly point:</strong> {venue.assembly_point}
                  </p>
                )}
                {venue.lat !== null && venue.lng !== null && (
                  <p className="font-mono text-xs text-[var(--text-subtle)]">
                    {venue.lat}, {venue.lng}
                  </p>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {venue.embed_url && (
                  <Button
                    variant="secondary"
                    size="sm"
                    leftIcon={
                      <Navigation className="h-4 w-4" aria-hidden="true" />
                    }
                    onClick={() => setShowVenueIframe((v) => !v)}
                  >
                    {showVenueIframe
                      ? "Hide Interactive Map"
                      : "Show Interactive Map"}
                  </Button>
                )}
                {venue.open_url && (
                  <a
                    href={venue.open_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] bg-[var(--accent)] px-3.5 text-sm font-semibold text-[var(--accent-fg)] transition-colors hover:bg-[var(--accent-hover)]"
                  >
                    <ExternalLink className="h-4 w-4" aria-hidden="true" />
                    <span>Open in Google Maps</span>
                  </a>
                )}
              </div>
            </div>

            {showVenueIframe && venue.embed_url && (
              <div className="overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)]">
                <iframe
                  title={`Map for ${venue.location_name ?? eventId}`}
                  src={venue.embed_url}
                  loading="lazy"
                  referrerPolicy="no-referrer-when-downgrade"
                  className="h-64 w-full border-0 sm:h-72"
                />
              </div>
            )}
          </div>

          {/* Per-Post Maps */}
          <div className="space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wide text-[var(--text-subtle)]">
              Posts ({data.posts.length})
            </h3>

            {data.posts.length === 0 ? (
              <p className="rounded-[var(--radius-md)] border border-dashed border-[var(--border-strong)] p-3.5 text-sm text-[var(--text-muted)]">
                No posts discovered yet. Import shifts to populate event posts.
              </p>
            ) : (
              <>
                <div className="flex flex-wrap gap-2">
                  {data.posts.map((post) => {
                    const active = post.post_key === selectedPostKey;
                    return (
                      <button
                        key={post.post_key}
                        type="button"
                        onClick={() => {
                          setSelectedPostKey(post.post_key);
                          setShowPostIframe(false);
                        }}
                        className={`min-h-[44px] rounded-[var(--radius-md)] border px-3.5 text-sm font-semibold transition-colors ${
                          active
                            ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
                            : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text)] hover:bg-[var(--surface-subtle)]"
                        }`}
                      >
                        {post.post_name}
                      </button>
                    );
                  })}
                </div>

                {activePost && (
                  <div className="space-y-3 rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface)] p-4">
                    <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                      <div className="min-w-0 space-y-1.5 text-sm">
                        <div className="flex flex-wrap items-center gap-2">
                          <h4 className="font-bold text-[var(--text)]">
                            {activePost.post_name}
                          </h4>
                          <span className="rounded-[var(--radius-sm)] border border-[var(--border)] bg-[var(--surface-subtle)] px-2 py-0.5 font-mono text-xs text-[var(--text-subtle)]">
                            {activePost.post_key}
                          </span>
                        </div>

                        {activePost.description ? (
                          <p className="text-[var(--text-muted)]">
                            {activePost.description}
                          </p>
                        ) : (
                          <p className="text-xs text-[var(--text-subtle)]">
                            No post description added yet.
                          </p>
                        )}

                        {activePost.assembly_point && (
                          <p className="text-xs text-[var(--text)]">
                            <strong>Assembly point:</strong>{" "}
                            {activePost.assembly_point}
                          </p>
                        )}

                        {postUsesFallback && (
                          <p className="text-xs text-[var(--text-subtle)]">
                            Showing main venue map (this post does not have a
                            custom map pin yet).
                          </p>
                        )}

                        {activePost.coordinator_account_id && (
                          <div>
                            <Link
                              to={`/staff/${encodeURIComponent(
                                activePost.coordinator_account_id
                              )}`}
                              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-sm)] border border-[var(--accent-border)] bg-[var(--accent-soft)] px-3 text-xs font-semibold text-[var(--accent)] transition-colors hover:brightness-95"
                            >
                              <UserRound
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                              <span>
                                Coordinator:{" "}
                                {activePost.coordinator_display_name ??
                                  activePost.coordinator_account_id}
                              </span>
                            </Link>
                          </div>
                        )}
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        {canEditPosts && (
                          <Button
                            variant="secondary"
                            size="sm"
                            leftIcon={
                              <Pencil className="h-4 w-4" aria-hidden="true" />
                            }
                            onClick={() => setEditingPost(activePost)}
                          >
                            Edit Post Location
                          </Button>
                        )}
                        {effectivePostEmbedUrl && (
                          <Button
                            variant="secondary"
                            size="sm"
                            leftIcon={
                              <Navigation
                                className="h-4 w-4"
                                aria-hidden="true"
                              />
                            }
                            onClick={() => setShowPostIframe((v) => !v)}
                          >
                            {showPostIframe
                              ? "Hide Interactive Map"
                              : "Show Interactive Map"}
                          </Button>
                        )}
                        {effectivePostOpenUrl && (
                          <a
                            href={effectivePostOpenUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
                          >
                            <ExternalLink
                              className="h-4 w-4"
                              aria-hidden="true"
                            />
                            <span>Open in Google Maps</span>
                          </a>
                        )}
                      </div>
                    </div>

                    {showPostIframe && effectivePostEmbedUrl && (
                      <div className="overflow-hidden rounded-[var(--radius-md)] border border-[var(--border)] bg-[var(--surface-subtle)]">
                        <iframe
                          title={`Map for post ${activePost.post_name}`}
                          src={effectivePostEmbedUrl}
                          loading="lazy"
                          referrerPolicy="no-referrer-when-downgrade"
                          className="h-64 w-full border-0 sm:h-72"
                        />
                      </div>
                    )}
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      ) : null}

      <PostLocationModal
        open={editingPost !== null}
        eventId={eventId}
        post={editingPost}
        staffOptions={staffOptions}
        onClose={() => setEditingPost(null)}
        onSaved={() => load()}
      />
    </Card>
  );
}
