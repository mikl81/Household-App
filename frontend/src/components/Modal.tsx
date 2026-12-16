import { useEffect, useRef, type ReactNode } from 'react';

interface Props {
  onClose: () => void;
  /** Changes when the content changes, so focus moves into the new content. */
  contentKey: string;
  children: ReactNode;
}

export function Modal({ onClose, contentKey, children }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const returnFocus = useRef<Element | null>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  // Runs once per opening: listen for Escape, and give focus back when the modal closes.
  useEffect(() => {
    returnFocus.current = document.activeElement;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && closeRef.current();
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      (returnFocus.current as HTMLElement | null)?.focus?.();
    };
  }, []);

  useEffect(() => {
    ref.current?.scrollTo(0, 0);
    ref.current?.querySelector<HTMLElement>('input:not([type=checkbox]), button')?.focus();
  }, [contentKey]);

  return (
    <div className="ov on" role="dialog" aria-modal="true" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" ref={ref}>
        {children}
      </div>
    </div>
  );
}
