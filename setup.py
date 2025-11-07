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
from opt_model.functions import OptVars, OptSets, OptConstraints, OptObjective, OutputManager
import pyomo.environ as pyo
from pyomo.core import TransformationFactory
from pyomo.opt import SolverFactory

# ===============================
#  Helpers de exportación
# ===============================
# --- Directorio para guardar resultados ---
path = "logs/"
os.makedirs(path, exist_ok=True)

def print_to_csv(df, file_name):
    if df is None:
        return
    df.to_csv(os.path.join(path, file_name), index=True)

def write_excel_sheets(dfs_dict, xlsx_path):
    """
    Escribe un Excel con una hoja por cada DataFrame del diccionario.
    Intenta engine 'openpyxl' y luego 'xlsxwriter' como fallback.
    """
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
            print(f"Aviso: no se pudo escribir Excel (openpyxl/xlsxwriter no disponibles o error). "
                  f"Instala 'openpyxl' o 'XlsxWriter'. Detalle: {e1} | {e2}")

# ===============================
#            MAIN
# ===============================
try:
    # 0) Instanciar componentes base
    Demanda  = load.ActiveLoad()
    PV       = pv_gen.PhotovoltaicGen()
    red      = grid.Grid_grid()
    tiempo   = time_series.Time()
    thermal  = thermal_gen.ThermalGen()
    otros    = others.Others()
    Wind     = w_gen.WindGen()

    # 0.1) Instanciar reservas con compatibilidad de nombres
    #      - Si existen clases separadas *_up/_down: úsalas.
    #      - Si no, usa la clase unificada RerserveRequirementLoad(sheet=...).
    try:
        reserva_up   = reserve.RerserveRequirementLoad_up()
        reserva_down = reserve.RerserveRequirementLoad_down()
    except AttributeError:
        # Fallback a clase unificada
        if hasattr(reserve, "RerserveRequirementLoad"):
            reserva_up   = reserve.RerserveRequirementLoad(sheet="reserva_subida")
            reserva_down = reserve.RerserveRequirementLoad(sheet="reserva_bajada")
        else:
            raise ImportError(
                "El módulo gen.reserve no expone RerserveRequirementLoad_up/_down "
                "ni RerserveRequirementLoad(sheet=...). Revisa gen/reserve.py."
            )

    # 1) Construir modelo (OJO con el orden que espera OptRules.__init__)
    # Firma correcta (PV, red, tiempo, thermal, otros, Demanda, reserva_up, reserva_down, Wind)
    opt = OptModel(PV, red, tiempo, thermal, otros, Demanda, reserva_up, reserva_down, Wind)
    model = opt.build_model()

    # 2) Crear OutputManager.
    #    NOTA: la clase acepta dos objetos de reserva; si no tienes reserva de bajada
    #    pásala como None y se reutilizará la información de subida internamente.
    crear_outputmanager = OutputManager(
        PV,
        red,
        tiempo,
        thermal,
        otros,
        Demanda,
        reserva_up,
        reserva_down=reserva_down,
        Wind=Wind,
    )

    # 3) Sufijo para importar duales (lo usaremos en la corrida LP)
    if not hasattr(model, "dual"):
        model.dual = pyo.Suffix(direction=pyo.Suffix.IMPORT)

    # 4) Resolver MIP normalmente (UC + despacho) con tu wrapper
    #    Ajusta el mipgap si quieres (0.5% aquí)
    opt.solve_model(0.5/100, solvername='gurobi', log_folder=path, model=model)

    # 5) Fijar binarios al óptimo (protegido si vienen None)
    def _fix_bin(varname, g, t):
        if hasattr(model, varname):
            v = getattr(model, varname)[g, t]
            val = v.value
            if val is None:
                val = 0.0
            v.fix(val)

    for g in model.G.ordered_data():
        for t in model.T.ordered_data():
            _fix_bin("x_th", g, t)   # aparece en límites -> importante fijarlo
            _fix_bin("u_th", g, t)   # si no participa en restricciones suele ser None -> fijar 0
            _fix_bin("d_th", g, t)   # idem

    # 6) Relajar integralidad (LP puro)
    TransformationFactory('core.relax_integer_vars').apply_to(model)

    # 7) Reasegurar el sufijo dual (por si el relax recrea componentes)
    if not hasattr(model, "dual"):
        model.dual = pyo.Suffix(direction=pyo.Suffix.IMPORT)

    # 8) Segunda resolución (LP) llamando directo a Gurobi importando duales
    solver = SolverFactory('gurobi')
    results = solver.solve(model, tee=False, load_solutions=True, suffixes=['dual'])

    # 9) Exportar variables principales (CSV)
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

    # 10) Exportar LMPs (costos marginales por barra y hora)
    LMP = None
    try:
        # $/MWh si tu FO multiplica por dt
        LMP = crear_outputmanager.get_LMPs(model, divide_by_dt=True)
    except Exception as e:
        print(f"Advertencia: no se pudieron obtener LMPs ({e}).")
    print_to_csv(LMP, "LMP.csv")

    # 11) Excel unificado con hojas separadas
    excel_path = os.path.join(path, "resultados.xlsx")
    sheets = {
        "P_th": P_th,
        "P_ls": P_ls,
        "P_w": P_w,
        "P_pv": P_pv,
        "flow": Flow,
        "LMP": LMP,
        "R_up": R_up,
        "R_down": R_down,
    }
    write_excel_sheets(sheets, excel_path)
    print(f"Resultados guardados en: {excel_path}")

    # 12) Limpieza (si tu reader crea temporales parquet)
    reader.eliminar_parquet()

except Exception as e:
    print("Error:", e)
    try:
        reader.eliminar_parquet()
    except Exception:
        pass
