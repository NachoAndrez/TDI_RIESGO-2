import in_out.reader as reader
import vehiculos.EV as EV
import vehiculos.Task as Task
import gen.PV as PV
import gen.microgrid as microgrid
import time_series
import gen.diesel_gen as diesel_gen
from opt_model import manager

crear_tareas = Task.Task()
crear_EV = EV.Truck()
crear_PV = PV.Panels()
crear_grid = microgrid.Grid()
crear_time = time_series.Time()
crear_ConvGen = diesel_gen.ConvGen()


try:
    opt = manager.OptModel(crear_EV, crear_tareas, crear_PV, crear_grid, crear_time, crear_ConvGen)
    opt.build_model()
    opt.solve_model(gap=0.01, solvername='gurobi')

except Exception as e:
    print(e)
    reader.eliminar_parquet()
