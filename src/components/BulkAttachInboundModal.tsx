import { Search, Server, X } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";

export type BulkInboundOption = {
  id: number;
  label: string;
  detail?: string;
};

export default function BulkAttachInboundModal({
  open, count, inbounds, busy, onClose, onConfirm,
}: {
  open: boolean;
  count: number;
  inbounds: BulkInboundOption[];
  busy: boolean;
  onClose: () => void;
  onConfirm: (inboundIds: number[]) => void | Promise<void>;
}) {
  const titleId = useId();
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [query, setQuery] = useState("");
  useEffect(() => {
    if (open) {
      setSelected(new Set());
      setQuery("");
    }
  }, [open]);
  const shown = useMemo(() => inbounds.filter(item => `${item.label} ${item.detail || ""} ${item.id}`.toLowerCase().includes(query.toLowerCase())), [inbounds, query]);
  const selectedIds = inbounds.filter(item => selected.has(item.id)).map(item => item.id);
  if (!open) return null;

  return <div className="cu-backdrop bulk-inbound-backdrop" onMouseDown={event => { if (event.target === event.currentTarget && !busy) onClose(); }}>
    <section className="cu-modal bulk-inbound-modal" role="dialog" aria-modal="true" aria-labelledby={titleId}>
      <header className="cu-header">
        <div className="cu-header-icon"><Server size={22}/></div>
        <div><h2 id={titleId}>Add Inbound</h2><p><span>Selected items</span> · {count.toLocaleString()}</p></div>
        <button type="button" onClick={onClose} disabled={busy} aria-label="Close"><X/></button>
      </header>
      <div className="bulk-inbound-body">
        <p className="bulk-inbound-selection"><span>Selected inbounds</span> · {selectedIds.length.toLocaleString()}</p>
        <label className="cu-inbound-search"><Search size={18}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search inbounds" disabled={busy}/></label>
        <div className="cu-inbound-list">
          {shown.map(item => {
            const checked = selected.has(item.id);
            return <button
              type="button"
              key={item.id}
              className={`cu-inbound-item ${checked ? "selected" : ""}`}
              aria-pressed={checked}
              disabled={busy}
              onClick={() => setSelected(current => {
                const next = new Set(current);
                if (next.has(item.id)) next.delete(item.id);
                else next.add(item.id);
                return next;
              })}
            >
              <span className={`cu-check ${checked ? "checked" : ""}`} aria-hidden="true">{checked ? "✓" : ""}</span>
              <span className="cu-inbound-copy"><strong>{item.label}</strong><small>{item.detail || "Inbound"}</small></span>
              <span className="cu-inbound-id">#{item.id}</span>
            </button>;
          })}
          {!shown.length && <div className="bulk-inbound-empty">No inbounds found</div>}
        </div>
      </div>
      <footer className="cu-footer"><button type="button" className="cu-cancel" onClick={onClose} disabled={busy}>Cancel</button><button type="button" className="cu-submit" disabled={!selectedIds.length || !count || busy} onClick={() => void onConfirm(selectedIds)}>{busy ? "Applying…" : "Add Inbound"}</button></footer>
    </section>
  </div>;
}
