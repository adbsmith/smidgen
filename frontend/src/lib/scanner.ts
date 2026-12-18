import { prepareZXingModule, readBarcodes, type ReaderOptions } from 'zxing-wasm/reader';
import wasmUrl from 'zxing-wasm/reader/zxing_reader.wasm?url';

// By default this reader is fetched from a public server. This copy comes with
// the app, so scanning works without the internet and nobody else hears of it.
prepareZXingModule({
  overrides: { locateFile: (path: string, prefix: string) => (path.endsWith('.wasm') ? wasmUrl : prefix + path) },
});

const PRODUCT_CODES: ReaderOptions = { formats: ['EAN13', 'EAN8', 'UPCA', 'UPCE'], maxNumberOfSymbols: 1 };

interface Detector {
  detect(picture: ImageBitmapSource): Promise<{ rawValue: string }[]>;
}

/**
 * The phone's own barcode reader, which copes better with blur and bad light.
 * Chrome on Android has it; Safari and Firefox don't.
 */
let detector: Detector | null = null;
if ('BarcodeDetector' in globalThis) {
  try {
    const { BarcodeDetector } = globalThis as unknown as { BarcodeDetector: new (options: { formats: string[] }) => Detector };
    detector = new BarcodeDetector({ formats: ['ean_13', 'ean_8', 'upc_a', 'upc_e'] });
  } catch {
    // It's there, but can't read these
  }
}

/** The number in a product's barcode, or null if none can be read in the picture */
export async function readProductCode(picture: ImageData | Blob): Promise<string | null> {
  if (detector) {
    try {
      const [found] = await detector.detect(picture);
      if (found?.rawValue) return found.rawValue;
    } catch {
      // Not every phone that says it can really can, so leave it at that
      detector = null;
    }
  }
  const [result] = await readBarcodes(picture, PRODUCT_CODES);
  return result?.text || null;
}
