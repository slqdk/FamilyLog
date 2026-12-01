import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, within } from '@testing-library/react';
import { mpApi, type MpDish, type MpImport, type MpWeek } from './api';
import { DishPage, MAX_LINKS, MadplanPage, NewDish, grams, linksIn, madplanTileLine } from './Madplan';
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
              { line: '2 tsk røget paprika', name: 'røget paprika', grams: 10, ingredient: null, matched: null,
                group: 'Krydderier & sovse' }] });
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
    // A new ingredient keeps the shop group the import found for it.
    expect(screen.getByText(/“2 tsk røget paprika” · ny ingrediens/)).toBeInTheDocument();
    await waitFor(() => expect(save).toHaveBeenCalledWith({
      name: 'Testgryde', category: 'Supper & gryder', minutes: 75, servings: 4, tags: ['hverdag'], note: '',
      url: 'https://opskrifter.example/t', imageToken: undefined,
      items: [{ ingredient: 'kyllingebryst', grams: 600 },
              { name: 'røget paprika', grams: 10, group: 'Krydderier & sovse' }] }, undefined));
  });

  const imported = (name: string, more: Partial<MpImport> = {}): MpImport => ({
    name, minutes: 30, servings: 4, category: 'Vegetar', url: `https://opskrifter.example/${name}`,
    source: 'opskrifter.example', skipped: [], image: null, imageError: '',
    items: [{ line: '1 liter Sødmælk', name: 'Sødmælk', grams: 1000, ingredient: 'sødmælk', matched: 'Sødmælk', group: 'Mejeri & æg' }],
    ...more });

  it("the recipe's picture is shown in the form and kept with the dish - unless unticked (0.7.0)", async () => {
    vi.spyOn(mpApi, 'ingredients').mockResolvedValue([{ key: 'sødmælk', name: 'Sødmælk', group: 'Mejeri & æg', piece: 0 }]);
    vi.spyOn(mpApi, 'importRecipe').mockResolvedValue(imported('Grød', {
      image: { token: 'tok-1234567890abcdef', from: 'opskrifter.example' },
      items: [{ line: '1 liter Sødmælk', name: 'Sødmælk', grams: 1000, ingredient: 'sødmælk', matched: 'Sødmælk', group: 'Mejeri & æg' },
              { line: 'Olie til stegning', name: 'Olie', grams: 15, ingredient: 'olie', matched: 'Olie', group: 'Kolonial', guessed: true }] }));
    const save = vi.spyOn(mpApi, 'saveDish').mockResolvedValue(dish(5, 'Grød', { photoError: 'Billedet findes ikke længere - hent opskriften igen.' }));
    const { unmount } = render(<NewDish />);
    fireEvent.change(screen.getByLabelText('Link til opskriften'), { target: { value: 'https://opskrifter.example/Grød' } });
    fireEvent.click(screen.getByRole('button', { name: 'Hent' }));
    const pic = await screen.findByAltText('Opskriftens billede');
    expect(pic).toHaveAttribute('src', '/api/madplan/import/picture/tok-1234567890abcdef?thumb=1');
    expect(screen.getByLabelText(/Tag billedet med/)).toBeChecked();
    expect(screen.getByText(/mængden er et gæt/)).toBeInTheDocument();          // no amount on the recipe's line
    fireEvent.click(screen.getByRole('button', { name: 'Gem retten' }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    expect(save.mock.calls[0][0].imageToken).toBe('tok-1234567890abcdef');
    // The dish was saved but the picture was not kept: its page says so.
    await waitFor(() => expect(window.location.hash).toBe('#/madplan/ret/5'));
    unmount();
    vi.spyOn(mpApi, 'dish').mockResolvedValue(dish(5, 'Grød', { items: [] }));
    const page = render(<DishPage id={5} />);
    expect(await screen.findByText(/Retten er gemt, men billedet kom ikke med: Billedet findes ikke længere/)).toBeInTheDocument();
    page.unmount();
    // Unticked: the dish is saved without it. A picture that could not be fetched says why.
    save.mockClear();
    vi.spyOn(mpApi, 'importRecipe').mockResolvedValue(imported('Suppe', { image: { token: 'tok-abcdefabcdefabcd', from: 'opskrifter.example' } }));
    const second = render(<NewDish />);
    fireEvent.change(screen.getByLabelText('Link til opskriften'), { target: { value: 'https://opskrifter.example/Suppe' } });
    fireEvent.click(screen.getByRole('button', { name: 'Hent' }));
    fireEvent.click(await screen.findByLabelText(/Tag billedet med/));
    fireEvent.click(screen.getByRole('button', { name: 'Gem retten' }));
    await waitFor(() => expect(save).toHaveBeenCalledTimes(1));
    expect(save.mock.calls[0][0].imageToken).toBeUndefined();
    second.unmount();
    vi.spyOn(mpApi, 'importRecipe').mockResolvedValue(imported('Gryde', { imageError: 'Billedet svarede 404.' }));
    render(<NewDish />);
    fireEvent.change(screen.getByLabelText('Link til opskriften'), { target: { value: 'https://opskrifter.example/Gryde' } });
    fireEvent.click(screen.getByRole('button', { name: 'Hent' }));
    expect(await screen.findByText('Billedet kom ikke med: Billedet svarede 404.')).toBeInTheDocument();
    expect(screen.queryByAltText('Opskriftens billede')).toBeNull();
  });

  it('several links are taken one at a time: saved, skipped or failed - and the end says what was saved (0.7.0)', async () => {
    expect(linksIn(' https://a.example/1\nhttps://a.example/2  https://a.example/1,\n\n')).toEqual(['https://a.example/1', 'https://a.example/2']);
    expect(linksIn(Array.from({ length: 30 }, (_, i) => `https://a.example/${i}`).join('\n'))).toHaveLength(MAX_LINKS);
    vi.spyOn(mpApi, 'ingredients').mockResolvedValue([{ key: 'sødmælk', name: 'Sødmælk', group: 'Mejeri & æg', piece: 0 }]);
    const imp = vi.spyOn(mpApi, 'importRecipe')
      .mockResolvedValueOnce(imported('Grød'))
      .mockRejectedValueOnce(new Error('Siden har ingen opskriftsdata (schema.org/Recipe), som kan læses.'))
      .mockResolvedValueOnce(imported('Suppe'))
      .mockResolvedValueOnce(imported('Kage'));
    const save = vi.spyOn(mpApi, 'saveDish')
      .mockResolvedValueOnce(dish(11, 'Grød', { photo: { url: '/p/11', thumb: '/p/11?thumb=1', from: 'opskrifter.example' } }))
      .mockResolvedValueOnce(dish(12, 'Kage'));
    render(<NewDish />);
    fireEvent.change(screen.getByLabelText('Link til opskriften'), {
      target: { value: 'https://a.example/1\nhttps://a.example/2\nhttps://a.example/3\nhttps://a.example/4' } });
    fireEvent.click(screen.getByRole('button', { name: 'Hent 4' }));
    expect(await screen.findByDisplayValue('Grød')).toBeInTheDocument();
    expect(screen.getByText('Opskrift 1 af 4')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Gem retten' }));
    // The second link has no recipe: it says why, and the rest goes on.
    expect(await screen.findByText(/ingen opskriftsdata/)).toBeInTheDocument();
    expect(screen.getByText('Opskrift 2 af 4')).toBeInTheDocument();
    expect(screen.getByText('Gemt: Grød')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Spring over' }));
    expect(await screen.findByDisplayValue('Suppe')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Spring denne over' }));
    expect(await screen.findByDisplayValue('Kage')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Gem retten' }));
    expect(await screen.findByText('2 af 4 retter gemt')).toBeInTheDocument();
    expect(imp.mock.calls.map((c) => c[0])).toEqual(['https://a.example/1', 'https://a.example/2', 'https://a.example/3', 'https://a.example/4']);
    expect(save).toHaveBeenCalledTimes(2);
    const done = screen.getByLabelText('Gemte retter');
    expect(within(done).getByText('Grød').closest('a')).toHaveAttribute('href', '#/madplan/ret/11');
    expect(within(done).getByText('Kage')).toBeInTheDocument();
    expect(done.querySelector('img.mp-thumb')).toHaveAttribute('src', '/p/11?thumb=1');
  });

  it("a dish's picture: shown with where it is from, added, changed and removed (0.7.0)", async () => {
    const photo = { url: '/api/madplan/dishes/3/photo?v=3-abc', thumb: '/api/madplan/dishes/3/photo?v=3-abc&thumb=1', from: 'opskrifter.example' };
    vi.spyOn(mpApi, 'dish').mockResolvedValue(dish(3, 'Risengrød', { items: [], url: 'https://opskrifter.example/groed', photo,
      nutrition: { kcal: 600, protein: 18, fat: 20, carbs: 80, fiber: 2, matched: 1, items: 1 } }));
    const up = vi.spyOn(mpApi, 'uploadPhoto').mockResolvedValue(dish(3, 'Risengrød', { items: [],
      photo: { url: '/api/madplan/dishes/3/photo?v=3-own', thumb: '/x', from: '' } }));
    const del = vi.spyOn(mpApi, 'deletePhoto').mockResolvedValue(dish(3, 'Risengrød', { items: [], photo: null }));
    render(<DishPage id={3} />);
    expect(await screen.findByAltText('Billede af Risengrød')).toHaveAttribute('src', photo.url);
    expect(screen.getByText('opskrifter.example').closest('a')).toHaveAttribute('href', 'https://opskrifter.example/groed');
    const file = new File(['x'], 'ret.jpg', { type: 'image/jpeg' });
    fireEvent.change(screen.getByLabelText('Billede af retten'), { target: { files: [file] } });
    await waitFor(() => expect(up).toHaveBeenCalledWith(3, file));
    await waitFor(() => expect(screen.getByAltText('Billede af Risengrød')).toHaveAttribute('src', '/api/madplan/dishes/3/photo?v=3-own'));
    expect(screen.queryByText(/Billede fra/)).toBeNull();                        // the family's own: no source line
    fireEvent.click(screen.getByRole('button', { name: 'Fjern billedet' }));
    await waitFor(() => expect(del).toHaveBeenCalledWith(3));
    await waitFor(() => expect(screen.queryByAltText('Billede af Risengrød')).toBeNull());
    expect(screen.getByText('📷 Tilføj et billede')).toBeInTheDocument();
    // A picture the server refuses says why.
    up.mockRejectedValueOnce(new Error('Billedet kunne ikke læses (JPEG, PNG eller WebP).'));
    fireEvent.change(screen.getByLabelText('Billede af retten'), { target: { files: [file] } });
    expect(await screen.findByText('Billedet kunne ikke læses (JPEG, PNG eller WebP).')).toBeInTheDocument();
  });

  it('the dish list and the week show the picture; the bought-but-not-eaten share is said', async () => {
    const photo = { url: '/p/7', thumb: '/p/7?thumb=1', from: '' };
    vi.spyOn(mpApi, 'dishes').mockResolvedValue({ dishes: [dish(7, 'Lasagne', { photo }), dish(8, 'Tacos')], categories: [], tags: [], frida: false });
    const list = render(<MadplanPage tab="retter" week={null} />);
    expect(await screen.findByText('Lasagne')).toBeInTheDocument();
    expect(document.querySelectorAll('img.mp-thumb')).toHaveLength(1);
    expect(document.querySelector('img.mp-thumb')).toHaveAttribute('src', '/p/7?thumb=1');
    list.unmount();
    const start = weekStart(todayLocal());
    const todayIndex = (new Date(`${todayLocal()}T12:00:00`).getDay() + 6) % 7;
    vi.spyOn(mpApi, 'week').mockResolvedValue(week(start, { [todayIndex]: { dish: dish(7, 'Lasagne', { photo }), text: 'Lasagne' } }));
    const wk = render(<MadplanPage tab="uge" week={null} />);
    expect(await screen.findByText('Lasagne')).toBeInTheDocument();
    expect(document.querySelector('img.mp-day-pic')).toHaveAttribute('src', '/p/7?thumb=1');
    wk.unmount();
    vi.spyOn(mpApi, 'dish').mockResolvedValue(dish(9, 'Hønsekødssuppe', {
      nutrition: { kcal: 500, protein: 40, fat: 20, carbs: 30, fiber: 4, matched: 1, items: 1 },
      items: [{ ingredient: 'kylling_hel', name: 'Hel kylling', grams: 1400, group: 'Kød & fisk', piece: 1400,
                food: 'Kylling, kød og skind, rå', kcal: 1583, eaten: 0.65 }] }));
    render(<DishPage id={9} />);
    expect(await screen.findByText('Kylling, kød og skind, rå · 1583 kcal (65 % spises)')).toBeInTheDocument();
  });
});
