import in_out.reader as reader
import gen.PV as PV
import gen.Grid as Grid
import time_series
import gen.diesel_gen as diesel_gen
import gen.BESS as BESS
import gen.Demand as Demand
from opt_model.manager import OptModel
from opt_model.functions import OptVars, OptSets, OptConstraints, OptObjective, OutputManager
import pyomo.environ as pyo

import pandas as pd
import os

# --- Crear instancias de los componentes ---
crear_Demanda  = Demand.DEMAND()
crear_PV       = PV.Panels()
crear_grid     = Grid.Grid()
crear_time     = time_series.Time()
crear_ConvGen  = diesel_gen.ConvGen()
crear_BESS     = BESS.BESS()
crear_outputmanager = OutputManager(crear_PV, crear_grid, crear_time, crear_ConvGen, crear_BESS, crear_Demanda)

# --- Directorio para guardar resultados ---
path = "logs/"
os.makedirs(path, exist_ok=True)

def print_to_csv(df, file_name):
    df.to_csv(os.path.join(path, file_name), index=True)

# --- Proceso principal ---
try:
    # Crear y resolver el modelo
    opt = OptModel(crear_PV, crear_grid, crear_time, crear_ConvGen, crear_BESS, crear_Demanda)
    opt.build_model()
    opt.solve_model(0.5/100, solvername='gurobi', log_folder=path)


    print_to_csv(crear_outputmanager.get_var(opt.model.PD,      ['nodes', 'interval']), "PD.csv")
    print_to_csv(crear_outputmanager.get_var(opt.model.PPV,     ['nodes', 'interval']), "PPV.csv")
    print_to_csv(crear_outputmanager.get_var(opt.model.Pbat_d,  ['nodes', 'interval']), "Pbat_d.csv")
    print_to_csv(crear_outputmanager.get_var(opt.model.Pbat_c,  ['nodes', 'interval']), "Pbat_c.csv")
    print_to_csv(crear_outputmanager.get_var(opt.model.Ebat,    ['nodes', 'interval']), "Ebat.csv")
    print_to_csv(crear_outputmanager.get_var(opt.model.f,       ['lines', 'interval']), "flow.csv")

    reader.eliminar_parquet()

except Exception as e:
    print("Error:", e)
    reader.eliminar_parquet()