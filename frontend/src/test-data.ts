import type { Food, Nutrient, NutrientList } from './types';

/** A few nutrients the way the API lists them */
export const nutrientList: NutrientList = {
  groups: [{ key: 'general', name: 'General' }, { key: 'fats', name: 'Fats' }, { key: 'minerals', name: 'Minerals' }],
  nutrients: [
    { key: 'energy', name: 'Calories', unit: 'kcal', group: 'general', parent: null, daily_value: 2000 },
    { key: 'fat', name: 'Total fat', unit: 'g', group: 'fats', parent: null, daily_value: 78 },
    { key: 'saturated_fat', name: 'Saturated fat', unit: 'g', group: 'fats', parent: 'fat', daily_value: 20 },
    { key: 'omega_3', name: 'Omega-3', unit: 'g', group: 'fats', parent: 'fat', daily_value: null },
    { key: 'carbs', name: 'Total carbohydrate', unit: 'g', group: 'carbohydrates', parent: null, daily_value: 275 },
    { key: 'protein', name: 'Protein', unit: 'g', group: 'protein', parent: null, daily_value: 50 },
    { key: 'sodium', name: 'Sodium', unit: 'mg', group: 'minerals', parent: null, daily_value: 2300 },
    { key: 'iron', name: 'Iron', unit: 'mg', group: 'minerals', parent: null, daily_value: 18 },
  ],
};

export const nutrients = new Map<string, Nutrient>(nutrientList.nutrients.map((nutrient) => [nutrient.key, nutrient]));

let lastId = 0;

export const food = (changes: Partial<Food> = {}): Food => ({
  id: ++lastId, source: 'usda', name: 'Rice', brand: null, category: null, base_unit: 'g', barcode: null, hidden: false,
  supplement: false,
  nutrients: { energy: 130, carbs: 28 }, calories: changes.nutrients?.energy ?? 130, incomplete: [], checked: false, can_edit: false,
  units: [{ label: 'cup', grams: 158, default_amount: 1 }, { label: 'g', grams: 1, default_amount: 100 }, { label: 'oz', grams: 28.35, default_amount: 1 }],
  ...changes,
});
