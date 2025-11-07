# opt_model/functions.py
import pyomo.environ as pyo
import pandas as pd

class OptRules(object):
    """
    Versión original: UNA reserva
    Firma: (PV, red, tiempo, thermal, otros, Demanda, reserva, Wind)
    """
    def __init__(self, PV, red, tiempo, thermal, otros, Demanda, reserva, Wind):
        self.pv = PV
        self.grid = red
        self.time = tiempo
        self.thermal = thermal
        self.others = otros
        self.load = Demanda
        self.reserva = reserva
        self.Wind = Wind

# =========================
#      CONJUNTOS
# =========================
class OptSets(OptRules):
    def build_sets(self, model: pyo.ConcreteModel):
        T_list = list(self.time.get_time_periods())
        B_list = list(self.grid.get_nodes())
        L_list = list(self.grid.get_line_ids())
        G_list = list(self.thermal.get_names())
        PV_list = list(self.pv.get_names())
        W_list = list(self.Wind.get_names())

        model.T = pyo.Set(initialize=T_list, ordered=True)
        model.B = pyo.Set(initialize=B_list, ordered=False)
        model.L = pyo.Set(initialize=L_list, ordered=False)
        model.G = pyo.Set(initialize=G_list, ordered=False)
        model.PVgen = pyo.Set(initialize=PV_list, ordered=False)
        model.Wgen  = pyo.Set(initialize=W_list, ordered=False)

        # Mapas línea->nodo
        i_map = self.grid.get_line_origin_nodes(L_list)
        j_map = self.grid.get_line_dest_nodes(L_list)
        model.i = pyo.Param(model.L, initialize=i_map, within=pyo.Any, mutable=False)
        model.j = pyo.Param(model.L, initialize=j_map, within=pyo.Any, mutable=False)

        # Líneas por bus
        model._Lin  = self.grid.get_lines_in_by_bus(L_list)
        model._Lout = self.grid.get_lines_out_by_bus(L_list)

# =========================
#      VARIABLES
# =========================
class OptVars(OptRules):
    def build_all_variables(self, model: pyo.ConcreteModel):
        # Térmicas
        model.P_th = pyo.Var(model.G, model.T, within=pyo.NonNegativeReals)
        model.x_th = pyo.Var(model.G, model.T, within=pyo.Binary)
        model.u_th = pyo.Var(model.G, model.T, within=pyo.Binary)
        model.d_th = pyo.Var(model.G, model.T, within=pyo.Binary)

        # PV / Eólica
        model.P_pv = pyo.Var(model.PVgen, model.T, within=pyo.NonNegativeReals)
        model.P_w  = pyo.Var(model.Wgen,  model.T, within=pyo.NonNegativeReals)

        # Red DC
        model.theta = pyo.Var(model.B, model.T, within=pyo.Reals)
        model.f     = pyo.Var(model.L, model.T, within=pyo.Reals)

        # Corte de carga
        model.P_ls  = pyo.Var(model.B, model.T, within=pyo.NonNegativeReals)

        # Reservas (subida/bajada) — se mantienen como dos variables
        model.R_up   = pyo.Var(model.G, model.T, within=pyo.NonNegativeReals)
        model.R_down = pyo.Var(model.G, model.T, within=pyo.NonNegativeReals)

# =========================
#    RESTRICCIONES
# =========================
class OptConstraints(OptRules):
    def build_all_constraints(self, model: pyo.ConcreteModel):
        dt = self.time.get_timestep()

        # 1) Límites P térmica
        def max_limits_gen(m, g, t):
            return m.P_th[g, t] <= self.thermal.get_max_power(g) * m.x_th[g, t]

        def min_limits_gen(m, g, t):
            return m.P_th[g, t] >= self.thermal.get_min_power(g) * m.x_th[g, t]

        # 2) Límite PV por perfil
        def pv_generation_limit_rule(m, pv, t):
            nodo = self.pv.get_nodes(pv)
            p_max_pv = self.pv.get_pmax(pv) * self.pv.get_perfil_solar(nodo, t)
            return m.P_pv[pv, t] <= p_max_pv

        # 3) Límite Eólico por perfil
        def w_generation_limit_rule(m, w, t):
            nodo = self.Wind.get_nodes(w)
            p_max_w = self.Wind.get_pmax(w) * self.Wind.get_perfil_eolico(nodo, t)
            return m.P_w[w, t] <= p_max_w

        # 4) Balance nodal
        def nodal_balance_rule(m, b, t):
            f_in  = sum(m.f[l, t] for l in model._Lin.get(b, []))
            f_out = sum(m.f[l, t] for l in model._Lout.get(b, []))
            gen_th = sum(m.P_th[g, t]  for g  in self.thermal.get_name_per_node(b))
            gen_pv = sum(m.P_pv[pv, t] for pv in self.pv.get_name_per_node(b))
            gen_w  = sum(m.P_w[w, t]   for w  in self.Wind.get_name_per_node(b))
            load   = self.load.consume_per_node(b, t)
            return gen_th + gen_pv + gen_w + f_in + m.P_ls[b, t] == load + f_out

        # 5) Flujo DC
        x_map = {l: self.grid.get_reactance(l) for l in model.L}
        model.x = pyo.Param(model.L, initialize=x_map, within=pyo.PositiveReals, mutable=False)

        def dc_flow_rule(m, l, t):
            return m.f[l, t] == (1.0 / m.x[l]) * (m.theta[m.i[l], t] - m.theta[m.j[l], t])

        # 6) Límite térmico línea
        fmax_map = {l: self.grid.get_max_flow(l) for l in model.L}
        model.Fmax = pyo.Param(model.L, initialize=fmax_map, within=pyo.NonNegativeReals, mutable=False)

        def flow_limit_rule(m, l, t):
            return pyo.inequality(-m.Fmax[l], m.f[l, t], m.Fmax[l])

        # 7) Slack de ángulo
        first_bus = next(iter(model.B.data())) if len(model.B) > 0 else None
        def slack_ref_rule(m, t):
            if first_bus is None:
                return pyo.Constraint.Skip
            return m.theta[first_bus, t] == 0.0

        # 8) UC: switch, rampas, mínimos
        x0_map = {g: 0.0 for g in model.G}

        def switch_rule(m, g, t):
            if t == m.T.first():
                return m.x_th[g, t] == x0_map[g] + m.u_th[g, t] - m.d_th[g, t]
            tprev = m.T.prev(t)
            return m.x_th[g, t] == m.x_th[g, tprev] + m.u_th[g, t] - m.d_th[g, t]

        def ramp_up_rule(m, g, t):
            if t == m.T.first():
                return pyo.Constraint.Skip
            tprev = m.T.prev(t)
            rup   = self.thermal.get_ramp_up(g) * dt
            pmax  = self.thermal.get_max_power(g)
            return m.P_th[g, t] - m.P_th[g, tprev] <= rup + m.u_th[g, t] * pmax

        def ramp_down_rule(m, g, t):
            if t == m.T.first():
                return pyo.Constraint.Skip
            tprev = m.T.prev(t)
            rdown = self.thermal.get_ramp_down(g) * dt
            pmax  = self.thermal.get_max_power(g)
            return m.P_th[g, tprev] - m.P_th[g, t] <= rdown + m.d_th[g, t] * pmax

        def min_up_time_rule(m, g, t):
            Ton = int(round(self.thermal.get_min_on_time(g)))
            if Ton <= 0:
                return pyo.Constraint.Skip
            t0 = max(m.T.first(), t - Ton + 1)
            return sum(m.u_th[g, τ] for τ in m.T if t0 <= τ <= t) <= m.x_th[g, t]

        def min_down_time_rule(m, g, t):
            Toff = int(round(self.thermal.get_min_off_time(g)))
            if Toff <= 0:
                return pyo.Constraint.Skip
            t0 = max(m.T.first(), t - Toff + 1)
            return sum(m.d_th[g, τ] for τ in m.T if t0 <= τ <= t) <= 1 - m.x_th[g, t]

        # 9) Requerimiento de reserva (versión original: POR BUS y con una sola fuente de requerimiento)
        def reserve_balance_up_rule(m, b, t):
            gens_b = self.thermal.get_name_per_node(b)
            return sum(m.R_up[g, t] for g in gens_b) == self.reserva.requirement_per_node(b, t)

        #def reserve_balance_down_rule(m, b, t):
            gens_b = self.thermal.get_name_per_node(b)
            return sum(m.R_down[g, t] for g in gens_b) == self.reserva.requirement_per_node(b, t)

        # 10) Acople P y reserva
        def reserve_coupling_up_rule(m, g, t):
            Pmax = self.thermal.get_max_power(g)
            return m.P_th[g, t] + m.R_up[g, t] <= m.x_th[g, t] * Pmax

        #def reserve_coupling_down_rule(m, g, t):
            Pmin = self.thermal.get_min_power(g)
            return m.P_th[g, t] - m.R_down[g, t] >= m.x_th[g, t] * Pmin

        # Registrar restricciones (manteniendo el comentario original sobre Min_gen)
        model.Max_gen      = pyo.Constraint(model.G, model.T, rule=max_limits_gen)
        # model.Min_gen    = pyo.Constraint(model.G, model.T, rule=min_limits_gen)
        model.PV_gen_limit = pyo.Constraint(model.PVgen, model.T, rule=pv_generation_limit_rule)
        model.W_gen_limit  = pyo.Constraint(model.Wgen,  model.T, rule=w_generation_limit_rule)
        model.NodalBalance = pyo.Constraint(model.B, model.T, rule=nodal_balance_rule)
        model.DCFlow       = pyo.Constraint(model.L, model.T, rule=dc_flow_rule)
        model.FlowLimit    = pyo.Constraint(model.L, model.T, rule=flow_limit_rule)
        model.SlackRef     = pyo.Constraint(model.T,      rule=slack_ref_rule)

        model.SwitchTH     = pyo.Constraint(model.G, model.T, rule=switch_rule)
        model.RampUpTH     = pyo.Constraint(model.G, model.T, rule=ramp_up_rule)
        model.RampDownTH   = pyo.Constraint(model.G, model.T, rule=ramp_down_rule)
        model.MinUpTH      = pyo.Constraint(model.G, model.T, rule=min_up_time_rule)
        model.MinDownTH    = pyo.Constraint(model.G, model.T, rule=min_down_time_rule)

        model.ReserveBalanceUp    = pyo.Constraint(model.B, model.T, rule=reserve_balance_up_rule)
        #model.ReserveBalanceDown  = pyo.Constraint(model.B, model.T, rule=reserve_balance_down_rule)
        model.ReserveCouplingUp   = pyo.Constraint(model.G, model.T, rule=reserve_coupling_up_rule)
        #model.ReserveCouplingDown = pyo.Constraint(model.G, model.T, rule=reserve_coupling_down_rule)

        print('All constraints have been successfully created.')

# =========================
#       OBJETIVO
# =========================
class OptObjective(OptRules):
    def build_objective(self, model: pyo.ConcreteModel):
        dt = self.time.get_timestep()
        Load_sheeding_cost = 1000.0  # $/MWh

        cost_var = sum(
            self.thermal.get_variable_cost(g) * model.P_th[g, t] * dt
            for g in model.G for t in model.T
        )
        cost_giro = sum(
            self.thermal.get_giro_cost(g) * model.x_th[g, t] * dt
            for g in model.G for t in model.T
        )
        cost_start = sum(
            self.thermal.get_startup_cost(g) * model.u_th[g, t]
            for g in model.G for t in model.T
        )
        cost_stop = sum(
            self.thermal.get_shutdown_cost(g) * model.d_th[g, t]
            for g in model.G for t in model.T
        )
        cost_ls = sum(
            Load_sheeding_cost * model.P_ls[b, t] * dt
            for b in model.B for t in model.T
        )

        expr = cost_var + cost_giro + cost_start + cost_stop + cost_ls
        return expr

# ==========================
class OutputManager(OptRules):
    def get_var(self, variable, index_names):
        var_values = pd.DataFrame.from_dict(variable.extract_values(), orient='index', columns=[str(variable)])
        var_values.index = pd.MultiIndex.from_tuples(var_values.index)
        var_values.index.names = index_names
        return var_values

    def get_dual_prices(self, constraint, index_names, model, divide_by_dt=True, colname="dual"):
        if not hasattr(model, "dual"):
            raise ValueError("Falta model.dual = pyo.Suffix(direction=pyo.Suffix.IMPORT).")
        dt = getattr(self.time, "get_timestep", lambda: 1.0)()

        data = {}
        for idx in constraint:
            con_comp = constraint[idx]
            if (con_comp is None) or (not con_comp.active):
                continue
            mu = model.dual.get(con_comp, None)
            if mu is None:
                continue
            val = mu / dt if (divide_by_dt and dt != 0) else mu
            data[idx] = val

        df = pd.DataFrame.from_dict(data, orient='index', columns=[colname])
        if not df.empty:
            if isinstance(next(iter(data.keys())), tuple):
                df.index = pd.MultiIndex.from_tuples(df.index)
                if len(index_names) == df.index.nlevels:
                    df.index.names = index_names
                else:
                    df.index.names = (index_names + [None]*df.index.nlevels)[:df.index.nlevels]
            else:
                df.index.name = index_names[0] if index_names else None
            df.sort_index(inplace=True)
        return df

    def get_LMPs(self, model, divide_by_dt=True):
        return self.get_dual_prices(
            constraint=model.NodalBalance,
            index_names=["bus", "t"],
            model=model,
            divide_by_dt=divide_by_dt,
            colname="LMP"
        )
