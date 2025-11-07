# opt_model/manager.py
import time
import os
import sys
import pandas as pd
import pyomo.environ as pyo
from pyomo.opt import TerminationCondition

# Importa bloques desde functions.py
from opt_model.functions import OptSets, OptVars, OptConstraints, OptObjective

class OptModel:
    """
    Firma alineada con OptRules.__init__ en functions_pyomo.py:
    (PV, red, tiempo, thermal, otros, Demanda, reserva_up, reserva_down, Wind)

    "reserva_down" es opcional; cuando es None el modelo reutiliza la información
    de "reserva_up" para ambos sentidos.
    """
    def __init__(
        self,
        PV,
        red,
        tiempo,
        thermal,
        otros,
        Demanda,
        reserva_up,
        reserva_down=None,
        Wind=None,
    ):
        self.pv           = PV
        self.grid         = red
        self.time         = tiempo
        self.thermal      = thermal
        self.others       = otros
        self.load         = Demanda
        self.reserva_up   = reserva_up
        self.reserva_down = reserva_down if reserva_down is not None else reserva_up
        self.Wind         = Wind

    def build_model(self):
        m = pyo.ConcreteModel()

        # Sets, Variables, Restricciones
        OptSets(self.pv, self.grid, self.time, self.thermal, self.others,
                self.load, self.reserva_up, self.reserva_down, self.Wind).build_sets(m)

        OptVars(self.pv, self.grid, self.time, self.thermal, self.others,
                self.load, self.reserva_up, self.reserva_down, self.Wind).build_all_variables(m)

        OptConstraints(self.pv, self.grid, self.time, self.thermal, self.others,
                       self.load, self.reserva_up, self.reserva_down, self.Wind).build_all_constraints(m)

        # Objetivo (functions_pyomo.OptObjective.build_objective retorna una expresión)
        obj_expr = OptObjective(self.pv, self.grid, self.time, self.thermal, self.others,
                                self.load, self.reserva_up, self.reserva_down, self.Wind).build_objective(m)
        m.OBJ = pyo.Objective(expr=obj_expr, sense=pyo.minimize)

        # (Opcional) escribir el LP para debug
        try:
            m.write('model.lp', io_options={'symbolic_solver_labels': True})
        except Exception:
            pass

        return m

    def solve_model(self, gap, solvername, log_folder=".", model=None):
        if model is None:
            model = self.build_model()

        # Preparar solver
        if solvername == 'glpk':
            solverpath_folder = 'C:\\glpk\\w64'
            sys.path.append(solverpath_folder)
            opt = pyo.SolverFactory('glpk', tee=True)
            opt.options['mipgap'] = gap
            opt.options['log'] = "log.out"
        elif solvername == 'gurobi':
            opt = pyo.SolverFactory('gurobi')
            opt.options['Threads'] = 4
            opt.options['MIPGap']  = gap
            try:
                os.makedirs(log_folder, exist_ok=True)
                opt.options['LogFile'] = os.path.join(log_folder, 'gurobi.log')
            except Exception:
                pass
        else:
            opt = pyo.SolverFactory(solvername)

        print("Solving opt model")
        t0 = time.time()
        results = opt.solve(model, tee=False, load_solutions=True)
        dt = time.time() - t0

        term = getattr(results.solver, 'termination_condition', None)
        if term == TerminationCondition.optimal:
            try:
                obj_val = pyo.value(model.OBJ)
                print(f"Solution time [sec]: {dt:.2f}")
                print(f"Operation Cost: {obj_val:.6f}")
            except Exception:
                pass
        else:
            print("Solver termination:", term)

        return results
