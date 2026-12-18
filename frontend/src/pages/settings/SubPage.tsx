import { ChevronLeft } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';

/** A page inside Settings, with the way back */
export function SubPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <>
      <Link to="/settings" className="-ml-1.5 inline-flex min-h-10 items-center font-bold text-berry">
        <ChevronLeft className="size-5" aria-hidden /> Settings
      </Link>
      <h1 className="mb-5 text-3xl">{title}</h1>
      {children}
    </>
  );
}
