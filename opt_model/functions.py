# functions_pyomo.py
#from typing import Any, Dict, Iterable, List, Tuple, Optional
import pyomo.environ as pyo
import time
import pandas as pd

class OptRules(object):
    """
    Clase base para definir conjuntos, variables, restricciones y función objetivo.
    """
    def __init__(self, pv, grid, time, Generator, BESS, Demand):
        self.pv = pv
        self.grid = grid
        self.time = time
        self.conv_gen = Generator
        self.batteries = BESS
        self.Demand = Demand


# =========================
#      CONJUNTOS
# =========================
class OptSets(OptRules):
    def build_sets(self, model: pyo.ConcreteModel):
        """
        Define los conjuntos y mapas de red en el modelo Pyomo.
        """
        # --- Sets base ---
        T_list = list(self.time.get_time_periods())
        B_list = list(self.grid.get_nodes())
        L_list = list(self.grid.get_line_ids())

        model.T = pyo.Set(initialize=T_list, ordered=True)
        model.B = pyo.Set(initialize=B_list, ordered=False)
        model.L = pyo.Set(initialize=L_list, ordered=False)

        # Mapas de línea -> nodos (parámetros)
        i_map = self.grid.get_line_origin_nodes(L_list)  # dict {l: bus_i}
        j_map = self.grid.get_line_dest_nodes(L_list)    # dict {l: bus_j}
        model.i = pyo.Param(model.L, initialize=i_map, within=pyo.Any, mutable=False)
        model.j = pyo.Param(model.L, initialize=j_map, within=pyo.Any, mutable=False)

        # Conjuntos de líneas que entran/salen de cada bus (diccionarios auxiliares)
        model._Lin = self.grid.get_lines_in_by_bus(L_list)   # dict {b: list(l)}
        model._Lout = self.grid.get_lines_out_by_bus(L_list) # dict {b: list(l)}

        # Buses con PV
        if hasattr(self.pv, "get_nodes"):
            pv_buses = set(self.pv.get_nodes())
        else:
            pv_buses = set()
        model.PVB = pyo.Set(initialize=list(pv_buses))

        # Buses con generador diésel
        if hasattr(self.conv_gen, "get_nodes"):
            dg_buses = set(self.conv_gen.get_nodes())
        else:
            dg_buses = set()
        model.DGB = pyo.Set(initialize=list(dg_buses))

        # Buses con batería
        if hasattr(self.batteries, "get_node"):
            bat_buses = set(self.batteries.get_node())
        else:
            bat_buses = set()
        model.BATB = pyo.Set(initialize=list(bat_buses))


# =========================
#      VARIABLES
# =========================
class OptVars(OptRules):
    def build_all_variables(self, model: pyo.ConcreteModel):
        # Generación diésel por bus [MW]
        model.PD = pyo.Var(model.B, model.T, within=pyo.NonNegativeReals)

        # Generación PV [MW]
        model.PPV = pyo.Var(model.B, model.T, within=pyo.NonNegativeReals)

        # Batería: carga/descarga [MW] y energía [MWh]
        model.Pbat_c = pyo.Var(model.B, model.T, within=pyo.NonNegativeReals)
        model.Pbat_d = pyo.Var(model.B, model.T, within=pyo.NonNegativeReals)
        model.Ebat   = pyo.Var(model.B, model.T, within=pyo.NonNegativeReals)

        # Ángulo de fase DC [rad]
        model.theta = pyo.Var(model.B, model.T, within=pyo.Reals)

        # Flujo por línea [MW]
        model.f = pyo.Var(model.L, model.T, within=pyo.Reals)


# =========================
#    RESTRICCIONES
# =========================
class OptConstraints(OptRules):
    def build_all_constraints(self, model: pyo.ConcreteModel):
        # Paso de tiempo (horas)
        dt = float(self.time.get_timestep()[0])

        # Eficiencias batería
        eta_c_bat = float(self.batteries.get_battery_eta_c()[0])
        eta_d_bat = float(self.batteries.get_battery_eta_d()[0])

        # Límites diésel globales (tu API devuelve PDmin, PDmax)
        PDmin, PDmax = self.conv_gen.get_power()

        # ----------- 1) Dinámica y límites de batería -----------
        SoC_max = float(self.batteries.get_SoC_max()[0])
        Pmax_ch = float(self.batteries.get_Pmax_ch()[0])
        Pmax_dis = float(self.batteries.get_Pmax_dis()[0])

        def soc_dyn_rule(m, b, t):
            if b not in m.BATB:
                # Sin batería en el bus: forzar a cero
                return (m.Pbat_c[b, t] == 0) & (m.Pbat_d[b, t] == 0) & (m.Ebat[b, t] == 0)
            # E_{t+1} = E_t + eta_c * P_c * dt - (1/eta_d) * P_d * dt
            t_list = list(m.T.data())
            if t != t_list[-1]:
                t_next = t_list[t_list.index(t) + 1]
                return m.Ebat[b, t_next] == m.Ebat[b, t] + eta_c_bat * m.Pbat_c[b, t] * dt - (1.0 / eta_d_bat) * m.Pbat_d[b, t] * dt
            return pyo.Constraint.Skip

        def soc_bounds_rule(m, b, t):
            if b in m.BATB:
                return m.Ebat[b, t] <= SoC_max
            return pyo.Constraint.Skip

        def soc_min_rule(m, b, t):
            if b in m.BATB:
                return m.Ebat[b, t] >= 0.2 * SoC_max
            return pyo.Constraint.Skip

        def pbat_c_max_rule(m, b, t):
            if b in m.BATB:
                return m.Pbat_c[b, t] <= Pmax_ch
            return m.Pbat_c[b, t] == 0.0

        def pbat_d_max_rule(m, b, t):
            if b in m.BATB:
                return m.Pbat_d[b, t] <= Pmax_dis
            return m.Pbat_d[b, t] == 0.0

        # Cíclico (primer = último) para buses con batería
        def soc_cyclic_rule(m, b):
            if b in m.BATB:
                t_list = list(m.T.data())
                return m.Ebat[b, t_list[0]] == m.Ebat[b, t_list[-1]]
            return pyo.Constraint.Skip

        # ----------- 2) Límites de generación diésel por nodo -----------
        def diesel_limits_rule(m, b, t):
            if b in m.DGB:
                return pyo.inequality(PDmin, m.PD[b, t], PDmax)
            return m.PD[b, t] == 0.0

        # ----------- 3) Límite de generación PV por nodo -----------
        def pv_limits_rule(m, b, t):
            if b in m.PVB:
                PVmax = float(self.pv.get_pv_limit(t))
                return m.PPV[b, t] <= PVmax
            return m.PPV[b, t] == 0.0

        # ----------- 4) Balance nodal de potencia activa (SIN red) -----------
        def nodal_balance_rule(m, b, t):
            # sum f_in (l: j(l)=b), sum f_out (l: i(l)=b)
            f_in = sum(m.f[l, t] for l in model._Lin.get(b, []))
            f_out = sum(m.f[l, t] for l in model._Lout.get(b, []))
            lhs = (m.Pbat_d[b, t] + m.PPV[b, t] + m.PD[b, t] + f_in)
            rhs = (m.Pbat_c[b, t] + float(self.Demand.consume_per_node(b, t)) + f_out)
            return lhs == rhs

        # ----------- 5) Flujo DC por línea -----------
        x_map = {l: float(self.grid.get_reactance(l)) for l in model.L}
        model.x = pyo.Param(model.L, initialize=x_map, within=pyo.PositiveReals, mutable=False)

        def dc_flow_rule(m, l, t):
            return m.f[l, t] == (1.0 / m.x[l]) * (m.theta[m.i[l], t] - m.theta[m.j[l], t])

        # ----------- 6) Límite térmico por línea -----------
        fmax_map = {l: float(self.grid.get_flow_limit(l)) for l in model.L}
        model.Fmax = pyo.Param(model.L, initialize=fmax_map, within=pyo.NonNegativeReals, mutable=False)

        def flow_limit_rule(m, l, t):
            return pyo.inequality(-m.Fmax[l], m.f[l, t], m.Fmax[l])

        # ----------- 7) Referencia de ángulo (slack) -----------
        first_bus = next(iter(model.B.data())) if len(model.B) > 0 else None

        def slack_ref_rule(m, t):
            if first_bus is None:
                return pyo.Constraint.Skip
            return m.theta[first_bus, t] == 0.0

        # Añadir todas las restricciones al modelo
        #model.BatteryDynamics = pyo.Constraint(model.B, model.T, rule=soc_dyn_rule)
        model.BatterySoCMax   = pyo.Constraint(model.B, model.T, rule=soc_bounds_rule)
        model.BatterySoCMin   = pyo.Constraint(model.B, model.T, rule=soc_min_rule)
        model.BatteryPchMax   = pyo.Constraint(model.B, model.T, rule=pbat_c_max_rule)
        model.BatteryPdisMax  = pyo.Constraint(model.B, model.T, rule=pbat_d_max_rule)
        model.BatteryCyclic   = pyo.Constraint(model.B, rule=soc_cyclic_rule)
        model.DieselLimits    = pyo.Constraint(model.B, model.T, rule=diesel_limits_rule)
        model.PVLimits        = pyo.Constraint(model.B, model.T, rule=pv_limits_rule)
        model.NodalBalance    = pyo.Constraint(model.B, model.T, rule=nodal_balance_rule)
        model.DCFlow          = pyo.Constraint(model.L, model.T, rule=dc_flow_rule)
        model.FlowLimit       = pyo.Constraint(model.L, model.T, rule=flow_limit_rule)
        model.SlackRef        = pyo.Constraint(model.T, rule=slack_ref_rule)

        print('All constraints have been successfully created.')


# =========================
#       OBJETIVO
# =========================
class OptObjective(OptRules):
    def build_objective(self, model: pyo.ConcreteModel):
        """
        Minimiza costo de diésel (no hay compras a red).
        """
        dt = float(self.time.get_timestep()[0])
        cost_diesel = float(self.conv_gen.get_cost_diesel())

        expr = sum(
            cost_diesel * model.PD[b, t] * dt
            for b in model.B
            for t in model.T
        )
        return expr
# ==========================
class OutputManager(OptRules):
    def get_var(self, variable, index_names):
        var_values = pd.DataFrame.from_dict(variable.extract_values(), orient='index', columns=[str(variable)])
        var_values.index = pd.MultiIndex.from_tuples(var_values.index)
        var_values.index.names = index_names
        return var_values
