import { useLayoutEffect, useRef, type Dispatch, type SetStateAction } from "react";

export default function SelectAllCheckbox({
  rows, selectedIds, setSelectedIds,
}: {
  rows: ReadonlyArray<{ id: number }>;
  selectedIds: Set<number>;
  setSelectedIds: Dispatch<SetStateAction<Set<number>>>;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const selectedCount = rows.filter(row => selectedIds.has(row.id)).length;
  const allSelected = rows.length > 0 && selectedCount === rows.length;

  useLayoutEffect(() => {
    if (inputRef.current) inputRef.current.indeterminate = selectedCount > 0 && !allSelected;
  }, [selectedCount, allSelected]);

  return (
    <label className="up-select-all">
      <input
        ref={inputRef}
        type="checkbox"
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
      <span>Select all</span>
    </label>
  );
}
