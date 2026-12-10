import { DownloadIcon } from './icons.jsx';
import { useT } from './i18n.js';

/**
 * CSV export for the panels that show a list.
 *
 * The rows are read from the rendered table, not from the data behind it: by
 * the time a table is on screen it is already filtered, sorted and formatted
 * in the reader's language, and reading it back means the file and the screen
 * cannot disagree.
 *
 * Liste gosteren paneller icin CSV disa aktarimi.
 *
 * Satirlar arkadaki veriden degil, cizilmis tablodan okunuyor: tablo ekrana
 * geldiginde zaten suzulmus, siralanmis ve okuyanin dilinde bicimlenmis
 * oluyor; geri okumak da dosyayla ekranin birbirini tutmamasini imkansiz
 * kiliyor.
 */

function escapeField(text) {
  return `"${text.replace(/"/g, '""')}"`;
}

// A cell can hold several pieces side by side -- an amount and its percent,
// a symbol and its badge -- with no whitespace between them in the markup.
// Read whole they would run together as "-4.000-1,18%", so the pieces are
// read one by one and joined with a space.
// Bir hucre yan yana birkac parca tutabiliyor -- bir tutar ve yuzdesi, bir
// sembol ve rozeti -- ve aralarinda bosluk olmuyor. Butun olarak okununca
// "-4.000-1,18%" gibi birbirine giriyorlar; bu yuzden parcalar tek tek
// okunup araya bosluk konuyor.
function cellText(cell) {
  const parts = [...cell.childNodes]
    .map((node) => (node.innerText ?? node.textContent ?? '').trim())
    .filter(Boolean);
  return parts.join(' ').replace(/\s+/g, ' ');
}

export function tableToCsv(table, separator) {
  const lines = [];
  for (const row of table.querySelectorAll('tr')) {
    const cells = [...row.querySelectorAll('th, td')];
    if (cells.length === 0) continue;
    // A cell spanning several columns -- a totals row, say -- is followed by
    // that many empty fields, so every row lines up under the same headers.
    // Birkac kolona yayilan hucrenin -- ornegin toplam satirinin -- ardina o
    // kadar bos alan konuyor; boylece her satir ayni basliklarin altina
    // denk geliyor.
    const fields = cells.flatMap((c) => [
      escapeField(cellText(c)),
      ...Array(Math.max(0, (c.colSpan || 1) - 1)).fill('""'),
    ]);
    lines.push(fields.join(separator));
  }
  return lines.join('\r\n');
}

// Turkish letters out of the file name, so the download lands with the same
// name on every system.
// Dosya adindan Turkce harfler cikiyor; indirme her sistemde ayni adla dussun.
const ASCII = { ç: 'c', ğ: 'g', ı: 'i', ö: 'o', ş: 's', ü: 'u' };

// The local date, not toISOString()'s: after midnight in Istanbul that is
// still the previous day in UTC, and the file would be dated yesterday.
// Yerel tarih, toISOString()'inki degil: Istanbul'da gece yarisi gectikten
// sonra UTC hala bir onceki gunde oluyor ve dosyaya dunun tarihi dusuyor.
function today() {
  const now = new Date();
  const pad = (n) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

function fileName(name) {
  const slug = name
    .toLowerCase()
    .replace(/[çğıöşü]/g, (c) => ASCII[c])
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '');
  return `${slug}-${today()}.csv`;
}

export function downloadCsv(name, text) {
  // The BOM is what makes Excel read the file as UTF-8 rather than as the
  // system codepage, where the Turkish letters arrive broken.
  // BOM, Excel'in dosyayi sistem kod sayfasi yerine UTF-8 okumasini saglayan
  // sey; olmazsa Turkce harfler bozuk geliyor.
  const blob = new Blob([`\ufeff${text}`], { type: 'text/csv;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = fileName(name);
  link.click();
  URL.revokeObjectURL(url);
}

function CsvButton({ tableRef, name }) {
  const t = useT();
  return (
    <button
      className="stc-icon-btn"
      title={t.csvTitle}
      aria-label={t.csvTitle}
      onClick={() => {
        const table = tableRef.current;
        if (table) downloadCsv(name, tableToCsv(table, t.csvSeparator));
      }}
    >
      <DownloadIcon />
    </button>
  );
}

export default CsvButton;
