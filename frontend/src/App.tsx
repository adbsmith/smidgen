import { QueryClientProvider } from '@tanstack/react-query';
import { createBrowserRouter, Navigate, ScrollRestoration, type RouteObject } from 'react-router';
import { RouterProvider } from 'react-router/dom';

import { makeQueryClient, useSession } from './api';
import { Layout } from './components/Layout';
import { ToastProvider } from './components/Toast';
import { Button, ButtonLink, Empty, ErrorNote, Loading } from './components/ui';
import { CheckMeal } from './pages/CheckMeal';
import { Connect } from './pages/Connect';
import { Diary } from './pages/Diary';
import { FoodEditor } from './pages/FoodEditor';
import { Foods } from './pages/Foods';
import { MealieImport } from './pages/MealieImport';
import { MealieRecipes } from './pages/MealieRecipes';
import { RecipeEditor } from './pages/RecipeEditor';
import { RecipePage } from './pages/RecipePage';
import { Recipes } from './pages/Recipes';
import { Assistants } from './pages/settings/Assistants';
import { DietSettings } from './pages/settings/Diet';
import { People } from './pages/settings/People';
import { Phone } from './pages/settings/Phone';
import { ProfileSettings } from './pages/settings/Profile';
import { Settings } from './pages/settings/Settings';
import { Targets } from './pages/settings/Targets';
import { Shortages } from './pages/Shortages';
import { SetUp, SignIn } from './pages/SignIn';
import { Trends } from './pages/Trends';
import { Welcome } from './pages/Welcome';

/** Shows the app to people who are signed in, and the way in to everyone else. */
function Gate() {
  const { data, error, refetch } = useSession();
  if (!data) {
    return (
      <div className="mx-auto max-w-md px-4 pt-16">
        {error ? <ErrorNote error={error} retry={() => void refetch()} /> : <Loading />}
      </div>
    );
  }
  if (data.setup_needed) return <SetUp />;
  if (!data.user) return <SignIn />;
  if (!data.welcomed) return <Welcome />;
  return (
    <>
      <Layout />
      <ScrollRestoration />
    </>
  );
}

function NotFound() {
  return (
    <Empty title="There’s no page here" heading="h1">
      <ButtonLink to="/">Go to the diary</ButtonLink>
    </Empty>
  );
}

/** What shows if a page breaks, instead of a blank screen */
function Broken() {
  return (
    <div className="mx-auto max-w-md px-4 pt-16">
      <Empty title="This page stopped working" heading="h1">
        <p>Nothing you’ve logged is lost. Reloading usually fixes it.</p>
        <Button onClick={() => window.location.reload()}>Reload</Button>
      </Empty>
    </div>
  );
}

export const routes: RouteObject[] = [
  {
    element: <Gate />,
    errorElement: <Broken />,
    children: [
      { path: '/', element: <Diary /> },
      { path: '/day/:date', element: <Diary /> },
      { path: '/meal/:id?', element: <CheckMeal /> },
      { path: '/recipes', element: <Recipes /> },
      { path: '/recipes/new', element: <RecipeEditor key="new" /> },
      { path: '/recipes/mealie', element: <MealieRecipes /> },
      { path: '/recipes/mealie/:slug', element: <MealieImport /> },
      { path: '/recipes/:id', element: <RecipePage /> },
      { path: '/recipes/:id/edit', element: <RecipeEditor /> },
      { path: '/foods', element: <Foods /> },
      { path: '/foods/new', element: <FoodEditor key="new" /> },
      { path: '/foods/:id/edit', element: <FoodEditor /> },
      { path: '/trends', element: <Trends /> },
      { path: '/trends/short', element: <Shortages /> },
      { path: '/settings', element: <Settings /> },
      { path: '/settings/profile', element: <ProfileSettings /> },
      { path: '/settings/targets', element: <Targets /> },
      { path: '/settings/diet', element: <DietSettings /> },
      { path: '/settings/phone', element: <Phone /> },
      { path: '/settings/assistants', element: <Assistants /> },
      { path: '/connect/:id?', element: <Connect /> },
      { path: '/settings/people', element: <People /> },
      { path: '/sign-in', element: <Navigate to="/" replace /> },
      { path: '*', element: <NotFound /> },
    ],
  },
];

const client = makeQueryClient();
const router = createBrowserRouter(routes);

export function App() {
  return (
    <QueryClientProvider client={client}>
      <ToastProvider>
        <RouterProvider router={router} />
      </ToastProvider>
    </QueryClientProvider>
  );
}
