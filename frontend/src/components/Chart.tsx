import { useEffect, useId, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react';

import { niceTicks, type Point } from '../lib/chart';

const HEIGHT = 180;
const TOP = 12;
const BOTTOM = 24;
const WIDEST_BAR = 24;

/** The width an element has, kept up to date */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width));
    observer.observe(ref.current!);
    return () => observer.disconnect();
  }, []);
  return { ref, width };
}

/**
 * One measurement over time, as bars from zero or as a line.
 *
 * The exact numbers show when pointing at the chart or moving through it with
 * the arrow keys, and all of them are in the table underneath.
 */
export function Chart({ title, points, kind, format, target, children }: {
  title: string;
  points: Point[];
  kind: 'bars' | 'line';
  /** Writes a value with its unit */
  format: (value: number) => string;
  /** A line to compare with */
  target?: { name: string; value: number } | null;
  /** Shown beside the title */
  children?: ReactNode;
}) {
  const { ref, width } = useWidth();
  const [active, setActive] = useState<number | null>(null);
  const id = useId();

  const values = points.map((point) => point.value).filter((value) => value !== null);
  const highest = Math.max(...values, target?.value ?? 0);
  // Bars have to start at zero for their lengths to compare; a line doesn't
  const lowest = kind === 'bars' ? 0 : Math.min(...values);
  const margin = kind === 'line' ? Math.max((highest - lowest) * 0.1, 0.5) : 0;
  const ticks = niceTicks(lowest - margin, highest + margin);
  const [bottom, top] = [ticks[0]!, ticks.at(-1)!];
  const decimals = ticks.some((tick) => !Number.isInteger(tick)) ? 1 : 0;
  const tickText = (tick: number) =>
    new Intl.NumberFormat('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals === 0 ? 0 : 2 }).format(tick);

  const left = Math.max(...ticks.map((tick) => tickText(tick).length)) * 7.5 + 10;
  const slot = Math.max(0, width - left) / points.length;
  const x = (index: number) => left + slot * (index + 0.5);
  const y = (value: number) => TOP + (1 - (value - bottom) / (top - bottom)) * (HEIGHT - TOP - BOTTOM);
  const barWidth = Math.max(1, Math.min(WIDEST_BAR, slot - Math.max(2, slot * 0.2)));
  // As many dates as fit, counted back from the latest
  const every = Math.max(1, Math.ceil(64 / slot));
  const shown = active !== null ? points[active] : undefined;
  const hasFood = points.some((item) => item.food !== undefined);

  function point(event: PointerEvent) {
    const offset = event.clientX - ref.current!.getBoundingClientRect().left - left;
    setActive(offset < 0 ? null : Math.min(points.length - 1, Math.floor(offset / slot)));
  }

  function move(event: KeyboardEvent) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step) return;
    event.preventDefault();
    setActive((current) => Math.min(points.length - 1, Math.max(0, (current ?? points.length) + step)));
  }

  return (
    <section aria-labelledby={id} className="rule-medium pt-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h2 id={id} className="text-xl">{title}</h2>
        {children}
      </div>
      {target && (
        <p className="mt-1 flex items-center justify-end gap-2 text-sm text-quiet">
          <svg aria-hidden width="22" height="2" className="text-quiet"><line x2="22" y1="1" y2="1" stroke="currentColor" strokeWidth="1.5" strokeDasharray="6 4" /></svg>
          {target.name} {format(target.value)}
        </p>
      )}
      <div
        ref={ref} role="group" aria-label={`${title} chart. Use the left and right arrow keys to read it.`} tabIndex={0}
        onKeyDown={move} onPointerMove={point} onPointerDown={point} onBlur={() => setActive(null)}
        // After a tap, the number stays until the next tap somewhere else
        onPointerLeave={(event) => { if (event.pointerType === 'mouse') setActive(null); }}
        className="relative mt-1 touch-pan-y"
      >
        <svg width={width} height={HEIGHT} aria-hidden className="block">
          {width > 0 && (
            <>
              {ticks.map((tick) => (
                <g key={tick}>
                  <line x1={left} x2={width} y1={y(tick)} y2={y(tick)} className={tick === bottom && kind === 'bars' ? 'stroke-ink' : 'stroke-hairline'} />
                  <text x={left - 8} y={y(tick)} dy="0.35em" textAnchor="end" className="fill-quiet text-xs">{tickText(tick)}</text>
                </g>
              ))}
              {points.map(({ tick }, index) => (points.length - 1 - index) % every === 0 && (
                <text
                  key={index} x={Math.min(x(index), width - (tick.length * 6.5) / 2)} y={HEIGHT - 6} textAnchor="middle"
                  className="fill-quiet text-xs"
                >
                  {tick}
                </text>
              ))}
              {active !== null && <line x1={x(active)} x2={x(active)} y1={TOP} y2={HEIGHT - BOTTOM} className="stroke-quiet" />}
              {kind === 'bars' ? points.map(({ value, food }, index) => value !== null && value > 0 && (
                <g key={index} className={index === active ? 'fill-ink' : 'fill-berry'}>
                  {/* Lighter where it came from supplements */}
                  <path d={barPath(x(index) - barWidth / 2, y(value), barWidth, y(0))} className={food === undefined ? undefined : 'opacity-35'} />
                  {food !== undefined && food > 0 && (
                    <rect x={x(index) - barWidth / 2} width={barWidth} y={y(food)} height={y(0) - y(food)} />
                  )}
                </g>
              )) : <Line points={points} x={x} y={y} active={active} dots={slot >= 14} />}
              {target && (
                // The paper-colored line under it keeps the dashes visible where they cross a bar
                <g>
                  <line x1={left} x2={width} y1={y(target.value)} y2={y(target.value)} strokeWidth="4" className="stroke-paper" />
                  <line x1={left} x2={width} y1={y(target.value)} y2={y(target.value)} strokeWidth="1.5" strokeDasharray="6 4" className="stroke-quiet" />
                </g>
              )}
            </>
          )}
        </svg>
        {shown && (
          <div
            className="pointer-events-none absolute top-0 z-1 max-w-48 border border-ink bg-paper px-2.5 py-1.5 text-sm"
            style={x(active!) > width / 2 ? { right: width - x(active!) + 10 } : { left: x(active!) + 10 }}
          >
            <p className="text-base font-extrabold">{shown.value === null ? 'Nothing recorded' : format(shown.value)}</p>
            {shown.food !== undefined && <p>{format(shown.food)} from food</p>}
            <p className="text-quiet">{shown.label}</p>
            {shown.note && <p className="text-quiet">{shown.note}</p>}
          </div>
        )}
        <p aria-live="polite" className="sr-only">
          {shown && `${shown.label}: ${shown.value === null ? 'nothing recorded' : format(shown.value)}`}
          {shown?.food !== undefined && `, ${format(shown.food)} from food`}
        </p>
      </div>
      <details className="mt-1">
        <summary className="inline-flex min-h-10 items-center text-sm font-bold text-berry">Show the numbers</summary>
        <div className="max-h-80 overflow-y-auto">
          <table className="w-full max-w-md text-sm">
            <tbody>
              {points.toReversed().map(({ label, value, food }) => value !== null && (
                <tr key={label} className="rule-thin">
                  <th scope="row" className="py-1 text-left font-normal">{label}</th>
                  {hasFood && <td className="py-1 text-right text-quiet">{food !== undefined && `${format(food)} from food`}</td>}
                  <td className="py-1 text-right font-bold">{format(value)}</td>
                </tr>
              ))}
              {target && (
                <tr className="rule-thin">
                  <th scope="row" colSpan={hasFood ? 2 : 1} className="py-1 text-left font-normal">{target.name}</th>
                  <td className="py-1 text-right font-bold">{format(target.value)}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </details>
    </section>
  );
}

/** A bar with slightly rounded corners at the top, standing flat on the axis */
function barPath(left: number, top: number, width: number, base: number): string {
  const radius = Math.min(3, width / 2, Math.abs(base - top));
  return `M${left} ${base}V${top + radius}Q${left} ${top} ${left + radius} ${top}`
    + `H${left + width - radius}Q${left + width} ${top} ${left + width} ${top + radius}V${base}Z`;
}

/** Connects the readings there are, with a dot for each unless they'd run together */
function Line({ points, x, y, active, dots }: {
  points: Point[];
  x: (index: number) => number;
  y: (value: number) => number;
  active: number | null;
  dots: boolean;
}) {
  const known = points.flatMap(({ value }, index) => (value === null ? [] : [{ index, value }]));
  const last = known.at(-1);
  return (
    <>
      <polyline
        points={known.map(({ index, value }) => `${x(index)},${y(value)}`).join(' ')} fill="none" strokeWidth="2"
        strokeLinejoin="round" strokeLinecap="round" className="stroke-berry"
      />
      {known.filter(({ index }) => dots || index === active || index === last?.index || known.length < 3).map(({ index, value }) => (
        <circle key={index} cx={x(index)} cy={y(value)} r="5" strokeWidth="2" className={`stroke-paper ${index === active ? 'fill-ink' : 'fill-berry'}`} />
      ))}
    </>
  );
}
