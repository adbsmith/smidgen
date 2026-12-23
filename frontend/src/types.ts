/** The shapes the API sends and takes. They match backend/app/schemas.py and the describe functions there. */

export type Nutrients = Record<string, number>;

export interface Nutrient {
  key: string;
  name: string;
  unit: 'kcal' | 'g' | 'mg' | 'µg';
  group: string;
  parent: string | null;
  daily_value: number | null;
  /** What it does, in a few sentences */
  about: string;
  /** The NIH's fact sheet about it, if there is one */
  fact_sheet: string | null;
}

export interface NutrientList {
  groups: { key: string; name: string }[];
  nutrients: Nutrient[];
}

export interface User {
  id: number;
  username: string;
  is_admin: boolean;
}

export type UnitSystem = 'us' | 'metric';

export interface Session {
  setup_needed: boolean;
  version: string;
  /** False when someone built it from the code, which can have more in it than the version says */
  released: boolean;
  user: User | null;
  welcomed?: boolean;
  units?: UnitSystem;
  foods?: { status: 'missing' | 'loading' | 'ready' | 'failed'; count?: number; version?: string };
  mealie?: boolean;
}

export interface UnitOption {
  label: string;
  /** Weight of one. Null when nobody has said yet, as for "1 pack" in an imported recipe. */
  grams: number | null;
  default_amount: number;
  /** Not the food's own unit or a standard one, so the recipe has to say what it weighs */
  custom?: boolean;
  /** One of the food's own measures, rather than one that's worked out from them or that every food has */
  own?: boolean;
}

export type BaseUnit = 'g' | 'ml' | 'serving';

export interface FoodSummary {
  id: number;
  source: 'usda' | 'openfoodfacts' | 'usda_branded' | 'custom' | 'recipe';
  name: string;
  brand: string | null;
  category: string | null;
  base_unit: BaseUnit;
  /** Per 100 of the base unit */
  calories: number | null;
  units: UnitOption[];
  hidden: boolean;
  supplement: boolean;
}

export interface RecentFood extends FoodSummary {
  last: { amount: number; unit: string; calories: number | null };
}

export interface Food extends FoodSummary {
  barcode: string | null;
  /** Per 100 of the base unit. A nutrient that isn't here has no data, which isn't zero. */
  nutrients: Nutrients;
  incomplete: string[];
  /** For a scanned product: whether someone has gone over what the online database says */
  checked: boolean;
  can_edit: boolean;
}

export interface FoodInput {
  name: string;
  brand: string | null;
  barcode: string | null;
  base_unit: BaseUnit;
  supplement: boolean;
  nutrients: Nutrients;
  servings: { label: string; grams: number; default_amount?: number }[];
  update_diary?: boolean;
}

export const MEALS = ['breakfast', 'lunch', 'dinner', 'snacks'] as const;
/** What a day in the diary is divided into. Supplements are apart, so it shows what came from food. */
export const SECTIONS = [...MEALS, 'supplements'] as const;
export type Meal = (typeof SECTIONS)[number];

export interface Entry {
  id: number;
  day: string;
  meal: Meal;
  position: number;
  food_id: number | null;
  name: string;
  brand: string | null;
  amount: number;
  unit: string;
  unit_grams: number;
  base_unit: BaseUnit;
  nutrients: Nutrients;
  incomplete: string[];
}

export interface Target {
  nutrient: string;
  target: number | null;
  limit: number | null;
  /** The most to have from supplements alone */
  supplement_limit: number | null;
  basis: 'rda' | 'ai' | 'calories' | 'weight' | 'guideline' | 'daily_value' | 'custom' | 'none';
  note: string | null;
}

export interface TargetSetting extends Target {
  calculated: Pick<Target, 'target' | 'limit' | 'supplement_limit'>;
}

export interface Workout {
  id: number;
  name: string;
  minutes: number;
  energy_kcal: number | null;
  distance_m: number | null;
}

export interface Day {
  day: string;
  meals: Record<Meal, Entry[]>;
  totals: Nutrients;
  /** How much of the totals came from supplements */
  supplements: Nutrients;
  /** For each nutrient, the foods with no data for it */
  missing: Record<string, number[]>;
  /** What was taken on the last day with supplements, except for what's on this day already */
  usual_supplements: { day: string; names: string[] } | null;
  targets: Record<string, Target>;
  activity: { steps: number | null; active_kcal: number | null; weight_kg: number | null; workouts: Workout[] };
}

export interface Ingredient {
  food: Food;
  amount: number;
  unit: string;
  unit_grams: number;
  original_text: string | null;
}

export interface RecipeSummary extends FoodSummary {
  servings: number;
  serving_grams: number;
  calories_per_serving: number;
  mealie_id: string | null;
  /** The nutrients came from the recipe's own nutrition facts */
  from_label: boolean;
}

export interface Recipe extends RecipeSummary, Food {
  cooked_weight_g: number | null;
  notes: string | null;
  mealie_slug: string | null;
  ingredients: Ingredient[];
}

export interface IngredientInput {
  food_id: number;
  amount: number;
  unit: string;
  unit_grams?: number;
  original_text?: string | null;
}

export interface RecipeInput {
  name: string;
  servings: number;
  cooked_weight_g: number | null;
  notes: string | null;
  ingredients: IngredientInput[];
  update_diary?: boolean;
}

export interface MealiePage {
  page: number;
  pages: number;
  total: number;
  recipes: {
    mealie_id: string;
    slug: string;
    name: string;
    servings: number;
    image: string | null;
    recipe_id: number | null;
  }[];
}

export interface MealieIngredient {
  name: string;
  text: string;
  amount: number;
  unit: string | null;
  unit_grams: number | null;
  food: Food | null;
  check: ('food' | 'weight' | 'amount')[];
}

/** The foods in a meal, with when it was if someone said so */
export interface MatchedMeal {
  meal: Meal | null;
  yesterday: boolean;
  foods: MealieIngredient[];
}

export interface MealieDraft {
  mealie_id: string;
  slug: string;
  name: string;
  servings: number;
  ingredients: MealieIngredient[];
  label: Nutrients | null;
  recipe_id: number | null;
}

export interface ProfileInput {
  sex: 'male' | 'female' | null;
  birth_date: string | null;
  height_cm: number | null;
  weight_kg: number | null;
  activity: 'sedentary' | 'light' | 'moderate' | 'very';
  goal: 'lose_faster' | 'lose' | 'maintain' | 'gain' | 'gain_faster';
  life_stage: 'none' | 'pregnant' | 'breastfeeding';
  protein_pct: number;
  carbs_pct: number;
  fat_pct: number;
  units: UnitSystem;
  timezone: string;
  use_phone_activity: boolean;
  use_phone_weight: boolean;
}

export interface EnergyEstimate {
  calories: number;
  bmr: number;
  maintenance: number;
  goal_adjustment: number;
  adjusted_for: 'minimum' | 'underweight' | 'age' | 'life_stage' | null;
}

export interface Profile extends ProfileInput {
  phone_weight_kg: number | null;
  energy: EnergyEstimate | null;
}

export type DietName = 'everything' | 'pescatarian' | 'vegetarian' | 'vegan';
export type Avoidable =
  'milk' | 'egg' | 'fish' | 'shellfish' | 'tree_nut' | 'peanut' | 'wheat' | 'gluten' | 'soy' | 'sesame' | 'pork' | 'beef';

/** What someone doesn't eat, which suggestions leave out */
export interface Diet {
  diet: DietName;
  avoid: Avoidable[];
  /** Other foods, in their own words */
  words: string[];
}

export interface ProfilePreview {
  energy: EnergyEstimate | null;
  targets: Record<'energy' | 'protein' | 'carbs' | 'fat' | 'fiber', Pick<Target, 'target' | 'limit'>>;
}

export interface TrendDay {
  day: string;
  logged: boolean;
  nutrients: Nutrients;
  /** How much of them came from supplements */
  supplements: Nutrients;
  steps: number | null;
  active_kcal: number | null;
  weight_kg: number | null;
}

export interface Trends {
  days: TrendDay[];
  days_logged: number;
  averages: Nutrients;
  /** How much of the averages came from supplements */
  supplements: Nutrients;
  /** Nutrients some foods had no data for, so their averages are probably too low */
  incomplete: string[];
  targets: Record<string, Pick<Target, 'target' | 'limit' | 'supplement_limit'>>;
}

/** How someone's average of a nutrient compares with their target */
export interface Shortage {
  nutrient: string;
  average: number;
  /** How much of the average came from supplements */
  supplements: number;
  target: number;
  /** How much of what they ate has data for it, from 0 to 1 */
  known: number;
}

/** A portion of a food that has something they're short on */
export interface HelpfulFood {
  food: FoodSummary;
  name: string;
  amount: number;
  unit: string;
  calories: number;
  why: 'eaten' | 'recipe' | 'idea';
  /** The day they last had it */
  last: string | null;
  /** How much it has of each nutrient they're short on */
  adds: Nutrients;
}

export interface Shortages {
  start: string;
  end: string;
  /** How many days there are to go by, and how many it takes */
  days: number;
  days_needed: number;
  /** Days with so little logged that a meal must be missing */
  left_out: number;
  short: Shortage[];
  /** Nutrients with too little data to tell */
  unclear: string[];
  /** Nutrients they'd be short on without supplements */
  covered: Shortage[];
  foods: HelpfulFood[];
}

/** An AI app someone connected, by signing in from it or with a key */
export interface AssistantConnection {
  id: number;
  name: string;
  kind: 'app' | 'key';
  /** Where an app that describes itself lives, such as claude.ai */
  from: string | null;
  /** Whether it may log food and add to Mealie's meal plan */
  can_change: boolean;
  created_at: string;
  last_used_at: string | null;
  /** Only there right after a key is made */
  key?: string;
}

export interface Assistants {
  /** What to paste into an AI app */
  address: string;
  /** Whether the connector has an address of its own, set on the server */
  apart: boolean;
  /** What the address's name points to, if the internet can't reach that */
  private_address: string | null;
  connections: AssistantConnection[];
}

/** An AI app asking to be connected */
export interface ConnectRequest {
  app: string;
  from: string | null;
  website: string | null;
  /** Where the browser goes back to */
  returns_to: string;
  wants_changes: boolean;
  connected: boolean;
}

export interface PhoneToken {
  id: number;
  name: string;
  created_at: string;
  last_used_at: string | null;
  last_summary: string | null;
  /** Whether it also gets to see what was eaten, for Apple Health */
  reads_diary: boolean;
  /** Only there right after it's made */
  token?: string;
}

export interface BarcodeResult {
  barcode: string;
  food: Food | null;
  /** Incomplete is a product without a name or calories. The rest of it is in "known". */
  problem: 'not_found' | 'offline' | 'incomplete' | null;
  known: Omit<Food, 'id'> | null;
}

/** Where some text is on a photo: x and y of where it starts and ends, and how high its letters are */
export type PhotoPart = [number, number, number, number, number];
/** A line of a label: a name, and then its amount, if it's known where that is */
export type PhotoLine = [PhotoPart, PhotoPart?];

/** What a label says, worked out from the text on a photo of it */
export interface LabelReading {
  supplement: boolean;
  serving: {
    /** The way it's printed, such as "2/3" */
    amount: string;
    unit: string;
    weight: number | null;
    weight_unit: 'g' | 'ml' | null;
    sure: boolean;
    /** Each line of it */
    where: PhotoLine[];
  } | null;
  /** The serving, for a label that has its amounts in 100 g */
  measures: { label: string; weight: number }[];
  /** For one serving */
  nutrients: {
    key: string;
    /** The way someone would type it, such as "4.5", "15%", or "1000 IU" */
    text: string;
    /** False if it was hard to read, or doesn't go with the rest of the label */
    sure: boolean;
    /** Why it's not the number on the label, if it isn't */
    why: 'insignificant' | 'less_than' | 'added_up' | 'salt' | 'with_fiber' | 'kilojoules' | 'iu' | 'old_percentage' | null;
    /** The line it's on. There can be more, such as for EPA and DHA. */
    where: PhotoLine[];
  }[];
  /** The same from top to bottom, with what a label like this has as well, but wasn't found */
  order: string[];
}
