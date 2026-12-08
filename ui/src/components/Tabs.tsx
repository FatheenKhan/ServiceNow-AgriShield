import { useId, type ReactNode } from "react";

export interface TabDef {
  id: string;
  label: ReactNode;
  content: ReactNode;
}

// Tablist built on `focusgroup="tablist"` (arrow keys, roles) with selection following focus.
// Panels are rendered with `hidden` so the initial state is correct before any script runs.
export function Tabs({ label, tabs, selected, onSelect }: { label: string; tabs: TabDef[]; selected: string; onSelect: (id: string) => void }) {
  const base = useId();
  const tablist = { focusgroup: "tablist nomemory" } as Record<string, string>;
  return (
    <div className="tabs">
      <div className="tablist" aria-label={label} {...tablist}>
        {tabs.map((tab) => {
          const isSelected = tab.id === selected;
          const start = isSelected ? ({ focusgroupstart: "" } as Record<string, string>) : {};
          return (
            <button
              key={tab.id}
              type="button"
              id={`${base}-${tab.id}-tab`}
              aria-selected={isSelected}
              onFocus={() => onSelect(tab.id)}
              onClick={() => onSelect(tab.id)}
              {...start}
            >
              {tab.label}
            </button>
          );
        })}
      </div>
      <div className="tabpanels">
        {tabs.map((tab) => {
          const isSelected = tab.id === selected;
          return (
            <div key={tab.id} role="tabpanel" aria-labelledby={`${base}-${tab.id}-tab`} hidden={!isSelected} tabIndex={isSelected ? 0 : undefined}>
              <div className="tabpanel-body">{tab.content}</div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
