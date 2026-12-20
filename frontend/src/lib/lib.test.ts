import { describe, expect, it } from 'vitest';

import type { Profile, TrendDay } from '../types';
import { averageOf, niceTicks, toPoints } from './chart';
import { addDays } from './dates';
import { aimOf, goalText, standing } from './nutrients';
import { connectLink, isOnlyThisComputer } from './phone';
import { ageOn, hasLifeStages, hasUsualSplit, readDraft, startDraft, switchUnits } from './profile';

describe('comparing with a goal', () => {
  const iron = { target: 8, limit: 45 }, fat = { target: 55, limit: 96 }, saturated = { target: null, limit: 28 };

  it('asks for what makes sense for each nutrient', () => {
    expect([aimOf('fiber', { target: 38, limit: null }), goalText('fiber', { target: 38, limit: null }, 'g')]).toEqual(['least', 'at least 38 g']);
    expect([aimOf('saturated_fat', saturated), goalText('saturated_fat', saturated, 'g')]).toEqual(['most', 'under 28 g']);
    expect([aimOf('fat', fat), goalText('fat', fat, 'g')]).toEqual(['between', '55–96 g']);
    // It has a limit, but nobody should try to get close to it
    expect([aimOf('iron', iron), goalText('iron', iron, 'mg')]).toEqual(['least', 'at least 8 mg']);
    expect(aimOf('fat', { target: 80, limit: null })).toBe('least');
    expect([aimOf('sugars', { target: null, limit: null }), aimOf('sugars', undefined)]).toEqual([null, null]);
  });

  it('fills up toward the least there should be', () => {
    expect(standing('iron', 4, iron)).toMatchObject({ state: 'below', percent: 50, line: { percent: 50, food: 50 } });
    expect(standing('iron', 12, iron)).toMatchObject({ state: 'reached', percent: 150 });
    // 7.96 shows as 8
    expect(standing('iron', 7.96, iron).state).toBe('reached');
  });

  it('has a range to land in', () => {
    const { line, ...low } = standing('fat', 24, fat);
    expect(low).toMatchObject({ state: 'below', passed: null });
    expect(line).toEqual({ percent: 25, food: 25, from: (55 / 96) * 100 });
    expect(standing('fat', 55, fat).state).toBe('reached');
    expect(standing('fat', 96.4, fat).state).toBe('reached');
    expect(standing('fat', 128, fat)).toMatchObject({
      state: 'over', passed: { limit: 96, supplements: false }, line: { percent: 100, food: 100, beyond: 25 },
    });
  });

  it('has nothing to reach when there’s only a limit', () => {
    expect(standing('saturated_fat', 14, saturated)).toMatchObject({ state: 'below', line: { percent: 50 } });
    expect(standing('saturated_fat', 28, saturated).state).toBe('below');
    expect(standing('saturated_fat', 56, saturated)).toMatchObject({ state: 'over', line: { percent: 100, beyond: 50 } });
  });

  it('counts only supplements where a limit is about those', () => {
    const magnesium = { target: 420, limit: null, supplement_limit: 350 };
    expect(standing('magnesium', 700, magnesium, 300)).toMatchObject({ state: 'reached', passed: null });
    expect(standing('magnesium', 500, magnesium, 400)).toMatchObject({
      state: 'over', passed: { limit: 350, supplements: true }, line: { percent: 100, food: 20, beyond: 10 },
    });
  });

  it('says nothing without a goal', () => {
    expect(standing('sugars', 15, { target: null, limit: null })).toEqual({ aim: null, state: 'none', percent: null, passed: null, line: null });
    expect(standing('sugars', 15, undefined).state).toBe('none');
  });
});

describe('charts', () => {
  it('have round numbers on the axis', () => {
    expect(niceTicks(0, 2140)).toEqual([0, 1000, 2000, 3000]);
    expect(niceTicks(0, 14)).toEqual([0, 5, 10, 15]);
    expect(niceTicks(0, 0.7)).toEqual([0, 0.2, 0.4, 0.6, 0.8]);
    expect(niceTicks(179.6, 182.3)).toEqual([179, 180, 181, 182, 183]);
    expect(niceTicks(0, 0)).toHaveLength(5);
  });

  const days = (count: number): TrendDay[] => Array.from({ length: count }, (_, index) => ({
    day: addDays('2026-01-01', index), logged: index % 2 === 0, steps: null, active_kcal: null, weight_kg: null, supplements: {},
    nutrients: (index % 2 === 0 ? { energy: 2000 } : {}) as TrendDay['nutrients'],
  }));

  it('show days one by one, and longer times by the week', () => {
    const month = toPoints(days(30), (day) => day.nutrients.energy);
    expect(month).toHaveLength(30);
    expect(month[1]!.value).toBeNull();

    const quarter = toPoints(days(90), (day) => day.nutrients.energy, 'logged');
    expect(quarter).toHaveLength(13);
    expect(quarter.at(-1)).toEqual({
      label: 'Mar 25 to Mar 31', tick: 'Mar 25', value: 2000, note: 'Average of 3 days logged',
    });
  });

  it('average only what there is', () => {
    expect(averageOf([1, null, 3])).toBe(2);
    expect(averageOf([null])).toBeNull();
  });
});

describe('the profile form', () => {
  const profile: Profile = {
    sex: 'female', birth_date: '1990-03-02', height_cm: 167.6, weight_kg: 68.04, activity: 'light', goal: 'lose',
    life_stage: 'pregnant', protein_pct: 20, carbs_pct: 50, fat_pct: 30, units: 'us', timezone: 'UTC',
    use_phone_activity: false, use_phone_weight: true, phone_weight_kg: null, energy: null,
  };
  const day = '2026-12-18';

  it('shows and reads pounds and feet', () => {
    const draft = startDraft(profile);
    expect(draft).toMatchObject({ height: '5', inches: '6', weight: '150' });
    const { input } = readDraft(draft, day);
    expect(input!.height_cm).toBeCloseTo(167.6);
    expect(input!.weight_kg).toBeCloseTo(68.04);
    expect(input!.life_stage).toBe('pregnant');
  });

  it('keeps the measurements when switching units', () => {
    const metric = switchUnits(startDraft(profile), 'metric', day);
    expect(metric).toMatchObject({ units: 'metric', height: '168', weight: '68' });
  });

  it('knows whether the recommended ranges apply', () => {
    expect(hasUsualSplit(startDraft(profile))).toBe(true);
    expect(hasUsualSplit({ ...startDraft(profile), protein: '20.0' })).toBe(true);
    expect(hasUsualSplit({ ...startDraft(profile), carbs: '40', fat: '40' })).toBe(false);
  });

  it('says what’s wrong', () => {
    const draft = { ...startDraft(profile), height: '15', weight: 'x', protein: '30' };
    const { input, errors } = readDraft(draft, day);
    expect(input).toBeNull();
    expect(errors).toEqual({
      height: 'Check the height.', weight: 'Check the weight.', macros: 'These add up to 110%. They have to make 100%.',
    });
  });

  it('can be left empty', () => {
    const empty = { ...startDraft(profile), sex: '' as const, birth_date: '', height: '', inches: '', weight: '' };
    expect(readDraft(empty, day).input).toMatchObject({ sex: null, birth_date: null, height_cm: null, weight_kg: null, life_stage: 'none' });
  });

  it('only asks about pregnancy where the amounts apply', () => {
    expect(ageOn('1990-12-19', day)).toBe(35);
    expect(ageOn('1990-12-18', day)).toBe(36);
    expect(hasLifeStages(startDraft(profile), day)).toBe(true);
    expect(hasLifeStages(startDraft({ ...profile, sex: 'male' }), day)).toBe(false);
    expect(hasLifeStages(startDraft({ ...profile, birth_date: '1970-01-01' }), day)).toBe(false);
  });
});

describe('connecting a phone', () => {
  it('makes a link with the address and the key', () => {
    const link = connectLink('https://food.example.com/api/health/import', 'sm_abc');
    expect(link).toMatch(/^hcwebhook:\/\/add\?v=1&name=Smidgen&/);
    const params = new URL(link).searchParams;
    expect(params.get('url')).toBe('https://food.example.com/api/health/import');
    expect(params.get('secret')).toBe('sm_abc');
  });

  it('knows which addresses a phone can’t reach', () => {
    expect(['localhost', '127.0.0.1', '[::1]'].every(isOnlyThisComputer)).toBe(true);
    expect(['192.168.1.20', 'food.example.com', 'nas.local'].some(isOnlyThisComputer)).toBe(false);
  });
});
