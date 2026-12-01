import { useEffect, useState } from 'react';
import { mpAdmin, type FridaFood, type FridaStatus, type MpAdminIngredient } from './api';

/** Madplan (FamilyLog 0.6.0): import Frida, and check which Frida food each
    ingredient has. 0.7.0: every ingredient of the catalogue names its Frida
    food (0.6.x matched by shared words - kartofler became the chips); the
    family's own ingredients get a food that begins with their name. A match
    set here by hand stays through a new import. */
export function MadplanAdmin() {
  const [st, setSt] = useState<FridaStatus | null>(null);
  const [rows, setRows] = useState<MpAdminIngredient[] | null>(null);
  const [only, setOnly] = useState<'' | 'unmatched'>('');
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  const load = () => {
    mpAdmin.status().then(setSt).catch((e) => setError((e as Error).message));
    mpAdmin.ingredients(only).then(setRows).catch((e) => setError((e as Error).message));
  };
  useEffect(load, [only]);                                         // eslint-disable-line react-hooks/exhaustive-deps

  async function upload(file: File) {
    setBusy(true); setError(null); setNote(null);
    try {
      const r = await mpAdmin.upload(file);
      setSt(r);
      setNote(`Imported ${r.foods} foods. ${r.autoMatched ?? 0} of ${r.ingredients} ingredients have their Frida food - see below.`);
      mpAdmin.ingredients(only).then(setRows).catch(() => {});
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  function replace(row: MpAdminIngredient) {
    setRows((rs) => rs?.map((r) => (r.key === row.key ? row : r)) ?? null);
    mpAdmin.status().then(setSt).catch(() => {});
  }

  const shown = (rows ?? []).filter((r) => !q || `${r.name} ${r.food ?? ''}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="fma">
      <header className="fma-head">
        <span className="fma-title">Madplan</span>
        <span className="fma-stats">The family plans dinners on the front page. Here: Frida, DTU's food composition
          database, for the nutrition per portion.</span>
      </header>
      <div className="fma-main fma-scroll fma-pad mpa">
        <section className="settings-group" data-help="madplan.frida">
          <div className="settings-group-head"><h2>Frida</h2></div>
          <p className="settings-note">
            Download DTU's dataset <b>FCDB_x.y_Dataset.xlsx</b> from{' '}
            <a href="https://doi.org/10.11583/DTU.32312844" target="_blank" rel="noreferrer">DTU Data (doi.org/10.11583/DTU.32312844)</a>{' '}
            and upload it here as it is. A table exported from fcdb.fooddata.dk (Excel or CSV) works too. A new import
            replaces the old one; matches set by hand are kept.
          </p>
          {st && (
            <p className="settings-note">
              {st.foods ? <>{st.foods} foods from <b>{st.import?.file}</b> ({st.import?.layout}, {st.import?.at.slice(0, 10)}).
                {' '}{st.matched} of {st.ingredients} ingredients have a match.
                {st.import?.credit && <><br /><small>{st.import.credit}</small></>}</>
                : <b>Not imported yet - the dishes show no nutrition until it is.</b>}
            </p>
          )}
          <div className="mpa-upload">
            <input type="file" accept=".xlsx,.xlsm,.csv,.txt" aria-label="Frida file" disabled={busy}
                   onChange={(e) => { const f = e.target.files?.[0]; if (f) void upload(f); e.target.value = ''; }} />
            {busy && <span>Importing…</span>}
            {note && <span className="fma-ok">{note}</span>}
            {error && <span className="fma-error">{error}</span>}
          </div>
        </section>
        <section className="settings-group" data-help="madplan.ingredients">
          <div className="settings-group-head"><h2>Ingredients and their Frida food</h2></div>
          <div className="mpa-filter">
            <input type="search" placeholder="Filter…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Filter ingredients" />
            <label><input type="checkbox" checked={only === 'unmatched'} onChange={(e) => setOnly(e.target.checked ? 'unmatched' : '')} /> Only those without a match</label>
          </div>
          {!st?.foods && <p className="settings-note">Import Frida first - then each ingredient gets its food.</p>}
          <table className="mpa-table">
            <thead><tr><th>Ingredient</th><th>Frida food</th><th>kcal/100 g</th><th>Used in</th><th /></tr></thead>
            <tbody>
              {shown.map((r) => (
                <tr key={r.key}>
                  <td>{r.name}<small>{r.group}{r.builtin ? '' : ' · the family\'s own'}</small></td>
                  <td className={r.food ? '' : 'none'}>
                    {r.food ?? (r.builtin && !r.hint && !r.manual ? 'Not in Frida' : 'No match')}
                    {r.manual && <small>set by hand</small>}
                    {!r.food && r.builtin && r.hint && !r.manual && <small>the file has no “{r.hint}”</small>}
                    {open === r.key && <FoodPicker hint={r.hint || r.name} onPick={async (id) => {
                      try { replace(await mpAdmin.match(r.key, { fridaId: id })); setOpen(null); }
                      catch (e) { setError((e as Error).message); }
                    }} />}
                  </td>
                  <td>{r.kcal ?? ''}</td>
                  <td>{r.used} dishes</td>
                  <td>
                    {st?.foods ? <button className="ghost-btn sm" onClick={() => setOpen(open === r.key ? null : r.key)}>{open === r.key ? 'Close' : 'Change'}</button> : null}
                    {r.manual && <button className="ghost-btn sm" onClick={() => mpAdmin.match(r.key, { auto: true }).then(replace).catch((e) => setError((e as Error).message))}>Auto</button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </div>
  );
}

function FoodPicker({ hint, onPick }: { hint: string; onPick: (id: number | null) => void }) {
  const [q, setQ] = useState(hint.split(/[\s,(]+/)[0]);       // the food's first word: every kind of it
  const [foods, setFoods] = useState<FridaFood[]>([]);
  useEffect(() => {
    const t = window.setTimeout(() => { mpAdmin.foods(q).then(setFoods).catch(() => setFoods([])); }, 200);
    return () => window.clearTimeout(t);
  }, [q]);
  return (
    <div className="mpa-pick">
      <input type="search" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search Frida" />
      {foods.map((f) => (
        <button key={f.id} className="ghost-btn sm" onClick={() => onPick(f.id)}>{f.name} <small>{f.kcal ?? '?'} kcal</small></button>
      ))}
      <button className="ghost-btn sm" onClick={() => onPick(null)}>No Frida food (leave it out)</button>
    </div>
  );
}
