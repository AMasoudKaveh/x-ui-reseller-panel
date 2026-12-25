import { useLayoutEffect, useRef, type Dispatch, type SetStateAction } from "react";

export default function SelectAllCheckbox({
  rows, selectedIds, setSelectedIds, mobile = false,
}: {
  rows: ReadonlyArray<{ id: number }>;
  selectedIds: Set<number>;
  setSelectedIds: Dispatch<SetStateAction<Set<number>>>;
  mobile?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const selectedCount = rows.filter(row => selectedIds.has(row.id)).length;
  const allSelected = rows.length > 0 && selectedCount === rows.length;

  useLayoutEffect(() => {
    if (inputRef.current) inputRef.current.indeterminate = selectedCount > 0 && !allSelected;
  }, [selectedCount, allSelected]);

  if (mobile && !rows.length) return null;

  return (
    <label className={mobile ? "up-check mobile-select-all" : "up-check"}>
      <input
        ref={inputRef}
        type="checkbox"
        aria-label="Select all"
        disabled={!rows.length}
        checked={allSelected}
        onChange={event => {
          const checked = event.target.checked;
          setSelectedIds(current => {
            const next = new Set(current);
            for (const { id } of rows) {
              if (checked) next.add(id);
              else next.delete(id);
            }
            return next;
          });
        }}
      />
      <span aria-hidden="true" />
      {mobile && <strong>Select all</strong>}
    </label>
  );
}
