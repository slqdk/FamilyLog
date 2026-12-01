/** Madplan's administrator API (FamilyLog 0.6.0): Frida and the ingredient matches. */
export interface FridaStatus {
  foods: number; ingredients: number; matched: number; autoMatched?: number;
  import: { file: string; foods: number; layout: string; columns: string[]; at: string; credit?: string } | null;
}
export interface MpAdminIngredient {
  key: string; name: string; group: string;
  /** the Frida food the catalogue names for it ("" when Frida has none, or for the family's own) */
  hint: string; builtin: boolean; fridaId: number | null; food: string | null;
  kcal: number | null; manual: boolean; used: number;
}
export interface FridaFood { id: number; name: string; group: string; kcal: number | null; protein: number | null;
  fat: number | null; carbs: number | null; fiber: number | null }

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = `${res.status} ${res.statusText}`;
    try { const b = await res.json(); if (b?.detail) detail = String(b.detail); } catch { /* */ }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const mpAdmin = {
  status: () => fetch('/api/madplan/admin/frida').then(json<FridaStatus>),
  upload: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return fetch('/api/madplan/admin/frida', { method: 'POST', body: form }).then(json<FridaStatus>);
  },
  ingredients: (only = '') => fetch(`/api/madplan/admin/ingredients${only ? `?only=${only}` : ''}`).then(json<MpAdminIngredient[]>),
  match: (key: string, body: { fridaId?: number | null; auto?: boolean }) =>
    fetch(`/api/madplan/admin/ingredients/${encodeURIComponent(key)}`, {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    }).then(json<MpAdminIngredient>),
  foods: (q: string) => fetch(`/api/madplan/admin/foods?q=${encodeURIComponent(q)}`).then(json<FridaFood[]>),
};
