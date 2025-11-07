# setup.py (versión original con UNA reserva)
# --- Importar módulo de lectura ---
import in_out.reader as reader
import pandas as pd
import os

# --- Importar módulo de series de tiempo ---
import time_series

# --- Importar módulos Generación y Demanda ---
import gen.Grid as grid
import gen.load as load
import gen.others as others
import gen.pv_gen as pv_gen
import gen.reserve as reserve
import gen.thermal_gen as thermal_gen
import gen.w_gen as w_gen

# --- Importar módulos de optimización ---
from opt_model.manager import OptModel
from opt_model.functions import OutputManager
import pyomo.environ as pyo
from pyomo.core import TransformationFactory
from pyomo.opt import SolverFactory

# --- Crear instancias de los componentes ---
Demanda  = load.ActiveLoad()
PV       = pv_gen.PhotovoltaicGen()
red      = grid.Grid_grid()
tiempo   = time_series.Time()
thermal  = thermal_gen.ThermalGen()
otros    = others.Others()
reserva  = reserve.RerserveRequirementLoad()   # <- UNA sola reserva
Wind     = w_gen.WindGen()

# OutputManager hereda de OptRules -> respeta el orden (PV, red, tiempo, thermal, otros, Demanda, reserva, Wind)
crear_outputmanager = OutputManager(PV, red, tiempo, thermal, otros, Demanda, reserva, Wind)

# --- Directorio para guardar resultados ---
path = "logs/"
os.makedirs(path, exist_ok=True)

def print_to_csv(df, file_name):
    if df is None:
        return
    df.to_csv(os.path.join(path, file_name), index=True)

def write_excel_sheets(dfs_dict, xlsx_path):
    dfs_dict = {k: v for k, v in dfs_dict.items() if v is not None}
    if not dfs_dict:
        print("Aviso: no hay DataFrames para exportar a Excel.")
        return
    def _write_with_engine(engine_name):
        with pd.ExcelWriter(xlsx_path, engine=engine_name) as writer:
            for sheet, df in dfs_dict.items():
                sheetname = str(sheet)[:31] if sheet else "Sheet"
                try:
                    df.to_excel(writer, sheet_name=sheetname, index=True)
                except Exception:
                    flat = df.copy()
                    if isinstance(flat.index, pd.MultiIndex):
                        flat = flat.reset_index()
                    flat.to_excel(writer, sheet_name=sheetname, index=False)
    try:
        _write_with_engine("openpyxl")
    except Exception as e1:
        try:
            _write_with_engine("xlsxwriter")
        except Exception as e2:
            print(f"Aviso: no se pudo escribir Excel. Detalle: {e1} | {e2}")

# Debug rápido:
L_list = list(red.get_line_ids())
print("[DEBUG] Line IDs:", L_list)
bad_ids = [l for l in L_list if isinstance(l, float) and (l != l)]  # NaN != NaN
print("[DEBUG] IDs NaN:", bad_ids)

reactancias = {l: red.get_reactance(l) for l in L_list}
import math
bad_vals = [l for l, x in reactancias.items() if (x is None) or (isinstance(x, float) and math.isnan(x)) or (x <= 0)]
print("[DEBUG] Líneas con reactancia inválida:", [(l, reactancias[l]) for l in bad_vals])
            

# ===============================
#            MAIN
# ===============================
try:
    # 1) Construir modelo
    opt = OptModel(Demanda, PV, red, tiempo, thermal, otros, reserva, Wind)
    model = opt.build_model()

    # Sufijo para importar duales
    if not hasattr(model, "dual"):
        model.dual = pyo.Suffix(direction=pyo.Suffix.IMPORT)

    # 2) Resolver MIP (UC + despacho)
    opt.solve_model(0.5/100, solvername='gurobi', log_folder=path, model=model)

    # 3) Fijar binarios al óptimo
    def _fix_bin(varname, g, t):
        if hasattr(model, varname):
            v = getattr(model, varname)[g, t]
            val = v.value
            if val is None:
                val = 0.0
            v.fix(val)

    for g in model.G.ordered_data():
        for t in model.T.ordered_data():
            _fix_bin("x_th", g, t)
            _fix_bin("u_th", g, t)
            _fix_bin("d_th", g, t)

    # 4) Relajar integralidad (LP puro)
    TransformationFactory('core.relax_integer_vars').apply_to(model)

    # Reasegurar sufijo dual
    if not hasattr(model, "dual"):
        model.dual = pyo.Suffix(direction=pyo.Suffix.IMPORT)

    # 5) Segunda resolución (LP) importando duales
    solver = SolverFactory('gurobi')
    results = solver.solve(model, tee=False, load_solutions=True, suffixes=['dual'])

    # 6) Exportar variables
    P_th   = crear_outputmanager.get_var(model.P_th, ['THgen', 'interval'])
    P_ls   = crear_outputmanager.get_var(model.P_ls, ['nodes', 'interval'])
    P_w    = crear_outputmanager.get_var(model.P_w,  ['Wgen', 'interval'])
    P_pv   = crear_outputmanager.get_var(model.P_pv, ['PVgen', 'interval'])
    Flow   = crear_outputmanager.get_var(model.f,    ['lines', 'interval'])
    R_up   = crear_outputmanager.get_var(model.R_up,   ['THgen', 'interval'])
    R_down = crear_outputmanager.get_var(model.R_down, ['THgen', 'interval'])

    print_to_csv(P_th,  "P_th.csv")
    print_to_csv(P_ls,  "P_ls.csv")
    print_to_csv(P_w,   "P_w.csv")
    print_to_csv(P_pv,  "P_pv.csv")
    print_to_csv(Flow,  "flow.csv")
    print_to_csv(R_up,   "R_up.csv")
    print_to_csv(R_down, "R_down.csv")

    # 7) LMPs
    LMP = None
    try:
        LMP = crear_outputmanager.get_LMPs(model, divide_by_dt=True)
    except Exception as e:
        print(f"Advertencia: no se pudieron obtener LMPs ({e}).")
    print_to_csv(LMP, "LMP.csv")

    # 8) Excel unificado
    excel_path = os.path.join(path, "resultados.xlsx")
    sheets = {
        "P_th": P_th, "P_ls": P_ls, "P_w": P_w, "P_pv": P_pv,
        "flow": Flow, "LMP": LMP, "R_up": R_up, "R_down": R_down,
    }
    write_excel_sheets(sheets, excel_path)
    print(f"Resultados guardados en: {excel_path}")

    # 9) Limpieza
    reader.eliminar_parquet()

except Exception as e:
    print("Error:", e)
    try:
        reader.eliminar_parquet()
    except Exception:
        pass
