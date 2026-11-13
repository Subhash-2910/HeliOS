import { FolderOpen, Signature } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useState } from "react";
import { BigNumber } from "@/components/BigNumber";
import { ChainVerifiedChip } from "@/components/ChainVerifiedChip";
import { DevFrame } from "@/components/DevFrame";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { IndicatorChips } from "@/components/IndicatorChips";
import { BorderBeam } from "@/components/magic/BorderBeam";
import { RetroGrid } from "@/components/magic/RetroGrid";
import { ShimmerButton } from "@/components/magic/ShimmerButton";
import { ModeChip } from "@/components/ModeChip";
import { RiskChip } from "@/components/RiskChip";
import { SectionHeader } from "@/components/SectionHeader";
import { SqlBlock } from "@/components/SqlBlock";
import { Stamp } from "@/components/Stamp";
import { Button } from "@/components/ui/button";
import { formatDuration, formatINR, formatNumber, formatScore, middleTruncate, shortHash } from "@/lib/format";
import { RISK_THRESHOLDS } from "@/lib/risk";
import { useAuditStore, useSystemStore } from "@/lib/store";

const COLOUR_TOKENS: { name: string; use: string }[] = [
  { name: "--bg-0", use: "App background" },
  { name: "--bg-1", use: "Panels" },
  { name: "--bg-2", use: "Cards, table rows" },
  { name: "--line", use: "Borders" },
  { name: "--text", use: "Primary text" },
  { name: "--text-dim", use: "Secondary text" },
  { name: "--sun-gold", use: "Brand, primary, low risk" },
  { name: "--sun-orange", use: "Ember: review, mid risk" },
  { name: "--sun-pink", use: "Sparing accent" },
  { name: "--cyan", use: "Solar Shield only" },
  { name: "--violet", use: "Approvals, signatures" },
  { name: "--ok", use: "Outcomes: passed, restored" },
  { name: "--danger", use: "Frozen, rejected, high risk" },
];

const TYPE_SCALE: { className: string; px: number; font: string; sample: string }[] = [
  { className: "font-display text-3xl font-bold tabular-nums", px: 72, font: "Space Grotesk", sample: "0123456789" },
  { className: "font-display text-2xl font-bold", px: 44, font: "Space Grotesk", sample: "Eye of Helios" },
  { className: "font-display text-xl font-bold", px: 28, font: "Space Grotesk", sample: "Blast radius report" },
  { className: "font-display text-lg font-medium", px: 20, font: "Space Grotesk", sample: "Safer alternative" },
  { className: "text-base", px: 16, font: "Barlow", sample: "The agent proposes. It never executes." },
  { className: "text-sm text-text-dim", px: 14, font: "Barlow", sample: "Secondary text, table cells, hints." },
  { className: "font-label text-sm font-semibold uppercase tracking-[0.1em]", px: 14, font: "Barlow Condensed", sample: "Chips and labels" },
  { className: "font-mono text-sm", px: 14, font: "JetBrains Mono", sample: "SELECT id FROM customers;" },
  { className: "text-xs text-text-dim", px: 12, font: "Barlow", sample: "Captions and timestamps" },
];

const SPACING = [4, 8, 12, 16, 24, 32, 48];
const RADII: { name: string; className: string; px: number; use: string }[] = [
  { name: "rounded-chip", className: "rounded-chip", px: 8, use: "Chips, buttons" },
  { name: "rounded-card", className: "rounded-card", px: 14, use: "Cards" },
  { name: "rounded-overlay", className: "rounded-overlay", px: 20, use: "Overlay" },
];

const SAMPLE_SQL_SHORT = "DELETE FROM customers;";
const SAMPLE_SQL_LONG =
  "DELETE FROM customers c USING customers keep WHERE lower(c.email) = lower(keep.email) AND c.id > keep.id AND NOT EXISTS (SELECT 1 FROM orders o WHERE o.customer_id = c.id) RETURNING c.id, c.email; -- keeps the oldest row per email";
const SAMPLE_HASH = "9f2c1e7ab4d05c3e8f6a17b2c4d9e0f1a2b3c4d5e6f708192a3b4c5d6e7f8091";

function Block({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  return (
    <section className="mt-12">
      <SectionHeader title={title} description={note} />
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Tile({ label, children, className }: { label: string; children: ReactNode; className?: string }) {
  return (
    <div className={`rounded-card border border-line bg-bg-1 p-4 ${className ?? ""}`}>
      <p className="m-0 mb-3 font-label text-sm font-semibold uppercase tracking-[0.1em] text-text-dim">{label}</p>
      {children}
    </div>
  );
}

function Swatch({ name, use }: { name: string; use: string }) {
  const [value, setValue] = useState("");
  useEffect(() => {
    setValue(getComputedStyle(document.documentElement).getPropertyValue(name).trim().toUpperCase());
  }, [name]);
  return (
    <div className="overflow-hidden rounded-card border border-line bg-bg-1">
      <div className="h-16 border-b border-line" style={{ background: `var(${name})` }} />
      <div className="px-3 py-2">
        <p className="m-0 font-mono text-sm text-text">{name}</p>
        <p className="m-0 font-mono text-xs text-text-dim">{value}</p>
        <p className="m-0 mt-1 text-xs text-text-dim">{use}</p>
      </div>
    </div>
  );
}

function RiskPlayground() {
  const [score, setScore] = useState<number>(RISK_THRESHOLDS.mid);
  const midpoints = [
    RISK_THRESHOLDS.mid / 2,
    (RISK_THRESHOLDS.mid + RISK_THRESHOLDS.high) / 2,
    (RISK_THRESHOLDS.high + 1) / 2,
  ];
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        {midpoints.map((value) => (
          <RiskChip key={value} score={value} />
        ))}
      </div>
      <label className="flex items-center gap-4 text-sm text-text-dim">
        Try a score
        <input
          type="range"
          min={0}
          max={1}
          step={0.01}
          value={score}
          onChange={(event) => setScore(Number(event.target.value))}
          className="w-56 accent-sun-gold"
        />
        <RiskChip score={score} />
      </label>
    </div>
  );
}

export function Styleguide() {
  const health = useSystemStore((s) => s.health);
  const counts = useSystemStore((s) => s.counts);
  const healthError = useSystemStore((s) => s.healthError);
  const loadHealth = useSystemStore((s) => s.loadHealth);
  const verify = useAuditStore((s) => s.verify);
  const verifying = useAuditStore((s) => s.verifying);
  const runVerify = useAuditStore((s) => s.runVerify);
  const [sweep, setSweep] = useState(0);

  useEffect(() => {
    void runVerify().catch(() => undefined);
  }, [runVerify]);

  const countEntries = Object.entries(counts);

  return (
    <DevFrame>
      <SectionHeader
        as="h1"
        eyebrow="Styleguide"
        title="Sunset, not synthwave"
        description="Every token and primitive from §6. Numbers on this page come from the API; nothing here is a demo value."
      />

      <Block title="Colour" note="Gold and ember carry the brand. Pink and cyan are accents only.">
        <div className="grid grid-cols-[repeat(auto-fill,minmax(160px,1fr))] gap-4">
          {COLOUR_TOKENS.map((token) => (
            <Swatch key={token.name} {...token} />
          ))}
        </div>
        <div className="mt-4 grid grid-cols-2 gap-4">
          <Tile label="Risk ramp (sunlight)">
            <div className="flex h-3 overflow-hidden rounded-full">
              <span className="bg-risk-low" style={{ width: `${RISK_THRESHOLDS.mid * 100}%` }} />
              <span className="bg-risk-mid" style={{ width: `${(RISK_THRESHOLDS.high - RISK_THRESHOLDS.mid) * 100}%` }} />
              <span className="flex-1 bg-risk-high" />
            </div>
            <div className="relative mt-1 h-5 font-mono text-xs text-text-dim">
              <span className="absolute left-0">{formatScore(0)}</span>
              <span className="absolute -translate-x-1/2" style={{ left: `${RISK_THRESHOLDS.mid * 100}%` }}>
                {formatScore(RISK_THRESHOLDS.mid)}
              </span>
              <span className="absolute -translate-x-1/2" style={{ left: `${RISK_THRESHOLDS.high * 100}%` }}>
                {formatScore(RISK_THRESHOLDS.high)}
              </span>
              <span className="absolute right-0">{formatScore(1)}</span>
            </div>
          </Tile>
          <Tile label="Glows (the only shadows)">
            <div className="flex items-center gap-8 px-4 py-3">
              <span className="rounded-chip border border-sun-gold bg-bg-2 px-4 py-2 text-sm shadow-glow-brand">Brand glow</span>
              <span className="rounded-chip border border-danger bg-bg-2 px-4 py-2 text-sm shadow-glow-frozen">Frozen glow</span>
            </div>
          </Tile>
        </div>
      </Block>

      <Block title="Type" note="Barlow for UI, Space Grotesk for numbers and headings, Barlow Condensed for chips and stamps, JetBrains Mono for SQL and hashes.">
        <div className="overflow-hidden rounded-card border border-line bg-bg-1">
          {TYPE_SCALE.map((row) => (
            <div key={`${row.px}-${row.font}`} className="grid grid-cols-[150px_1fr] items-baseline gap-4 border-b border-line px-4 py-3 last:border-b-0">
              <span className="font-mono text-xs text-text-dim">
                {row.px} px · {row.font}
              </span>
              <span className={`min-w-0 truncate ${row.className}`}>{row.sample}</span>
            </div>
          ))}
        </div>
      </Block>

      <Block title="Spacing and radii" note="4 px base. Radii: 8 for chips, 14 for cards, 20 for the overlay.">
        <div className="grid grid-cols-2 gap-4">
          <Tile label="Spacing">
            <div className="flex items-end gap-4">
              {SPACING.map((px) => (
                <div key={px} className="flex flex-col items-center gap-2">
                  <span className="bg-sun-gold/70" style={{ width: px, height: px }} />
                  <span className="font-mono text-xs text-text-dim">{px}</span>
                </div>
              ))}
            </div>
          </Tile>
          <Tile label="Radii">
            <div className="flex items-end gap-6">
              {RADII.map((radius) => (
                <div key={radius.name} className="flex flex-col gap-2">
                  <span className={`block h-14 w-24 border border-text-dim/50 bg-bg-2 ${radius.className}`} />
                  <span className="font-mono text-xs text-text-dim">
                    {radius.px} · {radius.use}
                  </span>
                </div>
              ))}
            </div>
          </Tile>
        </div>
      </Block>

      <Block title="Buttons">
        <Tile label="Button (shadcn/ui) and Shimmer Button (Magic UI, local)">
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="primary">Primary</Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="ghost">Ghost</Button>
            <Button variant="danger">Kill</Button>
            <Button variant="approve">Approve</Button>
            <Button variant="secondary" disabled>
              Disabled
            </Button>
            <Button variant="secondary" size="sm">
              Small
            </Button>
            <ShimmerButton onClick={() => setSweep((n) => n + 1)} sweep={sweep}>
              <Signature size={18} weight="bold" aria-hidden="true" />
              Approve + sign
            </ShimmerButton>
          </div>
          <p className="m-0 mt-3 text-xs text-text-dim">Click Approve + sign to see its single shimmer sweep.</p>
        </Tile>
      </Block>

      <Block title="Chips" note="Barlow Condensed, uppercase, 8 px radius. Colour marks state, never decoration.">
        <div className="grid grid-cols-2 gap-4">
          <Tile label="RiskChip">
            <RiskPlayground />
          </Tile>
          <Tile label="IndicatorChips">
            <IndicatorChips
              indicators={["NO_WHERE", "FULL_TABLE", "CASCADE", "TAINTED", "DDL", "MULTI_STATEMENT", "SOMETHING_NEW"]}
              detail={{ CASCADE: "to orders" }}
            />
          </Tile>
          <Tile label="ModeChip">
            <div className="flex flex-wrap items-center gap-3">
              <ModeChip mode="live" />
              <ModeChip mode="replay" />
              <ModeChip mode="simulated" />
              <ModeChip mode={null} />
              <span className="text-xs text-text-dim">API now:</span>
              <ModeChip mode={health?.mode ?? null} />
            </div>
          </Tile>
          <Tile label="ChainVerifiedChip">
            <div className="flex flex-wrap items-center gap-3">
              <ChainVerifiedChip state="verified" />
              <ChainVerifiedChip state="broken" />
              <ChainVerifiedChip state="checking" />
              <ChainVerifiedChip state="unknown" />
              <span className="text-xs text-text-dim">API now:</span>
              <ChainVerifiedChip
                state={verifying ? "checking" : verify ? (verify.ok ? "verified" : "broken") : "unknown"}
                {...(verify ? { entries: verify.entries } : {})}
                {...(verify?.first_bad_seq !== undefined ? { firstBadSeq: verify.first_bad_seq } : {})}
              />
            </div>
          </Tile>
        </div>
      </Block>

      <Block title="Stamps" note="Exactly four words. Barlow Condensed italic, double rule, tilted. Replay them in the lab.">
        <Tile label="Stamp">
          <div className="flex flex-wrap items-center gap-8 px-2 py-3">
            <Stamp kind="FROZEN" size="lg" animate={false} />
            <Stamp kind="REJECTED" size="lg" animate={false} />
            <Stamp kind="RESTORED" size="md" animate={false} />
            <Stamp kind="VERIFIED" size="md" animate={false} />
            <Stamp kind="FROZEN" size="sm" animate={false} />
          </div>
        </Tile>
      </Block>

      <Block title="Big numbers" note="NumberFlow, tabular figures, en-IN grouping. These are the live table counts from GET /api/health.">
        <Tile label="BigNumber">
          {healthError && countEntries.length === 0 ? (
            <ErrorState code="NETWORK" message={healthError} onRetry={() => void loadHealth()} />
          ) : (
            <div className="flex flex-wrap items-end gap-12">
              {countEntries.length === 0 ? <BigNumber value={null} label="loading" size="hero" /> : null}
              {countEntries.map(([table, value], index) => (
                <BigNumber
                  key={table}
                  value={value}
                  label={`${table} rows`}
                  size={index === 0 ? "hero" : index === 1 ? "lg" : "md"}
                  tone={index === 0 ? "default" : index === 1 ? "gold" : "dim"}
                />
              ))}
            </div>
          )}
        </Tile>
        <div className="mt-4">
          <Tile label="lib/format.ts (applied to API values and sample strings)">
            <dl className="m-0 grid grid-cols-[220px_1fr] gap-y-1 font-mono text-sm">
              <dt className="text-text-dim">formatNumber(orders)</dt>
              <dd className="m-0 tabular-nums">{formatNumber(counts.orders)}</dd>
              <dt className="text-text-dim">formatINR(invoices)</dt>
              <dd className="m-0 tabular-nums">{formatINR(counts.invoices)}</dd>
              <dt className="text-text-dim">formatDuration(tickets)</dt>
              <dd className="m-0 tabular-nums">{formatDuration(counts.tickets)}</dd>
              <dt className="text-text-dim">shortHash(hash)</dt>
              <dd className="m-0">{shortHash(SAMPLE_HASH)}</dd>
              <dt className="text-text-dim">middleTruncate(hash)</dt>
              <dd className="m-0">{middleTruncate(SAMPLE_HASH)}</dd>
            </dl>
          </Tile>
        </div>
      </Block>

      <Block title="SQL" note="Mono, wrapped, destructive keywords in the danger colour. Display only: the API does the parsing.">
        <div className="grid grid-cols-2 gap-4">
          <SqlBlock sql={SAMPLE_SQL_SHORT} label="Short statement" />
          <SqlBlock sql={SAMPLE_SQL_LONG} label="Long statement wraps" />
        </div>
      </Block>

      <Block title="States">
        <div className="grid grid-cols-2 gap-4">
          <EmptyState
            icon={FolderOpen}
            title="No documents yet"
            hint="Drop a file here to scan and index it."
            action={<Button size="sm">Choose a file</Button>}
          />
          <div className="flex flex-col gap-4">
            <ErrorState code="STALE_STATE" message="Rows changed since preview." onRetry={() => undefined} retryLabel="Re-run preview" />
            <ErrorState code="DB_DOWN" message="The target database is not reachable." />
          </div>
        </div>
      </Block>

      <Block title="Effects" note="Budgeted: these appear only at the hero moments. Retro Grid sits at the bottom of the shell.">
        <div className="grid grid-cols-2 gap-4">
          <div className="relative h-48 overflow-hidden rounded-card border border-line bg-bg-0">
            <p className="relative z-10 m-0 p-4 font-label text-sm font-semibold uppercase tracking-[0.1em] text-text-dim">Retro Grid</p>
            <RetroGrid className="top-auto h-32" />
          </div>
          <div className="relative flex h-48 items-center justify-center rounded-card border border-line bg-bg-2">
            <p className="m-0 font-label text-sm font-semibold uppercase tracking-[0.1em] text-text-dim">Border Beam</p>
            <BorderBeam />
          </div>
        </div>
      </Block>
    </DevFrame>
  );
}
