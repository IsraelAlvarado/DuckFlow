import QRCode from 'qrcode';
import type { LabelConfig, Reception } from './reception';

export type Translate = (key: string, params?: Record<string, string | number>) => string;

const ENTITIES: Record<string, string> = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = (value: unknown): string => String(value ?? '').replace(/[&<>"']/g, (c) => ENTITIES[c]);
const number = (value: number): string => value.toLocaleString(undefined, { maximumFractionDigits: 2 });

const STYLE = (cfg: LabelConfig): string => `
  @page { size: ${cfg.width_mm}mm ${cfg.height_mm}mm; margin: 0; }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; font-family: Arial, Helvetica, sans-serif; color: #000; }
  .label { width: ${cfg.width_mm}mm; height: ${cfg.height_mm}mm; padding: ${cfg.margin_mm}mm; overflow: hidden;
    page-break-after: always; break-after: page; display: flex; flex-direction: column; gap: 1.5mm; }
  .label:last-child { page-break-after: auto; break-after: auto; }
  .head { display: flex; justify-content: space-between; align-items: baseline; border-bottom: 0.4mm solid #000; padding-bottom: 1mm; }
  .brand { font-size: 8pt; font-weight: 700; letter-spacing: 0.5pt; }
  .count { font-size: 12pt; font-weight: 700; }
  .lot { font-size: 18pt; font-weight: 800; line-height: 1.1; overflow-wrap: anywhere; }
  .body { display: flex; gap: 2mm; flex: 1; min-height: 0; }
  dl { margin: 0; flex: 1; min-width: 0; display: grid; grid-template-columns: max-content 1fr; gap: 0.6mm 2mm; font-size: 8.5pt; align-content: start; }
  dt { font-weight: 700; } dd { margin: 0; overflow-wrap: anywhere; }
  .qr { width: 24mm; height: 24mm; align-self: flex-end; flex: none; }
`;

async function qr(text: string): Promise<string> {
  return QRCode.toDataURL(text, { margin: 0, width: 256, errorCorrectionLevel: 'M' });
}

export async function buildLabels(items: Reception[], cfg: LabelConfig, t: Translate, perContainer: boolean): Promise<string> {
  const labels: string[] = [];
  for (const item of items) {
    const total = perContainer ? item.containers : 1;
    const origin = [t(`reception.origin.${item.origin_type}`), item.origin_name].filter(Boolean).join(' - ');
    const source = [item.station && `${t('reception.station')} ${item.station}`, item.pond && `${t('reception.pond')} ${item.pond}`].filter(Boolean).join(' / ');
    const weight = `${number(item.weight)} ${item.unit}` + (item.unit === 'kg' ? '' : ` (${number(item.weight_kg)} kg)`);
    const arrival = item.received_at.replace('T', ' ');
    for (let n = 1; n <= total; n++) {
      const position = perContainer ? `${n}/${total}` : '';
      const code = cfg.qr ? await qr([item.lot, position].filter(Boolean).join('|')) : '';
      labels.push(`
        <section class="label">
          <div class="head"><span class="brand">ADIAN</span><span class="count">${esc(perContainer ? `${t(`reception.container.${item.container_type}`)} ${position}` : `${item.containers} ${t(`reception.container.${item.container_type}`)}`)}</span></div>
          <div class="lot">${esc(item.lot)}</div>
          <div class="body">
            <dl>
              <dt>${esc(t('reception.material'))}</dt><dd>${esc(item.material)}</dd>
              <dt>${esc(t('reception.origin'))}</dt><dd>${esc(origin)}</dd>
              <dt>${esc(t('reception.label.source'))}</dt><dd>${esc(source)}</dd>
              <dt>${esc(t('reception.weight'))}</dt><dd>${esc(weight)}</dd>
              <dt>${esc(t('reception.arrival'))}</dt><dd>${esc(arrival)}</dd>
            </dl>
            ${code ? `<img class="qr" alt="QR" src="${code}">` : ''}
          </div>
        </section>`);
    }
  }
  return `<!doctype html><html><head><meta charset="utf-8"><title>${esc(t('reception.labels'))}</title><style>${STYLE(cfg)}</style></head><body>${labels.join('')}</body></html>`;
}

export async function printLabels(items: Reception[], cfg: LabelConfig, t: Translate, perContainer: boolean): Promise<void> {
  const html = await buildLabels(items, cfg, t, perContainer);
  const frame = document.createElement('iframe');
  frame.setAttribute('aria-hidden', 'true');
  frame.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden';
  document.body.appendChild(frame);
  const doc = frame.contentWindow!.document;
  doc.open();
  doc.write(html);
  doc.close();
  const cleanup = () => frame.remove();
  frame.contentWindow!.addEventListener('afterprint', cleanup);
  setTimeout(cleanup, 120000);
  await new Promise((resolve) => setTimeout(resolve, 150));
  frame.contentWindow!.focus();
  frame.contentWindow!.print();
}
