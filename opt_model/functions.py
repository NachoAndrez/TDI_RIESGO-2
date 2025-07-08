import pulp
import math
import pandas as pd
import numpy as np
import time

class OptRules(object):

    def __init__(self,trucks, tasks, pv, grid, time, Generator):
        self.trucks = trucks
        self.tasks  = tasks
        self.pv     = pv
        self.grid   = grid
        self.time   = time
        self.conv_gen = Generator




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
        model.Vtask = self.tasks.get_task_min_per_EV(list(model.V)[0]) 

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
                    f"Pgrid_{b}_{t}", lowBound=0, cat='Continuous'
                )

        model.PD = {}
        for b in model.B:
            for t in model.T:
                model.PD[(b, t)] = pulp.LpVariable(
                    f"PD_{b}_{t}", lowBound=0, cat='Continuous'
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
            for t in model.T:
                model.y[(v, t)] = pulp.LpVariable(
                    f"y_{v}_{t}", cat='Binary'
                )

class OptConstraints(OptRules):
    def build_all_constraints(self, model):
        dt = self.time.get_timestep()

        # ======== 1. Límite de potencia desde la red ========
        def max_grid(model, b, t):
            if b == '632':
                Pmax = self.grid.get_grid_limit()
            else:
                Pmax = 0
            model += (model.Pgrid[b, t] <= Pmax
                      ), f"limit_Pgrid_{b}_{t}"
        for b in model.B:
            for t in model.T:
                max_grid(model, b, t)
        print('listo')

        # ======== 2. Dinámica del banco de baterías ========
        for b in model.B:
            eta_c = self.grid.get_battery_eta_c(b)
            eta_d = self.grid.get_battery_eta_d(b)
            for t in model.T[:-1]:
                model += (
                    model.Ebat[b, t+1] == model.Ebat[b, t]
                    + eta_c * model.Pbat_c[b, t] * dt
                    - (1 / eta_d) * model.Pbat_d[b, t] * dt
                ), f"Ebat_dynamics_{b}_{t}"
            model += model.Ebat[b, 0] == model.Ebat[b, model.T[-1]], f"Ebat_cyclic_{b}"

        # ======== 3. Restricciones de energía en vehículos eléctricos ========
        for v in model.V:
            eta_c = self.trucks.get_eta_c(v)
            eta_d = self.trucks.get_eta_d(v)
            E_tarea = self.trucks.get_energy_per_task(v)
            for t in model.T[:-1]:
                model += (
                    model.EEV[v, t+1] == model.EEV[v, t]
                    + eta_c * model.PEV_c[v, t] * dt
                    - (1 / eta_d) * (model.PEV_d[v, t] * dt + E_tarea * model.y[v, t])
                ), f"EEV_dynamics_{v}_{t}"
            model += model.EEV[v, 0] == model.EEV[v, model.T[-1]], f"EEV_cyclic_{v}"

        # ======== 4. Exclusividad de modo de operación de EV ========
        for v in model.V:
            for t in model.T:
                model += (
                    model.x_c[v, t] + model.x_d[v, t] + model.y[v, t] <= 1
                ), f"EV_mode_exclusivity_{v}_{t}"

        # ======== 5. Número de tareas por EV (mínimo y máximo) ========
        for v in model.V:
            min_tasks = self.trucks.get_min_tasks(v)
            max_tasks = self.trucks.get_max_tasks(v)
            model += (
                pulp.lpSum(model.y[v, t] for t in model.T) >= min_tasks
            ), f"min_tasks_{v}"
            model += (
                pulp.lpSum(model.y[v, t] for t in model.T) <= max_tasks
            ), f"max_tasks_{v}"

        # ======== 6. Límite de generación diésel por nodo ========
        for b in model.B:
            PDmin, PDmax = self.conv_gen.get_limit(b)
            for t in model.T:
                model += model.PD[b, t] >= PDmin, f"PD_min_{b}_{t}"
                model += model.PD[b, t] <= PDmax, f"PD_max_{b}_{t}"

        # ======== 7. Límite de generación PV por nodo ========
        for b in model.B:
            for t in model.T:
                PVmax = self.pv.get_pv_limit(b, t)
                model += model.PPV[b, t] <= PVmax, f"PPV_limit_{b}_{t}"


        # ======== 8. Balance nodal de potencia activa ========
        for b in model.B:
            for t in model.T:
                # Vehículos en b
                EVs_b = model.Vb.get(b, [])
                
                lhs = (
                    pulp.lpSum(model.PEV_d[v, t] + model.PEV_c[v, t] for v in EVs_b)
                    + model.Pbat_d[b, t]
                    + model.PPV[b, t]
                    + model.PD[b, t]
                    + pulp.lpSum(model.f[l, t] for l in model.Lin[b])
                )
                rhs = (
                    model.Pbat_c[b, t]
                    + model.Pgrid[b, t]
                    + self.grid.get_demand(b, t)
                    + pulp.lpSum(model.f[l, t] for l in model.Lout[b])
                )

                model += (lhs == rhs), f"balance_nodal_{b}_{t}"



        # ======== 9. Flujo de potencia activa por línea ========
        for l in model.L:
            i = model.i[l]
            j = model.j[l]
            x = self.grid.get_reactance(l)

            for t in model.T:
                model += (
                    model.f[l, t] == (1 / x) * (model.theta[i, t] - model.theta[j, t])
                ), f"flujo_dc_{l}_{t}"

        # ======== 10. Límite de flujo por línea ========
        for l in model.L:
            fmax = self.grid.get_flow_limit(l)
            for t in model.T:
                model += model.f[l, t] <= fmax, f"flujo_max_{l}_{t}"
                model += model.f[l, t] >= -fmax, f"flujo_min_{l}_{t}"




class OptObjective(OptRules):
    def build_objective_connected_to_grid(self, model):
        """
        Define la función objetivo para el caso conectado a la red:
        Minimizar el costo de operación de energía desde la red y generación diésel.
        """
        dt = self.time.get_timestep()

        model += pulp.lpSum(
            self.grid.get_cost_grid(b, t) * model.Pgrid[b, t] * dt +
            self.conv_gen.get_cost_diesel(b, t) * model.PD[b, t] * dt
            for b in model.B
            for t in model.T
        ), "Total_Operation_Cost"