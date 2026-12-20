import { useCallback, useEffect, useMemo, useState } from "react";
import { RefreshCw, RotateCcw, Trophy, Undo2 } from "lucide-react";
import {
  completeDailyPuzzle,
  getDailyPuzzle,
} from "../../shared/api/endpoints";
import type {
  DailyPuzzleResponse,
  PuzzleCompleteResponse,
  PuzzleWaypoint,
} from "../../shared/types/api";
import { Button } from "../../shared/ui/Button";
import { Card } from "../../shared/ui/Card";
import { ErrorBanner, extractErrorMessage } from "../../shared/ui/ErrorBanner";
import { LoadingState } from "../../shared/ui/LoadingState";
import { Mascot } from "../../shared/ui/Mascot";
import { useToast } from "../../shared/ui/ToastProvider";

interface CellCoord {
  row: number;
  col: number;
}

function cellKey(row: number, col: number): string {
  return `${row},${col}`;
}

function isAdjacent(a: CellCoord, b: CellCoord): boolean {
  return Math.abs(a.row - b.row) + Math.abs(a.col - b.col) === 1;
}

function formatDuration(sec: number): string {
  const safe = Math.max(0, Math.floor(sec));
  const mins = Math.floor(safe / 60);
  const rem = safe % 60;
  if (mins === 0) return `${rem}s`;
  return `${mins}m ${String(rem).padStart(2, "0")}s`;
}

export function DailyRoutePuzzle() {
  const toast = useToast();

  const [puzzle, setPuzzle] = useState<DailyPuzzleResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const [path, setPath] = useState<CellCoord[]>([]);
  const [moves, setMoves] = useState(0);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [started, setStarted] = useState(false);
  const [solved, setSolved] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [completion, setCompletion] = useState<PuzzleCompleteResponse | null>(
    null
  );
  const [hint, setHint] = useState<string | null>(null);

  const waypointsSorted = useMemo<PuzzleWaypoint[]>(() => {
    if (!puzzle) return [];
    return [...puzzle.waypoints].sort((a, b) => a.order - b.order);
  }, [puzzle]);

  const waypointByCell = useMemo(() => {
    const map = new Map<string, PuzzleWaypoint>();
    for (const wp of waypointsSorted) {
      map.set(cellKey(wp.row, wp.col), wp);
    }
    return map;
  }, [waypointsSorted]);

  const resetBoard = useCallback((nextPuzzle: DailyPuzzleResponse | null) => {
    const first = nextPuzzle
      ? [...nextPuzzle.waypoints].sort((a, b) => a.order - b.order)[0]
      : undefined;
    setPath(first ? [{ row: first.row, col: first.col }] : []);
    setMoves(0);
    setElapsedSec(0);
    setStarted(false);
    setSolved(false);
    setCompletion(null);
    setHint(null);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getDailyPuzzle();
      setPuzzle(res);
      resetBoard(res);
    } catch (err) {
      setError(err);
    } finally {
      setLoading(false);
    }
  }, [resetBoard]);

  useEffect(() => {
    void load();
  }, [load]);

  // Visibility-aware elapsed timer while actively solving
  useEffect(() => {
    if (!started || solved) return;
    const id = window.setInterval(() => {
      if (!document.hidden) {
        setElapsedSec((prev) => prev + 1);
      }
    }, 1000);
    return () => window.clearInterval(id);
  }, [started, solved]);

  const pathIndexByKey = useMemo(() => {
    const map = new Map<string, number>();
    path.forEach((cell, idx) => map.set(cellKey(cell.row, cell.col), idx));
    return map;
  }, [path]);

  const nextWaypointOrder = useMemo(() => {
    let highestVisited = 0;
    for (const cell of path) {
      const wp = waypointByCell.get(cellKey(cell.row, cell.col));
      if (wp && wp.order === highestVisited + 1) {
        highestVisited = wp.order;
      }
    }
    return highestVisited + 1;
  }, [path, waypointByCell]);

  const submitSolved = useCallback(
    async (finalMoves: number, finalDuration: number) => {
      if (!puzzle) return;
      setSubmitting(true);
      setError(null);
      try {
        const res = await completeDailyPuzzle({
          puzzle_date: puzzle.puzzle_date,
          moves_count: Math.max(1, finalMoves),
          duration_sec: Math.max(0, finalDuration),
        });
        setCompletion(res);
        setPuzzle((prev) =>
          prev
            ? {
                ...prev,
                completed: true,
                best_moves: res.moves_count,
                best_duration_sec: res.duration_sec,
              }
            : prev
        );
        toast.success("Daily route puzzle completed! Score saved.");
      } catch (err) {
        setError(err);
        toast.error(extractErrorMessage(err));
      } finally {
        setSubmitting(false);
      }
    },
    [puzzle, toast]
  );

  const handleCellTap = (row: number, col: number) => {
    if (!puzzle || solved || submitting) return;
    setHint(null);

    const key = cellKey(row, col);
    const existingIdx = pathIndexByKey.get(key);

    // Backtrack if user taps an earlier cell in the route
    if (existingIdx !== undefined) {
      if (existingIdx === path.length - 1) return;
      setPath((prev) => prev.slice(0, existingIdx + 1));
      setMoves((m) => m + 1);
      return;
    }

    if (path.length === 0) {
      const wp = waypointByCell.get(key);
      if (wp && wp.order !== 1) {
        setHint("Start at waypoint 1 first.");
        return;
      }
      setStarted(true);
      setPath([{ row, col }]);
      setMoves(1);
      return;
    }

    const last = path[path.length - 1];
    if (!isAdjacent(last, { row, col })) {
      setHint("Tap a cell next to the end of your route (up, down, left, or right).");
      return;
    }

    const wp = waypointByCell.get(key);
    if (wp && wp.order !== nextWaypointOrder) {
      setHint(`Visit waypoint ${nextWaypointOrder} before waypoint ${wp.order}.`);
      return;
    }

    if (!started) setStarted(true);
    const nextPath = [...path, { row, col }];
    const nextMoves = moves + 1;
    setPath(nextPath);
    setMoves(nextMoves);

    const totalCells = puzzle.size * puzzle.size;
    const reachedFinalWaypoint =
      waypointsSorted.length === 0 ||
      (wp !== undefined && wp.order === waypointsSorted.length);
    if (nextPath.length === totalCells && reachedFinalWaypoint) {
      setSolved(true);
      void submitSolved(nextMoves, elapsedSec);
    }
  };

  const handleUndo = () => {
    if (solved || path.length <= 1) return;
    setHint(null);
    setPath((prev) => prev.slice(0, -1));
    setMoves((m) => m + 1);
  };

  if (loading) return <LoadingState label="Loading daily route puzzle..." variant="inline" />;

  const totalCells = puzzle ? puzzle.size * puzzle.size : 25;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-bold text-[var(--text)]">
            Daily Route Puzzle
            {puzzle ? ` · ${puzzle.puzzle_date}` : ""}
          </h2>
          <p className="text-xs text-[var(--text-muted)]">
            Connect every post in order (1 → {waypointsSorted.length}) while
            visiting all {totalCells} cells in one continuous route.
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          leftIcon={<RefreshCw className="h-4 w-4" aria-hidden="true" />}
          onClick={() => void load()}
        >
          Reload
        </Button>
      </div>

      <ErrorBanner
        error={error}
        onDismiss={() => setError(null)}
        onRetry={() => void load()}
      />

      {puzzle && (
        <div className="grid gap-4 md:grid-cols-12">
          <Card padding="md" className="space-y-4 md:col-span-7">
            {/* Status strip */}
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-semibold tabular-nums">
              <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-1 text-[var(--text)]">
                Cells: {path.length} / {totalCells}
              </span>
              <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-1 text-[var(--text)]">
                Moves: {moves}
              </span>
              <span className="rounded-full border border-[var(--border)] bg-[var(--surface-subtle)] px-2.5 py-1 text-[var(--text)]">
                Time: {formatDuration(elapsedSec)}
              </span>
            </div>

            {hint && (
              <p
                role="status"
                className="rounded-[var(--radius-sm)] border border-[var(--warning-border)] bg-[var(--warning-bg)] px-3 py-2 text-xs font-medium text-[var(--text)]"
              >
                {hint}
              </p>
            )}

            {/* Touch-friendly 5x5 grid (>= 44px cells even at 360px) */}
            <div
              role="grid"
              aria-label="Daily route puzzle grid"
              className="mx-auto grid w-full max-w-[300px] gap-1.5 sm:max-w-[340px]"
              style={{
                gridTemplateColumns: `repeat(${puzzle.size}, minmax(0, 1fr))`,
              }}
            >
              {Array.from({ length: puzzle.size }).map((_, row) =>
                Array.from({ length: puzzle.size }).map((__, col) => {
                  const key = cellKey(row, col);
                  const stepIdx = pathIndexByKey.get(key);
                  const isVisited = stepIdx !== undefined;
                  const isHead =
                    isVisited && stepIdx === path.length - 1 && !solved;
                  const wp = waypointByCell.get(key);
                  return (
                    <button
                      key={key}
                      type="button"
                      disabled={solved || submitting}
                      aria-label={
                        wp
                          ? `Row ${row + 1} column ${col + 1}, waypoint ${wp.order} ${wp.label}`
                          : `Row ${row + 1} column ${col + 1}`
                      }
                      onClick={() => handleCellTap(row, col)}
                      className={`relative flex aspect-square min-h-[44px] w-full items-center justify-center rounded-[var(--radius-md)] border text-sm font-bold transition-colors ${
                        isHead
                          ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)] ring-2 ring-[var(--accent-border)]"
                          : isVisited
                          ? "border-[var(--accent-border)] bg-[var(--accent-soft)] text-[var(--accent)]"
                          : wp
                          ? "border-[var(--warning-border)] bg-[var(--warning-bg)] text-[var(--warning-fg)]"
                          : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-hover)]"
                      }`}
                    >
                      {wp ? (
                        <span className="text-base font-bold">{wp.order}</span>
                      ) : isVisited ? (
                        <span className="text-[11px] font-mono opacity-80">
                          {stepIdx + 1}
                        </span>
                      ) : null}
                    </button>
                  );
                })
              )}
            </div>

            <div className="flex flex-wrap items-center justify-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={solved || submitting || path.length <= 1}
                leftIcon={<Undo2 className="h-4 w-4" aria-hidden="true" />}
                onClick={handleUndo}
              >
                Undo
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={submitting}
                leftIcon={<RotateCcw className="h-4 w-4" aria-hidden="true" />}
                onClick={() => resetBoard(puzzle)}
              >
                Reset
              </Button>
            </div>
          </Card>

          <div className="space-y-3 md:col-span-5">
            {(solved || puzzle.completed) && (
              <Card padding="md" variant="operate" className="space-y-3">
                <div className="flex items-center gap-3">
                  <Mascot pose="success" size="sm" />
                  <div className="min-w-0">
                    <p className="flex items-center gap-1.5 text-sm font-bold text-[var(--success-fg)]">
                      <Trophy className="h-4 w-4" strokeWidth={1.75} aria-hidden="true" />
                      <span>
                        {solved ? "Route Complete!" : "Today's Puzzle Solved"}
                      </span>
                    </p>
                    <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                      Best moves:{" "}
                      <strong>
                        {completion?.moves_count ?? puzzle.best_moves ?? moves}
                      </strong>{" "}
                      · Best time:{" "}
                      <strong>
                        {formatDuration(
                          completion?.duration_sec ??
                            puzzle.best_duration_sec ??
                            elapsedSec
                        )}
                      </strong>
                    </p>
                  </div>
                </div>
              </Card>
            )}

            <Card padding="md" className="space-y-2.5">
              <h3 className="text-xs font-semibold text-[var(--text-muted)]">
                Post Waypoints (In Order)
              </h3>
              <ol className="space-y-1.5">
                {waypointsSorted.map((wp) => {
                  const visited = pathIndexByKey.has(cellKey(wp.row, wp.col));
                  return (
                    <li
                      key={wp.order}
                      className={`flex items-center justify-between gap-2 rounded-[var(--radius-sm)] border px-3 py-2 text-xs ${
                        visited
                          ? "border-[var(--success-border)] bg-[var(--success-bg)] text-[var(--success-fg)]"
                          : "border-[var(--border)] bg-[var(--surface-subtle)] text-[var(--text)]"
                      }`}
                    >
                      <span className="font-semibold">
                        {wp.order}. {wp.label}
                      </span>
                      <span className="font-mono text-[11px] opacity-80">
                        ({wp.row + 1}, {wp.col + 1})
                      </span>
                    </li>
                  );
                })}
              </ol>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
