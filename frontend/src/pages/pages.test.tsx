import { QueryClientProvider } from '@tanstack/react-query';
import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { createMemoryRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { makeQueryClient } from '../api';
import { browser } from '../lib/browser';
import { routes } from '../App';
import { ToastProvider } from '../components/Toast';
import { addDays, today } from '../lib/dates';
import { food, nutrientList } from '../test-data';
import { DIARY_NEWS, MEAL_NEWS, type AppleHealth, type LabelPhoto, type WaitingMeal } from '../lib/iphone';
import type {
  AssistantConnection, BarcodeResult, ConnectRequest, Day, Diet, Entry, HelpfulFood, LabelReading, MatchedMeal, MealieDraft, MealieIngredient, Profile, Session, Shortages,
} from '../types';

type Answer = unknown | ((body: never) => unknown);

const signedIn: Session = {
  setup_needed: false, version: '1.2.0', released: true, user: { id: 1, username: 'alex', is_admin: true }, welcomed: true, units: 'us',
  foods: { status: 'ready', count: 8000 }, mealie: true,
};

const target = (nutrient: string, goal: number | null, limit: number | null = null) =>
  ({ nutrient, target: goal, limit, supplement_limit: null, basis: 'rda' as const, note: null });

const emptyDay = (day: string): Day => ({
  day, meals: { breakfast: [], lunch: [], dinner: [], snacks: [], supplements: [] }, totals: {}, supplements: {}, missing: {},
  usual_supplements: null,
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
    if (answer instanceof Response) return answer;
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
    // Each unit says what it weighs
    const units = within(screen.getByRole('combobox', { name: 'Unit' })).getAllByRole('option');
    expect(units.map((option) => option.textContent)).toEqual(['cup (158 g)', 'g', 'oz (28 g)']);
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

  it('finds each food in a whole meal, and goes back to the diary', async () => {
    const user = userEvent.setup();
    const egg = food({ id: 12, name: 'Egg, boiled' });
    const meal = 'two eggs and zxcvbn';
    answers[`GET /diary/${today()}`] = emptyDay(today());
    answers['GET /foods/search'] = [];
    answers['GET /foods/12'] = egg;
    answers['POST /foods/match'] = {
      meal: null, yesterday: false, foods: [
        { name: 'eggs', text: 'Eggs, 2', amount: 2, unit: 'cup', unit_grams: null, food: egg, check: [] },
        { name: 'zxcvbn', text: 'Zxcvbn', amount: 1, unit: 'serving', unit_grams: null, food: null, check: ['food'] },
      ],
    } satisfies MatchedMeal;
    answers[`POST /diary/${today()}/meal`] = [entry({ id: 31, name: egg.name })];
    const router = open('/');
    await user.click((await screen.findAllByRole('button', { name: 'Add to lunch' }))[0]!);
    const search = screen.getByRole('searchbox', { name: 'Search foods' });
    await user.type(search, 'eggs');
    expect(screen.queryByRole('button', { name: /Find each food/ })).toBeNull();
    await user.clear(search);
    await user.type(search, `${meal}{Enter}`);

    expect(await screen.findByText(`“${meal}”`)).toBeVisible();
    expect(await screen.findByText('1 food left out')).toBeVisible();
    expect(sent).toEqual([{ request: 'POST /foods/match', body: { foods: [], words: meal } }]);
    // A dialog on top doesn't make it forget the words
    await user.click(screen.getByRole('button', { name: 'Pick a food' }));
    await user.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'Close' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    await user.click(screen.getByRole('button', { name: 'Add to lunch' }));

    expect(await screen.findByRole('status')).toHaveTextContent('Added 1 food to lunch');
    expect(sent.at(-1)).toEqual({
      request: `POST /diary/${today()}/meal`, body: { meal: 'lunch', foods: [{ food_id: 12, amount: 2, unit: 'cup' }] },
    });
    await waitFor(() => expect(router.state.location.pathname + router.state.location.search).toBe('/'));
  });

  it('says so if there’s no meal to check', async () => {
    open('/meal');
    expect(await screen.findByRole('heading', { name: 'There’s no meal to check here' })).toBeVisible();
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
    expect(label).toHaveTextContent(/^Nutrition FactsTuesday, December 1Amount per day/);
    // A day that's over has nothing left
    expect(within(label).getByText('1,491 less than 2,000')).toBeInTheDocument();
    const iron = within(label).getByRole('button', { name: /^Iron/ });
    expect(iron).toHaveTextContent('Iron 9.6 mg+120%');
    expect(within(iron).getByLabelText('Target reached')).toBeInTheDocument();
    expect(within(label).getByRole('button', { name: /^Sodium/ })).toHaveTextContent('Sodium 2,500 mg+Over 2,300 mg');

    await user.click(iron);
    const dialog = await screen.findByRole('dialog', { name: 'Iron' });
    expect(dialog).toHaveTextContent('Aim for at least 8 mg, and stay under 45 mg.');
    expect(within(dialog).getByRole('heading', { name: 'No data' }).parentElement).toHaveTextContent('Cake');
  });

  it('says what a nutrient does', async () => {
    const user = userEvent.setup();
    answers['GET /diary/2026-12-01'] = {
      ...emptyDay('2026-12-01'), meals: { ...emptyDay('').meals, lunch: [entry()] }, totals: { energy: 159, iron: 3.2, fat: 5 },
    };
    open('/day/2026-12-01');
    const label = await screen.findByRole('region', { name: 'Nutrition facts' });

    await user.click(within(label).getByRole('button', { name: /^Iron/ }));
    const iron = await screen.findByRole('dialog', { name: 'Iron' });
    const about = within(iron).getByRole('heading', { name: 'About iron' });
    expect(about.nextElementSibling).toHaveTextContent('Iron carries oxygen in your blood.');
    // Before the foods, so it's there without scrolling
    expect(about.compareDocumentPosition(within(iron).getByRole('heading', { name: 'Where it came from' })))
      .toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    const more = within(iron).getByRole('link', { name: 'More from the NIH' });
    expect(more).toHaveAttribute('href', 'https://ods.od.nih.gov/factsheets/Iron-Consumer/');
    expect(more).toHaveAttribute('target', '_blank');
    await user.click(within(iron).getByRole('button', { name: 'Close' }));

    await user.click(within(label).getByRole('button', { name: /^Total fat/ }));
    const fat = await screen.findByRole('dialog', { name: 'Total fat' });
    expect(within(fat).getByRole('heading', { name: 'About total fat' }).nextElementSibling).toHaveTextContent('Fat stores energy.');
    expect(within(fat).queryByRole('link', { name: 'More from the NIH' })).not.toBeInTheDocument();
  });

  it('has a range for what makes up the calories', async () => {
    const user = userEvent.setup();
    answers['GET /diary/2026-12-01'] = {
      ...emptyDay('2026-12-01'), meals: { ...emptyDay('').meals, lunch: [entry()] },
      totals: { energy: 2100, protein: 60, carbs: 250, fat: 95 },
      targets: {
        ...emptyDay('').targets, protein: target('protein', 100, 175), carbs: target('carbs', 225, 325),
        fat: { ...target('fat', 44, 78), basis: 'calories', note: 'This is 20% to 35% of your calories.' },
      },
    };
    open('/day/2026-12-01');
    const label = await screen.findByRole('region', { name: 'Nutrition facts' });
    expect(within(label).getByRole('button', { name: /^Protein/ })).toHaveTextContent('Protein 60 g100–175 g');
    const carbs = within(label).getByRole('button', { name: /^Total carbohydrate/ });
    expect(carbs).toHaveTextContent('250 g225–325 g');
    expect(within(carbs).getByLabelText('In your range')).toBeInTheDocument();
    const fat = within(label).getByRole('button', { name: /^Total fat/ });
    expect(fat).toHaveTextContent('Total fat 95 gOver 78 g');
    // Phones have these at the top of the meals as well
    expect(screen.getByRole('region', { name: 'Summary' })).toHaveTextContent('Protein60 g100–175 gCarbs250 g225–325 gFat95 gOver 78 g');

    await user.click(fat);
    expect(await screen.findByRole('dialog', { name: 'Total fat' })).toHaveTextContent(
      '95 g17 g overAim for 44 to 78 g.This is 20% to 35% of your calories.',
    );
  });

  it('tells supplements apart from food', async () => {
    const user = userEvent.setup();
    const pill = entry({ id: 9, name: 'Iron pills', meal: 'supplements', unit: 'pill', nutrients: { energy: 0, iron: 50 } });
    answers[`GET /diary/${today()}`] = {
      ...emptyDay(today()), meals: { ...emptyDay('').meals, lunch: [entry()], supplements: [pill] },
      totals: { energy: 159, iron: 53.2 }, supplements: { iron: 50 }, missing: { sodium: [7] },
    };
    open('/');
    const label = await screen.findByRole('region', { name: 'Nutrition facts' });
    const iron = within(label).getByRole('button', { name: /^Iron/ });
    expect(iron).toHaveTextContent('Iron 53 mg3.2 mg from food, 50 mg from supplementsOver 45 mg');
    expect(within(label).getByRole('button', { name: /^Sodium/ })).toHaveTextContent('Sodium no data');
    // Its 0 calories needn't be said
    expect(screen.getByRole('region', { name: 'Supplements' })).toHaveTextContent(/^SupplementsIron pills1 pill$/);

    await user.click(iron);
    expect(await screen.findByRole('dialog', { name: 'Iron' })).toHaveTextContent(
      '3.2 mg from food, 50 mg from supplements. Food alone is 40%.',
    );
  });

  it('adds the same supplements again', async () => {
    const user = userEvent.setup();
    const yesterday = addDays(today(), -1);
    answers[`GET /diary/${today()}`] = {
      ...emptyDay(today()), usual_supplements: { day: yesterday, names: ['Vitamin D3', 'Magnesium', 'Zinc', 'Iron', 'Fish oil'] },
    };
    answers[`POST /diary/${today()}/copy`] = { copied: 5 };
    open('/');
    await user.click(await screen.findByRole('button', { name: 'Add again: Vitamin D3, Magnesium, Zinc, 2 more' }));
    expect(await screen.findByRole('status')).toHaveTextContent('Added 5 supplements');
    expect(sent).toEqual([{
      request: `POST /diary/${today()}/copy`, body: { from_day: yesterday, meal: 'supplements', only_missing: true },
    }]);
  });

  it('makes a supplement without calories, and logs it in its own section', async () => {
    const user = userEvent.setup();
    const iron = food({ id: 21, name: 'Iron', supplement: true, source: 'custom', units: [{ label: 'tablet', grams: 1, default_amount: 1 }] });
    answers[`GET /diary/${today()}`] = emptyDay(today());
    answers['POST /foods'] = iron;
    answers['GET /foods/21'] = iron;
    answers[`POST /diary/${today()}/entries`] = entry({ meal: 'supplements', name: 'Iron' });
    open('/');
    await user.click(await screen.findByRole('button', { name: 'Add to supplements' }));
    // Neither of these has anything to do with a pill
    expect(screen.queryByRole('button', { name: 'Just log calories' })).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Create a supplement' }));
    expect(await screen.findByRole('heading', { name: 'Supplement Facts' })).toBeVisible();
    await user.type(screen.getByRole('textbox', { name: 'Name' }), 'Iron');
    await user.clear(screen.getByRole('textbox', { name: 'Serving size, unit' }));
    await user.type(screen.getByRole('textbox', { name: 'Serving size, unit' }), 'tablet');
    await user.type(screen.getByRole('textbox', { name: 'Iron' }), '100%');
    await user.click(screen.getByRole('button', { name: 'Add supplement' }));

    const dialog = await screen.findByRole('dialog', { name: 'Iron' });
    expect(within(dialog).getByRole('combobox', { name: 'Meal' })).toHaveValue('supplements');
    expect(sent[0]!.body).toEqual({
      name: 'Iron', brand: null, barcode: null, base_unit: 'serving', supplement: true, nutrients: { iron: 1800, energy: 0 },
      servings: [{ label: 'tablet', grams: 1, default_amount: 1 }],
    });
  });

  it('adds a food with more than one serving size', async () => {
    const user = userEvent.setup();
    const almonds = food({ id: 23, name: 'Almonds', source: 'custom' });
    Object.assign(answers, { 'POST /foods': almonds, 'GET /foods/23': almonds });
    open('/foods/new');
    await user.type(await screen.findByRole('textbox', { name: 'Name' }), 'Almonds');
    const unit = screen.getByRole('textbox', { name: 'Serving size, unit' });
    await user.clear(unit);
    await user.type(unit, 'oz');
    await user.type(screen.getByRole('textbox', { name: 'Weight of a serving' }), '28');
    await user.type(screen.getByRole('textbox', { name: 'Calories' }), '164');

    // A new one is ready to be named
    await user.click(screen.getByRole('button', { name: 'Add a serving size' }));
    expect(screen.getByRole('textbox', { name: 'Serving size 2, unit' })).toHaveFocus();
    await user.keyboard('almonds');
    await user.click(screen.getByRole('button', { name: 'Add a serving size' }));
    await user.keyboard('box');
    await user.click(screen.getByRole('button', { name: 'Add food' }));
    // What's wrong is where the cursor goes
    expect(screen.getByRole('textbox', { name: 'Weight of serving size 2' })).toHaveFocus();
    expect(screen.getByText('Give each serving size a name and a weight, like 1 slice, 28 g.')).toBeVisible();
    expect(sent).toEqual([]);

    const amount = screen.getByRole('textbox', { name: 'Serving size 2, amount' });
    await user.clear(amount);
    await user.type(amount, '23');
    await user.type(screen.getByRole('textbox', { name: 'Weight of serving size 2' }), '28');
    await user.click(screen.getByRole('button', { name: 'Remove serving size 3' }));
    expect(screen.queryByRole('textbox', { name: 'Serving size 3, unit' })).toBeNull();
    // Once it's right, the message goes
    expect(screen.queryByText(/Give each serving size/)).toBeNull();
    expect(screen.queryByText(/Something isn’t filled in right/)).toBeNull();
    await user.click(screen.getByRole('button', { name: 'Add food' }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]!.body).toMatchObject({
      base_unit: 'g', servings: [{ label: 'oz', grams: 28, default_amount: 1 }, { label: 'almonds', grams: 28 / 23, default_amount: 23 }],
    });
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

describe('what someone is short on', () => {
  const almonds = food({ id: 41, name: 'Nuts, almonds' });
  const helpful: HelpfulFood = {
    food: almonds, name: 'Almonds', amount: 2, unit: 'oz', calories: 328, why: 'eaten', last: '2026-12-14', adds: { iron: 2.1, fat: 28 },
  };
  const review: Shortages = {
    start: '2026-12-05', end: '2026-12-18', days: 12, days_needed: 3, left_out: 1,
    short: [
      { nutrient: 'iron', average: 3.2, supplements: 0, target: 8, known: 0.7 },
      { nutrient: 'fat', average: 40, supplements: 0, target: 78, known: 1 },
    ],
    unclear: ['sodium'], covered: [{ nutrient: 'protein', average: 60, supplements: 30, target: 50, known: 1 }], foods: [helpful],
  };

  it('shows what would help, and logs it in the portion that was suggested', async () => {
    const user = userEvent.setup();
    answers['GET /shortages'] = review;
    answers['GET /foods/41'] = almonds;
    answers[`POST /diary/${today()}/entries`] = entry({ name: almonds.name });
    const router = open('/trends/short');
    const iron = await screen.findByRole('button', { name: /^Iron/ });
    expect(iron).toHaveTextContent('Iron 3.2 mg of 8 mg30% of what you ate has no data for this40%');
    expect(screen.getByText(/12 days from Dec 5 to Dec 18/)).toHaveTextContent('A day with less than half of your calories logged is left out.');
    expect(screen.getByText(/without them/)).toHaveTextContent('You’d be short on this without them: protein, where food alone is 60%.');
    expect(screen.getByRole('region', { name: 'Can’t tell' })).toHaveTextContent('no data for sodium.');

    const suggestion = screen.getByRole('button', { name: /^Almonds/ });
    expect(suggestion).toHaveTextContent('Almonds2 oz, you had this Dec 1436% of your total fat and 26% of your iron328 kcal');
    await user.click(suggestion);
    expect(await screen.findByRole('textbox', { name: 'Amount' })).toHaveValue('2');
    expect(screen.getByRole('combobox', { name: 'Unit' })).toHaveValue('oz');
    await user.click(screen.getByRole('button', { name: 'Add' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(sent[0]!.body).toMatchObject({ food_id: 41, amount: 2, unit: 'oz' });
    expect(router.state.location.pathname).toBe('/trends/short');
  });

  it('lists good sources of one of them', async () => {
    const user = userEvent.setup();
    answers['GET /shortages'] = review;
    answers['GET /shortages/iron'] = [{ ...helpful, why: 'idea', last: null, adds: { iron: 2.1 } }];
    open('/trends/short');
    await user.click(await screen.findByRole('button', { name: /^Iron/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Iron' });
    expect(await within(dialog).findByRole('button', { name: /^Almonds/ })).toHaveTextContent('Almonds2 oz26% of your iron328 kcal');
  });

  it('waits for enough days', async () => {
    answers['GET /shortages'] = { ...review, days: 1, short: [], foods: [], covered: [], unclear: [] };
    open('/trends/short');
    expect(await screen.findByText(/It takes 3 days/)).toHaveTextContent('So far, there is 1.');
  });

  it('helps with today, next to where a nutrient came from', async () => {
    answers['GET /shortages'] = review;
    answers['GET /shortages/iron'] = [helpful];
    answers[`GET /diary/${today()}`] = {
      ...emptyDay(today()), meals: { ...emptyDay('').meals, lunch: [entry()] }, totals: { energy: 159, iron: 3.2 },
    };
    open('/?nutrient=iron');
    const dialog = await screen.findByRole('dialog', { name: 'Iron' });
    expect(await within(dialog).findByRole('heading', { name: 'What would help' })).toBeVisible();
    expect(within(dialog).getByRole('button', { name: /^Almonds/ })).toBeVisible();
    expect((await screen.findAllByRole('link', { name: 'Short lately: iron and total fat', hidden: true })).length).toBe(1);
  });
});

describe('diet and allergies', () => {
  const nothing: Diet = { diet: 'everything', avoid: [], words: [] };

  it('leaves out what someone doesn’t eat', async () => {
    const user = userEvent.setup();
    answers['GET /diet'] = nothing;
    answers['PUT /diet'] = (body: Diet) => body;
    const router = open('/settings/diet');
    await user.click(await screen.findByRole('radio', { name: 'Vegetarian' }));
    expect(screen.getByRole('radio', { name: 'Vegetarian' })).toHaveAccessibleDescription('No meat, poultry, fish, or seafood.');
    await user.click(screen.getByRole('checkbox', { name: 'Sesame' }));
    await user.click(screen.getByRole('checkbox', { name: 'Peanuts' }));
    await user.type(screen.getByRole('textbox', { name: 'Anything else' }), ' mushrooms,, kiwi  fruit ,');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(router.state.location.pathname).toBe('/settings'));
    expect(sent).toEqual([
      { request: 'PUT /diet', body: { diet: 'vegetarian', avoid: ['peanut', 'sesame'], words: ['mushrooms', 'kiwi fruit'] } },
    ]);
  });

  it('says what’s wrong with a word before saving', async () => {
    const user = userEvent.setup();
    answers['GET /diet'] = { ...nothing, words: ['mushrooms'] };
    open('/settings/diet');
    const field = await screen.findByRole('textbox', { name: 'Anything else' });
    expect(field).toHaveValue('mushrooms');
    await user.type(field, ', a very long name for a food that nobody eats');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(field).toHaveAccessibleDescription(/“a very long name for a food th…” is too long/);
    expect(sent).toEqual([]);
  });

  it('shows in Settings, and under what would help', async () => {
    const user = userEvent.setup();
    answers['GET /diet'] = { diet: 'vegetarian', avoid: ['peanut', 'tree_nut'], words: ['mushrooms', 'kiwi'] };
    open('/settings');
    expect(await screen.findByRole('link', { name: /^Diet and allergiesVegetarian/ }))
      .toHaveTextContent('Diet and allergiesVegetarian, without tree nuts, peanuts, mushrooms, and kiwi');

    answers['GET /shortages'] = {
      start: '2026-12-05', end: '2026-12-18', days: 12, days_needed: 3, left_out: 0,
      short: [{ nutrient: 'iron', average: 3.2, supplements: 0, target: 8, known: 1 }], unclear: [], covered: [], foods: [],
    } satisfies Shortages;
    answers['GET /shortages/iron'] = [];
    cleanup();
    open('/trends/short');
    const helpful = await screen.findByRole('region', { name: 'What would help' });
    expect(helpful).toHaveTextContent('Nothing that fits what you eat would help much.');
    expect(within(helpful).getByRole('link', { name: 'diet and allergies' })).toHaveAttribute('href', '/settings/diet');
    await user.click(screen.getByRole('button', { name: /^Iron/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Iron' });
    expect(await within(dialog).findByText(/don’t fit your/)).toHaveTextContent('Foods that don’t fit your diet and allergies are left out.');
  });
});

describe('AI assistants', () => {
  const claude: AssistantConnection = {
    id: 7, name: 'Claude', kind: 'app', from: 'claude.ai', can_change: true,
    created_at: '2026-12-20T15:00:00', last_used_at: '2026-12-22T14:30:00',
  };

  it('shows the address, what’s connected, and how to connect', async () => {
    const user = userEvent.setup();
    answers['GET /assistants'] = { address: 'https://food.example.com/mcp', apart: false, private_address: null, connections: [claude] };
    answers['DELETE /assistants/7'] = null;
    open('/settings/assistants');
    expect(await screen.findByRole('textbox', { name: 'Address' })).toHaveValue('https://food.example.com/mcp');
    const connected = screen.getByRole('list', { name: 'Connected' });
    expect(connected).toHaveTextContent('Claude from claude.ai');
    expect(connected).toHaveTextContent('Can read and make changes. Last used Dec 22');
    await user.click(screen.getByRole('button', { name: 'Disconnect Claude' }));
    await waitFor(() => expect(sent).toEqual([{ request: 'DELETE /assistants/7', body: undefined }]));
    await user.click(screen.getByRole('button', { name: 'ChatGPT' }));
    expect(screen.getByRole('link', { name: 'chatgpt.com/plugins' })).toHaveAttribute('href', 'https://chatgpt.com/plugins');
  });

  it('says when the address is a private one', async () => {
    answers['GET /assistants'] = {
      address: 'https://smidgen.example.com/mcp', apart: false, private_address: '100.86.238.48', connections: [],
    };
    open('/settings/assistants');
    expect(await screen.findByText(/points to 100\.86\.238\.48/)).toHaveTextContent(
      'smidgen.example.com points to 100.86.238.48, which is a private address, so Claude and ChatGPT probably can’t reach Smidgen.',
    );
    expect(screen.getByRole('link', { name: 'give them an address of their own' }))
      .toHaveAttribute('href', expect.stringContaining('#if-smidgen-is-only-on-your-own-network'));
  });

  it('says when the connector has an address of its own', async () => {
    answers['GET /assistants'] = { address: 'https://ai.example.com/mcp', apart: true, private_address: null, connections: [] };
    open('/settings/assistants');
    expect(await screen.findByText(/This address is the connector’s own/)).toBeInTheDocument();
    expect(screen.queryByText(/private address|only works on this computer|only connect over HTTPS/)).not.toBeInTheDocument();
  });

  it('makes a key for an app that can’t sign in', async () => {
    const user = userEvent.setup();
    answers['GET /assistants'] = { address: 'https://food.example.com/mcp', apart: false, private_address: null, connections: [] };
    answers['POST /assistants/keys'] = (body: { name: string; can_change: boolean }) => (
      { ...claude, id: 8, kind: 'key', from: null, name: body.name, can_change: body.can_change, key: 'sm_ai_secret' }
    );
    open('/settings/assistants');
    await user.click(await screen.findByRole('button', { name: 'Another app' }));
    await user.type(screen.getByRole('textbox', { name: 'Which app it’s for' }), 'Open WebUI');
    await user.click(screen.getByRole('checkbox', { name: 'It can make changes' }));
    await user.click(screen.getByRole('button', { name: 'Make a key' }));
    expect(await screen.findByRole('textbox', { name: 'Header value' })).toHaveValue('Bearer sm_ai_secret');
    expect(sent).toEqual([{ request: 'POST /assistants/keys', body: { name: 'Open WebUI', can_change: false } }]);
  });

  it('asks before an app is connected', async () => {
    const user = userEvent.setup();
    const go = vi.spyOn(browser, 'go').mockImplementation(() => undefined);
    answers['GET /assistants/requests/abc'] = {
      app: 'Claude', from: 'claude.ai', website: null, returns_to: 'claude.ai', wants_changes: true, connected: false,
    } satisfies ConnectRequest;
    answers['POST /assistants/requests/abc'] = { redirect: 'https://claude.ai/api/mcp/auth_callback?code=xyz' };
    open('/connect/abc');
    expect(await screen.findByRole('heading', { name: 'Connect Claude?' })).toBeInTheDocument();
    expect(screen.getByText(/wants to use your Smidgen/)).toHaveTextContent('Claude from claude.ai wants to use your Smidgen as alex.');
    await user.click(screen.getByRole('checkbox', { name: 'Make changes' }));
    await user.click(screen.getByRole('button', { name: 'Connect' }));
    await waitFor(() => expect(go).toHaveBeenCalledWith('https://claude.ai/api/mcp/auth_callback?code=xyz'));
    expect(sent).toEqual([{ request: 'POST /assistants/requests/abc', body: { allow: true, can_change: false } }]);
    expect(screen.getByRole('heading', { name: 'Claude is connected' })).toBeInTheDocument();
  });

  it('says when an app can’t be connected', async () => {
    answers['GET /assistants/requests/old'] = Response.json(
      { detail: 'This request to connect an app has expired. Go back to the app and connect again.' }, { status: 404 },
    );
    open('/connect/old');
    expect(await screen.findByText(/has expired/)).toBeInTheDocument();
    cleanup();
    open('/connect?problem=wrong-address');
    expect(await screen.findByText(/didn’t register/)).toBeInTheDocument();
  });

  it('shows in Settings', async () => {
    answers['GET /assistants'] = {
      address: 'https://food.example.com/mcp', apart: false, private_address: null,
      connections: [claude, { ...claude, id: 8, name: 'Goose' }],
    };
    open('/settings');
    expect(await screen.findByRole('link', { name: /^AI assistants.*connected$/ })).toHaveTextContent('Claude and Goose connected');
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

it('takes one number for calories, and a least and a most for the rest', async () => {
  const user = userEvent.setup();
  answers['GET /targets'] = [
    { ...target('energy', 2480), calculated: { target: 2140, limit: null } },
    { ...target('fat', 55, 96), calculated: { target: 55, limit: 96 } },
  ];
  answers['PUT /targets/fat'] = {};
  open('/settings/targets');
  expect(await screen.findByRole('button', { name: /^Calories/ })).toHaveTextContent('CaloriesAbout 2,480 kcal');
  await user.click(screen.getByRole('button', { name: /^Calories/ }));
  const calories = await screen.findByRole('dialog', { name: 'Calories' });
  expect(calories).toHaveTextContent('From your profile, it’s about 2,140 kcal a day.');
  expect(within(calories).getAllByRole('textbox')).toHaveLength(1);
  await user.click(within(calories).getByRole('button', { name: 'Close' }));

  await user.click(screen.getByRole('button', { name: /^Total fat/ }));
  const fat = await screen.findByRole('dialog', { name: 'Total fat' });
  expect(fat).toHaveTextContent('From your profile, it’s 55 g to 96 g.');
  await user.clear(within(fat).getByLabelText('At least'));
  await user.clear(within(fat).getByLabelText('At most'));
  await user.type(within(fat).getByLabelText('At most'), '80');
  await user.click(within(fat).getByRole('button', { name: 'Save' }));
  await waitFor(() => expect(sent).toContainEqual({ request: 'PUT /targets/fat', body: { target: null, limit: 80 } }));
});

it('shows a problem the server found, next to the form', async () => {
  const user = userEvent.setup();
  answers['GET /session'] = { setup_needed: false, version: '1.2.0', released: true, user: null };
  open('/');
  await user.type(await screen.findByLabelText('Username'), 'alex');
  await user.type(screen.getByLabelText('Password'), 'wrong');
  await user.click(screen.getByRole('button', { name: 'Sign in' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('No answer for POST /sign-in');
});

describe('while the USDA foods are missing', () => {
  const foods = (status: 'failed' | 'ready') => ({ ...signedIn, foods: { status } });
  afterEach(() => { vi.useRealTimers(); });

  it('lets an admin try now', async () => {
    const user = userEvent.setup();
    answers['GET /session'] = foods('failed');
    answers['POST /load-foods'] = () => {
      answers['GET /session'] = foods('ready');
      return { status: 'loading' };
    };
    open('/settings');
    expect(await screen.findByRole('alert')).toHaveTextContent('The USDA foods couldn’t be downloaded. Smidgen keeps trying.');
    await user.click(screen.getByRole('button', { name: 'Try now' }));
    await waitFor(() => expect(screen.queryByRole('alert')).not.toBeInTheDocument());
  });

  it('notices when the server’s next try worked', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    answers['GET /session'] = foods('failed');
    open('/settings');
    await screen.findByRole('alert');
    answers['GET /session'] = foods('ready');
    await act(() => vi.advanceTimersByTimeAsync(15_000));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });
});

it.each([[true, 'Smidgen 1.2.0. What’s new'], [false, 'Smidgen 1.2.0, built from the code. What’s new']])(
  'says which version this is (a release: %s)', async (released, words) => {
    answers['GET /session'] = { ...signedIn, released };
    open('/settings');
    expect((await screen.findByText(/^Smidgen 1/)).textContent).toBe(words);
    expect(screen.getByRole('link', { name: 'What’s new' })).toHaveAttribute('href', expect.stringContaining('/releases'));
  },
);

describe('in the iPhone app', () => {
  const profile: Profile = {
    sex: 'male', birth_date: '1988-05-04', height_cm: 180, weight_kg: 82, activity: 'light', goal: 'maintain',
    life_stage: 'none', protein_pct: 20, carbs_pct: 50, fat_pct: 30, units: 'us', timezone: 'America/Detroit',
    use_phone_activity: false, use_phone_weight: true, phone_weight_kg: null, energy: null,
  };
  const health = (changes: Partial<AppleHealth> = {}): AppleHealth =>
    ({ available: true, connected: null, syncing: false, last: null, problem: null, ...changes });
  const key = { id: 4, name: 'iPhone app', created_at: '2026-12-18T18:00:00', last_used_at: null, last_summary: null, reads_diary: true };

  const here = { person: 'alex', server: window.location.origin, token_id: 4 };

  let asked: { ask: string }[];
  let replies: Record<string, unknown>;

  beforeEach(() => {
    asked = [];
    replies = { health: health(), 'food-changed': null };
    vi.stubGlobal('webkit', {
      messageHandlers: {
        smidgen: {
          postMessage: async (question: { ask: string }) => {
            asked.push(question);
            const answer = replies[question.ask];
            const reply: unknown = typeof answer === 'function' ? answer() : answer;
            if (reply instanceof Error) throw reply;
            return reply;
          },
        },
      },
    });
    Object.assign(answers, { 'GET /profile': profile, 'GET /health/tokens': [] });
  });

  afterEach(() => { vi.unstubAllGlobals(); });

  it('scans with the phone’s camera, then asks how much', async () => {
    const cookies = food({ id: 3, name: 'Oat cookies' });
    replies.scan = '0012345678905';
    answers['GET /barcode/0012345678905'] = { barcode: '0012345678905', food: cookies, problem: null };
    answers['GET /foods/3'] = cookies;
    answers[`GET /diary/${today()}`] = emptyDay(today());
    open('/?add=lunch&with=scan');
    expect(await screen.findByRole('dialog', { name: 'Oat cookies' })).toBeVisible();
    expect(asked.filter(({ ask }) => ask === 'scan')).toHaveLength(1);
  });

  it('still takes a typed number when the camera is closed', async () => {
    replies.scan = null;
    answers[`GET /diary/${today()}`] = emptyDay(today());
    open('/?add=lunch&with=scan');
    expect(await screen.findByRole('button', { name: 'Open the camera' })).toBeEnabled();
    expect(screen.getByLabelText('Or type the number')).toBeVisible();
    expect(screen.queryByText(/secure \(https\)/)).toBeNull();
  });

  it('connects Apple Health with a key that may read the diary', async () => {
    answers['POST /health/tokens'] = { ...key, token: 'sm_secret' };
    open('/settings/phone');
    const button = await screen.findByRole('button', { name: 'Connect Apple Health' });
    replies.connect = health({ connected: here });
    replies.health = health({
      connected: here, last: { at: '2026-12-18T18:10:00Z', sent: '14 step counts', added: 3 },
    });
    answers['GET /health/tokens'] = [key];
    await userEvent.click(button);
    expect(await screen.findByText('Sent 14 step counts. Added 3 foods to Apple Health.')).toBeVisible();
    expect(sent).toContainEqual({ request: 'POST /health/tokens', body: { name: 'iPhone app', reads_diary: true } });
    expect(asked).toContainEqual({ ask: 'connect', token: 'sm_secret', token_id: 4, person: 'alex' });
    // It's the phone in your hand, so it isn't listed as another one
    expect(screen.queryByRole('button', { name: 'Disconnect iPhone app' })).toBeNull();
  });

  it('leaves no key behind when Apple Health says no', async () => {
    answers['POST /health/tokens'] = { ...key, token: 'sm_secret' };
    answers['DELETE /health/tokens/4'] = {};
    replies.connect = new Error('Apple Health couldn’t be opened.');
    open('/settings/phone');
    await userEvent.click(await screen.findByRole('button', { name: 'Connect Apple Health' }));
    expect(await screen.findByText('Apple Health couldn’t be opened.')).toBeVisible();
    expect(sent.map(({ request }) => request)).toContain('DELETE /health/tokens/4');
  });

  it('tells the app when the diary changes', async () => {
    answers[`GET /diary/${today()}`] = { ...emptyDay(today()), meals: { ...emptyDay(today()).meals, lunch: [entry()] } };
    answers['GET /diary/entries/7/units'] = [{ label: 'cup', grams: 248, default_amount: 1 }];
    answers['DELETE /diary/entries/7'] = entry();
    open('/');
    await userEvent.click(await screen.findByRole('button', { name: /Lentil soup/ }));
    await userEvent.click(await screen.findByRole('button', { name: 'Delete' }));
    await waitFor(() => expect(asked).toContainEqual({ ask: 'food-changed' }));
  });

  it('leaves another server’s key alone, whatever has its number here', async () => {
    const android = { ...key, name: 'Android phone', reads_diary: false };
    answers['GET /health/tokens'] = [android];
    replies.health = health({ connected: { ...here, server: 'http://192.168.1.20:8082' } });
    replies.disconnect = health();
    open('/settings/phone');
    expect(await screen.findByText(/This iPhone still syncs with/)).toHaveTextContent('http://192.168.1.20:8082');
    expect(await screen.findByRole('button', { name: 'Disconnect Android phone' })).toBeVisible();
    await userEvent.click(screen.getByRole('button', { name: 'Disconnect' }));
    await waitFor(() => expect(asked).toContainEqual({ ask: 'disconnect' }));
    expect(sent).toEqual([]);
  });

  describe('with a label', () => {
    const scanned = '/?add=lunch&with=scan';
    const photo: LabelPhoto = {
      photo: 'data:image/jpeg;base64,AAAA', width: 600, height: 900, looks: [[{ text: 'Calories 190', corners: [0, 0, 90, 0, 90, 9, 0, 9] }]],
    };
    const reading: LabelReading = {
      supplement: false, measures: [],
      serving: { amount: '2', unit: 'bars', weight: 42, weight_unit: 'g', sure: true, where: [[[10, 20, 300, 20, 18]]] },
      nutrients: [
        { key: 'energy', text: '190', sure: true, why: null, where: [[[10, 50, 90, 50, 18], [250, 50, 300, 50, 30]]] },
        { key: 'sodium', text: '14', sure: false, why: null, where: [[[10, 90, 200, 90, 18]]] },
        { key: 'fat', text: '0.5', sure: true, why: 'less_than', where: [[[10, 120, 200, 120, 18]]] },
      ],
      // Unlike labels in the US
      order: ['energy', 'protein', 'sodium', 'fat', 'iron'],
    };
    const missing: BarcodeResult = { barcode: '0012345678905', food: null, known: null, problem: 'not_found' };
    /** What there is to fill in, from top to bottom */
    const boxes = () => screen.getAllByRole<HTMLInputElement>('textbox').filter((box) => !box.closest('details'))
      .map((box) => box.getAttribute('aria-label') ?? box.labels![0]!.textContent);

    beforeEach(() => {
      Object.assign(replies, { photos: { labels: true, ready: false, problem: null, waiting: [] }, scan: '0012345678905', label: photo });
      Object.assign(answers, {
        'GET /barcode/0012345678905': missing, 'POST /foods/label': reading, [`GET /diary/${today()}`]: emptyDay(today()),
      });
    });

    it('photographs a product that isn’t in the database, and logs it', async () => {
      const user = userEvent.setup();
      const added = food({ id: 51, name: 'Oat bars', source: 'custom' });
      Object.assign(answers, { 'POST /foods': added, 'GET /foods/51': added });
      const router = open('/', scanned);
      expect(await screen.findByText('This product isn’t in the database')).toBeVisible();
      await user.click(screen.getByRole('button', { name: 'Photograph the label' }));

      // The camera opens by itself, and only once
      expect(await screen.findByRole('heading', { name: 'Check the label' })).toBeVisible();
      expect(screen.getByText('Hard to read:').parentElement).toHaveTextContent('Hard to read: sodium');
      expect(screen.getByText('Not found:').parentElement).toHaveTextContent('Not found: protein and iron');
      expect(asked.filter(({ ask }) => ask === 'label')).toEqual([{ ask: 'label', from: 'camera' }]);
      expect(sent).toEqual([{ request: 'POST /foods/label', body: { looks: photo.looks } }]);
      // Everything is where it is on the label
      expect(boxes()).toEqual([
        'Name', 'Serving size, amount', 'Serving size, unit', 'Weight of a serving', 'Calories', 'Protein', 'Sodium', 'Total fat', 'Iron',
        'Brand', 'Barcode',
      ]);
      expect(screen.getByRole('textbox', { name: 'Barcode' })).toHaveValue('0012345678905');
      expect(screen.getByRole('textbox', { name: 'Weight of a serving' })).toHaveValue('42');
      expect(screen.getByRole('textbox', { name: 'Total fat' })).toHaveAccessibleDescription('“Less than” counts as half.');
      expect(screen.getAllByText('Not found on the photo')).toHaveLength(2);
      const sodium = screen.getByRole('textbox', { name: 'Sodium' });
      expect(sodium).toHaveValue('14');
      expect(sodium).toHaveAccessibleDescription('This was hard to read, so check it.');
      await user.type(sodium, '0');
      expect(sodium).not.toHaveAccessibleDescription();

      const name = screen.getByRole('textbox', { name: 'Name' });
      await user.type(screen.getByRole('textbox', { name: 'Serving size, unit' }), '{Enter}');
      expect(name).not.toHaveAccessibleDescription();
      await user.click(screen.getByRole('button', { name: 'Add food' }));
      expect(name).toHaveFocus();
      expect(name).toHaveAccessibleDescription('Enter a name.');
      // The numbers come after that, so the return key doesn't save yet
      await user.type(name, 'Oat bars{Enter}');
      expect(name).not.toHaveFocus();
      expect(sent).toHaveLength(1);
      await user.click(screen.getByRole('button', { name: 'Add food' }));
      expect(await screen.findByRole('dialog', { name: 'Oat bars' })).toBeVisible();
      const { nutrients, servings, barcode } = sent[1]!.body as { nutrients: Record<string, number>; servings: unknown; barcode: string };
      expect({ servings, barcode }).toEqual({ servings: [{ label: 'bars', grams: 21, default_amount: 2 }], barcode: '0012345678905' });
      expect(nutrients.sodium).toBeCloseTo((140 / 42) * 100);
      expect(router.state.location.search).toBe('?add=lunch&food=51');
    });

    it('goes on with another photo of the same label', async () => {
      const user = userEvent.setup();
      open('/foods/new');
      await user.click(await screen.findByRole('button', { name: 'Photograph the label' }));
      expect(await screen.findByText('Hard to read:')).toBeVisible();
      answers['POST /foods/label'] = {
        ...reading, serving: null, order: ['sodium', 'carbs', 'iron'],
        nutrients: [
          { key: 'sodium', text: '140', sure: true, why: null, where: [[[10, 90, 200, 90, 18]]] },
          { key: 'iron', text: '1.4', sure: true, why: null, where: [[[10, 120, 200, 120, 18]]] },
        ],
      } satisfies LabelReading;
      await user.click(screen.getByRole('button', { name: 'Photograph it again' }));
      expect(await screen.findByDisplayValue('1.4')).toBeVisible();
      expect(screen.getByRole('textbox', { name: 'Sodium' })).toHaveValue('140');
      expect(screen.getByRole('textbox', { name: 'Calories' })).toHaveValue('190');
      expect(boxes().slice(4, -2)).toEqual(['Calories', 'Protein', 'Sodium', 'Total fat', 'Total carbohydrate', 'Iron']);
      expect(screen.queryByText('Hard to read:')).toBeNull();
      expect(screen.getByText('Not found:').parentElement).toHaveTextContent('Not found: protein and total carbohydrate');
      expect(asked.filter(({ ask }) => ask === 'label')).toHaveLength(2);
    });

    it('fills in what’s missing from a scanned product, and comes back to it', async () => {
      const user = userEvent.setup();
      const bars = food({ id: 52, name: 'Oat bars', source: 'openfoodfacts', barcode: '0012345678905', can_edit: true, nutrients: { energy: 452, sodium: 300 } });
      Object.assign(answers, { 'GET /foods/52': bars, 'PUT /foods/52': bars });
      const router = open('/?add=lunch&food=52');
      expect(await screen.findByText(/Open Food Facts has no data/)).toHaveTextContent(
        'Open Food Facts has no data for its total fat, saturated fat, total carbohydrate, and 2 more.',
      );
      await user.click(screen.getByRole('button', { name: 'Photograph the label' }));
      expect(await screen.findByText('Check each number against the photo.')).toBeVisible();
      expect(router.state.location.pathname).toBe('/foods/52/edit');
      expect(screen.getByRole('textbox', { name: 'Name' })).toHaveValue('Oat bars');
      expect(screen.getByRole('textbox', { name: 'Calories' })).toHaveValue('190');
      await user.click(screen.getByRole('button', { name: 'Save' }));
      expect(await screen.findByRole('dialog', { name: 'Oat bars' })).toBeVisible();
      expect(sent.map(({ request }) => request)).toEqual(['POST /foods/label', 'PUT /foods/52']);
    });

    it('makes a copy of a product that someone else scanned', async () => {
      answers['GET /foods/52'] = food({ id: 52, name: 'Oat bars', source: 'openfoodfacts', barcode: '0012345678905', nutrients: { energy: 452 } });
      const router = open('/?add=lunch&food=52');
      await userEvent.click(await screen.findByRole('button', { name: 'Photograph the label' }));
      expect(await screen.findByRole('textbox', { name: 'Barcode' })).toHaveValue('0012345678905');
      expect(router.state.location.pathname).toBe('/foods/new');
    });

    it('starts from what’s known about a product without calories', async () => {
      const known = food({ name: 'Oat bars', source: 'openfoodfacts', barcode: '0012345678905', nutrients: { iron: 4 } });
      answers['GET /barcode/0012345678905'] = { ...missing, known, problem: 'incomplete' };
      open('/', scanned);
      expect(await screen.findByText('This product isn’t complete')).toBeVisible();
      await userEvent.click(screen.getByRole('button', { name: 'Type it in' }));
      expect(await screen.findByRole('textbox', { name: 'Name' })).toHaveValue('Oat bars');
      expect(screen.getByRole('textbox', { name: 'Iron' })).toHaveValue('6.32');
      expect(asked.map(({ ask }) => ask)).not.toContain('label');
    });

    it('says when there’s no label on the photo, and leaves the form alone when the camera is closed', async () => {
      const user = userEvent.setup();
      answers['POST /foods/label'] = { ...reading, nutrients: [] };
      open('/foods/new');
      await user.click(await screen.findByRole('button', { name: 'Photograph the label' }));
      expect(await screen.findByText(/No label could be made out/)).toBeVisible();
      replies.label = null;
      await user.click(screen.getByRole('button', { name: 'Choose a photo of the label' }));
      await waitFor(() => expect(asked).toContainEqual({ ask: 'label', from: 'library' }));
      expect(screen.queryByText(/No label could be made out/)).toBeNull();
      expect(screen.queryByText(/Check each number/)).toBeNull();
    });

    it('isn’t offered by an older app', async () => {
      replies.photos = { ready: false, problem: null, waiting: [] };
      open('/', scanned);
      expect(await screen.findByRole('button', { name: 'Add it from the label' })).toBeVisible();
      expect(screen.queryByRole('button', { name: 'Photograph the label' })).toBeNull();
    });
  });

  describe('with a meal to check', () => {
    const rice = food({ id: 12, name: 'Rice, white, cooked' });
    const found = (changes: Partial<MealieIngredient> = {}): MealieIngredient => ({
      name: 'cooked white rice', text: 'Cooked white rice, 1 cup', amount: 1, unit: 'cup', unit_grams: null, food: rice, check: [],
      ...changes,
    });
    const photo = (changes: Partial<WaitingMeal> = {}): WaitingMeal => ({
      id: 'A1', at: new Date().toISOString(), title: 'Rice with curry', picture: 'data:image/jpeg;base64,AAAA', fresh: false,
      foods: [{ name: 'cooked white rice', amount: 1, unit: 'cup', grams: 160 }, { name: 'curry', amount: 1, unit: 'cup', grams: 200 }],
      ...changes,
    });
    const matched = (changes: Partial<MatchedMeal> = {}): MatchedMeal => ({
      meal: null, yesterday: false, foods: [found(), found({ name: 'curry', text: 'Curry, 1 cup', food: null, check: ['food'] })],
      ...changes,
    });
    /** The app keeps a meal until it's told that it's done */
    let waiting: WaitingMeal[];

    beforeEach(() => {
      waiting = [];
      replies.photos = () => ({ ready: true, problem: null, waiting: [...waiting] });
      answers[`GET /diary/${today()}`] = emptyDay(today());
      answers['POST /foods/match'] = matched();
      answers[`POST /diary/${today()}/meal`] = [entry({ id: 31, name: rice.name, meal: 'breakfast' })];
      answers['DELETE /diary/entries/31'] = entry({ id: 31 });
    });

    it('takes a photo, has it checked, and logs what’s on it', async () => {
      const user = userEvent.setup();
      replies.photograph = () => { waiting = [photo()]; return 'A1'; };
      const router = open('/');
      await user.click((await screen.findAllByRole('button', { name: 'Add to breakfast' }))[0]!);
      await user.click(await screen.findByRole('button', { name: 'Take a photo of a meal' }));

      expect(await screen.findByRole('heading', { name: 'Check your meal' })).toBeVisible();
      expect(asked.filter(({ ask }) => ask === 'photograph')).toEqual([{ ask: 'photograph', from: 'camera' }]);
      expect(sent).toEqual([{ request: 'POST /foods/match', body: { foods: photo().foods, words: '' } }]);
      expect(await screen.findByText('1 food left out')).toBeVisible();
      const amount = screen.getByRole('textbox', { name: 'Amount of Rice, white, cooked' });
      await user.clear(amount);
      await user.type(amount, '1 1/2');
      await user.click(screen.getByRole('button', { name: 'Add to breakfast' }));

      expect(await screen.findByRole('status')).toHaveTextContent('Added 1 food to breakfast');
      expect(sent.at(-1)).toEqual({
        request: `POST /diary/${today()}/meal`, body: { meal: 'breakfast', foods: [{ food_id: 12, amount: 1.5, unit: 'cup' }] },
      });
      expect(asked).toContainEqual({ ask: 'photo-done', id: 'A1' });
      await waitFor(() => expect(router.state.location.pathname + router.state.location.search).toBe('/'));
      await user.click(screen.getByRole('button', { name: 'Undo' }));
      await waitFor(() => expect(sent.at(-1)?.request).toBe('DELETE /diary/entries/31'));
    });

    it('opens a photo that was just taken, and puts it in the meal of that time', async () => {
      const router = open('/trends');
      await waitFor(() => expect(asked).toContainEqual({ ask: 'photos' }));
      const noon = new Date();
      noon.setHours(12, 10);
      waiting = [photo({ fresh: true, at: noon.toISOString() })];
      act(() => { window.dispatchEvent(new Event(MEAL_NEWS)); });
      expect(await screen.findByRole('button', { name: 'Add to lunch' })).toBeVisible();
      expect(router.state.location.pathname).toBe('/meal/A1');
    });

    it('lets someone correct what Siri heard, and keeps the meal and day they said', async () => {
      const user = userEvent.setup();
      const yesterday = addDays(today(), -1);
      waiting = [photo({ title: 'Meal', picture: null, words: 'last night I had right and curry' })];
      answers['POST /foods/match'] = matched({ meal: 'dinner', yesterday: true });
      answers[`GET /diary/${yesterday}`] = emptyDay(yesterday);
      answers[`POST /diary/${yesterday}/meal`] = [entry({ id: 31, meal: 'dinner' })];
      // The app understands the new words
      replies.describe = photo().foods.slice(0, 1);
      const router = open('/');
      await user.click(await screen.findByRole('button', { name: /right and curry/ }));
      await user.click(await screen.findByRole('button', { name: 'Change this' }));
      const box = screen.getByRole('textbox', { name: 'What did you have?' });
      await user.clear(box);
      await user.type(box, 'last night I had rice');
      await user.click(screen.getByRole('button', { name: 'Find the foods' }));

      expect(await screen.findByText('“last night I had rice”')).toBeVisible();
      expect(asked.filter(({ ask }) => ask === 'describe')).toEqual([{ ask: 'describe', words: 'last night I had rice' }]);
      expect(sent.map(({ body }) => body)).toEqual([
        { foods: photo().foods, words: 'last night I had right and curry' },
        { foods: photo().foods.slice(0, 1), words: 'last night I had rice' },
      ]);
      await user.click(await screen.findByRole('button', { name: 'Add to dinner' }));
      await waitFor(() => expect(router.state.location.pathname).toBe(`/day/${yesterday}`));
      expect(sent.at(-1)?.request).toBe(`POST /diary/${yesterday}/meal`);
      expect(asked).toContainEqual({ ask: 'photo-done', id: 'A1' });
    });

    it('shows what Siri put in the diary', async () => {
      open('/');
      expect((await screen.findAllByText('Nothing yet')).length).toBeGreaterThan(0);
      answers[`GET /diary/${today()}`] = {
        ...emptyDay(today()), meals: { ...emptyDay('').meals, lunch: [entry()] },
      };
      act(() => { window.dispatchEvent(new Event(DIARY_NEWS)); });
      expect(await screen.findByText('Lentil soup')).toBeVisible();
    });

    it('keeps the ones nobody has checked in the diary until they’re discarded', async () => {
      const user = userEvent.setup();
      waiting = [photo()];
      open('/');
      await user.click(await screen.findByRole('button', { name: /Rice with curry/ }));
      await user.click(await screen.findByRole('button', { name: 'Discard this photo' }));
      expect(asked).not.toContainEqual({ ask: 'photo-done', id: 'A1' });
      await user.click(screen.getByRole('button', { name: 'Discard' }));
      await waitFor(() => expect(asked).toContainEqual({ ask: 'photo-done', id: 'A1' }));
      expect(sent.map(({ request }) => request)).toEqual(['POST /foods/match']);
    });

    it('says what’s in the way, and doesn’t open the camera', async () => {
      replies.photos = { ready: false, problem: 'Turn on Apple Intelligence.', waiting: [] };
      open('/?add=lunch&with=photo');
      expect(await screen.findByText('Turn on Apple Intelligence.')).toBeVisible();
      expect(screen.getByRole('button', { name: 'Open the camera' })).toBeDisabled();
      expect(asked.map(({ ask }) => ask)).not.toContain('photograph');
    });

    it('isn’t offered by an iPhone that can’t, or an older app', async () => {
      replies.photos = new Error('There’s no “photos” here.');
      open('/?add=lunch');
      expect(await screen.findByRole('button', { name: 'Scan a barcode' })).toBeVisible();
      await waitFor(() => expect(asked).toContainEqual({ ask: 'photos' }));
      expect(screen.queryByRole('button', { name: 'Take a photo of a meal' })).toBeNull();
    });
  });

  it('disconnects Apple Health before signing out', async () => {
    replies.health = health({ connected: here });
    replies.disconnect = health();
    Object.assign(answers, {
      'GET /targets': [], 'DELETE /health/tokens/4': {}, 'POST /sign-out': {}, [`GET /diary/${today()}`]: emptyDay(today()),
    });
    open('/settings');
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }));
    await waitFor(() => expect(sent.at(-1)?.request).toBe('POST /sign-out'));
    expect(sent.map(({ request }) => request)).toEqual(['DELETE /health/tokens/4', 'POST /sign-out']);
    expect(asked).toContainEqual({ ask: 'disconnect' });
  });
});
