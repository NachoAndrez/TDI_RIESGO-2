import in_out.reader as reader
import vehiculos.EV as EV
import vehiculos.Task as Task
import gen.PV as PV
import gen.microgrid as microgrid
import time_series
import gen.diesel_gen as diesel_gen
import gen.BESS as BESS
from opt_model import manager
import pandas

crear_tareas = Task.Task()
crear_EV = EV.Truck()
crear_PV = PV.Panels()
crear_grid = microgrid.Grid()
crear_time = time_series.Time()
crear_ConvGen = diesel_gen.ConvGen()
crear_BESS = BESS.BESS()

#opt = manager.OptModel(crear_EV, crear_tareas, crear_PV, crear_grid, crear_time, crear_ConvGen, crear_BESS)
#opt.build_model()
#opt.solve_model(gap=0.01, solvername='gurobi')


path = "logs/"
def print_to_csv(df, file_name):
    df.to_csv(path + file_name, index=True)

try:
    opt = manager.OptModel(crear_EV, crear_tareas, crear_PV, crear_grid, crear_time, crear_ConvGen, crear_BESS)
    opt.build_model()
    opt.solve_model(gap=0.01, solvername='gurobi')
    
    print_to_csv(opt.get_var(opt.model.Pgrid,['nodes','interval'],opt),
                          "Pgrid.csv")
    print_to_csv(opt.get_var(opt.model.PD,['nodes','interval'],opt),
                          "PD.csv")
    print_to_csv(opt.get_var(opt.model.PPV,['nodes','interval'],opt),
                          "PPV.csv")
    print_to_csv(opt.get_var(opt.model.Pbat_d,['nodes','interval'],opt),
                          "Pbat_d.csv")    

    reader.eliminar_parquet()

except Exception as e:
    print(e)
    reader.eliminar_parquet()
