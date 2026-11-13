import { Fragment, useMemo } from "react";
import { cn } from "@/lib/utils";

/**
 * Display-only SQL colouring. This is a lexer for highlighting, not a parser:
 * nothing in the UI decides anything from SQL text. Understanding SQL is the
 * API's job (sqlglot, in app/eye).
 */
type TokenKind = "destructive" | "keyword" | "string" | "number" | "comment" | "plain";

interface Token {
  kind: TokenKind;
  text: string;
}

const DESTRUCTIVE = new Set(["DELETE", "DROP", "TRUNCATE", "UPDATE", "ALTER", "CASCADE", "GRANT", "REVOKE"]);

const KEYWORDS = new Set([
  "SELECT", "FROM", "WHERE", "AND", "OR", "NOT", "IN", "IS", "NULL", "AS", "ON", "USING",
  "JOIN", "LEFT", "RIGHT", "INNER", "OUTER", "FULL", "CROSS", "GROUP", "BY", "ORDER", "HAVING",
  "LIMIT", "OFFSET", "INSERT", "INTO", "VALUES", "SET", "RETURNING", "WITH", "DISTINCT",
  "UNION", "ALL", "EXISTS", "BETWEEN", "LIKE", "ILIKE", "CASE", "WHEN", "THEN", "ELSE", "END",
  "CREATE", "TABLE", "INDEX", "OVER", "PARTITION", "ASC", "DESC", "TRUE", "FALSE", "BEGIN",
  "COMMIT", "ROLLBACK", "COUNT", "SUM", "MIN", "MAX", "AVG", "LOWER", "UPPER",
]);

const PATTERN =
  /(--[^\n]*|\/\*[\s\S]*?\*\/)|('(?:[^']|'')*'?)|("(?:[^"]|"")*"?)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_$]*)|(\s+|[\s\S])/g;

function tokenize(sql: string): Token[] {
  const tokens: Token[] = [];
  for (const match of sql.matchAll(PATTERN)) {
    const [text, comment, single, , number, word] = match;
    if (comment !== undefined) tokens.push({ kind: "comment", text });
    else if (single !== undefined) tokens.push({ kind: "string", text });
    else if (number !== undefined) tokens.push({ kind: "number", text });
    else if (word !== undefined) {
      const upper = word.toUpperCase();
      tokens.push({
        kind: DESTRUCTIVE.has(upper) ? "destructive" : KEYWORDS.has(upper) ? "keyword" : "plain",
        text,
      });
    } else tokens.push({ kind: "plain", text });
  }
  return tokens;
}

const TOKEN_CLASS: Record<TokenKind, string> = {
  destructive: "font-semibold text-danger",
  keyword: "text-sun-gold",
  string: "text-text-dim",
  number: "text-text-dim",
  comment: "italic text-text-dim/70",
  plain: "",
};

export interface SqlBlockProps {
  sql: string;
  /** Caption above the block, e.g. "Proposed statement". */
  label?: string;
  /** Cap the height and scroll inside (long statements on the freeze screen). */
  maxHeight?: number;
  className?: string;
}

/** SQL in mono, wrapped, with destructive keywords in the danger colour. */
export function SqlBlock({ sql, label, maxHeight, className }: SqlBlockProps) {
  const tokens = useMemo(() => tokenize(sql), [sql]);

  return (
    <figure className={cn("m-0 overflow-hidden rounded-card border border-line bg-bg-0", className)}>
      {label ? (
        <figcaption className="border-b border-line px-4 py-2 font-label text-sm font-medium uppercase tracking-[0.1em] text-text-dim">
          {label}
        </figcaption>
      ) : null}
      <pre
        className="m-0 overflow-y-auto whitespace-pre-wrap break-words px-4 py-3 font-mono text-sm text-text [overflow-wrap:anywhere]"
        style={maxHeight === undefined ? undefined : { maxHeight }}
      >
        <code>
          {tokens.map((token, index) =>
            token.kind === "plain" ? (
              <Fragment key={index}>{token.text}</Fragment>
            ) : (
              <span key={index} className={TOKEN_CLASS[token.kind]}>
                {token.text}
              </span>
            ),
          )}
        </code>
      </pre>
    </figure>
  );
}
