import { BookOpen, ChartColumn, ChefHat, Salad, Settings as Gear } from 'lucide-react';
import { useEffect } from 'react';
import { Link, Outlet, useLocation, useNavigate } from 'react-router';

import { useAppleHealthNews, useLoadFoods, useMealNews, useSession, useWaitingMeals } from '../api';
import { cx } from './ui';

const PAGES = [
  { to: '/', label: 'Diary', icon: BookOpen },
  { to: '/recipes', label: 'Recipes', icon: ChefHat },
  { to: '/foods', label: 'Foods', icon: Salad },
  { to: '/trends', label: 'Trends', icon: ChartColumn },
  { to: '/settings', label: 'Settings', icon: Gear },
];

export function Layout() {
  const { pathname } = useLocation();
  useAppleHealthNews();
  useNewMeal();
  // A day's page is part of the diary, though its address doesn't start the same way
  const isCurrent = (to: string) => (to === '/' ? pathname === '/' || pathname.startsWith('/day/') : pathname.startsWith(to));

  return (
    <div className="flex min-h-dvh flex-col">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-10 focus:bg-paper focus:p-3">Skip to the page</a>
      <header className="sticky top-0 z-10 hidden border-b border-ink bg-paper lg:block">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6">
          <span className="text-lg font-black">Smidgen</span>
          <nav aria-label="Pages" className="-mr-3 flex">
            {PAGES.map(({ to, label }) => (
              <Link
                key={to} to={to} aria-current={isCurrent(to) ? 'page' : undefined}
                className={cx('border-b-4 px-3 pt-4 pb-3 font-bold', isCurrent(to) ? 'border-ink' : 'border-transparent hover:border-hairline')}
              >
                {label}
              </Link>
            ))}
          </nav>
        </div>
      </header>

      <main id="main" className="mx-auto w-full max-w-5xl flex-1 px-4 pt-[max(0.75rem,env(safe-area-inset-top))] pb-24 sm:px-6 lg:pt-8 lg:pb-16">
        <FoodsNotice />
        <Outlet />
      </main>

      <nav aria-label="Pages" className="fixed inset-x-0 bottom-0 z-10 border-t border-ink bg-paper pb-[env(safe-area-inset-bottom)] lg:hidden">
        <ul className="mx-auto flex max-w-lg">
          {PAGES.map(({ to, label, icon: Icon }) => (
            <li key={to} className="flex-1">
              <Link
                to={to} aria-current={isCurrent(to) ? 'page' : undefined}
                className={cx(
                  '-mt-px flex min-h-14 flex-col items-center justify-center gap-0.5 border-t-4 pb-1 text-xs',
                  isCurrent(to) ? 'border-ink font-extrabold' : 'border-transparent text-quiet',
                )}
              >
                <Icon className="size-5" aria-hidden /> {label}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
    </div>
  );
}

/** Opens a meal that someone just photographed or described, with Siri or the Action button */
function useNewMeal() {
  const navigate = useNavigate();
  useMealNews();
  const id = useWaitingMeals().data?.waiting.find((meal) => meal.fresh)?.id;
  useEffect(() => {
    if (id) void navigate(`/meal/${id}`);
  }, [id, navigate]);
}

/** Says so when the USDA foods aren't there yet, because search finds next to nothing without them. */
function FoodsNotice() {
  const { data } = useSession();
  const load = useLoadFoods();
  const status = data?.foods?.status;
  if (status === 'failed') {
    return (
      <div role="alert" className="mb-4 bg-over-wash p-3 text-over">
        <b>The USDA foods couldn’t be downloaded.</b> Smidgen keeps trying. If this stays here, check that the server can
        reach fdc.nal.usda.gov.{' '}
        {data?.user?.is_admin && <button type="button" className="underline" onClick={() => load.mutate()}>Try now</button>}
      </div>
    );
  }
  if (status === 'loading' || status === 'missing') {
    return <p role="status" className="mb-4 bg-wash p-3">Getting the USDA foods ready. This only happens once, and takes a minute or two.</p>;
  }
  return null;
}
