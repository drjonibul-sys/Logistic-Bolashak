"""Тесты ядра имитации (версия 0.1): кинематика, T1 (цикл), T2 (баланс массы),
T3 (насыщение), T5 (воспроизводимость), окна работы и загрузка не выше 100 %.
Запуск: python3 tests/test_sim.py
"""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from sim import kinematics as K  # noqa: E402
from sim import params as PR  # noqa: E402
from sim.engine import Engine, scheme, simulate, make_windows  # noqa: E402


LEG = {"k_v_g": 0, "k_v_p": 0, "t_wag_atu": 0, "n_wagons": 9, "dyn_disp": 0}   # база до калибровки 18.12.2026: общий k_v, 9 вагонов, без нормы АТУ

def P(**kw):
    p = PR.defaults()
    p.update(LEG)
    p.update(kw)
    return p


class TestKinematics(unittest.TestCase):
    def test_values_from_concept(self):
        v = K.speed_ms(20, 0.7)
        self.assertAlmostEqual(v, 3.8889, 3)
        self.assertAlmostEqual(K.accel_path(v, 0.146), 51.8, 1)
        self.assertAlmostEqual(K.brake_path(v, 0.5), 15.1, 1)
        self.assertAlmostEqual(K.stop_loss(v, 0.146, 0.5), 17.2, 1)

    def test_short_edge(self):
        v = K.speed_ms(20, 0.7)
        t = K.edge_time(40.0, v, 0.146, 0.5)
        self.assertAlmostEqual(t, 26.6, 1)

    def test_long_edge_matches_position(self):
        v = K.speed_ms(20, 0.7)
        L = 500.0
        T = K.edge_time(L, v, 0.146, 0.5)
        self.assertAlmostEqual(T, 145.8, 1)
        self.assertAlmostEqual(K.position_on_edge(T, L, v, 0.146, 0.5), L, 6)
        self.assertAlmostEqual(K.position_on_edge(0, L, v, 0.146, 0.5), 0.0, 6)

    def test_loop_capacity_default(self):
        p = P()
        lp = K.train_length(p["L_loco"], p["n_wagons"], p["L_wag"])
        self.assertEqual(lp, 61.0)
        self.assertEqual(K.loop_capacity(p["L_razm"], lp, p["L_zap"]), 2)

    def test_windows(self):
        w, h, n = make_windows(P(), "shift")
        self.assertEqual(n, 1)
        self.assertAlmostEqual(w[0][1] - w[0][0], 26496.0, 6)  # 441,6 мин
        w, h, n = make_windows(P(), "day")
        self.assertEqual(n, 2)
        self.assertAlmostEqual(h, 86400.0, 6)


class TestT1Cycle(unittest.TestCase):
    """T1: один локомотив без конфликтов, цикл равен аналитическому."""

    def _check(self, nb):
        p = P(n_loco=1, n_blocks=nb)
        r = simulate(p, windows=[(0.0, 40000.0)], horizon=40000.0)
        an = K.cycle_analytic(p)
        k = r["kpi"]
        self.assertIsNotNone(k["cycle_mean"])
        self.assertAlmostEqual(k["cycle_mean"], an, 3)
        self.assertAlmostEqual(k["cycle_min"], k["cycle_max"], 6)
        self.assertGreaterEqual(r["kpi"]["trains"], 10)

    def test_one_block(self):
        self._check(1)

    def test_six_blocks(self):
        self._check(6)

    def test_calibrated_cycle(self):
        """Калибровка 18.12.2026: раздельные k_v (0,46 гружёный, 0,63 порожний), 8 вагонов, норма АТУ 21,2 мин на состав."""
        d = PR.defaults()
        p = dict(d, n_loco=1, n_blocks=1, dyn_disp=0)
        vg, ve = K.speeds_ms(p)
        self.assertAlmostEqual(vg * 3.6, 9.2, 9)
        self.assertAlmostEqual(ve * 3.6, 12.6, 9)
        self.assertAlmostEqual(K.loading_train_time(p), 8 * 159.0, 9)
        lg, le, _ = K.lanes(p)
        an = (K.loading_train_time(p) + p["t_unload"] + lg / vg + le / ve
              + K.stop_loss(vg, p["a"], p["b"]) + K.stop_loss(ve, p["a"], p["b"]))
        self.assertAlmostEqual(K.cycle_analytic(p), an, 9)
        r = simulate(p, windows=[(0.0, 40000.0)], horizon=40000.0)
        self.assertAlmostEqual(r["kpi"]["cycle_mean"], an, 3)
        # k_v_г = k_v_п = 0: общий k_v
        q = dict(d, k_v_g=0, k_v_p=0, k_v=0.7)
        self.assertAlmostEqual(K.speeds_ms(q)[0], 14 / 3.6, 9)
        self.assertAlmostEqual(K.speeds_ms(q)[1], 14 / 3.6, 9)

    def test_dynamic_stations(self):
        """19.12.2026: гружёный состав выбирает станцию по занятости; при равной занятости действует доля КДРВ №1 60 %."""
        p = dict(PR.defaults(), n_loco=1, n_blocks=1)
        r = simulate(p, windows=[(0.0, 80000.0)], horizon=80000.0)
        n2, n1 = r["resources"]["kdrv_trains"]
        self.assertGreaterEqual(n1 + n2, 15)
        self.assertAlmostEqual(n1 / (n1 + n2), 0.6, delta=0.05)
        self.assertGreater(r["resources"]["sw_events"], 0)
        # перевод стрелки: каждая смена станции (на гружёном и порожнем ходе) добавляет t_стрелка
        self.assertAlmostEqual(r["resources"]["sw_time"], r["resources"]["sw_events"] * p["t_strelka"], 6)
        # без перевода стрелок и дополнительных 156 м цикл короче
        q = dict(p, t_strelka=0.0, L_kd12=0.0)
        r0 = simulate(q, windows=[(0.0, 80000.0)], horizon=80000.0)
        self.assertLess(r0["kpi"]["cycle_mean"], r["kpi"]["cycle_mean"])
        # прежний режим: SLC только на КДРВ №2
        leg = simulate(dict(p, dyn_disp=0), windows=[(0.0, 80000.0)], horizon=80000.0)
        self.assertEqual(leg["resources"]["kdrv_trains"][1], 0)
        self.assertEqual(leg["resources"]["sw_events"], 0)

    def test_dynamic_two_stations_busy(self):
        """Семь составов: оба КДРВ работают, станция не выбирается занятой при свободной другой."""
        p = dict(PR.defaults(), n_loco=7)
        r = simulate(p, "shift")
        n2, n1 = r["resources"]["kdrv_trains"]
        self.assertGreater(n1, 0)
        self.assertGreater(n2, 0)
        self.assertEqual(n1 + n2, r["kpi"]["trains"])

    def test_ort_repair(self):
        """Орт на перекрепке выключается из добычи: меньше постов GSC, названия оставшихся ортов, составы перераспределяются."""
        import sys; sys.path.insert(0, "/tmp")
        base = dict(PR.defaults(), n_loco=7, n_loco_gsc=3, n_loco_rez=1, plan_slc=1200.0, plan_gsc=1680.0, n_posts=1,
                    L_gruz=2076.1, L_por=4190.3, L_obsh=756.2, x_obsh_g=677.5, x_obsh_p=2825.5,
                    L_gruz_gsc=3242.3, L_por_gsc=4174.7, x_obsh_g_gsc=1727.8, x_obsh_p_gsc=2753.1,
                    L_atu=415.8, L_atu_e=183.9, L_atu_g=232.2, x_atu_gsc=866.9, L_et_a=422.1, L_et_b=1874.2, L_lt2=497.4)
        r3 = simulate(dict(base, n_posts_gsc=3, ort_mask=7), "shift")
        r2 = simulate(dict(base, n_posts_gsc=2, ort_mask=5), "shift")
        self.assertEqual(r3["route"]["post_names"][1:], ["Орт №26", "Орт №27", "Орт №28"])
        self.assertEqual(r2["route"]["post_names"][1:], ["Орт №26", "Орт №28"])
        self.assertFalse(r2["checks"]["deadlock"])
        self.assertEqual(r2["route"]["n_posts_gsc"], 2)
        # составы с закрытого орта уходят на АТУ: SLC получает больше составов
        slc3 = r3["kpi"]["systems"][0]["trains"]
        slc2 = r2["kpi"]["systems"][0]["trains"]
        self.assertGreaterEqual(slc2, slc3)
        # все орты на перекрепке: GSC не работает, все составы грузятся на АТУ
        r0 = simulate(dict(base, n_posts_gsc=1, n_loco_gsc=0, ort_mask=0), "shift")
        self.assertEqual(len(r0["kpi"]["systems"]), 1)
        self.assertGreater(r0["kpi"]["trains"], 0)

    def test_cycle_value(self):
        # L = 2400 м: 46,87 мин (46,3 мин без разгона и торможения + 0,57 мин)
        an = K.cycle_analytic(P())
        self.assertAlmostEqual(an / 60.0, 46.87, 2)


class TestT2Mass(unittest.TestCase):
    def test_balance_shift_and_day(self):
        for kind in ("shift", "day"):
            r = simulate(P(), kind)
            self.assertAlmostEqual(r["checks"]["balance_diff"], 0.0, 6)
            self.assertFalse(r["checks"]["deadlock"])
            self.assertGreater(r["kpi"]["tonnes"], 0)

    def test_balance_many_locos(self):
        r = simulate(P(n_loco=20), "day")
        self.assertAlmostEqual(r["checks"]["balance_diff"], 0.0, 6)
        self.assertFalse(r["checks"]["deadlock"])


class TestT3Saturation(unittest.TestCase):
    """T3: при избытке локомотивов выпуск определяется самым узким ресурсом."""

    @staticmethod
    def _rate(p, H=300000.0):
        eng = Engine(p, [(0.0, H)], H)
        eng.run()
        ev = [(t, c) for t, c in eng.unload_events if t >= 30000.0]
        assert len(ev) > 100
        (t0, c0), (t1, c1) = ev[0], ev[-1]
        return ((c1 - c0) / (p["n_wagons"] * p["m_wag"])) / ((t1 - t0) / 3600.0), eng

    def test_one_post_limit(self):
        # один пост: предел 3600 / t_погр.сост = 2,476 состава/ч
        p = P(n_loco=14, n_posts=1)
        rate, eng = self._rate(p)
        lim = 3600.0 / K.loading_train_time(p)
        self.assertAlmostEqual(rate / lim, 1.0, delta=0.01)
        self.assertFalse(eng.deadlock)

    def test_loader_limit_with_three_posts(self):
        # три поста: предел ПДМ 3600 / (n · t_ПДМ) = 4,535 состава/ч
        p = P(n_loco=14, n_posts=3)
        rate, eng = self._rate(p)
        lim = 3600.0 / (p["n_wagons"] * p["t_pdm"] / p["n_loader"])
        self.assertAlmostEqual(rate / lim, 1.0, delta=0.02)
        self.assertFalse(eng.deadlock)

    def test_two_posts_below_loader_limit(self):
        # два поста: из-за постановки состава (120 с) ПДМ простаивает, выпуск 90–100 % предела ПДМ
        p = P(n_loco=14, n_posts=2)
        rate, eng = self._rate(p)
        lim = 3600.0 / (p["n_wagons"] * p["t_pdm"] / p["n_loader"])
        self.assertGreater(rate / lim, 0.90)
        self.assertLess(rate / lim, 1.0)
        self.assertFalse(eng.deadlock)


class TestT5Determinism(unittest.TestCase):
    def test_same_result(self):
        a = simulate(P(n_loco=9), "day")
        b = simulate(P(n_loco=9), "day")
        self.assertEqual(a["kpi"], b["kpi"])
        self.assertEqual(a["tracks"], b["tracks"])
        self.assertEqual(a["series"], b["series"])


class TestSanity(unittest.TestCase):
    def test_utilization_not_above_100(self):
        r = simulate(P(n_loco=12), "shift")
        for lc in r["locos"]:
            self.assertLessEqual(lc["util"], 1.0 + 1e-9)
            self.assertLessEqual(sum(lc["share"].values()), 1.0 + 1e-6)
        res = r["resources"]
        for x in res["blocks"] + res["posts"] + [res["loader"], res["kdrv"]]:
            self.assertLessEqual(x, 1.0 + 1e-9)

    def test_tracks_continuous(self):
        r = simulate(P(), "shift")
        for tr in r["tracks"]:
            for i in range(1, len(tr)):
                self.assertAlmostEqual(tr[i][0], tr[i - 1][1], 1)
                self.assertAlmostEqual(tr[i][3], tr[i - 1][4], 0)

    def test_blocks_hold_single_train(self):
        # на каждом блок-участке занятость не пересекается: суммарная занятость не больше окна
        r = simulate(P(n_loco=10), "shift")
        for x in r["resources"]["blocks"]:
            self.assertLessEqual(x, 1.0 + 1e-9)

    def test_no_loading_started_after_window(self):
        for kind in ("shift", "day"):
            r = simulate(P(n_loco=9), kind)
            ends = [b for _, b in r["derived"]["windows"]]
            idx = r["state_names"].index("постановка под погрузку")
            for tr in r["tracks"]:
                for seg in tr:
                    if seg[2] == idx:
                        # начало постановки должно лежать внутри какого-либо окна
                        self.assertTrue(any(a <= seg[0] < b for a, b in r["derived"]["windows"]), seg)

    def test_output_saturates_with_many_locos(self):
        # при избытке электровозов выпуск не растёт: ограничивают посты и ПДМ
        r8 = simulate(P(n_loco=8), "shift")["kpi"]["tonnes"]
        r12 = simulate(P(n_loco=12), "shift")["kpi"]["tonnes"]
        self.assertLessEqual(r12, r8 + 1e-9 + 90.0 * 2)

    def test_validate(self):
        clean, err = PR.validate(PR.defaults())
        self.assertEqual(err, [])
        bad = PR.defaults()
        bad["n_loco"] = 0
        _, err = PR.validate(bad)
        self.assertTrue(err)


class TestScheme(unittest.TestCase):
    """Аналитическая схема (страница «Схема») согласуется с ядром и с имитацией."""

    def test_defaults(self):
        s = scheme(P())
        cap = s["capacity"]
        self.assertEqual(cap["bottleneck"], "loader")
        self.assertAlmostEqual(cap["rate_min"], 3600.0 / (9 * 88.2), 6)
        self.assertAlmostEqual(s["times"]["cycle_analytic"], K.cycle_analytic(P()), 6)
        self.assertEqual(s["geometry"]["cap_loop"], 2)
        self.assertAlmostEqual(s["geometry"]["L_train"], 61.0, 6)
        self.assertAlmostEqual(s["times"]["t_eff_shift"], 26496.0, 6)
        self.assertAlmostEqual(cap["required_rate"], 2500.0 / (90.0 * 26496.0 / 3600.0), 6)
        self.assertEqual(len(s["geometry"]["nodes"]), 7)

    def test_reference_matches_simulation(self):
        # ориентир выпуска: имитация ниже него, но не выше, чем на число постов
        # (составы на постах в конце окна дозагружаются после него)
        for kw in ({}, {"n_loco": 3}, {"n_posts": 1}, {"n_posts": 3}, {"n_wagons": 5}, {"ktg": 0.5}, {"t_pdm": 40.0}):
            p = P(**kw)
            ref = scheme(p)["capacity"]["trains_ref"]
            r = simulate(p, "shift")
            self.assertFalse(r["checks"]["deadlock"], kw)
            self.assertLessEqual(r["kpi"]["trains"], ref + int(p["n_posts"]) + 1e-9, kw)
            self.assertGreaterEqual(r["kpi"]["trains"], 0.9 * ref, kw)

    def test_bottleneck_follows_parameters(self):
        self.assertEqual(scheme(P(n_loco=3))["capacity"]["bottleneck"], "locos")
        self.assertEqual(scheme(P(n_posts=1))["capacity"]["bottleneck"], "posts")
        self.assertEqual(scheme(P(t_unload=900.0))["capacity"]["bottleneck"], "kdrv")   # 4 состава/ч < 4,535 у ПДМ


class TestKnownLimits(unittest.TestCase):
    def test_deadlock_is_detected_with_3_posts_2_loaders(self):
        # ограничение версии 0.1: жадный диспетчер без предотвращения тупиков; детектор должен сработать
        r = simulate(P(n_posts=3, n_loader=2), "shift")
        self.assertTrue(r["checks"]["deadlock"])
        self.assertAlmostEqual(r["checks"]["balance_diff"], 0.0, 6)

    def test_no_deadlock_with_defaults_for_any_fleet(self):
        for n in (1, 5, 12, 30):
            self.assertFalse(simulate(P(n_loco=n), "shift")["checks"]["deadlock"], n)


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestSharedLanes(unittest.TestCase):
    """Раздельные гружёный и порожний путь, общий участок — грузовой квершлаг №1 (версия 0.14.0)."""

    LAN = dict(PR.defaults(), **LEG, L_path=3133.0, L_gruz=2076.1, L_por=4190.3, L_obsh=756.2, x_obsh_g=677.5, x_obsh_p=2825.5)

    def test_zero_params_is_legacy(self):
        d = PR.defaults()
        a = simulate(dict(d, n_loco=6), "shift")
        b = simulate(dict(d, n_loco=6, L_gruz=d["L_path"], L_por=d["L_path"], L_obsh=0.0), "shift")
        self.assertEqual(a["tracks"], b["tracks"])

    def test_one_loco_cycle(self):
        r = simulate(dict(self.LAN, n_loco=1), "shift")
        v = r["derived"]["v_ms"]
        stops = 2 * (r["derived"]["loss_accel"] + r["derived"]["loss_brake"])
        an = r["derived"]["t_load_train"] + self.LAN["t_unload"] + (2076.1 + 4190.3) / v + stops
        self.assertAlmostEqual(r["derived"]["cycle_analytic"], an, 6)
        self.assertAlmostEqual(r["kpi"]["cycle_mean"], an, 6)

    def test_no_deadlock_balance(self):
        for n in range(1, 21):
            r = simulate(dict(self.LAN, n_loco=n), "shift")
            self.assertAlmostEqual(r["checks"]["balance_diff"], 0.0, 6)
            self.assertFalse(r["checks"]["deadlock"], n)

    def test_loaded_priority(self):
        r = simulate(dict(self.LAN, n_loco=10), "shift")
        names = r["state_names"]
        w = {0: 0.0, 1: 0.0}
        for tr in r["tracks"]:
            for s in tr:
                if names[s[2]] in ("стоянка на разминовке", "ожидание блок-участка", "ожидание в выработке"):
                    w[s[5]] += s[1] - s[0]
        self.assertLessEqual(w[0], w[1] + 1e-6)


class TestDualSystems(unittest.TestCase):
    """SLC (прямая погрузка с АТУ) и GSC (орты 26, 27, 28): роли электровозов, планы, посты (версия 0.16.0)."""

    DUAL = dict(PR.defaults(), **LEG, L_path=3133.0, L_gruz=2076.1, L_por=4190.3, L_obsh=756.2, x_obsh_g=677.5, x_obsh_p=2825.5,
                n_posts=1, plan_slc=1200.0, plan_gsc=1680.0, n_loco=9, n_loco_gsc=4, n_loco_rez=1, n_loco_rem=1,
                L_gruz_gsc=3242.3, L_por_gsc=4174.7, x_obsh_g_gsc=1727.8, x_obsh_p_gsc=2753.1)

    def test_fleet_roles(self):
        from sim import kinematics as K
        self.assertEqual(K.fleet(self.DUAL), {"gsc": 4, "rez": 1, "rem": 1, "por": 0, "slc": 3})
        r = simulate(self.DUAL, "shift")
        self.assertEqual([x["system"] for x in r["locos"]], ["SLC"] * 3 + ["GSC"] * 4 + ["—", "—"])
        self.assertEqual([x["role"] for x in r["locos"][7:]], ["резерв", "ремонт"])
        for x in r["locos"][7:]:
            self.assertEqual((x["trips"], x["util"]), (0, 0.0))

    def test_plans_sum_and_systems(self):
        r = simulate(self.DUAL, "shift")
        self.assertEqual(r["derived"]["plan_total"], 2880.0)
        s = r["kpi"]["systems"]
        self.assertAlmostEqual(s[0]["tonnes"] + s[1]["tonnes"], r["kpi"]["tonnes"], 6)
        self.assertAlmostEqual(s[0]["plan"] + s[1]["plan"], r["derived"]["plan_total"], 6)
        self.assertEqual(s[0]["trains"] + s[1]["trains"], r["kpi"]["trains"])
        self.assertAlmostEqual(r["checks"]["balance_diff"], 0.0, 6)
        self.assertFalse(r["checks"]["deadlock"])
        self.assertEqual(r["route"]["post_names"], ["С-20 (АТУ)", "Орт №26", "Орт №27", "Орт №28"])
        self.assertEqual(simulate(self.DUAL, "day")["derived"]["plan_total"], 5760.0)

    def test_gsc_cycle_and_no_loader(self):
        p = dict(self.DUAL, n_loco=1, n_loco_gsc=1, n_loco_rez=0, n_loco_rem=0)
        r = simulate(p, "shift")
        self.assertEqual(r["kpi"]["systems"][0]["trains"], 0)
        self.assertAlmostEqual(r["kpi"]["cycle_mean"], r["derived"]["cycle_analytic_gsc"], 6)
        self.assertEqual(r["resources"]["loader"], 0.0)
        p3 = dict(p, n_loco=3, n_loco_gsc=3)
        self.assertGreaterEqual(simulate(p3, "shift")["kpi"]["systems"][1]["trains"], 2.2 * r["kpi"]["systems"][1]["trains"])

    def test_capacity_adds_up(self):
        sc = scheme(self.DUAL)
        c = sc["capacity"]
        self.assertAlmostEqual(c["tonnes_ref"], sum(x["tonnes_ref"] for x in c["systems"]), 6)
        self.assertEqual(c["plan_shift"], 2880.0)
        self.assertEqual(len(scheme(dict(self.DUAL, n_loco_gsc=0))["capacity"]["systems"]), 1)

    ZONE = dict(L_atu=415.8, L_atu_e=183.9, L_atu_g=232.2, x_atu_gsc=866.9)

    def test_atu_zone_gsc_waits_for_slc_loading(self):
        """Однопутный участок у С-20: пока состав SLC стоит на посту, груженый GSC на участок не входит (26.11.2026)."""
        from sim import engine as E
        p = dict(self.DUAL, n_loco=9, n_loco_gsc=3, n_loco_rez=1, n_loco_rem=0, **self.ZONE)
        seen, bad = [0], []
        orig = E.Engine.grant

        def grant(eng, l, j):
            B = eng.lane(l).blocks[j]
            if B is eng.za and l.sys == 1:
                seen[0] += 1
                if eng.posts[0] is not None or B.holder not in (None, l):
                    bad.append((eng.t, l.id))
            if B is eng.za and l.sys == 0 and l.loaded is False and B.holder not in (None, l):
                bad.append((eng.t, l.id))
            orig(eng, l, j)
        E.Engine.grant = grant
        try:
            r = simulate(p, "shift")
        finally:
            E.Engine.grant = orig
        self.assertGreater(seen[0], 10, "груженые составы GSC должны проходить участок")
        self.assertEqual(bad, [])
        self.assertFalse(r["checks"]["deadlock"])
        self.assertAlmostEqual(r["checks"]["balance_diff"], 0.0, 6)

    def test_atu_zone_costs_throughput(self):
        base = simulate(dict(self.DUAL, n_loco=9, n_loco_gsc=3, n_loco_rez=1, n_loco_rem=0), "shift")
        zone = simulate(dict(self.DUAL, n_loco=9, n_loco_gsc=3, n_loco_rez=1, n_loco_rem=0, **self.ZONE), "shift")
        self.assertLess(zone["kpi"]["tonnes"], base["kpi"]["tonnes"])
        sc = scheme(dict(self.DUAL, n_loco=9, n_loco_gsc=3, n_loco_rez=1, n_loco_rem=0, **self.ZONE))
        z = sc["capacity"]["zone"]
        self.assertGreater(z["t_slc"], z["t_gsc"])
        self.assertTrue(any(x["key"] == "zone" for x in sc["capacity"]["links"]))
        self.assertAlmostEqual(sc["capacity"]["tonnes_ref"], sum(x["tonnes_ref"] for x in sc["capacity"]["systems"]), 6)

    TRUNK = dict(L_et_a=422.1, L_et_b=1874.2, L_lt2=497.4)

    def test_single_track_trunk_is_shared_between_systems(self):
        """В шахте нет двухколейных участков: попутные перегоны SLC и GSC делят одни и те же блоки (26.11.2026)."""
        from sim import engine as E
        p = dict(self.DUAL, n_loco=9, n_loco_gsc=3, n_loco_rez=1, n_loco_rem=0, **self.ZONE, **self.TRUNK)
        eng = E.Engine(p, [(0.0, 1000.0)], 1000.0)
        s0, s1 = eng.sys
        same = lambda a, b: [x for x in a.blocks if any(x is y for y in b.blocks)]
        # гружёные: однопутный участок, перегон до и после грузового квершлага, сам квершлаг; порожние: перегон до и после квершлага
        self.assertGreaterEqual(len(same(s0.lane_g, s1.lane_g)), 4)
        self.assertGreaterEqual(len(same(s0.lane_e, s1.lane_e)), 3)
        # гружёный и порожний путь делят только участок у С-20 и грузовой квершлаг
        self.assertEqual(len(same(s0.lane_g, s0.lane_e)), 2)
        no = E.Engine(dict(p, L_et_a=0.0), [(0.0, 1000.0)], 1000.0)
        self.assertEqual(len(same(no.sys[0].lane_e, no.sys[1].lane_e)), 1, "без перегонов общий только грузовой квершлаг")
        r = simulate(p, "shift")
        z = simulate(dict(p, L_et_a=0.0), "shift")
        self.assertFalse(r["checks"]["deadlock"])
        self.assertAlmostEqual(r["checks"]["balance_diff"], 0.0, 6)
        self.assertLessEqual(r["kpi"]["tonnes"], z["kpi"]["tonnes"] + 1e-9)
        sc = scheme(p)["capacity"]
        self.assertIn("trunk", [x["key"] for x in sc["links"]])
        self.assertIn("trunk", sc["zone"])

    def test_atu_zone_off_without_direct_post(self):
        from sim import kinematics as K
        # зона задана -> один пост SLC принудительно (n_posts=2 игнорируется), зона работает и без GSC
        self.assertIsNotNone(K.zone_atu(dict(self.DUAL, n_posts=2, **self.ZONE)))
        self.assertEqual(K.slc_posts(dict(self.DUAL, n_posts=2, **self.ZONE)), 1)
        self.assertIsNotNone(K.zone_atu(dict(self.DUAL, n_loco_gsc=0, **self.ZONE)))
        self.assertIsNone(K.zone_atu(dict(self.DUAL, L_atu_e=0.0, **{k: v for k, v in self.ZONE.items() if k != "L_atu_e"})))

    def test_single_loading_train_on_atu_post(self):
        """При n_posts=2 и заданной зоне вагонетки грузятся только у одного состава: посты не чередуются."""
        p = dict(self.DUAL, n_posts=2, **self.ZONE)
        r = simulate(p, "shift")
        self.assertEqual(scheme(p)["geometry"]["n_posts"], 1)
        self.assertFalse(r["checks"]["deadlock"])
        self.assertEqual(simulate(dict(p, n_posts=1), "shift")["kpi"]["tonnes"], r["kpi"]["tonnes"])

    def test_single_loading_train_when_zone_off(self):
        """Зона движения выключена (нет длины проезда GSC), но участок у С-20 задан: пост один, составы SLC грузятся строго по очереди."""
        z = {k: v for k, v in self.ZONE.items() if k not in ("L_atu", "x_atu_gsc")}
        for mode in ("shift", "day"):
            p = dict(self.DUAL, n_posts=2, n_loco=8, n_loco_gsc=3, L_atu=0.0, x_atu_gsc=0.0, **z)
            r = simulate(p, mode)
            self.assertEqual(r["route"]["n_posts"], 1)
            names = r["state_names"]
            busy = {"постановка под погрузку", "подача вагона", "погрузка", "ожидание ПДМ"}
            iv = sorted((s[0], s[1], i) for i, tr in enumerate(r["tracks"]) for s in tr if names[s[2]] in busy and s[6] == 0)
            end, who = -1.0, -1
            for a, b, i in iv:
                self.assertTrue(a >= end - 1e-6 or i == who, (mode, a, end, i, who))
                if b > end:
                    end, who = b, i

    def test_legacy_unchanged(self):
        d = PR.defaults()
        r = simulate(d, "shift")
        self.assertEqual(len(r["kpi"]["systems"]), 1)
        self.assertEqual(r["derived"]["plan_total"], d["plan_shift"])
