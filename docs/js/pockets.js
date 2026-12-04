'use strict';
/* Ёмкость карманов гор. −480 (версия 0.20.0, ответ Dr. Joni от 04.12.2026): карман С-1 вмещает 1000 т; карманы С-14, С-15, С-16 считаются
   по геометрии и коэффициентам шахты. Состояние хранится в браузере (ключ lg.pockets).
   Формулы:
     V_геом = S · h                          объём кармана, м³ (h — глубина тупика по плану −480, S — сечение, допущение)
     V_разр = V_геом · k_зап                 разрыхлённая масса занимает 75 % объёма ниши
     γ_р    = γ / k_р                        плотность разрыхлённой массы: порода 2,7 / 1,6 = 1,69 т/м³, руда 3,7 / 1,6 = 2,31 т/м³
     M      = V_разр · γ_р                   вместимость, т
     t_зап  = M / Q_подв · 60                время заполнения ПДМ ST1030 №1 из пустого состояния, мин
     n_ваг  = M / m_ваг                      эквивалент в вагонах (ВДР руды или ВГ-5,8 породы). */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) module.exports = factory();
  else root.LG_POCKETS = factory();
}(typeof self !== 'undefined' ? self : this, function () {
  const KEY = 'lg.pockets';
  const DEFAULTS = {
    c1_t: 1000,                    // карман С-1, т (ответ шахты)
    gamma_rock: 2.7, gamma_ore: 3.7, k_r: 1.6, k_fill: 0.75,
    list: [
      { id: 'c16', name: 'С-16', kind: 'ore',  h: 16, S: 30 },
      { id: 'c15', name: 'С-15', kind: 'rock', h: 11, S: 30 },
      { id: 'c14', name: 'С-14', kind: 'rock', h: 16, S: 30 }],
  };
  const defaults = () => JSON.parse(JSON.stringify(DEFAULTS));
  const num = (v, d, lo, hi) => { const x = parseFloat(v); return Number.isFinite(x) ? Math.min(hi, Math.max(lo, x)) : d; };
  function clean(o) {
    const d = defaults(), s = o && typeof o === 'object' ? o : {};
    const out = { c1_t: num(s.c1_t, d.c1_t, 0, 100000), gamma_rock: num(s.gamma_rock, d.gamma_rock, 1, 6), gamma_ore: num(s.gamma_ore, d.gamma_ore, 1, 8),
      k_r: num(s.k_r, d.k_r, 1, 3), k_fill: num(s.k_fill, d.k_fill, 0.1, 1), list: [] };
    const src = Array.isArray(s.list) && s.list.length ? s.list : d.list;
    out.list = src.slice(0, 6).map((p, i) => {
      const b = d.list.find(x => x.id === (p && p.id)) || d.list[Math.min(i, d.list.length - 1)];
      return { id: String((p && p.id) || ('p' + i)), name: String((p && p.name) || b.name).slice(0, 40),
        kind: p && p.kind === 'ore' ? 'ore' : p && p.kind === 'rock' ? 'rock' : b.kind, h: num(p && p.h, b.h, 1, 200), S: num(p && p.S, b.S, 1, 200) };
    });
    return out;
  }
  function load() { try { return clean(JSON.parse(localStorage.getItem(KEY))); } catch (e) { return defaults(); } }
  function save(s) { try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* без сохранения */ } }
  /* mWag: {ore, rock} т в вагоне; rates: {id: т/ч подвоза в карман}; chainRate — т/ч самосвалов (заполнение С-1). */
  function calc(st, mWag, rates, chainRate) {
    const gOre = st.gamma_ore / st.k_r, gRock = st.gamma_rock / st.k_r;
    const rows = st.list.map(p => {
      const gp = p.kind === 'ore' ? gOre : gRock, mw = mWag ? (p.kind === 'ore' ? mWag.ore : mWag.rock) : 0;
      const Vg = p.S * p.h, Vr = Vg * st.k_fill, M = Vr * gp, q = rates && rates[p.id] > 0 ? rates[p.id] : 0;
      return { p, V_geom: Vg, V_loose: Vr, g_loose: gp, M, wagons: mw > 0 ? M / mw : null, t_fill: q > 0 ? M / q * 60 : null, rate: q };
    });
    const sum = k => rows.filter(r => r.p.kind === k).reduce((s, r) => s + r.M, 0);
    return { rows, c1_t: st.c1_t, g_ore: gOre, g_rock: gRock, M_ore: sum('ore'), M_rock: sum('rock'),
      t_c1: chainRate > 0 ? st.c1_t / chainRate * 60 : null };
  }
  return { KEY, DEFAULTS, defaults, clean, load, save, calc };
}));
