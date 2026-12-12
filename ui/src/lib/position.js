// Both menus and hints need to clear the sticky header and scrollable panels.
export function position(node, { anchor, matchWidth = false }) {
  const gap = 6;
  const edge = 10;

  function place() {
    const rect = anchor.getBoundingClientRect();
    const width = document.documentElement.clientWidth;
    const header = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--strip-h')) || 0;
    if (matchWidth) node.style.width = Math.min(rect.width, width - 2 * edge) + 'px';
    const below = window.innerHeight - rect.bottom - gap - edge;
    const above = rect.top - header - gap - edge;
    const up = below < Math.min(node.scrollHeight + 2, 320) && above > below;
    node.style.maxHeight = Math.max(0, Math.min(320, up ? above : below)) + 'px';
    const left = matchWidth ? rect.left : rect.left + (rect.width - node.offsetWidth) / 2;
    node.style.left = Math.max(edge, Math.min(left, width - node.offsetWidth - edge)) + 'px';
    node.style.top = (up ? rect.top - gap - node.offsetHeight : rect.bottom + gap) + 'px';
    node.style.visibility = rect.bottom <= header || rect.top >= window.innerHeight ? 'hidden' : 'visible';
  }

  if (node.popover === 'manual') node.showPopover?.();
  place();
  const observer = new ResizeObserver(place);
  observer.observe(anchor);
  observer.observe(node);
  window.addEventListener('scroll', place, true);
  window.addEventListener('resize', place);
  return {
    destroy() {
      observer.disconnect();
      window.removeEventListener('scroll', place, true);
      window.removeEventListener('resize', place);
    }
  };
}
