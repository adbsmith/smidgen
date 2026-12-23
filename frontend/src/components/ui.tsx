import { CircleAlert, LoaderCircle, type LucideIcon } from 'lucide-react';
import {
  useId, type ButtonHTMLAttributes, type ComponentProps, type InputHTMLAttributes, type ReactNode, type Ref,
  type SelectHTMLAttributes,
} from 'react';
import { Link } from 'react-router';

export const cx = (...names: (string | false | null | undefined)[]) => names.filter(Boolean).join(' ');

// --- Buttons ---

const BUTTON = {
  primary: 'bg-berry text-on-berry hover:bg-berry-deep',
  plain: 'border border-ink hover:bg-wash',
  quiet: 'text-berry hover:bg-berry-wash',
  danger: 'border border-over text-over hover:bg-over-wash',
};

const buttonClass = (look: keyof typeof BUTTON, extra?: string) =>
  cx(
    'inline-flex min-h-11 items-center justify-center gap-2 rounded-[3px] px-4 py-2 font-bold',
    'disabled:opacity-50', BUTTON[look], extra,
  );

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  look?: keyof typeof BUTTON;
  icon?: LucideIcon;
  /** Shows a spinner and can't be pressed again */
  busy?: boolean;
}

export function Button({ look = 'primary', icon: Icon, busy, className, children, disabled, ...rest }: ButtonProps) {
  return (
    <button type="button" {...rest} disabled={disabled || busy} className={buttonClass(look, className)}>
      {busy ? <LoaderCircle className="size-5 animate-spin" aria-hidden /> : Icon && <Icon className="size-5" aria-hidden />}
      {children}
    </button>
  );
}

export function ButtonLink({
  look = 'primary', icon: Icon, className, children, ...rest
}: ComponentProps<typeof Link> & { look?: keyof typeof BUTTON; icon?: LucideIcon }) {
  return (
    <Link {...rest} className={buttonClass(look, className)}>
      {Icon && <Icon className="size-5" aria-hidden />}
      {children}
    </Link>
  );
}

/** A button that's only an icon. The label is read out, and shows on hover. */
/** A link to another website */
export const External = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} target="_blank" rel="noreferrer" className="font-bold text-berry underline underline-offset-4">{children}</a>
);

export function IconButton({ icon: Icon, label, className, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & {
  icon: LucideIcon;
  label: string;
}) {
  return (
    <button
      type="button" aria-label={label} title={label} {...rest}
      className={cx('inline-flex size-11 shrink-0 items-center justify-center rounded-[3px] hover:bg-wash disabled:opacity-40', className)}
    >
      <Icon className="size-5" aria-hidden />
    </button>
  );
}

// --- Forms ---

/**
 * Puts the cursor in a field when its form opens, but not on a phone, where
 * the keyboard would cover what's there. Dialogs look for the data attribute.
 */
export const focusFirst = () =>
  window.matchMedia?.('(pointer: fine)').matches ? { autoFocus: true, 'data-focus-first': true } : {};

interface FieldProps {
  label: string;
  hint?: ReactNode;
  error?: string | null;
  className?: string;
}

function FieldShell({ label, hint, error, className, id, children }: FieldProps & { id: string; children: ReactNode }) {
  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1 block font-bold">{label}</label>
      {children}
      {hint && <p id={`${id}-hint`} className="mt-1 text-sm text-quiet">{hint}</p>}
      {error && <p id={`${id}-error`} className="mt-1 text-sm font-bold text-over">{error}</p>}
    </div>
  );
}

const describedBy = (id: string, { hint, error }: FieldProps) =>
  cx(hint ? `${id}-hint` : '', error ? `${id}-error` : '') || undefined;

interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  /** Shown at the end of the box */
  unit?: string;
  ref?: Ref<HTMLInputElement>;
}

/** A box on its own, for where one label covers two. Needs an aria-label. */
export function Input({ unit, autoFocus, className, ...rest }: InputProps) {
  return (
    <div className={cx('relative', className)}>
      <input {...rest} {...(autoFocus && focusFirst())} className={cx('field', unit && (unit.length > 2 ? 'pr-12' : 'pr-9'))} />
      {unit && <span aria-hidden className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-quiet">{unit}</span>}
    </div>
  );
}

export function TextField({ label, hint, error, className, ...rest }: FieldProps & InputProps) {
  const id = useId();
  return (
    <FieldShell {...{ label, hint, error, className, id }}>
      <Input {...rest} id={id} aria-invalid={!!error} aria-describedby={describedBy(id, { label, hint, error })} />
    </FieldShell>
  );
}

export function SelectField({ label, hint, error, className, children, ...rest }: FieldProps & SelectHTMLAttributes<HTMLSelectElement>) {
  const id = useId();
  return (
    <FieldShell {...{ label, hint, error, className, id }}>
      <select {...rest} id={id} aria-invalid={!!error} aria-describedby={describedBy(id, { label, hint, error })} className="field">
        {children}
      </select>
    </FieldShell>
  );
}

export function Checkbox({ label, hint, ...rest }: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: ReactNode }) {
  const id = useId();
  return (
    <div className="flex gap-3">
      <input
        {...rest} type="checkbox" id={id} aria-describedby={hint ? `${id}-hint` : undefined}
        className="mt-0.5 size-5 shrink-0 accent-berry"
      />
      <div>
        <label htmlFor={id} className="font-bold">{label}</label>
        {hint && <p id={`${id}-hint`} className="text-sm text-quiet">{hint}</p>}
      </div>
    </div>
  );
}

/** A few choices side by side, with one picked */
export function Choices<T extends string>({ label, options, value, onChange, className }: {
  label: string;
  options: readonly { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  className?: string;
}) {
  return (
    <div role="group" aria-label={label} className={cx('flex rounded-[3px] border border-ink', className)}>
      {options.map((option) => (
        <button
          key={option.value} type="button" aria-pressed={value === option.value} onClick={() => onChange(option.value)}
          className={cx(
            'min-h-10 flex-1 px-3 font-bold not-first:border-l not-first:border-ink',
            value === option.value ? 'bg-ink text-paper' : 'hover:bg-wash',
          )}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

// --- Messages ---

export function Loading({ what = 'Loading' }: { what?: string }) {
  return (
    <p role="status" className="flex items-center gap-2 py-8 text-quiet">
      <LoaderCircle className="size-5 animate-spin" aria-hidden /> {what}…
    </p>
  );
}

export function ErrorNote({ error, retry }: { error: unknown; retry?: () => void }) {
  if (!error) return null;
  return (
    <div role="alert" className="flex items-start gap-2 bg-over-wash p-3 text-over">
      <CircleAlert className="mt-0.5 size-5 shrink-0" aria-hidden />
      <div>
        <p className="font-bold">{error instanceof Error ? error.message : String(error)}</p>
        {retry && <button type="button" onClick={retry} className="mt-1 underline">Try again</button>}
      </div>
    </div>
  );
}

/** What a page says when there's nothing on it yet, and what to do about it */
export function Empty({ title, heading: Heading = 'p', children }: {
  title: string;
  /** h1 where it's the whole page */
  heading?: 'p' | 'h1';
  children?: ReactNode;
}) {
  return (
    <div className="rule-thin py-10">
      <Heading className="text-xl font-extrabold">{title}</Heading>
      {children && <div className="mt-2 max-w-prose space-y-4 text-quiet">{children}</div>}
    </div>
  );
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-3xl">{title}</h1>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </div>
  );
}
