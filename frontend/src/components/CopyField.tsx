import { Check, Copy } from 'lucide-react';
import { useRef, useState } from 'react';

import { Button, TextField } from './ui';

/** Something to copy to another app */
export function CopyField({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false);
  const shell = useRef<HTMLDivElement>(null);

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
    } catch {
      // Browsers only offer that over HTTPS. This older way works without.
      shell.current?.querySelector('input')?.select();
      if (!document.execCommand('copy')) return;
    }
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div ref={shell} className="flex items-end gap-2">
      <TextField label={label} value={value} readOnly onFocus={(event) => event.target.select()} className="min-w-0 flex-1" />
      <Button look="plain" icon={copied ? Check : Copy} onClick={() => void copy()} className="w-28">
        {copied ? 'Copied' : 'Copy'}
      </Button>
    </div>
  );
}
