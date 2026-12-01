import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import {
  mpApi, type MpDay, type MpDish, type MpDishBody, type MpDishes, type MpImport, type MpIngredient, type MpShopping,
  type MpWeek,
} from './api';
import { Bar, weekNumber } from './Dagbog';
import { addDays, dayTitle, routeHash, todayLocal, weekStart, type MpTab } from './logic';

/** Madplan (FamilyLog 0.6.0, Søren): the family's dinners. The rest of the
    week first; a week to plan (everyone in the family can change it, and
    "Foreslå" fills the empty days from the family's favourites); 170+
    Danish dishes with ingredients; each person's favourites; and the
    shopping list for what is planned. Nutrition comes from Frida (DTU) once
    the administrator has imported it - until then the page says so.
    0.7.0: a dish can have a picture - the family's own, or the recipe's
    from the page it was imported from - shown on the dish, in the list and
    on the week. */

export function MadplanPage({ tab, week }: { tab: MpTab; week: string | null }) {
  const sub = tab === 'plan' || tab === 'indkob';
  return (
    <div className="fm-page hm-page mp-page">
      <Bar title={tab === 'plan' ? 'Ugens madplan' : tab === 'indkob' ? 'Indkøbsliste' : 'Madplan'}
           back={sub ? routeHash({ name: 'madplan', tab: 'uge', week: null }) : '#/'} />
      {!sub && (
        <nav className="hm-tabs" aria-label="Madplan">
          {([['uge', 'Ugen'], ['retter', 'Retter'], ['favoritter', 'Favoritter']] as const).map(([t, label]) => (
            <a key={t} className={tab === t ? 'on' : ''} href={routeHash({ name: 'madplan', tab: t, week: null })}>{label}</a>
          ))}
        </nav>
      )}
      <main className="hm-form">
        {tab === 'uge' && <RestOfWeek />}
        {tab === 'plan' && <PlanWeek start={weekStart(week ?? todayLocal())} />}
        {tab === 'retter' && <DishList />}
        {tab === 'favoritter' && <Favorites />}
        {tab === 'indkob' && <Shopping start={weekStart(week ?? todayLocal())} />}
      </main>
    </div>
  );
}

// ---- small pieces ------------------------------------------------------------------------------

export function grams(g: number): string {
  if (g >= 1000) return `${(Math.round(g / 100) / 10).toString().replace('.', ',')} kg`;
  return `${g} g`;
}

function kcalLine(d: MpDish): string | null {
  const n = d.nutrition;
  if (!n || n.matched === 0) return null;
  return `${Math.round(n.kcal)} kcal pr. person${n.matched < n.items ? ' (delvis)' : ''}`;
}

function Heart({ dish, onChange }: { dish: MpDish; onChange: (on: boolean) => void }) {
  const [on, setOn] = useState(dish.favorite);
  useEffect(() => setOn(dish.favorite), [dish.favorite]);
  return (
    <button className={`mp-heart${on ? ' on' : ''}`} aria-pressed={on}
            aria-label={on ? `Fjern ${dish.name} fra dine favoritter` : `Gør ${dish.name} til din favorit`}
            onClick={async (e) => {
              e.preventDefault(); e.stopPropagation();
              const next = !on;
              setOn(next);
              try { await mpApi.favorite(dish.id, next); onChange(next); } catch { setOn(!next); }
            }}>{on ? '♥' : '♡'}</button>
  );
}

function DishRow({ d, onFav }: { d: MpDish; onFav?: (on: boolean) => void }) {
  const kcal = kcalLine(d);
  return (
    <a className="mp-row" href={routeHash({ name: 'mpDish', id: d.id })}>
      <span className="mp-row-main">
        <b>{d.name}</b>
        <small>{d.category} · {d.minutes} min{kcal ? ` · ${kcal}` : ''}</small>
        {d.favoredBy.length > 0 && <small className="mp-fans">♥ {d.favoredBy.join(', ')}</small>}
      </span>
      {d.photo && <img className="mp-thumb" src={d.photo.thumb} alt="" loading="lazy" />}
      <Heart dish={d} onChange={(on) => onFav?.(on)} />
    </a>
  );
}

function useErr() {
  const [error, setError] = useState<string | null>(null);
  return { error, setError, fail: (e: unknown) => setError((e as Error).message) };
}

// ---- the rest of the week ------------------------------------------------------------------------

function RestOfWeek() {
  const today = todayLocal();
  const [w, setW] = useState<MpWeek | null>(null);
  const { error, fail } = useErr();
  useEffect(() => { mpApi.week().then(setW).catch(fail); }, []);       // eslint-disable-line react-hooks/exhaustive-deps
  if (error) return <p className="fm-error mp-pad">{error}</p>;
  if (!w) return <p className="fm-note mp-pad">Henter…</p>;
  const rest = w.days.filter((d) => d.day >= today);
  const nextMonday = addDays(w.start, 7);
  return (
    <>
      {rest.map((d) => <DayCard key={d.day} d={d} today={today} />)}
      <div className="mp-actions">
        <a className="fm-primary mp-btn" href={routeHash({ name: 'madplan', tab: 'plan', week: w.start })}>Ret ugens madplan</a>
        <a className="fm-secondary mp-btn" href={routeHash({ name: 'madplan', tab: 'indkob', week: w.start })}>Indkøbsliste</a>
        <a className="fm-secondary mp-btn" href={routeHash({ name: 'madplan', tab: 'plan', week: nextMonday })}>
          Planlæg næste uge (uge {weekNumber(nextMonday)})</a>
      </div>
    </>
  );
}

function DayCard({ d, today }: { d: MpDay; today: string }) {
  const title = d.day === today ? 'I dag' : d.day === addDays(today, 1) ? 'I morgen' : dayTitle(d.day, today);
  const name = d.dish?.name ?? d.text;
  const kcal = d.dish ? kcalLine(d.dish) : null;
  const body = (
    <>
      <span className="mp-day-text">
        <small className="mp-day-when">{title}</small>
        {name ? <b className="mp-day-dish">{name}</b> : <span className="mp-day-empty">Ingen ret endnu</span>}
        {d.dish && <small className="mp-day-meta">⏱ {d.dish.minutes} min{kcal ? ` · ${kcal}` : ''}</small>}
        {d.note && <small className="mp-day-note">{d.note}</small>}
      </span>
      {d.dish?.photo && <img className="mp-day-pic" src={d.dish.photo.thumb} alt="" loading="lazy" />}
    </>
  );
  return d.dish
    ? <a className={`fm-sheet mp-day${d.day === today ? ' mp-today' : ''}`} href={routeHash({ name: 'mpDish', id: d.dish.id })}>{body}</a>
    : <div className={`fm-sheet mp-day${d.day === today ? ' mp-today' : ''}`}>{body}</div>;
}

// ---- a week to plan ------------------------------------------------------------------------------

function PlanWeek({ start }: { start: string }) {
  const today = todayLocal();
  const [w, setW] = useState<MpWeek | null>(null);
  const [pick, setPick] = useState<MpDay | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { error, setError, fail } = useErr();
  useEffect(() => { setW(null); mpApi.week(start).then(setW).catch(fail); }, [start]);  // eslint-disable-line react-hooks/exhaustive-deps

  async function suggest() {
    setBusy(true); setError(null); setNote(null);
    try {
      const r = await mpApi.suggest(start);
      setW(r);
      setNote(r.filled ? `${r.filled} ${r.filled === 1 ? 'dag' : 'dage'} fyldt ud`
        + (r.fromFavorites ? ` - ${r.fromFavorites} fra familiens favoritter` : ' fra hele listen (ingen favoritter passede)')
        : 'Der var ingen tomme dage at fylde ud.');
    } catch (e) { fail(e); }
    finally { setBusy(false); }
  }

  return (
    <>
      <div className="mp-weeknav">
        <a className="hm-step-s" aria-label="Ugen før" href={routeHash({ name: 'madplan', tab: 'plan', week: addDays(start, -7) })}>‹</a>
        <b>Uge {weekNumber(start)}</b>
        <a className="hm-step-s" aria-label="Ugen efter" href={routeHash({ name: 'madplan', tab: 'plan', week: addDays(start, 7) })}>›</a>
      </div>
      {error && <p className="fm-error mp-pad">{error}</p>}
      {!w && !error && <p className="fm-note mp-pad">Henter…</p>}
      {w && (
        <>
          <section className="fm-sheet mp-plan" aria-label={`Uge ${weekNumber(start)}`}>
            {w.days.map((d) => {
              const past = d.day < today;
              const name = d.dish?.name ?? d.text;
              return (
                <button key={d.day} className={`mp-plan-row${past ? ' past' : ''}${d.day === today ? ' mp-today' : ''}`}
                        onClick={() => setPick(d)} aria-label={`${d.weekday}: ${name || 'ingen ret'}`}>
                  <span className="mp-plan-day">{d.weekday.slice(0, 3)}<small>{Number(d.day.slice(8))}.</small></span>
                  <span className="mp-plan-dish">
                    {name ? <b>{name}</b> : <em>Vælg ret…</em>}
                    {d.note && <small>{d.note}</small>}
                  </span>
                </button>
              );
            })}
          </section>
          <div className="mp-actions">
            <button className="fm-primary mp-btn" disabled={busy} onClick={() => void suggest()}>
              {busy ? 'Finder retter…' : 'Foreslå til de tomme dage'}</button>
            {note && <p className="mp-done" role="status">{note}</p>}
            <a className="fm-secondary mp-btn" href={routeHash({ name: 'madplan', tab: 'indkob', week: start })}>Indkøbsliste for ugen</a>
          </div>
          <p className="hm-lead">Forslagene kommer fra familiens favoritter - de mest elskede først, ikke noget I har spist
            de sidste to uger, og hurtige retter mandag til torsdag.</p>
        </>
      )}
      {pick && <DayPicker d={pick} onClose={() => setPick(null)} onSaved={(nw) => { setW(nw); setPick(null); }} />}
    </>
  );
}

/** Choose the dinner of one day: a favourite, a search, or free text. */
function DayPicker({ d, onClose, onSaved }: { d: MpDay; onClose: () => void; onSaved: (w: MpWeek) => void }) {
  const [q, setQ] = useState('');
  const [list, setList] = useState<MpDish[] | null>(null);
  const [mine, setMine] = useState<'family' | ''>('family');
  const [text, setText] = useState(d.dish ? '' : d.text);
  const [note, setNote] = useState(d.note);
  const { error, setError, fail } = useErr();
  useEffect(() => {
    const t = window.setTimeout(() => {
      mpApi.dishes({ q, favorites: q ? '' : mine }).then((r) => setList(r.dishes)).catch(fail);
    }, q ? 250 : 0);
    return () => window.clearTimeout(t);
  }, [q, mine]);                                                   // eslint-disable-line react-hooks/exhaustive-deps

  async function save(body: { dishId?: number | null; text?: string }) {
    setError(null);
    try { onSaved(await mpApi.setDay(d.day, { note, ...body })); } catch (e) { fail(e); }
  }

  return createPortal(
    <div className="fm-scrim mp-scrim" role="dialog" aria-modal="true" aria-label={`${d.weekday} ${d.day}`} onClick={onClose}>
      <div className="mp-sheet" onClick={(e) => e.stopPropagation()}>
        <div className="mp-sheet-head">
          <b>{d.weekday} {Number(d.day.slice(8))}.</b>
          <button className="fm-x" onClick={onClose} aria-label="Luk">×</button>
        </div>
        <input className="mp-search" type="search" placeholder="Søg ret eller ingrediens…" value={q}
               aria-label="Søg ret" onChange={(e) => setQ(e.target.value)} />
        {!q && (
          <div className="hm-range mp-range" role="group" aria-label="Vis">
            <button className={mine === 'family' ? 'on' : ''} onClick={() => setMine('family')}>Favoritter</button>
            <button className={mine === '' ? 'on' : ''} onClick={() => setMine('')}>Alle retter</button>
          </div>
        )}
        <div className="mp-pick-list">
          {list === null && <p className="fm-note">Henter…</p>}
          {list?.length === 0 && <p className="fm-note">{q ? 'Ingen retter passer.' : 'Ingen favoritter endnu - vælg "Alle retter".'}</p>}
          {list?.slice(0, 80).map((x) => (
            <button key={x.id} className={`mp-pick${d.dish?.id === x.id ? ' on' : ''}`} onClick={() => void save({ dishId: x.id })}>
              <b>{x.name}</b><small>{x.category} · {x.minutes} min{x.favoredBy.length ? ` · ♥ ${x.favoredBy.length}` : ''}</small>
            </button>
          ))}
        </div>
        <label className="fm-field"><span className="fm-label">Eller skriv selv</span>
          <span className="mp-inline">
            <input value={text} placeholder="fx Rester, Ude at spise" onChange={(e) => setText(e.target.value)} />
            <button className="fm-secondary" disabled={!text.trim()} onClick={() => void save({ dishId: null, text })}>Gem</button>
          </span>
        </label>
        <label className="fm-field"><span className="fm-label">Note til dagen</span>
          <input value={note} maxLength={300} placeholder="fx Mormor kommer" onChange={(e) => setNote(e.target.value)} />
        </label>
        {error && <p className="fm-error">{error}</p>}
        <div className="mp-sheet-foot">
          {(d.dish || d.text) && <button className="fm-link" onClick={() => void save({ dishId: null, text: '' })}>Ryd dagen</button>}
          {d.dish && <button className="fm-secondary" onClick={() => void save({ dishId: d.dish!.id })}>Gem noten</button>}
        </div>
      </div>
    </div>,
    document.body,
  );
}

// ---- dishes ----------------------------------------------------------------------------------------

function DishList() {
  const [q, setQ] = useState('');
  const [cat, setCat] = useState('');
  const [hidden, setHidden] = useState(false);
  const [r, setR] = useState<MpDishes | null>(null);
  const { error, fail } = useErr();
  useEffect(() => {
    const t = window.setTimeout(() => { mpApi.dishes({ q, category: cat, hidden }).then(setR).catch(fail); }, q ? 250 : 0);
    return () => window.clearTimeout(t);
  }, [q, cat, hidden]);                                            // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <>
      <div className="mp-pad mp-searchbar">
        <input className="mp-search" type="search" placeholder="Søg ret eller ingrediens…" aria-label="Søg ret"
               value={q} onChange={(e) => setQ(e.target.value)} />
        <a className="fm-primary mp-new" href={routeHash({ name: 'mpEdit', id: null })}>+ Ny ret</a>
      </div>
      <div className="mp-cats" role="group" aria-label="Kategori">
        <button className={cat === '' ? 'on' : ''} onClick={() => setCat('')}>Alle</button>
        {r?.categories.map((c) => <button key={c} className={cat === c ? 'on' : ''} onClick={() => setCat(c)}>{c}</button>)}
      </div>
      {error && <p className="fm-error mp-pad">{error}</p>}
      {!r && !error && <p className="fm-note mp-pad">Henter…</p>}
      {r && (
        <section className="fm-sheet mp-list" aria-label="Retter">
          {r.dishes.length === 0 && <p className="fm-note">Ingen retter passer.</p>}
          {r.dishes.map((d) => <DishRow key={d.id} d={d} />)}
        </section>
      )}
      {r && (
        <p className="hm-lead">{r.dishes.length} retter.{' '}
          <button className="fm-link mp-light" onClick={() => setHidden((h) => !h)}>
            {hidden ? 'Skjul de skjulte igen' : 'Vis også skjulte retter'}</button></p>
      )}
    </>
  );
}

function Favorites() {
  const [mine, setMine] = useState<MpDish[] | null>(null);
  const [fam, setFam] = useState<MpDish[] | null>(null);
  const { error, fail } = useErr();
  const load = () => {
    mpApi.dishes({ favorites: 'mine' }).then((r) => setMine(r.dishes)).catch(fail);
    mpApi.dishes({ favorites: 'family' }).then((r) => setFam(r.dishes)).catch(fail);
  };
  useEffect(load, []);                                             // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <>
      {error && <p className="fm-error mp-pad">{error}</p>}
      <h2 className="mp-h">Mine favoritter</h2>
      <section className="fm-sheet mp-list" aria-label="Mine favoritter">
        {mine === null && <p className="fm-note">Henter…</p>}
        {mine?.length === 0 && (
          <p className="fm-note">Ingen endnu. Tryk ♡ ved en ret under <a href={routeHash({ name: 'madplan', tab: 'retter', week: null })}>Retter</a>.</p>
        )}
        {mine?.map((d) => <DishRow key={d.id} d={d} onFav={load} />)}
      </section>
      <h2 className="mp-h">Hele familiens</h2>
      <section className="fm-sheet mp-list" aria-label="Familiens favoritter">
        {fam?.length === 0 && <p className="fm-note">Ingen har valgt favoritter endnu.</p>}
        {fam?.map((d) => <DishRow key={d.id} d={d} onFav={load} />)}
      </section>
      <p className="hm-lead">Familiens favoritter er dem, "Foreslå" bygger ugens madplan af - de mest elskede først.</p>
    </>
  );
}

/** Said once on the dish's page after saving: the dish is there, but its
    picture could not be kept (no failure is silent). */
let afterSave: { id: number; text: string } | null = null;

export function DishPage({ id }: { id: number }) {
  const today = todayLocal();
  const [d, setD] = useState<MpDish | null>(null);
  const [placing, setPlacing] = useState(false);
  const [done, setDone] = useState<string | null>(null);
  const [picBusy, setPicBusy] = useState(false);
  const { error, setError, fail } = useErr();
  useEffect(() => {
    mpApi.dish(id).then(setD).catch(fail);
    if (afterSave?.id === id) { setError(afterSave.text); afterSave = null; }
  }, [id]);                                                           // eslint-disable-line react-hooks/exhaustive-deps

  async function picture(file: File | undefined) {
    if (!file) return;
    setPicBusy(true); setError(null);
    try { setD(await mpApi.uploadPhoto(id, file)); } catch (e) { fail(e); }
    finally { setPicBusy(false); }
  }
  async function noPicture() {
    setPicBusy(true); setError(null);
    try { setD(await mpApi.deletePhoto(id)); } catch (e) { fail(e); }
    finally { setPicBusy(false); }
  }
  const days = useMemo(() => Array.from({ length: 14 }, (_, i) => addDays(today, i)), [today]);

  async function place(day: string) {
    setError(null);
    try {
      await mpApi.setDay(day, { dishId: id });
      setPlacing(false);
      setDone(`Sat på ${dayTitle(day, today).toLowerCase()}.`);
    } catch (e) { fail(e); }
  }
  async function remove() {
    if (!d) return;
    try {
      const r = await mpApi.deleteDish(d.id);
      if (r.hidden) setD({ ...d, hidden: true });
      else window.location.hash = routeHash({ name: 'madplan', tab: 'retter', week: null });
    } catch (e) { fail(e); }
  }

  return (
    <div className="fm-page hm-page mp-page">
      <Bar title="Ret" back={routeHash({ name: 'madplan', tab: 'retter', week: null })} />
      <main className="hm-form">
        {error && <p className="fm-error mp-pad">{error}</p>}
        {!d && !error && <p className="fm-note mp-pad">Henter…</p>}
        {d && (
          <>
            <section className="fm-sheet mp-dish">
              {d.photo && (
                <figure className="mp-hero">
                  <img src={d.photo.url} alt={`Billede af ${d.name}`} />
                  {d.photo.from && (
                    <figcaption>Billede fra {d.url
                      ? <a href={d.url} target="_blank" rel="noreferrer">{d.photo.from}</a> : d.photo.from}</figcaption>
                  )}
                </figure>
              )}
              <div className="mp-dish-head">
                <h1>{d.name}</h1>
                <Heart dish={d} onChange={(on) => mpApi.dish(id).then(setD).catch(() => setD({ ...d, favorite: on }))} />
              </div>
              <p className="mp-dish-meta">{d.category} · ⏱ {d.minutes} min · til {d.servings} personer
                {d.lastEaten ? ` · sidst ${dayTitle(d.lastEaten, today).toLowerCase()}` : ''}</p>
              {d.tags.length > 0 && <div className="hm-tags hm-tags-ro">{d.tags.map((t) => <span key={t}>{t}</span>)}</div>}
              {d.favoredBy.length > 0 && <p className="mp-fans">♥ {d.favoredBy.join(', ')}</p>}
              {d.hidden && <p className="fm-dim">Skjult i listen. <button className="fm-link" onClick={() => mpApi.unhide(d.id).then(setD).catch(fail)}>Vis den igen</button></p>}
              <div className="mp-pic-actions">
                <label className={`fm-link mp-pic-pick${picBusy ? ' busy' : ''}`}>
                  {picBusy ? 'Gemmer billedet…' : d.photo ? 'Skift billede' : '📷 Tilføj et billede'}
                  <input type="file" accept="image/*" hidden disabled={picBusy} aria-label="Billede af retten"
                         onChange={(e) => { void picture(e.target.files?.[0]); e.target.value = ''; }} />
                </label>
                {d.photo && !picBusy && <button className="fm-link" onClick={() => void noPicture()}>Fjern billedet</button>}
              </div>
            </section>
            <Nutrition d={d} />
            <section className="fm-sheet mp-ingredients" aria-label="Ingredienser">
              <h2 className="hm-field-label">Ingredienser til {d.servings} personer</h2>
              {(d.items ?? []).length === 0 && <p className="fm-note">Ingen ingredienser skrevet på.</p>}
              <ul>{(d.items ?? []).map((it, i) => (
                <li key={i}>
                  <span>{it.name}
                    {d.nutrition && <small className="mp-food">{it.food
                      ? `${it.food} · ${it.kcal ?? '?'} kcal${it.eaten != null && it.eaten < 1 ? ` (${Math.round(it.eaten * 100)} % spises)` : ''}`
                      : 'Ikke i Frida - tæller ikke med'}</small>}
                  </span>
                  <b>{grams(it.grams)}{it.piece ? ` (≈ ${Math.max(1, Math.round(it.grams / it.piece))} stk)` : ''}</b></li>
              ))}</ul>
            </section>
            {(d.note || d.url) && (
              <section className="fm-sheet">
                {d.note && <p className="mp-note">{d.note}</p>}
                {d.url && <a href={d.url} target="_blank" rel="noreferrer">Opskriften ↗</a>}
              </section>
            )}
            <div className="mp-actions">
              {done && <p className="mp-done" role="status">{done}</p>}
              {placing ? (
                <div className="fm-sheet mp-place" role="group" aria-label="Vælg dag">
                  {days.map((day) => (
                    <button key={day} className="fm-secondary" onClick={() => void place(day)}>
                      {day === today ? 'I dag' : day === addDays(today, 1) ? 'I morgen' : dayTitle(day, today)}</button>
                  ))}
                </div>
              ) : <button className="fm-primary mp-btn" onClick={() => setPlacing(true)}>Sæt på madplanen</button>}
              <a className="fm-secondary mp-btn" href={routeHash({ name: 'mpEdit', id: d.id })}>Ret retten</a>
              {!d.hidden && (
                <button className="fm-link mp-light" onClick={() => void remove()}>
                  {d.builtin ? 'Skjul retten i listen' : 'Slet retten'}</button>
              )}
            </div>
          </>
        )}
      </main>
    </div>
  );
}

function Nutrition({ d }: { d: MpDish }) {
  const n = d.nutrition;
  if (!n) {
    return (
      <section className="fm-sheet mp-nutrition" aria-label="Næring">
        <p className="fm-note">Næringsindhold kommer, når administratoren har indlæst Frida (DTU's fødevaredatabase)
          i admin-appen under Madplan.</p>
      </section>
    );
  }
  const rows: [string, number, string][] = [['Energi', n.kcal, 'kcal'], ['Protein', n.protein, 'g'],
    ['Fedt', n.fat, 'g'], ['Kulhydrat', n.carbs, 'g'], ['Kostfibre', n.fiber, 'g']];
  return (
    <section className="fm-sheet mp-nutrition" aria-label="Næring">
      <h2 className="hm-field-label">Pr. person</h2>
      <div className="mp-nut-grid">
        {rows.map(([label, v, unit]) => (
          <div key={label}><b>{Math.round(v)}</b><small>{unit}</small><span>{label}</span></div>
        ))}
      </div>
      <p className="fm-dim mp-small">
        {n.matched === n.items ? `Beregnet for alle ${n.items} ingredienser.`
          : `Beregnet for ${n.matched} af ${n.items} ingredienser - resten tæller ikke med.`}
        {' '}Kilde: {d.credit || 'Den Danske Fødevaredatabase, DTU Fødevareinstituttet - CC BY 4.0'}.</p>
    </section>
  );
}

// ---- a dish to write or change -------------------------------------------------------------------

type Row = { ingredient: string; name: string; grams: string; line?: string; group?: string; guessed?: boolean };
const CATS = ['Danske klassikere', 'Kød', 'Kylling', 'Fisk', 'Vegetar', 'Pasta', 'Supper & gryder', 'Fra hele verden', 'Weekend & fest'];
const TAGS = ['hverdag', 'weekend', 'børn', 'billig', 'fest', 'vegetar'];

export function DishEdit({ id, initial, top, onSaved }: {
  id: number | null; initial?: MpImport; top?: ReactNode;
  /** several links being imported: the next one, instead of the dish's page */
  onSaved?: (d: MpDish) => void;
}) {
  const [ings, setIngs] = useState<MpIngredient[]>([]);
  const [f, setF] = useState<Omit<MpDishBody, 'items' | 'minutes' | 'servings'> & { minutes: string; servings: string } | null>(
    initial ? { name: initial.name, category: initial.category, minutes: String(initial.minutes),
                servings: String(initial.servings), tags: ['hverdag'], note: '', url: initial.url }
      : id == null ? { name: '', category: 'Danske klassikere', minutes: '30', servings: '4', tags: ['hverdag'], note: '', url: '' } : null);
  const [rows, setRows] = useState<Row[]>(initial
    ? initial.items.map((it) => ({ ingredient: it.ingredient ?? '', name: it.matched ?? it.name, grams: String(it.grams),
                                   line: it.line, group: it.ingredient ? undefined : it.group, guessed: it.guessed }))
    : id == null ? [{ ingredient: '', name: '', grams: '' }] : []);
  const [keepPic, setKeepPic] = useState(true);
  const [busy, setBusy] = useState(false);
  const { error, setError, fail } = useErr();
  useEffect(() => { mpApi.ingredients().then(setIngs).catch(fail); }, []);           // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (id == null) return;
    mpApi.dish(id).then((d) => {
      setF({ name: d.name, category: d.category, minutes: String(d.minutes), servings: String(d.servings),
             tags: d.tags, note: d.note ?? '', url: d.url ?? '' });
      setRows((d.items ?? []).map((it) => ({ ingredient: it.ingredient, name: it.name, grams: String(it.grams) })));
    }).catch(fail);
  }, [id]);                                                        // eslint-disable-line react-hooks/exhaustive-deps
  const byName = useMemo(() => new Map(ings.map((i) => [i.name.toLowerCase(), i])), [ings]);

  async function save() {
    if (!f) return;
    setBusy(true); setError(null);
    try {
      const items = rows.filter((r) => r.name.trim() || r.grams.trim()).map((r) => {
        const known = byName.get(r.name.trim().toLowerCase());
        return known ? { ingredient: known.key, grams: Number(r.grams) }
          : { name: r.name.trim(), grams: Number(r.grams), group: r.group };
      });
      const d = await mpApi.saveDish({
        ...f, minutes: Number(f.minutes), servings: Number(f.servings), items,
        imageToken: initial?.image && keepPic ? initial.image.token : undefined,
      }, id ?? undefined);
      if (onSaved) { onSaved(d); return; }
      if (d.photoError) afterSave = { id: d.id, text: `Retten er gemt, men billedet kom ikke med: ${d.photoError}` };
      window.location.hash = routeHash({ name: 'mpDish', id: d.id });
    } catch (e) { fail(e); }
    finally { setBusy(false); }
  }

  return (
    <div className="fm-page hm-page mp-page">
      <Bar title={initial ? 'Ny ret fra et link' : id == null ? 'Ny ret' : 'Ret retten'}
           back={id == null ? routeHash({ name: 'madplan', tab: 'retter', week: null }) : routeHash({ name: 'mpDish', id })} />
      <main className="hm-form">
        {top}
        {!f && !error && <p className="fm-note mp-pad">Henter…</p>}
        {initial && (
          <section className="fm-sheet mp-imported" aria-label="Importeret">
            <p><b>Fra {initial.source}:</b> {initial.items.length} ingredienser læst og regnet om til gram - tjek
              mængderne, og ret en ingrediens, der er blevet til den forkerte.</p>
            {initial.servingsGuessed && <p className="mp-warn">Siden siger ikke, hvor mange personer opskriften er til - der står 4. Ret det, hvis det ikke passer.</p>}
            {initial.plain && <p className="fm-dim mp-small">Læst fra sidens tekst - siden har ingen opskriftsdata.</p>}
            {initial.skipped.length > 0 && <p className="fm-dim mp-small">Ikke med: {initial.skipped.join(' · ')}</p>}
            {initial.image && (
              <label className="mp-import-pic">
                <img src={mpApi.pendingPicture(initial.image.token)} alt="Opskriftens billede" />
                <span><input type="checkbox" checked={keepPic} onChange={(e) => setKeepPic(e.target.checked)} />
                  Tag billedet med <small>fra {initial.image.from}</small></span>
              </label>
            )}
            {initial.imageError && <p className="mp-warn">Billedet kom ikke med: {initial.imageError}</p>}
            <p className="fm-dim mp-small">Fremgangsmåden bliver på siden - linket gemmes med retten.</p>
          </section>
        )}
        {f && (
          <>
            <section className="fm-sheet fm-stack">
              <label className="fm-field"><span className="fm-label">Navn</span>
                <input value={f.name} maxLength={120} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
              <label className="fm-field"><span className="fm-label">Kategori</span>
                <select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>
                  {CATS.map((c) => <option key={c}>{c}</option>)}
                </select></label>
              <div className="mp-two">
                <label className="fm-field"><span className="fm-label">Minutter</span>
                  <input type="number" inputMode="numeric" min={1} max={600} value={f.minutes}
                         onChange={(e) => setF({ ...f, minutes: e.target.value })} /></label>
                <label className="fm-field"><span className="fm-label">Personer</span>
                  <input type="number" inputMode="numeric" min={1} max={20} value={f.servings}
                         onChange={(e) => setF({ ...f, servings: e.target.value })} /></label>
              </div>
              <div className="hm-tags" role="group" aria-label="Mærker">
                {TAGS.map((t) => (
                  <button key={t} className={f.tags.includes(t) ? 'on' : ''} aria-pressed={f.tags.includes(t)}
                          onClick={() => setF({ ...f, tags: f.tags.includes(t) ? f.tags.filter((x) => x !== t) : [...f.tags, t] })}>{t}</button>
                ))}
              </div>
            </section>
            <section className="fm-sheet mp-edit-items" aria-label="Ingredienser">
              <h2 className="hm-field-label">Ingredienser (gram til hele retten)</h2>
              <datalist id="mp-ings">{ings.map((i) => <option key={i.key} value={i.name} />)}</datalist>
              {rows.map((r, i) => (
                <div key={i} className="mp-edit-row">
                  <input list="mp-ings" placeholder="Ingrediens" aria-label={`Ingrediens ${i + 1}`} value={r.name}
                         onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, name: e.target.value, ingredient: '', group: undefined } : x)))} />
                  <input type="number" inputMode="numeric" placeholder="g" aria-label={`Gram ${i + 1}`} value={r.grams}
                         onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, grams: e.target.value, guessed: false } : x)))} />
                  <button className="fm-x" aria-label={`Fjern ingrediens ${i + 1}`}
                          onClick={() => setRows(rows.filter((_, j) => j !== i))}>×</button>
                  {r.line && <small className="mp-line">“{r.line}”{r.guessed && <b> · mængden er et gæt</b>}
                    {!r.ingredient && r.group && <> · ny ingrediens</>}</small>}
                </div>
              ))}
              <button className="fm-secondary" onClick={() => setRows([...rows, { ingredient: '', name: '', grams: '' }])}>+ Ingrediens</button>
              <p className="fm-dim mp-small">Vælg fra listen, så kender indkøbslisten og Frida den. En ny ingrediens bliver
                tilføjet til listen.</p>
            </section>
            <section className="fm-sheet fm-stack">
              <label className="fm-field"><span className="fm-label">Fremgangsmåde / note</span>
                <textarea rows={4} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} /></label>
              <label className="fm-field"><span className="fm-label">Link til opskrift</span>
                <input type="url" placeholder="https://…" value={f.url} onChange={(e) => setF({ ...f, url: e.target.value })} /></label>
            </section>
            {error && <p className="fm-error mp-pad">{error}</p>}
            <div className="mp-actions">
              <button className="fm-primary mp-btn" disabled={busy || !f.name.trim()} onClick={() => void save()}>
                {busy ? 'Gemmer…' : 'Gem retten'}</button>
            </div>
          </>
        )}
      </main>
    </div>
  );
}

// ---- a recipe from a link (0.6.1), several of them (0.7.0) -----------------------------------------

export const MAX_LINKS = 20;

/** The links in what was pasted: one per line or with spaces between, at most 20, each once. */
export function linksIn(text: string): string[] {
  const out: string[] = [];
  for (const raw of text.split(/\s+/)) {
    const u = raw.trim().replace(/[,;]+$/, '');
    if (u && !out.includes(u)) out.push(u);
  }
  return out.slice(0, MAX_LINKS);
}

/** Paste a link to a recipe (Valdemarsro, Arla, DK-kogebogen …): the page's
    own recipe data fills in the dish form - name, time, people, the
    ingredients in grams and the picture - to check before saving. Several
    links at once (0.7.0, Søren: "Jo flere opskrifter vi kan scrape, jo
    bedre") are taken one after another: each is checked and saved, or
    skipped, and the end says what was saved. The method stays on the site;
    the link is kept with the dish. */
export function NewDish() {
  const [links, setLinks] = useState<string[]>([]);
  const [at, setAt] = useState(0);
  const [preview, setPreview] = useState<MpImport | null>(null);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<MpDish[]>([]);
  const { error, setError, fail } = useErr();
  const many = links.length > 1;

  async function load(list: string[], n: number) {
    setLinks(list); setAt(n); setPreview(null); setError(null);
    if (n >= list.length) return;
    setBusy(true);
    try { setPreview(await mpApi.importRecipe(list[n])); } catch (e) { fail(e); }
    finally { setBusy(false); }
  }

  // One link, as before: the form below is filled in; an error stays by the box.
  if (!many) {
    if (preview) return <DishEdit key={preview.url} id={null} initial={preview} />;
    return <DishEdit id={null} top={<ImportBox busy={busy} error={error} onLinks={(l) => void load(l, 0)} />} />;
  }

  const bar = (
    <section className="fm-sheet mp-queue" aria-label="Flere links">
      <b>Opskrift {Math.min(at + 1, links.length)} af {links.length}</b>
      <small className="mp-queue-url">{links[at]}</small>
      {saved.length > 0 && <small>Gemt: {saved.map((d) => d.name).join(' · ')}</small>}
    </section>
  );
  if (at >= links.length) {
    return (
      <div className="fm-page hm-page mp-page">
        <Bar title="Opskrifter fra links" back={routeHash({ name: 'madplan', tab: 'retter', week: null })} />
        <main className="hm-form">
          <section className="fm-sheet mp-queue-done" aria-label="Gemte retter">
            <h2 className="hm-field-label">{saved.length} af {links.length} {links.length === 1 ? 'ret' : 'retter'} gemt</h2>
            {saved.length === 0 && <p className="fm-note">Ingen af opskrifterne blev gemt.</p>}
            {saved.map((d) => (
              <a key={d.id} className="mp-row" href={routeHash({ name: 'mpDish', id: d.id })}>
                <span className="mp-row-main"><b>{d.name}</b>
                  <small>{d.category} · {d.minutes} min</small>
                  {d.photoError && <small className="mp-warn">Billedet kom ikke med: {d.photoError}</small>}</span>
                {d.photo && <img className="mp-thumb" src={d.photo.thumb} alt="" />}
              </a>
            ))}
          </section>
          <div className="mp-actions">
            <a className="fm-primary mp-btn" href={routeHash({ name: 'madplan', tab: 'retter', week: null })}>Til retterne</a>
          </div>
        </main>
      </div>
    );
  }
  if (preview) {
    return (
      <DishEdit key={`${at}-${preview.url}`} id={null} initial={preview}
                onSaved={(d) => { setSaved((x) => [...x, d]); void load(links, at + 1); }}
                top={<>{bar}<div className="mp-actions"><button className="fm-secondary mp-btn"
                  onClick={() => void load(links, at + 1)}>Spring denne over</button></div></>} />
    );
  }
  return (
    <div className="fm-page hm-page mp-page">
      <Bar title="Opskrifter fra links" back={routeHash({ name: 'madplan', tab: 'retter', week: null })} />
      <main className="hm-form">
        {bar}
        {busy && <p className="fm-note mp-pad">Henter opskriften…</p>}
        {error && (
          <section className="fm-sheet fm-stack" aria-label="Kunne ikke hentes">
            <p className="fm-error">{error}</p>
            <div className="mp-inline">
              <button className="fm-secondary" onClick={() => void load(links, at)}>Prøv igen</button>
              <button className="fm-primary" onClick={() => void load(links, at + 1)}>
                {at + 1 < links.length ? 'Spring over' : 'Afslut'}</button>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}

/** "Ny ret" starts with this (0.6.3, Søren: "Flyt import ind under ny ret"):
    a link to a recipe fills in the form below - or several links, one per
    line, taken one at a time. */
function ImportBox({ busy, error, onLinks }: { busy: boolean; error: string | null; onLinks: (links: string[]) => void }) {
  const [text, setText] = useState('');
  const links = linksIn(text);
  return (
    <form className="fm-sheet fm-stack mp-importbox" aria-label="Importér fra et link"
          onSubmit={(e) => { e.preventDefault(); if (links.length) onLinks(links); }}>
      <label className="fm-field"><span className="fm-label">Har du et link til opskriften?</span>
        <span className="mp-inline">
          <textarea rows={links.length > 1 ? Math.min(6, links.length + 1) : 1} inputMode="url" value={text}
                    placeholder="https://www.valdemarsro.dk/…" aria-label="Link til opskriften"
                    onChange={(e) => setText(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && links.length === 1) { e.preventDefault(); onLinks(links); } }} />
          <button className="fm-secondary" disabled={busy || links.length === 0}>
            {busy ? 'Henter…' : links.length > 1 ? `Hent ${links.length}` : 'Hent'}</button>
        </span></label>
      {error && <p className="fm-error">{error}</p>}
      <p className="fm-dim mp-small">Opskriftens navn, tid, ingredienser og billede fyldes ind herunder, så du kan tjekke
        dem. Flere links på én gang: ét pr. linje (højst {MAX_LINKS}) - så får du dem en ad gangen. Ellers skriv retten ind selv.</p>
    </form>
  );
}

// ---- shopping list ---------------------------------------------------------------------------------

function Shopping({ start }: { start: string }) {
  const [s, setS] = useState<MpShopping | null>(null);
  const [persons, setPersons] = useState<number | null>(null);
  const [copied, setCopied] = useState(false);
  const key = `mp-shop-${start}`;
  const [checked, setChecked] = useState<Set<string>>(() => {
    try { return new Set(JSON.parse(localStorage.getItem(key) ?? '[]')); } catch { return new Set(); }
  });
  const { error, fail } = useErr();
  const load = () => mpApi.shopping(start).then((r) => { setS(r); setPersons(r.persons); }).catch(fail);
  useEffect(() => { void load(); }, [start]);                      // eslint-disable-line react-hooks/exhaustive-deps

  function toggle(name: string) {
    const next = new Set(checked);
    if (next.has(name)) next.delete(name); else next.add(name);
    setChecked(next);
    try { localStorage.setItem(key, JSON.stringify([...next])); } catch { /* a private window: in memory only */ }
  }
  async function changePersons(n: number) {
    if (n < 1 || n > 20) return;
    setPersons(n);
    try { await mpApi.setPersons(n); await load(); } catch (e) { fail(e); }
  }
  async function copy() {
    if (!s) return;
    const text = s.groups.map((g) => `${g.group}\n${g.items.map((i) => `- ${i.name}: ${grams(i.grams)}`).join('\n')}`).join('\n\n');
    try { await navigator.clipboard.writeText(text); setCopied(true); } catch { setCopied(false); }
  }

  if (error) return <p className="fm-error mp-pad">{error}</p>;
  if (!s) return <p className="fm-note mp-pad">Henter…</p>;
  return (
    <>
      <section className="fm-sheet mp-persons" aria-label="Antal personer">
        <span>Til</span>
        <button className="hm-step-s" aria-label="Færre personer" onClick={() => void changePersons((persons ?? 4) - 1)}>−</button>
        <b>{persons} personer</b>
        <button className="hm-step-s" aria-label="Flere personer" onClick={() => void changePersons((persons ?? 4) + 1)}>+</button>
      </section>
      {s.days.length === 0 ? (
        <p className="fm-sheet fm-note">Der er ingen retter på madplanen fra {dayTitle(s.from, todayLocal()).toLowerCase()} og
          ugen ud. <a href={routeHash({ name: 'madplan', tab: 'plan', week: start })}>Planlæg ugen</a>.</p>
      ) : (
        <>
          <p className="hm-lead">{s.days.map((d) => d.dish).join(' · ')}</p>
          {s.groups.map((g) => (
            <section key={g.group} className="fm-sheet mp-shop" aria-label={g.group}>
              <h2 className="hm-field-label">{g.group}</h2>
              {g.items.map((i) => (
                <label key={i.name} className={`mp-shop-row${checked.has(i.name) ? ' done' : ''}`} title={i.dishes.join(', ')}>
                  <input type="checkbox" checked={checked.has(i.name)} onChange={() => toggle(i.name)} />
                  <span>{i.name}</span>
                  <b>{grams(i.grams)}{i.pieces ? ` · ≈ ${Math.max(1, Math.ceil(i.pieces))} stk` : ''}</b>
                </label>
              ))}
            </section>
          ))}
          <div className="mp-actions">
            <button className="fm-secondary mp-btn" onClick={() => void copy()}>{copied ? 'Kopieret ✓' : 'Kopiér listen'}</button>
          </div>
          <p className="hm-lead">Salt, peber og krydderier er ikke med. Afkrydsningen huskes på denne telefon.</p>
        </>
      )}
    </>
  );
}

/** The front page tile's line: tonight's dinner. */
export function madplanTileLine(w: MpWeek | null): string {
  if (!w) return 'Ugens aftensmad';
  const t = w.days.find((d) => d.day === w.today);
  const name = t?.dish?.name ?? t?.text;
  return name ? `I aften: ${name}` : 'Hvad skal vi have?';
}
