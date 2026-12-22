import { QueryClient, useMutation, useQuery, useQueryClient, keepPreviousData } from '@tanstack/react-query';
import { useEffect } from 'react';

import { today } from './lib/dates';
import { DIARY_NEWS, HEALTH_NEWS, MEAL_NEWS, iphoneApp, keyHere, type WaitingMeal } from './lib/iphone';
import type {
  Assistants, AssistantConnection, BarcodeResult, ConnectRequest, Day, Diet, Entry, Food, FoodInput, FoodSummary,
  HelpfulFood, LabelReading, MatchedMeal, Meal, MealieDraft, MealiePage, NutrientList, Nutrients, PhoneToken, Profile,
  ProfileInput, ProfilePreview, RecentFood, Recipe, RecipeInput, RecipeSummary, Session, Shortages, TargetSetting,
  Trends, UnitOption, User, IngredientInput,
} from './types';

/** Something went wrong, with a message that can be shown to the person using the app. */
export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export async function api<T>(path: string, method = 'GET', body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: {
        // Shows the server that a change comes from this app and not another website
        'X-Requested-With': 'smidgen',
        ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("Can't reach the server. Check your connection and try again.", 0);
  }
  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail;
    throw new ApiError(
      typeof detail === 'string' ? detail : `Something went wrong on the server (${response.status}).`,
      response.status,
    );
  }
  return data as T;
}

/** An address with a query, leaving out anything that isn't set */
function withQuery(path: string, query: Record<string, string | number | boolean | undefined | string[]>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (Array.isArray(value)) value.forEach((item) => params.append(key, item));
    else if (value !== undefined && value !== '') params.set(key, String(value));
  }
  return params.size ? `${path}?${params}` : path;
}

export function makeQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        // Asking again doesn't help when the server has said no
        retry: (count, error) => count < 2 && !(error instanceof ApiError && error.status >= 400),
      },
    },
  });
  // Being signed out shows up as a 401 on whatever was asked for next
  const check = (error: unknown) => {
    if (error instanceof ApiError && error.status === 401) void client.invalidateQueries({ queryKey: ['session'] });
  };
  client.getQueryCache().subscribe((event) => { if (event.type === 'updated') check(event.query.state.error); });
  client.getMutationCache().subscribe((event) => { if (event.type === 'updated') check(event.mutation.state.error); });
  return client;
}

// --- Reading ---

export const useSession = () =>
  useQuery({
    queryKey: ['session'],
    queryFn: () => api<Session>('/session'),
    // Keep checking until a new installation has its foods. The server goes on trying, too.
    refetchInterval: (query) => {
      const data = query.state.data;
      const status = data?.user ? data.foods?.status : undefined;
      return status === 'missing' || status === 'loading' ? 3000 : status === 'failed' ? 15_000 : false;
    },
  });

export const useNutrients = () =>
  useQuery({ queryKey: ['nutrients'], queryFn: () => api<NutrientList>('/nutrients'), staleTime: Infinity });

export const useDay = (day: string) =>
  useQuery({ queryKey: ['day', day], queryFn: () => api<Day>(`/diary/${day}`) });

export const useFoodSearch = (query: string, cooking: boolean) =>
  useQuery({
    queryKey: ['search', query, cooking],
    queryFn: () => api<FoodSummary[]>(withQuery('/foods/search', { q: query, cooking: cooking || undefined })),
    enabled: query.length > 0,
    placeholderData: keepPreviousData,
  });

export const useRecentFoods = (meal: Meal | undefined, enabled = true) =>
  useQuery({
    queryKey: ['recent', meal],
    queryFn: () => api<RecentFood[]>(withQuery('/foods/recent', { meal })),
    enabled,
  });

const foodQuery = (id: number | null) => ({ queryKey: ['food', id], queryFn: () => api<Food>(`/foods/${id}`) });

export const useFood = (id: number | null) => useQuery({ ...foodQuery(id), enabled: id !== null });

/** Gets a food's nutrients at the moment someone picks it */
export function useFetchFood() {
  const client = useQueryClient();
  return (id: number) => client.fetchQuery(foodQuery(id));
}

export const useLibrary = (kind: 'custom' | 'scanned' | 'supplements') =>
  useQuery({ queryKey: ['library', kind], queryFn: () => api<FoodSummary[]>(withQuery('/foods', { kind })) });

export const useEntryUnits = (id: number) =>
  useQuery({ queryKey: ['entry-units', id], queryFn: () => api<UnitOption[]>(`/diary/entries/${id}/units`) });

export const useRecipes = () =>
  useQuery({ queryKey: ['recipes'], queryFn: () => api<RecipeSummary[]>('/recipes') });

export const useRecipe = (id: number | null) =>
  useQuery({ queryKey: ['recipe', id], queryFn: () => api<Recipe>(`/recipes/${id}`), enabled: id !== null });

export const useMealieRecipes = (search: string, page: number) =>
  useQuery({
    queryKey: ['mealie', search, page],
    queryFn: () => api<MealiePage>(withQuery('/mealie/recipes', { search, page })),
    placeholderData: keepPreviousData,
  });

export const useMealieDraft = (slug: string) =>
  useQuery({
    queryKey: ['mealie-draft', slug],
    queryFn: () => api<MealieDraft>(`/mealie/recipes/${encodeURIComponent(slug)}`),
    // Someone is editing what this filled in, so don't swap it out underneath them
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });

export const useTrends = (start: string, end: string, nutrients: string[]) =>
  useQuery({
    queryKey: ['trends', start, end, nutrients],
    queryFn: () => api<Trends>(withQuery('/trends', { start, end, nutrient: nutrients })),
    placeholderData: keepPreviousData,
  });

/** What someone has been short on in the two weeks before today */
export const useShortages = () =>
  useQuery({ queryKey: ['shortages', today()], queryFn: () => api<Shortages>(withQuery('/shortages', { today: today() })) });

/** Foods with a lot of one nutrient, in portions someone would have */
export const useHelpfulFoods = (nutrient: string, enabled = true) =>
  useQuery({
    queryKey: ['shortages', today(), nutrient],
    queryFn: () => api<HelpfulFood[]>(withQuery(`/shortages/${nutrient}`, { today: today() })),
    enabled,
  });

export const useProfile = () => useQuery({ queryKey: ['profile'], queryFn: () => api<Profile>('/profile') });

export const useDiet = () => useQuery({ queryKey: ['diet'], queryFn: () => api<Diet>('/diet') });

export const useAssistants = () => useQuery({ queryKey: ['assistants'], queryFn: () => api<Assistants>('/assistants') });

/** An AI app's request to be connected, which ends once it's answered */
export const useConnectRequest = (id: string) =>
  useQuery({ queryKey: ['connect', id], queryFn: () => api<ConnectRequest>(`/assistants/requests/${id}`), retry: false });

export const useProfilePreview = (profile: ProfileInput | null) =>
  useQuery({
    queryKey: ['profile-preview', profile],
    queryFn: () => api<ProfilePreview>('/profile/preview', 'POST', profile),
    enabled: profile !== null,
    placeholderData: keepPreviousData,
    retry: false,
  });

export const useTargets = () =>
  useQuery({ queryKey: ['targets'], queryFn: () => api<TargetSetting[]>('/targets') });

export const usePhoneTokens = () =>
  useQuery({ queryKey: ['tokens'], queryFn: () => api<PhoneToken[]>('/health/tokens') });

export const useUsers = () => useQuery({ queryKey: ['users'], queryFn: () => api<User[]>('/users') });

/** A food and an amount for each thing the iPhone saw on a photo */
export const useMealFoods = ({ id, foods, words }: WaitingMeal) =>
  useQuery({
    queryKey: ['meal-foods', id, words],
    queryFn: async () => {
      // An iPhone can understand more than the server does, which looks for foods and numbers
      const seen = foods.length || !words ? foods : await iphoneApp()?.describe(words) ?? [];
      return api<MatchedMeal>('/foods/match', 'POST', { foods: seen, words: words ?? '' });
    },
    // Someone is editing what this filled in, so don't swap it out underneath them
    staleTime: Infinity,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });

export const scanBarcode = (code: string) => api<BarcodeResult>(`/barcode/${encodeURIComponent(code)}`);

/** Has the iPhone read a label, and the server make sense of it. Null if someone closed the camera. */
export async function readLabel(from: 'camera' | 'library') {
  const photo = await iphoneApp()!.label(from);
  if (!photo) return null;
  const reading = await api<LabelReading>('/foods/label', 'POST', { looks: photo.looks });
  if (reading.nutrients.length < 2) {
    throw new ApiError(
      'No label could be made out on this photo. Get close enough for it to fill the picture, and hold the iPhone still.', 422,
    );
  }
  return { photo, reading };
}

// --- Changing ---

interface Callbacks<Result> {
  onSuccess?: (result: Result) => void;
  onError?: (error: unknown) => void;
}

// Lists on pages of their own. They're forgotten when something in them
// changes, or what was just deleted would show for a moment when the page opens.
const LISTS = ['library', 'recipes', 'search', 'mealie'];

/** A change to send, and the queries whose answers it makes out of date. */
function useChange<Input, Result = void>(send: (input: Input) => Promise<Result>, ...outdated: string[]) {
  const client = useQueryClient();
  const mutation = useMutation({
    mutationFn: send,
    // Done once the new answers are in, so nothing shows the old ones in between
    onSuccess: () => {
      if (outdated.includes('day')) iphoneApp()?.foodChanged();
      return Promise.all(outdated.map((key) => {
        if (LISTS.includes(key)) client.removeQueries({ queryKey: [key], type: 'inactive' });
        return client.invalidateQueries({ queryKey: [key] });
      }));
    },
  });
  const { mutateAsync } = mutation;
  return {
    ...mutation,
    // The library's own version doesn't call back if what was on screen is
    // gone by then, which it is after deleting it
    mutate: (input: Input, { onSuccess, onError }: Callbacks<Result> = {}) =>
      void mutateAsync(input).then(onSuccess, onError ?? (() => {})),
  };
}

// What logging something changes
const DIARY = ['day', 'recent', 'trends', 'shortages'];
// What changing a food changes: recipes are made of foods, and the diary may be corrected too
const FOODS = ['food', 'library', 'search', 'recipes', 'recipe', ...DIARY];

type NewEntry = { day: string; meal: Meal; food_id: number; amount: number; unit: string };

export const useAddEntry = () =>
  useChange(({ day, ...body }: NewEntry) => api<Entry>(`/diary/${day}/entries`, 'POST', body), ...DIARY);

/** Logs all the foods of a meal, or none of them if something's wrong with one */
export const useAddMeal = () =>
  useChange(
    ({ day, ...body }: { day: string; meal: Meal; foods: { food_id: number; amount: number; unit: string }[] }) =>
      api<Entry[]>(`/diary/${day}/meal`, 'POST', body),
    ...DIARY,
  );

export const useAddQuickEntry = () =>
  useChange(
    ({ day, ...body }: { day: string; meal: Meal; name?: string; nutrients: Nutrients }) =>
      api<Entry>(`/diary/${day}/quick-entries`, 'POST', body),
    ...DIARY,
  );

export const useChangeEntry = () =>
  useChange(
    ({ id, ...body }: { id: number; amount?: number; unit?: string; meal?: Meal; day?: string }) =>
      api<Entry>(`/diary/entries/${id}`, 'PATCH', body),
    ...DIARY,
  );

export const useDeleteEntry = () =>
  useChange((id: number) => api<Entry>(`/diary/entries/${id}`, 'DELETE'), ...DIARY);

export const useRestoreEntry = () =>
  useChange((entry: Entry) => {
    const { day, id, ...body } = entry;
    return api<Entry>(`/diary/${day}/restore`, 'POST', body);
  }, ...DIARY);

export const useCopyMeals = () =>
  useChange(
    ({ day, ...body }: { day: string; from_day: string; meal?: Meal; only_missing?: boolean }) =>
      api<{ copied: number }>(`/diary/${day}/copy`, 'POST', body),
    ...DIARY,
  );

export const useSaveFood = (id: number | null) =>
  useChange(
    (food: FoodInput) => {
      const { update_diary, ...body } = food;
      return id === null ? api<Food>('/foods', 'POST', body) : api<Food>(`/foods/${id}`, 'PUT', { ...body, update_diary });
    },
    ...FOODS,
  );

export const useDeleteFood = () => useChange((id: number) => api(`/foods/${id}`, 'DELETE'), ...FOODS);

export const useSaveRecipe = (id: number | null) =>
  useChange(
    (recipe: RecipeInput) => {
      const { update_diary, ...body } = recipe;
      return id === null
        ? api<Recipe>('/recipes', 'POST', body)
        : api<Recipe>(`/recipes/${id}`, 'PUT', { ...body, update_diary });
    },
    ...FOODS,
  );

export const useDeleteRecipe = () => useChange((id: number) => api(`/recipes/${id}`, 'DELETE'), ...FOODS);

export interface MealieImport {
  name: string;
  servings: number;
  cooked_weight_g: number | null;
  ingredients: IngredientInput[];
  matches: Record<string, number>;
}

export const useImportFromMealie = (slug: string) =>
  useChange(
    (body: MealieImport) => api<Recipe>(`/mealie/recipes/${encodeURIComponent(slug)}`, 'POST', body),
    'mealie', ...FOODS,
  );

export const useImportMealieLabel = (slug: string) =>
  useChange(
    (servings: number) => api<Recipe>(`/mealie/recipes/${encodeURIComponent(slug)}/label`, 'POST', { servings }),
    'mealie', ...FOODS,
  );

export const useSaveProfile = () =>
  useChange((body: ProfileInput) => api<Profile>('/profile', 'PUT', body), 'profile', 'session', 'targets', 'day', 'trends', 'shortages');

export const useSaveDiet = () => useChange((body: Diet) => api<Diet>('/diet', 'PUT', body), 'diet', 'shortages');

export const useDisconnect = () => useChange((id: number) => api(`/assistants/${id}`, 'DELETE'), 'assistants');

export const useMakeKey = () =>
  useChange((body: { name: string; can_change: boolean }) => api<AssistantConnection>('/assistants/keys', 'POST', body), 'assistants');

export const useAnswerConnect = (id: string) =>
  useMutation({
    mutationFn: (body: { allow: boolean; can_change: boolean }) =>
      api<{ redirect: string }>(`/assistants/requests/${id}`, 'POST', body),
  });

export const useSetTarget = () =>
  useChange(
    ({ nutrient, ...body }: { nutrient: string; target: number | null; limit: number | null }) =>
      api(`/targets/${nutrient}`, 'PUT', body),
    'targets', 'day', 'trends', 'shortages',
  );

export const useResetTarget = () =>
  useChange((nutrient: string) => api(`/targets/${nutrient}`, 'DELETE'), 'targets', 'day', 'trends', 'shortages');

export const useAddToken = () =>
  useChange((name: string) => api<PhoneToken>('/health/tokens', 'POST', { name }), 'tokens');

const deleteToken = (id: number) => api(`/health/tokens/${id}`, 'DELETE');

export const useDeleteToken = () => useChange(deleteToken, 'tokens');

export const useAddUser = () =>
  useChange((body: { username: string; password: string; is_admin: boolean }) => api<User>('/users', 'POST', body), 'users');

export const useChangeUser = () =>
  useChange(({ id, ...body }: { id: number; is_admin: boolean }) => api<User>(`/users/${id}`, 'PATCH', body), 'users');

export const useResetPassword = () =>
  useChange(({ id, password }: { id: number; password: string }) => api(`/users/${id}/password`, 'POST', { password }));

export const useDeleteUser = () => useChange((id: number) => api(`/users/${id}`, 'DELETE'), 'users');

export const useChangePassword = () =>
  useChange((body: { current_password: string; password: string }) => api('/password', 'POST', body));

export const useLoadFoods = () => useChange<void, unknown>(() => api('/load-foods', 'POST'), 'session');

// --- In the iPhone app ---

export const useAppleHealth = () =>
  useQuery({ queryKey: ['apple-health'], queryFn: () => iphoneApp()!.health(), enabled: iphoneApp() !== null, staleTime: 0 });

/** Connects Apple Health on this iPhone to the diary of whoever is signed in */
export const useConnectAppleHealth = () =>
  useChange(async (person: string) => {
    const made = await api<PhoneToken>('/health/tokens', 'POST', { name: 'iPhone app', reads_diary: true });
    try {
      return await iphoneApp()!.connect(made.token!, made.id, person);
    } catch (problem) {
      // Don't leave a key behind that nothing uses
      await deleteToken(made.id).catch(() => {});
      throw problem;
    }
  }, 'apple-health', 'tokens');

async function disconnectAppleHealth() {
  const app = iphoneApp();
  const status = await app?.health();
  if (!app || !status?.connected) return;
  const key = keyHere(status);
  // It may be gone already, or belong to someone else
  if (key !== null) await deleteToken(key).catch(() => {});
  await app.disconnect();
}

/** Leaves this server, and goes back to where the app asks for one */
export async function changeServer() {
  await disconnectAppleHealth().catch(() => {});
  iphoneApp()!.changeServer();
}

export const useDisconnectAppleHealth = () => useChange(disconnectAppleHealth, 'apple-health', 'tokens');

export const useSyncAppleHealth = () => useChange(() => iphoneApp()!.sync(), 'apple-health');

/** Shows what came in from Apple Health as soon as it has */
export function useAppleHealthNews() {
  const client = useQueryClient();
  useEffect(() => {
    const refresh = () => ['apple-health', 'tokens', 'day', 'trends', 'profile', 'targets']
      .forEach((key) => void client.invalidateQueries({ queryKey: [key] }));
    window.addEventListener(HEALTH_NEWS, refresh);
    return () => window.removeEventListener(HEALTH_NEWS, refresh);
  }, [client]);
}

/**
 * The meals that wait in the iPhone app for someone to check them. Null in a
 * browser, and in an app from before it could do this.
 */
export const useWaitingMeals = () =>
  useQuery({
    queryKey: ['waiting-meals'],
    queryFn: async () => (await iphoneApp()?.waitingMeals().catch(() => null)) ?? null,
    staleTime: 0,
  });

/** Whether labels can be photographed here, which takes the iPhone app */
export const useCanReadLabels = () => !!useWaitingMeals().data?.labels;

/** Shows a new meal as soon as there is one */
export function useMealNews() {
  const client = useQueryClient();
  useEffect(() => {
    const outdated = (...keys: string[]) => () => keys.forEach((key) => void client.invalidateQueries({ queryKey: [key] }));
    const meals = outdated('waiting-meals'), diary = outdated(...DIARY);
    window.addEventListener(MEAL_NEWS, meals);
    window.addEventListener(DIARY_NEWS, diary);
    return () => {
      window.removeEventListener(MEAL_NEWS, meals);
      window.removeEventListener(DIARY_NEWS, diary);
    };
  }, [client]);
}

// --- Signing in and out ---

/** Signing in, setting up, and signing out all start over with nothing remembered. */
export function useSignIn(path: '/sign-in' | '/setup') {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { username: string; password: string }) => api<User>(path, 'POST', body),
    onSuccess: () => client.resetQueries(),
  });
}

export function useSignOut() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      // Or this phone would go on sending its health data here
      await disconnectAppleHealth().catch(() => {});
      return api('/sign-out', 'POST');
    },
    onSuccess: () => client.resetQueries(),
  });
}
