import { Books, MagnifyingGlass, ShieldCheck, ShieldWarning, X } from "@phosphor-icons/react";
import { motion } from "framer-motion";
import { useEffect, useState } from "react";
import type { Doc, DocTrust, KnowledgeHit, ScanFinding } from "@contracts/schemas";
import { EmptyState } from "@/components/EmptyState";
import { DropZone } from "@/components/knowledge/DropZone";
import { useListMotion } from "@/components/motion/list";
import { FindingsList } from "@/components/knowledge/FindingsList";
import { RedactedText, TokenText } from "@/components/knowledge/RedactedText";
import { type PlainColumn, PlainTable } from "@/components/PlainTable";
import { Facts, Pane, PaneSection, TwoPane } from "@/components/shell/TwoPane";
import { Tag } from "@/components/Tag";
import { api } from "@/lib/api";
import { formatBytes, formatNumber, formatScore, formatTime, shortHash } from "@/lib/format";
import { useDocsStore } from "@/lib/store";

function StatusTag({ doc }: { doc: Doc }) {
  if (doc.status !== "quarantined") return <Tag>{doc.status}</Tag>;
  return (
    <Tag tone="danger">
      <ShieldWarning size={14} weight="bold" aria-hidden="true" />
      {doc.status}
    </Tag>
  );
}

const DOC_COLUMNS: PlainColumn<Doc>[] = [
  { id: "file", header: "File", mono: true, cell: (d) => <span title={d.filename}>{d.filename}</span> },
  {
    id: "trust",
    header: "Trust",
    width: "136px",
    cell: (d) => <Tag tone={d.trust === "untrusted" ? "ember" : "neutral"}>{d.trust}</Tag>,
  },
  { id: "status", header: "Status", width: "152px", cell: (d) => <StatusTag doc={d} /> },
];

const SEARCH_DEBOUNCE_MS = 250;
const SEARCH_HITS = 5;

/** Knowledge search, debounced. `hits` is null until a query has an answer. */
function useKnowledgeSearch(query: string): { hits: KnowledgeHit[] | null; searching: boolean } {
  const [hits, setHits] = useState<KnowledgeHit[] | null>(null);
  const [searching, setSearching] = useState(false);
  const q = query.trim();

  useEffect(() => {
    if (q.length === 0) {
      setHits(null);
      setSearching(false);
      return;
    }
    const controller = new AbortController();
    setSearching(true);
    const timer = window.setTimeout(() => {
      api
        .searchKnowledge(q, SEARCH_HITS, { signal: controller.signal })
        .then((response) => {
          setHits(response.hits);
          setSearching(false);
        })
        .catch(() => {
          // Aborted by a newer query, or api.ts has shown the error toast.
          if (!controller.signal.aborted) setSearching(false);
        });
    }, SEARCH_DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [q]);

  return { hits, searching };
}

function SearchResults({ query, hits, searching }: { query: string; hits: KnowledgeHit[] | null; searching: boolean }) {
  const rowMotion = useListMotion();
  if (hits === null) {
    return <p className="m-0 px-4 py-3 text-sm text-text-dim">{searching ? "Searching" : "Type to search."}</p>;
  }
  if (hits.length === 0) {
    return (
      <EmptyState
        icon={MagnifyingGlass}
        title={`Nothing indexed matches "${query}"`}
        hint="Quarantined files are never indexed."
        className="m-4"
      />
    );
  }
  return (
    <ol className="m-0 flex list-none flex-col p-0">
      {hits.map((hit, index) => (
        <motion.li
          key={hit.chunk_id}
          {...rowMotion(index)}
          className="flex flex-col gap-1.5 border-b border-line px-4 py-3 last:border-b-0"
        >
          <div className="flex items-center gap-2">
            <span className="truncate font-mono text-sm text-text">{hit.filename}</span>
            <Tag tone={hit.trust === "untrusted" ? "ember" : "neutral"}>{hit.trust}</Tag>
            <span className="ml-auto font-mono text-xs tabular-nums text-text-dim">
              score {formatScore(hit.score)}
            </span>
          </div>
          <p className="m-0 line-clamp-3 whitespace-pre-wrap break-words font-mono text-sm text-text-dim">
            <TokenText text={hit.text} />
          </p>
        </motion.li>
      ))}
    </ol>
  );
}

function Verdict({ doc, findings }: { doc: Doc; findings: ScanFinding[] }) {
  const quarantined = doc.status === "quarantined";
  const Icon = quarantined ? ShieldWarning : ShieldCheck;
  return (
    <div
      className={
        quarantined
          ? "m-4 mb-0 flex items-center gap-3 rounded-card border border-danger/40 bg-danger/5 px-4 py-3"
          : "m-4 mb-0 flex items-center gap-3 rounded-card border border-line bg-bg-2 px-4 py-3"
      }
    >
      <Icon
        size={24}
        weight="fill"
        className={quarantined ? "shrink-0 text-danger" : "shrink-0 text-cyan"}
        aria-hidden="true"
      />
      <div className="min-w-0">
        <p className="m-0 text-base font-medium text-text">
          {quarantined ? "Quarantined by Solar Shield" : "Scanned by Solar Shield"}
        </p>
        <p className="m-0 text-sm text-text-dim">
          {quarantined
            ? "Not indexed. Nothing in this file reaches the agent or a model."
            : findings.length > 0
              ? "Indexed with every finding replaced by its token."
              : "Indexed."}
        </p>
      </div>
    </div>
  );
}

function FileDetail({ doc, findings, redacted }: { doc: Doc; findings: ScanFinding[]; redacted: string | null }) {
  return (
    <>
      <Verdict doc={doc} findings={findings} />
      <PaneSection title={`Findings (${formatNumber(findings.length)})`}>
        {findings.length > 0 ? (
          // A new document replays the scan reveal.
          <FindingsList key={doc.id} findings={findings} />
        ) : (
          <p className="m-0 px-4 pb-3 pt-1 text-sm text-text-dim">
            No findings loaded for this file. Findings arrive with the upload; drop the file again to rescan it.
          </p>
        )}
      </PaneSection>
      {redacted !== null ? (
        <PaneSection title="Redacted text">
          <div className="px-4 pb-4 pt-1">
            <RedactedText text={redacted} />
          </div>
        </PaneSection>
      ) : null}
      <PaneSection title="File">
        <Facts
          items={[
            { label: "Type", value: doc.mime ?? "—" },
            { label: "Size", value: formatBytes(doc.size_bytes) },
            { label: "SHA-256", value: <span className="font-mono">{shortHash(doc.sha256, 16)}</span> },
            { label: "Uploaded", value: formatTime(doc.created_at) },
          ]}
        />
      </PaneSection>
    </>
  );
}

/**
 * Policy documents (Rules › Policy documents): drop zone, documents and search
 * on the left; Solar Shield's view of the selected file on the right.
 */
export function Knowledge() {
  const docs = useDocsStore((s) => s.docs);
  const loading = useDocsStore((s) => s.loading);
  const findingsByDoc = useDocsStore((s) => s.findings);
  const redactedByDoc = useDocsStore((s) => s.redacted);
  const upload = useDocsStore((s) => s.upload);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [trust, setTrust] = useState<DocTrust>("untrusted");
  const [uploading, setUploading] = useState(false);
  const [query, setQuery] = useState("");
  const { hits, searching } = useKnowledgeSearch(query);

  // Findings can arrive over the WS for a document the list has not loaded yet
  // (another tab, Play demo); show them under their id until it does.
  const known = new Set(docs.map((doc) => doc.id));
  const pendingIds = Object.keys(findingsByDoc).filter((id) => !known.has(id));

  const selected =
    docs.find((doc) => doc.id === selectedId) ??
    docs.find((doc) => (findingsByDoc[doc.id]?.length ?? 0) > 0) ??
    docs[0] ??
    null;
  const pendingId = selected === null ? (pendingIds[0] ?? null) : null;
  const searchOpen = query.trim().length > 0;

  async function onFiles(files: File[]) {
    setUploading(true);
    try {
      for (const file of files) {
        const doc = await upload(file, trust);
        setSelectedId(doc.id);
        setQuery("");
      }
    } catch {
      // api.ts has shown the toast with the error code (TOO_LARGE, UNSUPPORTED).
    } finally {
      setUploading(false);
    }
  }

  return (
    <TwoPane
      title="Policy documents"
      left={
        <Pane title="Documents" meta={formatNumber(docs.length)}>
          <div className="flex flex-col gap-3 border-b border-line p-4">
            <DropZone trust={trust} onTrustChange={setTrust} onFiles={(files) => void onFiles(files)} busy={uploading} />
            <label className="flex h-10 items-center gap-2 rounded-chip border border-line bg-bg-0 px-3 focus-within:border-text-dim/60">
              <MagnifyingGlass size={16} className="shrink-0 text-text-dim" aria-hidden="true" />
              <input
                type="search"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="Search indexed knowledge"
                aria-label="Search indexed knowledge"
                className="min-w-0 flex-1 border-0 bg-transparent text-base text-text outline-none placeholder:text-text-dim [&::-webkit-search-cancel-button]:hidden"
              />
              {searchOpen ? (
                <button
                  type="button"
                  onClick={() => setQuery("")}
                  aria-label="Clear search"
                  className="flex size-6 cursor-pointer items-center justify-center rounded-chip border-0 bg-transparent text-text-dim hover:text-text"
                >
                  <X size={14} weight="bold" aria-hidden="true" />
                </button>
              ) : null}
            </label>
          </div>
          {docs.length > 0 ? (
            <PlainTable
              caption="Uploaded documents"
              columns={DOC_COLUMNS}
              rows={docs}
              rowKey={(doc) => doc.id}
              motionRows="layout"
              selectedKey={searchOpen ? null : (selected?.id ?? null)}
              onSelect={(doc) => {
                setSelectedId(doc.id);
                setQuery("");
              }}
            />
          ) : (
            <EmptyState
              icon={Books}
              title={loading ? "Loading documents" : "No documents yet"}
              hint={loading ? undefined : "Drop a file above to scan and index it."}
              className="m-4"
            />
          )}
        </Pane>
      }
      right={
        searchOpen ? (
          <Pane title="Search results" meta={hits ? formatNumber(hits.length) : undefined}>
            <SearchResults query={query.trim()} hits={hits} searching={searching} />
          </Pane>
        ) : (
          <Pane title="Solar Shield" meta={selected?.filename ?? pendingId ?? undefined}>
            {selected ? (
              <FileDetail
                doc={selected}
                findings={findingsByDoc[selected.id] ?? []}
                redacted={redactedByDoc[selected.id] ?? null}
              />
            ) : pendingId ? (
              <PaneSection title={`Findings (${formatNumber(findingsByDoc[pendingId]?.length ?? 0)})`}>
                <FindingsList findings={findingsByDoc[pendingId] ?? []} />
              </PaneSection>
            ) : (
              <EmptyState
                icon={ShieldCheck}
                title="No file selected"
                hint="Findings and the redacted text of a file show here."
                className="m-4"
              />
            )}
          </Pane>
        )
      }
    />
  );
}
