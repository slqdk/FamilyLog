import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { mpApi, type MpDish, type MpWeek } from './api';
import { DishPage, MadplanPage, NewDish, grams, madplanTileLine } from './Madplan';
import { addDays, parseRoute, routeHash, todayLocal, weekStart } from './logic';

const dish = (id: number, name: string, more: Partial<MpDish> = {}): MpDish => ({
  id, name, category: 'Danske klassikere', minutes: 45, tags: ['hverdag'], servings: 4, builtin: true, own: false,
  hidden: false, favorite: false, favoredBy: [], nutrition: null, ...more });

function week(start: string, plan: Record<number, Partial<MpWeek['days'][number]>> = {}): MpWeek {
  const names = ['Mandag', 'Tirsdag', 'Onsdag', 'Torsdag', 'Fredag', 'Lørdag', 'Søndag'];
  return {
    start, end: addDays(start, 6), today: todayLocal(), persons: 4, frida: false,
    days: names.map((weekday, i) => ({ day: addDays(start, i), weekday, dish: null, text: '', note: '', by: null, ...plan[i] })),
  };
}

describe('Madplan routes', () => {
  it('parses and builds every page', () => {
    expect(parseRoute('#/madplan')).toEqual({ name: 'madplan', tab: 'uge', week: null });
    expect(parseRoute('#/madplan/plan/2026-12-07')).toEqual({ name: 'madplan', tab: 'plan', week: '2026-12-07' });
    expect(parseRoute('#/madplan/indkob')).toEqual({ name: 'madplan', tab: 'indkob', week: null });
    expect(parseRoute('#/madplan/ret/12')).toEqual({ name: 'mpDish', id: 12 });
    expect(parseRoute('#/madplan/ret/12/rediger')).toEqual({ name: 'mpEdit', id: 12 });
    expect(parseRoute('#/madplan/ny')).toEqual({ name: 'mpEdit', id: null });
    expect(parseRoute('#/madplan/importer')).toEqual({ name: 'mpImport' });
    expect(routeHash({ name: 'madplan', tab: 'plan', week: '2026-12-07' })).toBe('#/madplan/plan/2026-12-07');
    expect(routeHash({ name: 'madplan', tab: 'uge', week: null })).toBe('#/madplan');
    expect(grams(1250)).toBe('1,3 kg');
    expect(grams(500)).toBe('500 g');
  });
});

describe('Madplan', () => {
  beforeEach(() => { vi.restoreAllMocks(); });

  it('shows the rest of the week, today first, and the tile says tonight', async () => {
    const start = weekStart(todayLocal());
    const todayIdx = (new Date().getDay() + 6) % 7;
    const w = week(start, { [todayIdx]: { dish: dish(1, 'Boller i karry'), note: 'Mormor kommer' } });
    vi.spyOn(mpApi, 'week').mockResolvedValue(w);
    render(<MadplanPage tab="uge" week={null} />);
    expect(await screen.findByText('Boller i karry')).toBeInTheDocument();
    expect(screen.getByText('I dag')).toBeInTheDocument();
    expect(screen.getByText('Mormor kommer')).toBeInTheDocument();
    expect(document.querySelectorAll('.mp-day')).toHaveLength(7 - todayIdx);      // only the rest of the week
    expect(madplanTileLine(w)).toBe('I aften: Boller i karry');
    expect(madplanTileLine(week(start))).toBe('Hvad skal vi have?');
  });

  it('plans a day from the favourites and fills the rest with a suggestion', async () => {
    const start = addDays(weekStart(todayLocal()), 7);
    vi.spyOn(mpApi, 'week').mockResolvedValue(week(start));
    vi.spyOn(mpApi, 'dishes').mockResolvedValue({ dishes: [dish(7, 'Lasagne', { favoredBy: ['mor', 'far'] })],
      categories: [], tags: [], frida: false });
    const setDay = vi.spyOn(mpApi, 'setDay').mockResolvedValue(week(start, { 0: { dish: dish(7, 'Lasagne') } }));
    const suggest = vi.spyOn(mpApi, 'suggest').mockResolvedValue({
      ...week(start, { 0: { dish: dish(7, 'Lasagne') }, 1: { dish: dish(8, 'Tacos') } }), filled: 1, fromFavorites: 1 });
    render(<MadplanPage tab="plan" week={start} />);
    fireEvent.click(await screen.findByRole('button', { name: 'Mandag: ingen ret' }));
    const sheet = await screen.findByRole('dialog');
    fireEvent.click(await within(sheet).findByText('Lasagne'));
    await waitFor(() => expect(setDay).toHaveBeenCalledWith(start, { note: '', dishId: 7 }));
    expect(await screen.findByRole('button', { name: 'Mandag: Lasagne' })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Foreslå til de tomme dage' }));
    expect(await screen.findByText('1 dag fyldt ud - 1 fra familiens favoritter')).toBeInTheDocument();
    expect(suggest).toHaveBeenCalledWith(start);
  });

  it('a dish says when there is no Frida yet, and how much it knows when there is', async () => {
    vi.spyOn(mpApi, 'dish').mockResolvedValueOnce(dish(3, 'Frikadeller', {
      items: [{ ingredient: 'æg', name: 'Æg', grams: 110, group: 'Mejeri & æg', piece: 55 }] }));
    const { unmount } = render(<DishPage id={3} />);
    expect(await screen.findByText(/når administratoren har indlæst Frida/)).toBeInTheDocument();
    expect(screen.getByText('110 g (≈ 2 stk)')).toBeInTheDocument();
    unmount();
    vi.spyOn(mpApi, 'dish').mockResolvedValueOnce(dish(3, 'Frikadeller', {
      nutrition: { kcal: 640.4, protein: 30, fat: 35, carbs: 50, fiber: 6, matched: 8, items: 10 }, items: [] }));
    render(<DishPage id={3} />);
    expect(await screen.findByText('640')).toBeInTheDocument();
    expect(screen.getByText(/for 8 af 10 ingredienser/)).toBeInTheDocument();
  });

  it('a new dish starts with an import from a link, filling the form to check (0.6.1, 0.6.3)', async () => {
    vi.spyOn(mpApi, 'ingredients').mockResolvedValue([
      { key: 'kyllingebryst', name: 'Kyllingebryst', group: 'Kød & fisk', piece: 150 }]);
    const imp = vi.spyOn(mpApi, 'importRecipe').mockResolvedValue({
      name: 'Testgryde', minutes: 75, servings: 4, category: 'Supper & gryder', url: 'https://opskrifter.example/t',
      source: 'opskrifter.example', skipped: ['½ tsk salt'],
      items: [{ line: '600 g kyllingebrystfilet', name: 'kyllingebrystfilet', grams: 600, ingredient: 'kyllingebryst',
                matched: 'Kyllingebryst', group: 'Kød & fisk' },
              { line: '2 tsk røget paprika', name: 'røget paprika', grams: 10, ingredient: null, matched: null, group: 'Kolonial' }] });
    const save = vi.spyOn(mpApi, 'saveDish').mockResolvedValue(dish(99, 'Testgryde'));
    render(<NewDish />);
    expect(screen.getByLabelText('Navn')).toHaveValue('');                    // the empty form is there too
    fireEvent.change(screen.getByPlaceholderText('https://www.valdemarsro.dk/…'), { target: { value: 'https://opskrifter.example/t' } });
    fireEvent.click(screen.getByRole('button', { name: 'Hent' }));
    expect(await screen.findByDisplayValue('Testgryde')).toBeInTheDocument();
    expect(imp).toHaveBeenCalledWith('https://opskrifter.example/t');
    expect(screen.getByText(/Fra opskrifter.example:/)).toBeInTheDocument();
    expect(screen.getByText('Ikke med: ½ tsk salt')).toBeInTheDocument();
    expect(screen.getByText('“600 g kyllingebrystfilet”')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText('Ingrediens 1')).toHaveValue('Kyllingebryst'));
    fireEvent.click(screen.getByRole('button', { name: 'Gem retten' }));
    await waitFor(() => expect(save).toHaveBeenCalledWith({
      name: 'Testgryde', category: 'Supper & gryder', minutes: 75, servings: 4, tags: ['hverdag'], note: '',
      url: 'https://opskrifter.example/t',
      items: [{ ingredient: 'kyllingebryst', grams: 600 }, { name: 'røget paprika', grams: 10 }] }, undefined));
  });
});
