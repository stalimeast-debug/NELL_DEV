import { Link, useSearchParams } from "react-router-dom";
import { ArrowLeftRight, CalendarCheck, Puzzle, Scale } from "lucide-react";
import { PageContainer } from "../../shared/ui/PageContainer";
import { PageHeader } from "../../shared/ui/PageHeader";
import { DailyRoutePuzzle } from "./DailyRoutePuzzle";
import { SwapBoardPanel } from "./SwapBoardPanel";

type CommunityTab = "swaps" | "puzzle";

export function CommunityPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const tabParam = searchParams.get("tab");
  const activeTab: CommunityTab = tabParam === "puzzle" ? "puzzle" : "swaps";

  const setTab = (next: CommunityTab) => {
    const updated = new URLSearchParams(searchParams);
    if (next === "swaps") {
      updated.delete("tab");
    } else {
      updated.set("tab", next);
    }
    setSearchParams(updated, { replace: true });
  };

  return (
    <PageContainer className="animate-ui-in space-y-5 py-6 sm:py-8">
      <PageHeader
        title="Volunteer Community"
        subtitle="Trade upcoming shifts with teammates or unwind with today's route puzzle between events."
        actions={
          <>
            <Link
              to="/my-schedule"
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
            >
              <CalendarCheck className="h-4 w-4" aria-hidden="true" />
              <span>My Shifts</span>
            </Link>
            <Link
              to="/charter"
              className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--radius-md)] border border-[var(--border-strong)] bg-[var(--surface)] px-3.5 text-sm font-semibold text-[var(--text)] transition-colors hover:bg-[var(--surface-subtle)]"
            >
              <Scale className="h-4 w-4" aria-hidden="true" />
              <span>Charter</span>
            </Link>
          </>
        }
      />

      <div
        role="tablist"
        aria-label="Community sections"
        className="grid grid-cols-2 gap-2"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "swaps"}
          onClick={() => setTab("swaps")}
          className={`inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
            activeTab === "swaps"
              ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
              : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)]"
          }`}
        >
          <ArrowLeftRight className="h-4 w-4" aria-hidden="true" />
          <span>Shift Swap Board</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "puzzle"}
          onClick={() => setTab("puzzle")}
          className={`inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-[var(--radius-md)] border px-3 text-sm font-semibold transition-colors ${
            activeTab === "puzzle"
              ? "border-[var(--accent)] bg-[var(--accent)] text-[var(--accent-fg)]"
              : "border-[var(--border-strong)] bg-[var(--surface)] text-[var(--text-muted)] hover:bg-[var(--surface-subtle)]"
          }`}
        >
          <Puzzle className="h-4 w-4" aria-hidden="true" />
          <span>Daily Route Puzzle</span>
        </button>
      </div>

      {activeTab === "swaps" ? <SwapBoardPanel /> : <DailyRoutePuzzle />}
    </PageContainer>
  );
}
