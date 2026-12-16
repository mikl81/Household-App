import { useCallback, useState, type MouseEvent } from 'react';

/** A small hover tooltip that follows the pointer. */
export function useTooltip() {
  const [tip, setTip] = useState<{ x: number; y: number; text: string } | null>(null);
  const show = useCallback((e: MouseEvent, text: string) => setTip({ x: Math.min(window.innerWidth - 230, e.clientX + 12), y: e.clientY + 14, text }), []);
  const hide = useCallback(() => setTip(null), []);
  const node = tip ? (
    <div className="tip" style={{ display: 'block', left: tip.x, top: tip.y }}>
      {tip.text}
    </div>
  ) : null;
  return { show, hide, node };
}
