import { useEffect, useId, useRef, type ReactNode } from "react";

// Native modal <dialog>: the browser provides focus containment, Esc, inert page and
// focus return. Cancel (the safe action) gets initial focus.
export function ConfirmDialog({ open, title, children, confirmLabel, onClose }: {
  open: boolean;
  title: string;
  children: ReactNode;
  confirmLabel: string;
  onClose: (confirmed: boolean) => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      aria-labelledby={titleId}
      onClose={() => {
        const dialog = ref.current!;
        const confirmed = dialog.returnValue === "confirm";
        dialog.returnValue = "";
        onClose(confirmed);
      }}
    >
      <h1 id={titleId}>{title}</h1>
      <div className="dialog-body">{children}</div>
      <form method="dialog" className="dialog-actions">
        <button value="cancel" className="button" autoFocus>
          Cancel
        </button>
        <button value="confirm" className="button danger">
          {confirmLabel}
        </button>
      </form>
    </dialog>
  );
}
