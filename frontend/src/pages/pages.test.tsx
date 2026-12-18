import { QueryClientProvider } from '@tanstack/react-query';
import { act, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { makeQueryClient } from '../api';
import { routes } from '../App';
import { ToastProvider } from '../components/Toast';
import { today } from '../lib/dates';
import { food, nutrientList } from '../test-data';
import type { Day, Entry, MealieDraft, Session } from '../types';

type Answer = unknown | ((body: never) => unknown);

const signedIn: Session = {
  setup_needed: false, version: '1', user: { id: 1, username: 'alex', is_admin: true }, welcomed: true, units: 'us',
  foods: { status: 'ready', count: 8000 }, mealie: true,
};

const target = (nutrient: string, goal: number | null, limit: number | null = null) =>
  ({ nutrient, target: goal, limit, basis: 'rda' as const, note: null });

const emptyDay = (day: string): Day => ({
  day, meals: { breakfast: [], lunch: [], dinner: [], snacks: [] }, totals: {}, missing: {}, grams: 0,
  targets: { energy: target('energy', 2000), iron: target('iron', 8, 45), sodium: target('sodium', null, 2300) },
  activity: { steps: null, active_kcal: null, weight_kg: null, workouts: [] },
});

let answers: Record<string, Answer>;
let sent: { request: string; body: unknown }[];

beforeEach(() => {
  sent = [];
  answers = { 'GET /session': signedIn, 'GET /nutrients': nutrientList, 'GET /foods/recent': [] };
  vi.stubGlobal('fetch', async (address: string, { method = 'GET', body }: { method?: string; body?: string } = {}) => {
    const request = `${method} ${address.replace('/api', '')}`;
    const data: unknown = body && JSON.parse(body);
    if (method !== 'GET') sent.push({ request, body: data });
    const answer = answers[request] ?? answers[request.split('?')[0]!];
    if (answer === undefined) return Response.json({ detail: `No answer for ${request}` }, { status: 404 });
    return Response.json(typeof answer === 'function' ? await answer(data) : answer);
  });
});

/** Opens a page. Any pages before the last one are in the history. */
function open(...paths: string[]) {
  const router = createMemoryRouter(routes, { initialEntries: paths });
  render(
    <QueryClientProvider client={makeQueryClient()}>
      <ToastProvider><RouterProvider router={router} /></ToastProvider>
    </QueryClientProvider>,
  );
  return router;
}

const entry = (changes: Partial<Entry> = {}): Entry => ({
  id: 7, day: today(), meal: 'lunch', position: 0, food_id: 3, name: 'Lentil soup', brand: null, amount: 1, unit: 'cup',
  unit_grams: 248, base_unit: 'g', nutrients: { energy: 159, iron: 3.2 }, incomplete: [], ...changes,
});

describe('the diary', () => {
  it('adds a food to a meal', async () => {
    const user = userEvent.setup();
    const rice = food({ id: 12, name: 'Rice, white, cooked' });
    const days = [emptyDay(today()), { ...emptyDay(today()), totals: { energy: 308 } }];
    answers[`GET /diary/${today()}`] = () => (sent.length ? days[1] : days[0]);
    answers['GET /foods/search?q=rice'] = [rice];
    answers['GET /foods/12'] = rice;
    answers[`POST /diary/${today()}/entries`] = entry({ name: rice.name, meal: 'dinner' });
    const router = open('/');

    await user.click((await screen.findAllByRole('button', { name: 'Add to dinner' }))[0]!);
    await user.type(screen.getByRole('searchbox', { name: 'Search foods' }), 'rice');
    await user.click(await screen.findByRole('button', { name: /Rice, white, cooked/ }));
    const amount = await screen.findByRole('textbox', { name: 'Amount' });
    await user.clear(amount);
    await user.type(amount, '1 1/2');
    await user.click(screen.getByRole('button', { name: 'Add' }));

    expect(await screen.findByRole('status')).toHaveTextContent('Added to dinner');
    expect(sent).toEqual([{
      request: `POST /diary/${today()}/entries`, body: { meal: 'dinner', food_id: 12, amount: 1.5, unit: 'cup' },
    }]);
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(router.state.location.pathname + router.state.location.search).toBe('/');
  });

  it('adds several foods without starting over', async () => {
    const user = userEvent.setup();
    const recent = [1, 2].map((id) => ({
      ...food({ id, name: `Food ${id}` }), last: { amount: 2, unit: 'cup', calories: 410 },
    }));
    answers[`GET /diary/${today()}`] = emptyDay(today());
    answers['GET /foods/recent'] = recent;
    answers[`POST /diary/${today()}/entries`] = ({ food_id }: { food_id: number }) => entry({ food_id });
    open('/?add=breakfast');

    await user.click(await screen.findByRole('button', { name: 'Add Food 1 again' }));
    await user.click(screen.getByRole('button', { name: 'Add Food 2 again' }));
    const dialog = screen.getByRole('dialog');
    expect(await within(dialog).findByText('Added 2 foods')).toBeInTheDocument();
    expect(sent.map(({ body }) => body)).toEqual([1, 2].map((id) => ({ meal: 'breakfast', food_id: id, amount: 2, unit: 'cup' })));

    await user.click(within(dialog).getByRole('button', { name: 'Done' }));
    await waitFor(() => expect(dialog).not.toBeInTheDocument());
  });

  it('doesn’t go back twice when Close is pressed twice', async () => {
    const user = userEvent.setup();
    answers[`GET /diary/${today()}`] = emptyDay(today());
    const router = open('/recipes', '/');
    await user.click(await screen.findByRole('button', { name: 'Add to lunch' }));
    const close = screen.getByRole('button', { name: 'Close' });
    act(() => { close.click(); close.click(); });
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(router.state.location.pathname).toBe('/');
  });

  it('shows totals against the targets, and what has no data', async () => {
    const user = userEvent.setup();
    const cake = entry({ id: 8, name: 'Cake', meal: 'snacks', nutrients: { energy: 350 } });
    answers['GET /diary/2026-12-01'] = {
      ...emptyDay('2026-12-01'), meals: { ...emptyDay('').meals, lunch: [entry()], snacks: [cake] },
      totals: { energy: 509, iron: 9.6, sodium: 2500 }, missing: { iron: [8], sodium: [8] },
    };
    open('/day/2026-12-01');

    const label = await screen.findByRole('region', { name: 'Nutrition facts' });
    // A day that's over has nothing left
    expect(within(label).getByText('1,491 less than 2,000')).toBeInTheDocument();
    const iron = within(label).getByRole('button', { name: /^Iron/ });
    expect(iron).toHaveTextContent('Iron 9.6 mg+120%');
    expect(within(iron).getByLabelText('Target reached')).toBeInTheDocument();
    expect(within(label).getByRole('button', { name: /^Sodium/ })).toHaveTextContent('Over limit 109%');

    await user.click(iron);
    const dialog = await screen.findByRole('dialog', { name: 'Iron' });
    expect(dialog).toHaveTextContent('Target: 8 mg. Limit: 45 mg.');
    expect(within(dialog).getByRole('heading', { name: 'No data' }).parentElement).toHaveTextContent('Cake');
  });

  it('deletes an entry, and can take that back', async () => {
    const user = userEvent.setup();
    const soup = entry();
    let there = true;
    answers[`GET /diary/${today()}`] = () => ({
      ...emptyDay(today()), meals: { ...emptyDay('').meals, lunch: there ? [soup] : [] },
    });
    answers['GET /diary/entries/7/units'] = food().units;
    answers['DELETE /diary/entries/7'] = () => { there = false; return soup; };
    answers[`POST /diary/${today()}/restore`] = () => { there = true; return soup; };
    open('/');

    await user.click(await screen.findByRole('button', { name: /Lentil soup/ }));
    await user.click(await screen.findByRole('button', { name: 'Delete' }));
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Deleted Lentil soup'));
    expect(screen.queryByRole('button', { name: /Lentil soup/ })).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Undo' }));
    expect(await screen.findByRole('button', { name: /Lentil soup/ })).toBeInTheDocument();
    const { id, day, ...rest } = soup;
    expect(sent.at(-1)).toEqual({ request: `POST /diary/${today()}/restore`, body: rest });
    expect([id, day]).toEqual([7, today()]);
  });
});

it('imports a recipe from Mealie once its weights are known', async () => {
  const user = userEvent.setup();
  const pack = { label: 'pack', grams: null, default_amount: 1, custom: true };
  const paste = food({ id: 21, name: 'Curry paste', nutrients: { energy: 100 }, units: [pack, ...food().units] });
  const draft: MealieDraft = {
    mealie_id: 'a', slug: 'curry', name: 'Curry', servings: 4, label: { energy: 300 }, recipe_id: null,
    ingredients: [
      { name: 'curry paste', text: '1 pack curry paste', amount: 1, unit: 'pack', unit_grams: null, food: paste, check: ['weight'] },
      { name: 'salt', text: 'salt, to taste', amount: 0, unit: 'g', unit_grams: 1, food: food({ id: 22, name: 'Salt' }), check: ['amount'] },
    ],
  };
  answers['GET /mealie/recipes/curry'] = draft;
  answers['POST /mealie/recipes/curry'] = { id: 30, name: 'Curry' };
  answers['GET /recipes/30'] = {
    ...food({ id: 30, name: 'Curry', source: 'recipe' }), servings: 4, serving_grams: 15, calories_per_serving: 15,
    mealie_id: 'a', mealie_slug: 'curry', from_label: false, cooked_weight_g: null, notes: null, ingredients: [],
  };
  const router = open('/recipes/mealie/curry');

  expect(await screen.findByText(/2 ingredients need a look/)).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Save recipe' }));
  expect(screen.getByRole('alert')).toHaveTextContent('Enter how much 1 pack of Curry paste weighs, or remove it.');
  expect(sent).toEqual([]);

  await user.type(screen.getByRole('textbox', { name: 'How much does 1 pack weigh?' }), '60');
  expect(screen.getByText('1 ingredient left out')).toBeInTheDocument();
  await user.click(screen.getByRole('button', { name: 'Save recipe' }));

  await waitFor(() => expect(router.state.location.pathname).toBe('/recipes/30'));
  expect(sent[0]!.body).toEqual({
    name: 'Curry', servings: 4, cooked_weight_g: null,
    ingredients: [{ food_id: 21, amount: 1, unit: 'pack', unit_grams: 60, original_text: '1 pack curry paste' }],
    matches: { 'curry paste': 21, salt: 22 },
  });
});

it('opens a target straight away, even if the list of nutrients comes late', async () => {
  answers['GET /targets'] = [{ ...target('iron', 8, 45), calculated: { target: 8, limit: 45 } }];
  answers['GET /nutrients'] = () => new Promise((resolve) => setTimeout(() => resolve(nutrientList), 50));
  open('/settings/targets?nutrient=iron');
  const dialog = await screen.findByRole('dialog', { name: 'Iron' });
  expect(dialog).toHaveTextContent('The recommended amount is at least 8 mg and at most 45 mg.');
});

it('shows a problem the server found, next to the form', async () => {
  const user = userEvent.setup();
  answers['GET /session'] = { setup_needed: false, version: '1', user: null };
  open('/');
  await user.type(await screen.findByLabelText('Username'), 'alex');
  await user.type(screen.getByLabelText('Password'), 'wrong');
  await user.click(screen.getByRole('button', { name: 'Sign in' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('No answer for POST /sign-in');
});
