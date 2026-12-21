'use strict';
/* Страница «Обзор»: три блока (электровозы с АТУ и ортов, автосамосвалы, ПДМ на погрузке с АТУ), ключевые параметры, карта разделов. */

function tile(value, label, cls) {
  return `<div class="tile${cls ? ' ' + cls : ''}"><div class="v">${value}</div><div class="l">${esc(label)}</div></div>`;
}
function planClass(p) { return p >= 1 ? 'ok' : p >= 0.9 ? 'warn' : 'bad'; }

function renderLast(last) {
  const box = $('#lastCard');
  if (!last.has) {
    box.innerHTML = '<h3>Последний расчёт электровозов</h3><p>Расчёт ещё не выполнялся.</p>' +
      '<a class="btn primary" href="locos.html">Перейти к расчёту электровозов</a>';
    return;
  }
  const R = last.result, k = R.kpi, d = R.derived;
  const dead = R.checks && R.checks.deadlock;
  let h = '<h3>Последний расчёт электровозов</h3>';
  if (dead) h += '<div class="banner err">Составы заблокировали друг друга: показатели этого расчёта использовать нельзя (см. страницу «Электровозы»).</div>';
  h += `<p class="hint">${esc(lastBannerText(last))}${last.stale ? ' Справочник изменён после расчёта: результат устарел.' : ''}</p>`;
  h += '<div class="tiles">' +
    tile(fmt(k.tonnes, 0) + ' т', 'выгружено на КДРВ', dead ? 'bad' : planClass(k.plan_pct)) +
    tile(pct(k.plan_pct), 'выполнение плана ' + fmt(d.plan_total, 0) + ' т', dead ? 'bad' : planClass(k.plan_pct)) +
    tile(fmt(k.trains, 0), 'составов выгружено') +
    tile(pct(k.util_mean), 'средняя загрузка электровозов') +
    tile(k.cycle_mean == null ? '—' : mins(k.cycle_mean) + ' мин', 'средний цикл электровоза') + '</div>';
  h += '<p class="row"><a class="btn primary" href="animation.html">Анимация</a><a class="btn" href="kpi.html">Показатели</a>' +
    '<a class="btn" href="charts.html">Графики</a><a class="btn" href="locos.html">Новый расчёт электровозов</a></p>';
  box.innerHTML = h;
}

function sysName(x) { return x.key === 'GSC' ? 'Откаточные орты 26–28 (GSC)' : 'АТУ, пост С-20 (SLC)'; }

/* Откатка по системам: факт последнего расчёта отдельно для АТУ и для ортов. */
function renderSystems(last) {
  const box = $('#sysCard');
  if (!last.has) { box.innerHTML = '<h3>Откатка по системам</h3><p class="hint">Появится после расчёта электровозов.</p>'; return; }
  const R = last.result, k = R.kpi, sys = k.systems || [], dyn = R.params && R.params.dyn_disp === 1;
  const sc = x => x >= 1 ? 'ok' : x >= 0.9 ? 'warn' : 'bad';
  let h = '<h3>Откатка по системам (последний расчёт)</h3><div class="scroll"><table><tr><th class="l">Откуда</th><th>Составов</th><th>Выгружено, т</th><th>План, т</th><th>Выполнение</th></tr>';
  if (sys.length > 1) {
    sys.forEach(x => {
      h += `<tr><td class="l">${esc(sysName(x))}</td><td>${fmt(x.trains, 0)}</td><td>${fmt(x.tonnes, 0)}</td><td>${fmt(x.plan, 0)}</td>` +
        `<td><span class="flag ${sc(x.plan_pct)}">${pct(x.plan_pct)}</span></td></tr>`;
    });
    h += `<tr><td class="l"><b>Всего</b></td><td><b>${fmt(k.trains, 0)}</b></td><td><b>${fmt(k.tonnes, 0)}</b></td><td><b>${fmt(R.derived.plan_total, 0)}</b></td>` +
      `<td><span class="flag ${sc(k.plan_pct)}">${pct(k.plan_pct)}</span></td></tr>`;
  } else {
    h += `<tr><td class="l">${esc(sysName({ key: 'SLC' }))}</td><td>${fmt(k.trains, 0)}</td><td>${fmt(k.tonnes, 0)}</td><td>${fmt(R.derived.plan_total, 0)}</td>` +
      `<td><span class="flag ${sc(k.plan_pct)}">${pct(k.plan_pct)}</span></td></tr>`;
  }
  h += '</table></div>';
  const r = R.resources || {};
  if (dyn && r.kdrv_trains) {
    const kt = r.kdrv_trains, tot = kt[0] + kt[1];
    h += `<p class="hint">Электровозы не закреплены за системой. На КДРВ №2 / КДРВ №1: ${kt[0]} / ${kt[1]}` +
      (tot ? ` (${Math.round(100 * kt[1] / tot)} % на КДРВ №1)` : '') + `; переводов стрелки ${r.sw_events}.</p>`;
  }
  box.innerHTML = h;
}

function renderBottleneck(sch) {
  const c = sch.capacity;
  const low = c.links.find(l => l.key === c.bottleneck);
  let h = '<h3>Пропускная способность откатки (оценка без имитации)</h3>';
  if (c.systems && c.systems.length > 1) {
    h += '<div class="scroll"><table><tr><th class="l">Система</th><th>Составов/ч</th><th>За смену, т</th><th class="l">Лимитирующее звено</th></tr>';
    c.systems.forEach(x => {
      h += `<tr><td class="l">${esc(sysName(x))}</td><td>${fmt(x.rate_min, 2)}</td><td>${fmt(x.tonnes_ref, 0)}</td><td class="l">${esc(x.bottleneck_name)}</td></tr>`;
    });
    h += '</table></div>';
  }
  h += `<p>Наименьшую пропускную способность имеет звено «${esc(low.name)}»: ${fmt(low.rate, 2)} составов/ч. ` +
    `Для плана ${fmt(c.plan_shift, 0)} т за смену нужно ${fmt(c.required_rate, 2)} составов/ч.</p>`;
  h += `<p>Ориентир выпуска за смену: ${fmt(c.trains_ref, 1)} составов (${fmt(c.tonnes_ref, 0)} т, ${pct(c.plan_pct_ref)} плана).</p>`;
  h += '<a class="btn" href="scheme.html">Схема и пропускная способность</a>';
  $('#bnCard').innerHTML = h;
}

/* Автосамосвалы MT436: цепочка забой −402 → АТУ → С-1 (аналитический расчёт страницы «ПДМ и самосвалы»). */
function renderTrucks(P, blk, t) {
  const c = t.plan_pct == null ? '' : planClass(t.plan_pct);
  const row = (a, b, n) => `<tr><td class="l">${a}</td><td>${b}</td><td class="l note">${n}</td></tr>`;
  let h = '<div class="tiles">' +
    tile(fmt(t.tonnes_shift, 0) + ' т', 'за смену по цепочке −402 + АТУ', c) +
    tile(t.plan_pct == null ? '—' : pct(t.plan_pct), 'плана ' + fmt(t.plan, 0) + ' т', c) +
    tile(fmt(t.rate, 0) + ' т/ч', 'производительность цепочки') +
    tile(fmt(t.loads_per_shift, 0), 'рейсов самосвалов за смену') +
    tile(t.required_trucks + ' из ' + t.n_truck, 'самосвалов нужно / в работе', t.required_trucks <= t.n_truck ? 'ok' : 'bad') + '</div>';
  h += '<div class="scroll"><table><tr><th class="l">Звено цепочки</th><th>т/ч</th><th class="l">Формула</th></tr>';
  t.parts.forEach(x => {
    h += `<tr${x.key === t.bottleneck ? ' class="hot"' : ''}><td class="l">${esc(x.name)}${x.key === t.bottleneck ? ' <span class="badge">узкое место</span>' : ''}</td><td>${fmt(x.rate, 0)}</td><td class="l note">${x.formula}</td></tr>`;
  });
  h += '</table></div><div class="scroll"><table>' +
    row('Цикл самосвала', fmt(t.t_cycle / 60, 1) + ' мин', 'постановка + погрузка + ход гружёного + разгрузка + ход порожнего') +
    row('Рейсов одного самосвала за смену', fmt(t.trips_per_truck, 1), 'T<sub>эф</sub> / t<sub>ц</sub>') +
    row('Производительность одного самосвала', fmt(t.rate_truck, 0) + ' т/ч', 'G<sub>ф</sub> · 3600 / t<sub>ц</sub>, G<sub>ф</sub> = ' + fmt(t.load.g_fact, 1) + ' т') +
    '</table></div><p class="hint">Однополосный проезд даёт нижнюю оценку: разъезды на −402 и АТУ неизвестны (F2, F3). ' +
    '<a class="btn" href="trucks.html">Подробный расчёт и породная смена</a></p>';
  $('#trkCard').innerHTML = h;
}

/* ПДМ ST1030 №2: погрузка вагонов состава у С-20 на АТУ; ПДМ ST1030 №1 подвозит груз из С-1 в карманы. */
function renderPdm(P, sch, t, last) {
  const sl = (sch.capacity.systems || []).find(x => x.key === 'SLC');
  const links = sl ? sl.links : sch.capacity.links;
  const lk = key => links.find(l => l.key === key);
  const n = P.n_wagons, mTrain = n * P.m_wag;
  const norm = P.t_wag_atu > 0;
  const tPdm = norm ? Math.max(P.t_wag_atu - P.t_podacha, 1) : (P.n_kov || 1) * P.t_pdm;
  const tWag = P.t_podacha + tPdm, tPost = norm ? 0 : P.t_post;
  const tTrain = tPost + n * tWag;
  const rLoader = lk('loader'), rPost = lk('posts');
  const trainsPerHour = Math.min(rLoader ? rLoader.rate : Infinity, rPost ? rPost.rate : Infinity);
  const busy = last.has && last.result.resources ? last.result.resources.loader : null;
  const row = (a, b, nn) => `<tr><td class="l">${a}</td><td>${b}</td><td class="l note">${nn}</td></tr>`;
  let h = '<div class="tiles">' +
    tile(fmt(tTrain / 60, 1) + ' мин', 'погрузка состава из ' + fmt(n, 0) + ' вагонов') +
    tile(fmt(tWag / 60, 2) + ' мин', 'на один вагон') +
    tile(fmt(trainsPerHour, 2) + ' сост/ч', 'потолок погрузки с АТУ') +
    tile(fmt(trainsPerHour * mTrain, 0) + ' т/ч', 'в тоннах, состав ' + fmt(mTrain, 0) + ' т') +
    tile(busy == null ? '—' : pct(busy), 'занятость ПДМ в последнем расчёте') + '</div>';
  h += '<div class="scroll"><table>' +
    row('Подача вагона', fmt(P.t_podacha, 0) + ' с', 't<sub>подача</sub>') +
    row('Работа ПДМ ST1030 №2 на вагон', fmt(tPdm, 0) + ' с',
      norm ? 't<sub>ваг,АТУ</sub> − t<sub>подача</sub> = ' + fmt(P.t_wag_atu, 0) + ' − ' + fmt(P.t_podacha, 0) + ' (норма хронометража 2,65 мин на вагон)'
           : 'n<sub>ков</sub> · t<sub>ПДМ</sub> = ' + fmt(P.n_kov || 1, 0) + ' · ' + fmt(P.t_pdm, 1)) +
    row('Постановка состава', fmt(tPost, 0) + ' с', norm ? 'входит в норму 21,2 мин на состав' : 't<sub>пост</sub>') +
    row('Погрузка состава', fmt(tTrain, 0) + ' с', 't<sub>погр</sub> = t<sub>пост</sub> + n · (t<sub>подача</sub> + t<sub>ПДМ</sub>)') +
    row('Темп ПДМ ST1030 №2', rLoader ? fmt(rLoader.rate, 2) + ' сост/ч' : '—', rLoader ? esc(rLoader.formula) : '') +
    row('Темп поста С-20', rPost ? fmt(rPost.rate, 2) + ' сост/ч' : '—', rPost ? esc(rPost.formula) : '') + '</table></div>';
  const sh = t.shuttle;
  h += '<h3>Подвоз из С-1 в карманы: ПДМ ST1030 №1</h3><div class="scroll"><table>' +
    row('Руда в С-16', fmt(sh.rate_ore, 0) + ' т/ч', 'цикл ' + fmt(sh.t_cycle, 1) + ' с, ковш ' + fmt(sh.q_ore, 2) + ' т') +
    row('Порода в С-14 и С-15', fmt(sh.rate_rock, 0) + ' т/ч', 'цикл ' + fmt(sh.t_cycle_rock, 1) + ' с, ковш ' + fmt(sh.q_rock, 2) + ' т') + '</table></div>' +
    '<p class="hint">Один пост погрузки: пока состав стоит у С-20, другие составы в зону не въезжают. ' +
    '<a class="btn" href="trucks.html">Карманы и подвоз</a> <a class="btn" href="locos.html">Расчёт электровозов</a></p>';
  $('#pdmCard').innerHTML = h;
}

function renderParams(ref) {
  const v = ref.values, def = ref.defaults;
  const changed = Object.keys(v).filter(k => Math.abs(v[k] - def[k]) > 1e-12).length;
  const mTrain = v.n_wagons * v.m_wag;
  const row = (a, b) => `<tr><td>${a}</td><td>${b}</td></tr>`;
  let h = '<h3>Ключевые параметры</h3><table>';
  h += row('Электровозов Ferrit в работе', fmt(v.n_loco, 0));
  h += row('Состав', `${fmt(v.n_wagons, 0)} ВДР × ${fmt(v.m_wag, 0)} т = ${fmt(mTrain, 0)} т`);
  const kg = v.k_v_g || v.k_v, kp = v.k_v_p || v.k_v;
  h += row('Скорость гружёного / порожнего хода', `${fmt(v.v_kmh * kg, 1)} / ${fmt(v.v_kmh * kp, 1)} км/ч (${fmt(kg * 100, 0)} % и ${fmt(kp * 100, 0)} % от паспортной ${fmt(v.v_kmh, 0)})`);
  h += row('Длина пути пост → КДРВ', fmt(v.L_path, 0) + ' м');
  h += row('Постов погрузки / ПДМ', `${fmt(v.n_posts, 0)} / ${fmt(v.n_loader, 0)}`);
  h += row('КТГ электровозов', fmt(v.ktg, 2));
  h += row('План руды в смену', fmt(v.plan_shift, 0) + ' т');
  h += '</table>';
  h += `<p class="hint">${changed ? 'Изменено относительно значений по умолчанию: ' + changed + '.' : 'Все параметры имеют значения по умолчанию.'} ` +
    '<a href="reference.html">Открыть справочник</a></p>';
  $('#paramCard').innerHTML = h;
}

function renderSitemap() {
  const items = [];
  PAGES.forEach(g => g.items.forEach(it => { if (it.id !== 'index' && !it.parent) items.push(it); }));
  $('#sitemap').innerHTML = items.map(it =>
    `<a href="${it.href}"><b>${esc(it.title)}${it.admin ? ' · админ' : ''}</b><span>${esc(it.desc)}</span></a>`).join('');
}

boot(async () => {
  renderSitemap();
  const [last, ref, sch, blk] = await Promise.all([loadLast(true), loadRef(), api('GET', '/api/scheme'), api('GET', '/api/blocks')]);
  renderLast(last);
  renderSystems(last);
  renderBottleneck(sch);
  const t = LG_BLOCKS.calcTrucks(ref.values, { blocks: blk.blocks });
  renderTrucks(ref.values, blk, t);
  renderPdm(ref.values, sch, t, last);
  renderParams(ref);
});
