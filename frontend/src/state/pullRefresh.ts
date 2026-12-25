export interface PullOptions {
  threshold: number;
  pull: string;
  release: string;
  onRefresh?: () => void;
}

function scrolledAncestor(start: EventTarget | null): boolean {
  let el = start instanceof Element ? start : null;
  while (el && el !== document.documentElement) {
    const style = getComputedStyle(el);
    const scrollable = /(auto|scroll)/.test(style.overflowY) && el.scrollHeight > el.clientHeight;
    if (scrollable && el.scrollTop > 0) return true;
    el = el.parentElement;
  }
  return false;
}

export function pullRefresh(node: HTMLElement, initial: PullOptions) {
  let options = initial;
  let startY = 0;
  let startX = 0;
  let active = false;
  let distance = 0;

  const bar = document.createElement('div');
  bar.className = 'pull-indicator no-print';
  bar.setAttribute('aria-hidden', 'true');
  node.appendChild(bar);

  function show(value: number): void {
    distance = value;
    bar.style.transform = `translateY(${Math.min(value, options.threshold * 1.5) - 100}%)`;
    bar.style.opacity = String(Math.min(value / options.threshold, 1));
    bar.textContent = value >= options.threshold ? options.release : options.pull;
  }

  function reset(): void {
    active = false;
    show(0);
  }

  function onStart(e: TouchEvent): void {
    const touch = e.touches[0];
    active = options.threshold > 0 && e.touches.length === 1 && !scrolledAncestor(e.target) && !(e.target as Element).closest('canvas, textarea, input, select');
    startY = touch.clientY;
    startX = touch.clientX;
    distance = 0;
  }

  function onMove(e: TouchEvent): void {
    if (!active) return;
    const touch = e.touches[0];
    const dy = touch.clientY - startY;
    if (dy <= 0 || Math.abs(touch.clientX - startX) > dy) return reset();
    if (scrolledAncestor(e.target)) return reset();
    show(dy * 0.5);
  }

  function onEnd(): void {
    const fire = active && distance >= options.threshold;
    reset();
    if (fire) (options.onRefresh ?? (() => location.reload()))();
  }

  node.addEventListener('touchstart', onStart, { passive: true });
  node.addEventListener('touchmove', onMove, { passive: true });
  node.addEventListener('touchend', onEnd);
  node.addEventListener('touchcancel', reset);

  return {
    update(next: PullOptions) { options = next; },
    destroy() {
      node.removeEventListener('touchstart', onStart);
      node.removeEventListener('touchmove', onMove);
      node.removeEventListener('touchend', onEnd);
      node.removeEventListener('touchcancel', reset);
      bar.remove();
    },
  };
}
