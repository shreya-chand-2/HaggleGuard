import type { InvoiceData } from '../api/types';

function isAsciiOnly(text: string): boolean {
  return /^[\x20-\x7E]*$/.test(text);
}

function toPdfAsciiFallback(text: string): string {
  return text.replace(/₹/g, 'Rs. ').replace(/–|—/g, '-').replace(/[^\x20-\x7E]/g, '').trim();
}

function formatPdfMoney(paise: number): string {
  const rupees = paise / 100;
  const formatted = rupees.toLocaleString('en-IN', {
    minimumFractionDigits: paise % 100 === 0 ? 0 : 2,
    maximumFractionDigits: 2,
  });
  return `Rs. ${formatted}`;
}

function renderTextToPng(text: string, fontSizePx = 22): { dataUrl: string; widthPt: number; heightPt: number } | null {
  if (typeof document === 'undefined') return null;
  const canvas = document.createElement('canvas');
  const ctx = canvas.getContext('2d');
  if (!ctx) return null;

  const font = `${fontSizePx}px system-ui, -apple-system, 'Noto Sans Devanagari', 'Segoe UI', Roboto, sans-serif`;
  ctx.font = font;
  const metrics = ctx.measureText(text);
  const width = Math.max(20, Math.ceil(metrics.width + 12));
  const height = Math.ceil(fontSizePx * 1.6);

  canvas.width = width;
  canvas.height = height;
  ctx.font = font;
  ctx.fillStyle = '#000000';
  ctx.textBaseline = 'middle';
  ctx.fillText(text, 2, height / 2);

  return {
    dataUrl: canvas.toDataURL('image/png'),
    widthPt: width * 0.5,
    heightPt: height * 0.5,
  };
}

export async function downloadInvoicePdf(invoice: InvoiceData): Promise<string> {
  const { jsPDF } = await import('jspdf');
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  const filename = `haggleguard-invoice-${invoice.invoice_number}.pdf`;

  let y = 50;
  const left = 44;

  doc.setFontSize(18);
  doc.text('HaggleGuard Demo Invoice', left, y);
  y += 22;

  doc.setFontSize(10);
  doc.text(`Invoice #: ${invoice.invoice_number}`, left, y);
  doc.text(`Date: ${invoice.issued_date}`, 380, y);
  y += 24;

  doc.setFontSize(11);
  doc.text(`Seller: ${toPdfAsciiFallback(invoice.seller.name)} (${toPdfAsciiFallback(invoice.seller.note)})`, left, y);
  y += 18;

  // Buyer name: plain text for ASCII, canvas-rendered PNG via addImage for Devanagari / non-ASCII.
  if (isAsciiOnly(invoice.buyer.name)) {
    doc.text(`Buyer: ${invoice.buyer.name}`, left, y);
  } else {
    doc.text('Buyer:', left, y);
    const img = renderTextToPng(invoice.buyer.name, 22);
    if (img) {
      doc.addImage(img.dataUrl, 'PNG', left + 40, y - img.heightPt + 4, img.widthPt, img.heightPt);
    } else {
      doc.text(toPdfAsciiFallback(invoice.buyer.name), left + 40, y);
    }
  }
  y += 16;

  if (invoice.buyer.note) {
    doc.setFontSize(10);
    if (isAsciiOnly(invoice.buyer.note)) {
      doc.text(`Note: ${invoice.buyer.note}`, left, y);
    } else {
      doc.text('Note:', left, y);
      const noteImg = renderTextToPng(invoice.buyer.note, 20);
      if (noteImg) {
        doc.addImage(noteImg.dataUrl, 'PNG', left + 34, y - noteImg.heightPt + 4, noteImg.widthPt, noteImg.heightPt);
      } else {
        doc.text(toPdfAsciiFallback(invoice.buyer.note), left + 34, y);
      }
    }
    y += 16;
  }

  doc.setFontSize(10);
  doc.text(`Reference: Session ${invoice.reference.session_id_short} | Rounds: ${invoice.reference.rounds}`, left, y);
  y += 24;

  doc.setDrawColor(180);
  doc.line(left, y, 550, y);
  y += 16;

  doc.setFontSize(10);
  doc.text('Item', left, y);
  doc.text('Qty', 250, y);
  doc.text('Original', 290, y);
  doc.text('Negotiated', 360, y);
  doc.text('Discount', 435, y);
  doc.text('Line Total', 495, y);
  y += 10;
  doc.line(left, y, 550, y);
  y += 16;

  for (const item of invoice.items) {
    doc.text(toPdfAsciiFallback(item.product_name).slice(0, 34), left, y);
    doc.text(String(item.quantity), 255, y);
    doc.text(formatPdfMoney(item.original_unit_price_paise), 290, y);
    doc.text(formatPdfMoney(item.negotiated_unit_price_paise), 360, y);
    doc.text(`${item.discount_percent.toFixed(2)}%`, 435, y);
    doc.text(formatPdfMoney(item.line_total_paise), 495, y);
    y += 18;
  }

  y += 8;
  doc.line(left, y, 550, y);
  y += 20;

  doc.text(`Subtotal (list): ${formatPdfMoney(invoice.subtotal_list_paise)}`, left, y);
  y += 16;
  doc.text(`Total discount: -${formatPdfMoney(invoice.total_discount_paise)}`, left, y);
  y += 16;
  doc.text(
    `You saved: ${formatPdfMoney(invoice.you_saved_paise)} (${invoice.you_saved_percent.toFixed(2)}%)`,
    left,
    y
  );
  y += 16;
  doc.text(`Tax: ${toPdfAsciiFallback(invoice.tax.label)}`, left, y);
  if (invoice.tax.tax_amount_paise > 0) {
    y += 14;
    doc.text(`Tax amount: ${formatPdfMoney(invoice.tax.tax_amount_paise)}`, left, y);
  }
  y += 18;
  doc.setFontSize(12);
  doc.text(`Total payable: ${formatPdfMoney(invoice.tax.grand_total_paise)}`, left, y);
  y += 26;

  doc.setFontSize(8);
  doc.text(`SHA-256: ${invoice.content_hash}`, left, y);
  y += 18;
  doc.text(toPdfAsciiFallback(invoice.footer), left, y);

  doc.save(filename);
  return filename;
}
