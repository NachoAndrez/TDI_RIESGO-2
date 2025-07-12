import pulp
import math
import pandas as pd
import numpy as np
import time

class OptRules(object):

    def __init__(self,trucks, tasks, pv, grid, time, Generator, BESS, Demand):
        self.trucks = trucks
        self.tasks  = tasks
        self.pv     = pv
        self.grid   = grid
        self.time   = time
        self.conv_gen = Generator
        self.batteries = BESS
        self.Demand = Demand




class OptSets(OptRules):
    def build_sets(self, model):
        """
        Define todos los conjuntos utilizados en el modelo MILP de micro-red minera.
        """
        # T: conjunto de periodos de tiempo
        model.T = self.time.get_time_periods()  # e.g., range(24) o una lista

        # B: conjunto de nodos o barras
        model.B = self.grid.get_nodes()  # e.g., ['633', '650', '671', ...]

        # V: conjunto de vehículos eléctricos
        model.V = self.trucks.get_names()  # e.g., ['EV1', 'EV2', ...]

        # Vtaks: conjunto de tareas para cada vehículo
        model.Vtask = list(self.tasks.get_list_max_per_EV(list(model.V)[0]))


        # Vb: conjunto de vehículos asignados a cada barra (diccionario b → [v1, v2...])
        model.Vb = self.trucks.get_node_conect(model.V)  # e.g., {'633': ['EV1'], '692': ['EV2']}

        # L: conjunto de líneas de la red
        model.L = self.grid.get_line_ids()  # e.g., ['L1', 'L2', ...]

        # Lin(b): líneas que llegan a b (diccionario)
        model.Lin = self.grid.get_lines_in_by_bus(model.L)

        # Lout(b): líneas que salen de b (diccionario)
        model.Lout = self.grid.get_lines_out_by_bus(model.L)

        # i(l): nodo de origen de la línea l
        model.i = self.grid.get_line_origin_nodes(model.L)  # e.g., {'L1': '633', ...}

        # j(l): nodo de destino de la línea l
        model.j = self.grid.get_line_dest_nodes(model.L)


class OptVars(OptRules):

    def build_all_variables(self, model):
        # ======== Variables de red por barra y tiempo ========

        model.Pgrid = {}
        for b in model.B:
            for t in model.T:
                model.Pgrid[(b, t)] = pulp.LpVariable(
                    f"Pgrid_{b}_{t}", cat='Continuous'
                )

        model.PD = {}
        for b in model.B:
            for t in model.T:
                model.PD[(b, t)] = pulp.LpVariable(
                    f"PD_{b}_{t}", lowBound=0, cat='Continuous'
                )
        model.D_not_serv = {}
        for b in model.B:
            for t in model.T:
                model.D_not_serv[(b, t)] = pulp.LpVariable(
                    f"D_not_ser{b}_{t}", lowBound=0, cat='Continuous'
                )

        model.PPV = {}
        for b in model.B:
            for t in model.T:
                model.PPV[(b, t)] = pulp.LpVariable(
                    f"PPV_{b}_{t}", lowBound=0, cat='Continuous'
                )

        model.Pbat_c = {}
        for b in model.B:
            for t in model.T:
                model.Pbat_c[(b, t)] = pulp.LpVariable(
                    f"Pbat_c_{b}_{t}", lowBound=0, cat='Continuous'
                )

        model.Pbat_d = {}
        for b in model.B:
            for t in model.T:
                model.Pbat_d[(b, t)] = pulp.LpVariable(
                    f"Pbat_d_{b}_{t}", lowBound=0, cat='Continuous'
                )

        model.Ebat = {}
        for b in model.B:
            for t in model.T:
                model.Ebat[(b, t)] = pulp.LpVariable(
                    f"Ebat_{b}_{t}", lowBound=0, cat='Continuous'
                )

        model.theta = {}
        for b in model.B:
            for t in model.T:
                model.theta[(b, t)] = pulp.LpVariable(
                    f"theta_{b}_{t}", cat='Continuous'
                )

        # ======== Variables de flujo por línea y tiempo ========

        model.f = {}
        for l in model.L:
            for t in model.T:
                model.f[(l, t)] = pulp.LpVariable(
                    f"f_{l}_{t}", cat='Continuous'
                )

        # ======== Variables de vehículos por tiempo ========

        model.PEV_c = {}
        for v in model.V:
            for t in model.T:
                model.PEV_c[(v, t)] = pulp.LpVariable(
                    f"PEV_c_{v}_{t}", lowBound=0, cat='Continuous'
                )

        model.PEV_d = {}
        for v in model.V:
            for t in model.T:
                model.PEV_d[(v, t)] = pulp.LpVariable(
                    f"PEV_d_{v}_{t}", lowBound=0, cat='Continuous'
                )

        model.EEV = {}
        for v in model.V:
            for t in model.T:
                model.EEV[(v, t)] = pulp.LpVariable(
                    f"EEV_{v}_{t}", lowBound=0, cat='Continuous'
                )

        model.x_c = {}
        for v in model.V:
            for t in model.T:
                model.x_c[(v, t)] = pulp.LpVariable(
                    f"x_c_{v}_{t}", cat='Binary'
                )

        model.x_d = {}
        for v in model.V:
            for t in model.T:
                model.x_d[(v, t)] = pulp.LpVariable(
                    f"x_d_{v}_{t}", cat='Binary'
                )

        model.y = {}
        for v in model.V:
            for w in model.Vtask:
                for t in model.T:
                    model.y[(v, w,t)] = pulp.LpVariable(
                    f"y_{v}_{w}_{t}", cat='Binary'
                )

class OptConstraints(OptRules):
    def build_all_constraints(self, model):
        dt = float(self.time.get_timestep()[0])

        # ======== 1. Límite de potencia desde la red ========
        def max_grid(model, b, t):
            if b == False: #'650':
                Pmax = float(self.grid.get_grid_limit()[0])
                model += (model.Pgrid[(b, t)] <= Pmax
                      ), f"limit_Pgrid_{b}_{t}"
                model += (model.Pgrid[(b, t)] >= 0
                      ), f"limit_Pgrid_min_{b}_{t}"
            else:
                Pmax = 0
                model += (model.Pgrid[(b, t)] == Pmax
                      ), f"limit_Pgrid_{b}_{t}"
            
        # ======== 2. Dinámica del banco de baterías ========

        def SoC_constraint(model, b, t):
            if b ==   False: #self.batteries.get_node()[0]:
                if t != model.T[-1]:
                    model += (
                        model.Ebat[(b, t+1)] == model.Ebat[(b, t)] + eta_c_bat * model.Pbat_c[(b, t)] * dt - (1 / eta_d_bat) * model.Pbat_d[(b, t)] * dt
                    ), f"Ebat_dynamics_{b}_{t}"
                model += (
                    model.Ebat[(b, t)] <= float(self.batteries.get_SoC_max()[0])
                ), f"Ebat_max_c_{b}_{t}"

                model += (
                    model.Ebat[(b, t)] >= float(self.batteries.get_SoC_max()[0]) * 0.2
                ), f"Ebat_min_c_{b}_{t}"

                model += (
                    model.Pbat_c[(b, t)] <= float(self.batteries.get_Pmax_ch()[0])
                ), f"Pbat_max_c_{b}_{t}"

                model += (
                    model.Pbat_d[(b, t)] <= float(self.batteries.get_Pmax_dis()[0])
                ), f"Pbat_max_d_{b}_{t}"

            else:
                model += (
                        model.Pbat_c[(b, t)] == 0
                    ), f"Pbat_max_c_{b}_{t}"

                model += (
                        model.Pbat_d[(b, t)] == 0
                    ), f"Pbat_max_d_{b}_{t}"


        def bound_SoC_bat(model, b):
            model += (
                model.Ebat[(b, model.T[0])] == model.Ebat[(b, model.T[-1])]
            ), f"Ebat_cyclic_{b}"
        
        # ======== 3. Restricciones de energía en vehículos eléctricos ========

        def SoC_EV(model, v, t):
            if t != model.T[-1]:
                model += (
                    model.EEV[v, t+1] == model.EEV[v, t]
                    + eta_c_EV * model.PEV_c[v, t] * dt
                    - (1 / eta_d_EV) * (model.PEV_d[v, t] * dt + pulp.lpSum(self.tasks.get_energy_per_task(v, w)* self.tasks.get_n_per_task(v, w) * model.y[(v, w,t)] for w in model.Vtask))
                ), f"EEV_dynamics_{v}_{t}"
            else:
                model += model.EEV[v, model.T[0]] == model.EEV[v, model.T[-1]], f"EEV_cyclic_{v}"
                model += pulp.lpSum(model.y[v,w, model.T[-1]] for w in model.Vtask) + model.x_c[v, model.T[-1]] +  model.x_d[v, model.T[-1]] == 0, f"Last_task_{v}"
            model += (
                model.EEV[v, t] <= float(self.trucks.get_battery_capacity(v))
            ), f"EEV_bound_max_{v}_{t}"
            model += (
                model.EEV[v, t] >= float(self.trucks.get_battery_capacity(v))*0.2
            ), f"EEV_bound_min_{v}_{t}"

        def Charge_EV(model, v, t):
                model += (
                    model.PEV_c[v, t]   <= model.x_c[v, t] * float(self.trucks.get_charge_power(v))
                ), f"EV_charge_power_{v}_{t}"            

        def disCharge_EV(model, v, t):
                model += (
                    model.PEV_d[v, t]   <= model.x_d[v, t] * float(self.trucks.get_charge_power(v))
                ), f"EV_discharge_power_{v}_{t}"       


        # ======== 4. Exclusividad de modo de operación de EV ========

        def States_EV(model, v, t):
                model += (
                    model.x_c[v, t] + model.x_d[v, t] + 0.5 *pulp.lpSum(model.y[v, w, t] for w in model.Vtask) <= 1
                ), f"EV_mode_exclusivity_{v}_{t}"


        # ======== 5. Número de tareas por EV (mínimo y máximo) ========
        def Bound_task(model, v, w):
            model += (
                pulp.lpSum(model.y[v,w ,t] for t in model.T) >= 5 #self.tasks.get_min_tasks(v, w)
            ), f"min_tasks_{v}_{w}"
            model += (
                pulp.lpSum(model.y[v, w, t] for t in model.T) <= 10 #self.tasks.get_max_tasks(v, w)
            ), f"max_tasks_{v}_{w}"


        # ======== 6. Límite de generación diésel por nodo ========

        def diesel_limit_gen(model, b, t):
            if b in self.conv_gen.get_nodes() :
                model += model.PD[b, t] >= PDmin, f"PD_min_{b}_{t}"
                model += model.PD[b, t] <= PDmax*500/800*0.93, f"PD_max_{b}_{t}"
            else:
                model += model.PD[b, t] == 0, f"PD_min_{b}_{t}"


        # ======== 7. Límite de generación PV por nodo ========
        def PV_max_gen(model, b, t):
            if b in self.pv.get_nodes() :
                PVmax = self.pv.get_pv_limit(t)    
                model += model.PPV[b, t] <= PVmax, f"PPV_limit_{b}_{t}"
            else:
                model += model.PPV[b, t] == 0, f"PPV_limit_{b}_{t}"


        # ======== 8. Balance nodal de potencia activa ========
        def Balance_nodal(model, b, t):
            if 'Grid' == 'Grid':
                # Vehículos en b
                EVs_b = model.Vb.get(b, [])

                f_in = pulp.lpSum(model.f[l, t] for l in model.Lin[b]) if b in model.Lin else 0
                f_out = pulp.lpSum(model.f[l, t] for l in model.Lout[b]) if b in model.Lout else 0
                lhs = (
                    pulp.lpSum(model.PEV_d[v, t] for v in EVs_b)
                    + model.Pbat_d[b, t]
                    + model.PPV[b, t]
                    + model.PD[b, t]
                    + model.Pgrid[b, t]
                    +model.D_not_serv[(b, t)]
                    + f_in
                )

                rhs = (
                    model.Pbat_c[b, t]
                    + pulp.lpSum(model.PEV_c[v, t] for v in EVs_b)
                    + self.Demand.consume_per_node(b, t)   
                    + f_out
                )

                model += (lhs == rhs), f"balance_nodal_{b}_{t}"
            else:

                f_in = pulp.lpSum(model.f[l, t] for l in model.Lin[b]) if b in model.Lin else 0
                f_out = pulp.lpSum(model.f[l, t] for l in model.Lout[b]) if b in model.Lout else 0
                lhs = (
                    + model.Pbat_d[b, t]
                    + model.PPV[b, t]
                    + model.PD[b, t]
                    + model.Pgrid[b, t]
                    +model.D_not_serv[(b, t)]
                    + f_in
                )

                rhs = (
                    model.Pbat_c[b, t]
                    + self.Demand.consume_per_node(b, t) 
                    + f_out
                )

                model += (lhs == rhs), f"balance_nodal_{b}_{t}"


        # ======== 9. Flujo de potencia activa por línea ========
        def power_flow(model, l):
            i = model.i[l]
            j = model.j[l]
            x = self.grid.get_reactance(l)
            for t in model.T:
                model += (
                    model.f[l, t] == (1 / x) * (model.theta[i, t] - model.theta[j, t])
                ), f"flujo_dc_{l}_{t}"

        # ======== 10. Límite de flujo por línea ========
        def flow_limit(model, l):
            fmax = self.grid.get_flow_limit(l)
            for t in model.T:
                model += model.f[l, t] <= fmax, f"flujo_max_{l}_{t}"
                model += model.f[l, t] >= -fmax, f"flujo_min_{l}_{t}"


        eta_c_bat = float(self.batteries.get_battery_eta_c()[0])
        eta_d_bat = float(self.batteries.get_battery_eta_d()[0])
        
        eta_c_EV = float(self.trucks.get_eta_c()[0])
        eta_d_EV = float(self.trucks.get_eta_d()[0])

        PDmin, PDmax = self.conv_gen.get_power()

        for b in model.B:
            bound_SoC_bat(model, b)
            for t in model.T:
                max_grid(model, b, t)
                SoC_constraint(model, b, t)
                diesel_limit_gen(model, b, t)
                PV_max_gen(model, b, t)
                Balance_nodal(model, b, t)

        for v in model.V:
            for t in model.T:
                SoC_EV(model, v, t)
                States_EV(model, v, t)
                Charge_EV(model, v, t)
                disCharge_EV(model, v, t)

        for v in model.V:
            for w in model.Vtask:
                Bound_task(model, v, w)
        
        for l in model.L:
            power_flow(model, l)
            flow_limit(model, l)

        print('All constraints have been successfully created.')




class OptObjective(OptRules):
    def build_objective_connected_to_grid(self, model):
        """
        Define la función objetivo para el caso conectado a la red:
        Minimizar el costo de operación de energía desde la red y generación diésel.
        """
        penalty_cost = 1.9
        dt = float(self.time.get_timestep()[0])
        model += pulp.lpSum(
            self.time.get_fix_cost(t) * model.Pgrid[b, t] * dt +
            self.conv_gen.get_cost_diesel() * model.PD[b, t] * dt +
            penalty_cost * model.D_not_serv[b, t]
            for b in model.B
            for t in model.T
        ), "Total_Operation_Cost"

        print('Objective function has been defined successfully.')


