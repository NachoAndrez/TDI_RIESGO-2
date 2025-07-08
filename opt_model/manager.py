from opt_model.functions import OptRules, OptObjective, OptConstraints, OptSets, OptVars 
import pulp
import os
import time

class OptModel:
    def __init__(self, trucks, tasks, pv, grid, time, Generator):
        self.trucks = trucks
        self.tasks = tasks
        self.pv = pv
        self.grid = grid
        self.time = time
        self.conv_gen = Generator

    def build_model(self):
        # 1. Crear modelo base
        self.model = pulp.LpProblem("Microgrid_Operation_Model", pulp.LpMinimize)

        # 2. Cargar reglas comunes
        rules = OptRules(self.trucks, self.tasks, self.pv, self.grid, self.time, self.conv_gen)

        # 3. Construir conjuntos, variables, restricciones y objetivo
        OptSets.__init__(rules, self.trucks, self.tasks, self.pv, self.grid, self.time, self.conv_gen)
        OptSets.build_sets(rules, self.model)

        OptVars.__init__(rules, self.trucks, self.tasks, self.pv, self.grid, self.time, self.conv_gen)
        OptVars.build_all_variables(rules, self.model)

        OptConstraints.__init__(rules, self.trucks, self.tasks, self.pv, self.grid, self.time, self.conv_gen)
        OptConstraints.build_all_constraints(rules, self.model)

        OptObjective.__init__(rules, self.trucks, self.tasks, self.pv, self.grid, self.time, self.conv_gen)
        OptObjective.build_objective_connected_to_grid(rules, self.model)

        # 4. Exportar modelo a archivo .lp
        self.model.writeLP("model.lp")

        return self.model

    def solve_model(self, gap=0.01, solvername='gurobi'):
        log_file = f"NivelTransporte_log_{solvername}.txt"
        os.makedirs("logs", exist_ok=True)
        log_path = os.path.join("logs", log_file)
        if os.path.exists(log_path):
            os.remove(log_path)

        # Selección de solver
        if solvername == 'gurobi':
            opt = pulp.GUROBI(
                mip=True,
                msg=True,
                gapRel=gap,
                LogFile=log_path
            )
        elif solvername == 'highs':
            opt = pulp.HiGHS_CMD(
                msg=True,
                gapRel=gap,
                logPath=log_path,
                options=[
                    'ranging=off',
                    'simplex_strategy=1',
                    'mip_heuristic_effort=0.05'
                ]
            )
        else:
            opt = pulp.PULP_CBC_CMD(
                msg=True,
                keepFiles=True,
                options=[f'ratio={gap}']
            )

        # Resolver el modelo
        print(f"Resolviendo con {solvername}...")
        start = time.time()
        self.model.solve(opt)
        self.solve_time = time.time() - start

        self.status = pulp.LpStatus[self.model.status]
        self.opt_cost = pulp.value(self.model.objective) if self.status == 'Optimal' else None

        print(f"Status: {self.status}")
        if self.opt_cost is not None:
            print(f"Costo óptimo: {self.opt_cost:.2f}")
            print(f"Tiempo total: {self.solve_time:.2f} s")
        else:
            print("No se encontró solución óptima.")

        return self.status
