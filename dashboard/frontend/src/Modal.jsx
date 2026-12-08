import { useEffect, useRef } from "react";

export function Modal({ title, onClose, children, wide = false }) {
  const closeRef = useRef(null);
  useEffect(() => {
    const prev = document.activeElement;
    closeRef.current?.focus();
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => { window.removeEventListener("keydown", onKey); prev?.focus?.(); };
  }, [onClose]);
  return (
    <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <section className={`modal px-frame ${wide ? "wide" : ""}`} role="dialog" aria-modal="true" aria-label={title}>
        <header className="modal-head">
          <h2>{title}</h2>
          <button ref={closeRef} className="px-btn small" onClick={onClose} aria-label="Tutup">X</button>
        </header>
        <div className="modal-body">{children}</div>
      </section>
    </div>
  );
}
