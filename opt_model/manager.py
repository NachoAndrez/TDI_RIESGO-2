from opt_model.functions import OptRules, OptObjective, OptConstraints, OptSets, OptVars 
import pulp
import os
import time
import pandas as pd

class OptModel:
    def __init__(self, trucks, tasks, pv, grid, time, Generator, BESS, Demand):
        self.trucks = trucks
        self.tasks = tasks
        self.pv = pv
        self.grid = grid
        self.time = time
        self.conv_gen = Generator
        self.BESS = BESS
        self.Demand = Demand

    def build_model(self):
        # 1. Crear modelo base
        self.model = pulp.LpProblem("Microgrid_Operation_Model", pulp.LpMinimize)

        # 2. Cargar reglas comunes
        rules = OptRules(self.trucks, self.tasks, self.pv, self.grid, self.time, self.conv_gen, self.BESS, self.Demand)

        # 3. Construir conjuntos, variables, restricciones y objetivo
        OptSets.__init__(rules, self.trucks, self.tasks, self.pv, self.grid, self.time, self.conv_gen, self.BESS, self.Demand)
        OptSets.build_sets(rules, self.model)

        OptVars.__init__(rules, self.trucks, self.tasks, self.pv, self.grid, self.time, self.conv_gen, self.BESS, self.Demand)
        OptVars.build_all_variables(rules, self.model)

        OptConstraints.__init__(rules, self.trucks, self.tasks, self.pv, self.grid, self.time, self.conv_gen, self.BESS, self.Demand)
        OptConstraints.build_all_constraints(rules, self.model)

        OptObjective.__init__(rules, self.trucks, self.tasks, self.pv, self.grid, self.time, self.conv_gen, self.BESS, self.Demand)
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
    
    def get_solution_by_name(self, variable_prefix, save_to=None):
        """
        Extrae las variables cuya etiqueta contiene `variable_prefix` y tienen valor distinto de cero.
        """
        if not hasattr(self, 'model'):
            raise RuntimeError("Primero debes construir y resolver el modelo.")


        filtered = {
            var.name: var.varValue
            for var in self.model.variables()
            if variable_prefix in var.name and var.varValue is not None and abs(var.varValue) > 1e-6
        }

        df = pd.DataFrame(filtered.items(), columns=["Variable", "Value"])

    def get_var(self, variable_dict, index_names,opt_model):
        data = []
        for var_name, var in variable_dict.items():
            if hasattr(var, 'varValue'):  # Verificar que la variable tenga un valor asociado
                indices= []
                if 'nodes' in index_names:
                    node_index = next((t for t in opt_model.model.B if t in var_name), None)
                    indices.append(node_index)
                if 'truck' in index_names:
                    node_index = next((t for t in opt_model.model.V if t in var_name), None)
                    indices.append(node_index)
                if 'task' in index_names:
                    node_index = next((t for t in opt_model.model.Vtask if t in var_name), None)
                    indices.append(node_index)
                if 'lines' in index_names:
                    node_index = next((t for t in opt_model.model.L if t in var_name), None)
                    indices.append(node_index)
            
                parts = var.name.split('_') 
                indices.append(float(parts[-1]))   

                # Extraer índices del nombre
                data.append((*indices, var.varValue))  # Crear una entrada con índices y valor

        var_values = pd.DataFrame(data, columns=index_names + ['Value'])
        var_values.set_index(index_names, inplace=True)
        return var_values
