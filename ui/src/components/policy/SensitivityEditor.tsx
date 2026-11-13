import { Plus, Trash } from "@phosphor-icons/react";
import { useId } from "react";
import { FieldMessage, inputClass, type ServerFieldError, UnitInput } from "@/components/policy/fields";
import { Button } from "@/components/ui/button";
import { type DraftCheck, DEFAULT_TABLE_KEY, MAX_SENSITIVITY_TABLES, type TableRow } from "@/lib/policy";

export interface SensitivityEditorProps {
  rows: TableRow[];
  check: DraftCheck;
  disabled: boolean;
  /** Server rejections by row id and part, and for the table set as a whole. */
  serverErrors: Record<string, { key?: ServerFieldError; value?: ServerFieldError }>;
  serverTablesError: ServerFieldError | null;
  onChange: (rows: TableRow[]) => void;
}

let nextRowId = 0;

/**
 * Sensitivity per table. "default" applies to tables with no row of their
 * own; it can be changed, not removed. Removing a table sends null, and the
 * server then shows whatever value applies to it (possibly a built-in one).
 */
export function SensitivityEditor({
  rows,
  check,
  disabled,
  serverErrors,
  serverTablesError,
  onChange,
}: SensitivityEditorProps) {
  const baseId = useId();
  const tablesErrorId = `${baseId}-tables`;
  const full = rows.length >= MAX_SENSITIVITY_TABLES;

  function update(id: string, patch: Partial<Pick<TableRow, "key" | "value">>) {
    onChange(rows.map((row) => (row.id === id ? { ...row, ...patch } : row)));
  }

  function add() {
    nextRowId += 1;
    onChange([...rows, { id: `new:${nextRowId}`, key: "", value: "", isNew: true }]);
  }

  return (
    <div className="flex flex-col gap-2 px-4 pb-3 pt-1">
      <ul className="m-0 flex list-none flex-col gap-2 p-0">
        {rows.map((row) => {
          const keyId = `${baseId}-${row.id}-key`;
          const valueId = `${baseId}-${row.id}-value`;
          const errorId = `${baseId}-${row.id}-error`;
          const local = check.rowErrors[row.id];
          const server = serverErrors[row.id];
          const keyInvalid = local?.key !== undefined || server?.key !== undefined;
          const valueInvalid = local?.value !== undefined || server?.value !== undefined;
          const isDefault = row.key === DEFAULT_TABLE_KEY && !row.isNew;
          return (
            <li key={row.id} className="flex flex-col gap-1">
              <div className="grid grid-cols-[minmax(0,1fr)_88px_32px] items-center gap-2">
                {row.isNew ? (
                  <input
                    id={keyId}
                    type="text"
                    value={row.key}
                    placeholder="table_name"
                    autoComplete="off"
                    spellCheck={false}
                    aria-label="New table name"
                    aria-invalid={keyInvalid}
                    aria-describedby={keyInvalid ? errorId : undefined}
                    disabled={disabled}
                    onChange={(event) => update(row.id, { key: event.target.value })}
                    className={inputClass(keyInvalid)}
                  />
                ) : (
                  <label htmlFor={valueId} className="min-w-0 truncate font-mono text-sm text-text" title={row.key}>
                    {row.key}
                    {isDefault ? <span className="ml-2 font-sans text-text-dim">other tables</span> : null}
                  </label>
                )}
                <UnitInput
                  id={valueId}
                  value={row.value}
                  invalid={valueInvalid}
                  describedBy={valueInvalid ? errorId : undefined}
                  ariaLabel={row.isNew ? `Sensitivity of ${row.key || "the new table"}` : undefined}
                  disabled={disabled}
                  onChange={(value) => update(row.id, { value })}
                />
                {isDefault ? (
                  <span aria-hidden="true" />
                ) : (
                  <Button
                    size="sm"
                    variant="ghost"
                    className="w-8 px-0"
                    disabled={disabled}
                    aria-label={`Remove ${row.key || "this table"}`}
                    title="Remove this table's sensitivity"
                    onClick={() => onChange(rows.filter((candidate) => candidate.id !== row.id))}
                  >
                    <Trash size={16} aria-hidden="true" />
                  </Button>
                )}
              </div>
              {keyInvalid || valueInvalid ? (
                <FieldMessage id={errorId} server={server?.key ?? server?.value ?? null}>
                  {[local?.key, local?.value].filter(Boolean).join(" ")}
                </FieldMessage>
              ) : null}
            </li>
          );
        })}
      </ul>
      <div className="flex items-center gap-3 border-t border-line pt-2">
        <Button size="sm" disabled={disabled || full} onClick={add}>
          <Plus size={14} weight="bold" aria-hidden="true" />
          Add table
        </Button>
        <span className="text-sm text-text-dim">
          {rows.length} of {MAX_SENSITIVITY_TABLES} tables
        </span>
      </div>
      {check.tablesError !== null || serverTablesError !== null ? (
        <FieldMessage id={tablesErrorId} server={serverTablesError}>
          {check.tablesError}
        </FieldMessage>
      ) : null}
    </div>
  );
}
