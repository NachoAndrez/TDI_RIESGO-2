import in_out.reader as reader
import vehiculos.EV as EV
import vehiculos.Task as Task
import gen.PV as PV
import gen.microgrid as microgrid
import time_series
import gen.diesel_gen as diesel_gen
import gen.BESS as BESS
import gen.Demand as Demand
from opt_model import manager
import pandas
import os
import matplotlib.pyplot as plt
import numpy as np
import matplotlib.ticker as ticker

crear_tareas = Task.Task()
crear_Demanda = Demand.DEMAND()
crear_EV = EV.Truck()
crear_PV = PV.Panels()
crear_grid = microgrid.Grid()
crear_time = time_series.Time()
crear_ConvGen = diesel_gen.ConvGen()
crear_BESS = BESS.BESS()


def format_hour(x, pos):
    hours = int(x)
    minutes = int((x - hours) * 60)
    return f"{hours:02d}:{minutes:02d}"


path = "logs/"
def print_to_csv(df, file_name):
    df.to_csv(path + file_name, index=True)

try:
    opt = manager.OptModel(crear_EV, crear_tareas, crear_PV, crear_grid, crear_time, crear_ConvGen, crear_BESS, crear_Demanda)
    opt.build_model()
    opt.solve_model(gap=0.03/100, solvername='gurobi')
    
    print_to_csv(opt.get_var(opt.model.Pgrid,['nodes','interval'],opt),
                          "Pgrid.csv")
    print_to_csv(opt.get_var(opt.model.PD,['nodes','interval'],opt),
                          "PD.csv")
    print_to_csv(opt.get_var(opt.model.PPV,['nodes','interval'],opt),
                          "PPV.csv")
    print_to_csv(opt.get_var(opt.model.Pbat_d,['nodes','interval'],opt),
                          "Pbat_d.csv")    
    print_to_csv(opt.get_var(opt.model.EEV,['truck','interval'],opt),
                          "Evs.csv")
    print_to_csv(opt.get_var(opt.model.PEV_d,['truck','interval'],opt),
                          "PEV_d.csv")
    print_to_csv(opt.get_var(opt.model.PPV,['truck','interval'],opt),
                          "PPV.csv")
    print_to_csv(opt.get_var(opt.model.PEV_c,['truck','interval'],opt),
                          "PEV_c.csv")
    print_to_csv(opt.get_var(opt.model.f,['lines','interval'],opt),
                          "flow.csv")
    print_to_csv((opt.get_var(opt.model.D_not_serv, ['nodes', 'interval'], opt).groupby(['interval'], as_index=True).agg({'Value': 'sum'}).reset_index()),
                          "Dnot.csv")      
    reader.eliminar_parquet()

except Exception as e:
    print(e)
    reader.eliminar_parquet()

def SoC_plot():
    return

if not os.path.exists(path + '/summary_plots/'):
    os.makedirs(path + '/summary_plots/')

SoC = opt.get_var(opt.model.EEV,['truck', 'interval'],opt).reset_index()
Transit = opt.get_var(opt.model.y,['truck','task', 'interval'],opt).groupby(['truck', 'interval'], as_index=True).agg({'Value': 'sum'}).reset_index()
Pcharge = opt.get_var(opt.model.PEV_c,['truck', 'interval'],opt).reset_index()
Pdischarge = opt.get_var(opt.model.PEV_d,['truck', 'interval'],opt).reset_index()
P_grid = opt.get_var(opt.model.Pgrid, ['nodes', 'interval'], opt).groupby(['interval'], as_index=True).agg({'Value': 'sum'}).reset_index()
P_DC = opt.get_var(opt.model.PD, ['nodes', 'interval'], opt).reset_index()
P_PV = opt.get_var(opt.model.PPV, ['nodes', 'interval'], opt).reset_index()
Flow = opt.get_var(opt.model.f,['lines', 'interval'],opt).reset_index()
D_not_serv = opt.get_var(opt.model.D_not_serv, ['nodes', 'interval'], opt).groupby(['interval'], as_index=True).agg({'Value': 'sum'}).reset_index()


truck_names = SoC['truck'].unique()
Lines_names = Flow['lines'].unique()
time_set = opt.model.T
delta_t = 1


for name in truck_names:
    Marginal_cost= [crear_time.get_marginal_cost(t) for t in time_set]
    SoC_truck = SoC[SoC['truck'] == name]

    fig, ax1 = plt.subplots(figsize=(9, 5))
    # Plot SoC on the first y-axis
    ax1.plot(np.arange(0, (len(time_set))* delta_t, delta_t), np.array(SoC_truck['Value']), color='blue', label='State-of-Charge [%]')
    ax1.set_ylabel('SoC [kWh]', color='black')
    ax1.set_xlabel('Time (hours)')
    ax1.tick_params(axis='y', labelcolor='black')
            
    ax1.set_xticks(range(0, int((len(time_set) +2)* delta_t), 4))

    ax2 = ax1.twinx()
    ax2.plot(np.arange(0, (len(time_set))* delta_t , delta_t), Marginal_cost, color='gray', label='Energy Price [$/MWh]')
    ax2.set_ylabel('Energy Price [USD/MWh]', color='black')
    ax2.tick_params(axis='y', labelcolor='black')
    fig.suptitle(f'Energy Storage Level of Vehicle {name}', y=1.01)

    # Ajustar layout y agregar leyenda entre el título y el gráfico
    fig.legend(loc='upper center', bbox_to_anchor=(0.5, 0.94), ncol=3, frameon=True)
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    plt.grid(True)

    plt.savefig(path + '/summary_plots/' + f'SoC_{name}.png', bbox_inches='tight')
    plt.close()


for name in truck_names:
    Marginal_cost= [crear_time.get_fix_cost(t) for t in time_set]
    SoC_truck = SoC[SoC['truck'] == name]
    Transit_truck = Transit[Transit['truck'] == name]
    PCharge_truck = Pcharge[Pcharge['truck'] == name] 
    PdisCharge_truck = Pdischarge[Pdischarge['truck'] == name] 

    fig, ax1 = plt.subplots(figsize=(9, 5))

    # Eje secundario
    # Normalizar Marginal Cost entre 0 y 1
    min_price = min(Marginal_cost)
    max_price = max(Marginal_cost)
    norm_price = [(p - min_price)*353 / (max_price - min_price + 1e-6) for p in Marginal_cost]  # evitar división por cero
    norm_price.append(norm_price[-1])
    x_vals = np.arange(0, (len(time_set)+1)* delta_t, delta_t)
            # Graficar en el mismo eje (ax1), entre 0 y 1
    line2, = ax1.plot(
                    x_vals,
                    norm_price,
                    linestyle='--',
                    linewidth=1.2,            # más delgada
                    alpha=0.6,  
                    color='#4169E1',
                    label='Precio-de-la-energía'
                )

    SoC_list = list(SoC_truck['Value'])
    
    SoC_list.append(SoC_list[-1])
    # Plot SoC
    line1, = ax1.plot(np.arange(0, (len(time_set)+1)* delta_t, delta_t), np.array(SoC_list), color='#ff7f0e', label='Estado-de-carga')
    ax1.set_ylabel('Energía (kWh)')
    ax1.set_xlabel('Tiempo (horas)')
    ax1.tick_params(axis='y', labelcolor='black')


    # Título principal
    #fig.suptitle(f'{name}', y=1.08)

    
    # ============ TASK STATES (dentro del mismo gráfico) ============
    handles_tasks = []
    labels_tasks = []

    for t in range(1, 25):
        nivel = -7
        high = -0.8
        x_start = (t-1)*delta_t+0.05
        x_end = t*delta_t-0.05
        x_end1= t*delta_t-0.5

        if list(Transit_truck['Value'])[t-1] == 1:
            h =ax1.fill_between([x_start, x_end1], nivel, high, color='#ff7f0e', label='Viajando')
            if 'Viajando' not in labels_tasks:
                handles_tasks.append(h)
                labels_tasks.append('Viajando')

        elif list(Transit_truck['Value'])[t-1] == 2:
            h =ax1.fill_between([x_start, x_end], nivel, high, color='#FF8C00', label='Viajando')
            if 'Viajando' not in labels_tasks:
                handles_tasks.append(h)
                labels_tasks.append('Viajando')

        elif list(PCharge_truck['Value'])[t-1] > 0.01:
            h =ax1.fill_between([x_start, x_end], nivel, high,color='#2ca02c', label='Cargando')
            if 'Cargando' not in labels_tasks:
                handles_tasks.append(h)
                labels_tasks.append('Cargando')

        elif list(PdisCharge_truck['Value'])[t-1] > 0.01:
            h =ax1.fill_between([x_start, x_end], nivel, high,color='#d62728', label='Descargando')
            if 'Descargando' not in labels_tasks:
                handles_tasks.append(h)
                labels_tasks.append('Descargando')

        else:
            h =ax1.fill_between([x_start, x_end], nivel,high ,color='#1f77b4', label='Inactivo')
            if 'Inactivo' not in labels_tasks:
                handles_tasks.append(h)
                labels_tasks.append('Inactivo')

            # ============ LEYENDAS ============

    # Leyenda 1: SoC/Fuel y Precios (arriba)
    fig.legend([line1, line2], [line1.get_label(), line2.get_label()],
           loc='upper center', bbox_to_anchor=(0.5, 1.07), ncol=2, frameon=True)

    # Leyenda 2: Task states (debajo del gráfico)
    ax1.legend(handles_tasks, labels_tasks, loc='upper center',
           bbox_to_anchor=(0.5-0.02, 1.2), ncol=4, frameon=True, title='Tareas')

        # Ajustar espacio
    fig.tight_layout(rect=[0, 0.05, 0.95, 1.02])
    ax1.xaxis.set_major_formatter(ticker.FuncFormatter(format_hour))

    # Establecer ubicación de los ticks en el eje X (cada 4 horas, por ejemplo)
    ax1.set_xticks(range(0, int(len(time_set) + 2), 4))

    ax1.set_xlim(x_vals[0]-0.1, x_vals[-1]+0.1)
    plt.grid(False)

    plt.savefig(path + '/summary_plots/' + f'SoC_2_{name}.png', bbox_inches='tight')

    plt.close()




P_grid_values = list(P_grid['Value'])
C_gen_nodes = crear_ConvGen.get_nodes()
PV_gen_nodes = crear_PV.get_nodes()


# Crear figura y eje
fig, ax1 = plt.subplots(figsize=(10, 5))

# Eje X (tiempo en horas)
x_vals = list(range(len(time_set)))  # Asumiendo que len(GC) == len(time_set)

# Graficar P_grid
ax1.plot(x_vals, P_grid_values, label='Red', linewidth=2)
contador = 1
# Graficar cada generación diésel (GC) por nodo


for i in PV_gen_nodes:
    contador+=1
    power = P_PV[P_PV['nodes'] == i]
    PV_gen = list(power['Value'])
    ax1.plot(x_vals, PV_gen, linestyle='--', linewidth=1.5, label=f'PV en nodo {i}')

for i in opt.model.Vb:
    contador+=1
    Pch_se = np.zeros(len(list(power['Value'])))
    Pdisch_se = np.zeros(len(list(power['Value'])))
    for name in opt.model.Vb.get(i, []):
        PCharge_truck = Pcharge[Pcharge['truck'] == name] 
        PdisCharge_truck = Pdischarge[Pdischarge['truck'] == name] 

        Pch = np.array(PCharge_truck['Value'])
        Pdisch = np.array(PdisCharge_truck['Value'])    
        Pch_se = Pch_se + Pch
        Pdisch_se = Pdisch_se + Pdisch
    ax1.plot(x_vals, Pdisch_se-Pch_se, linewidth=1.5, label=f'Inyección de estación de carga en nodo {i}')

for i in C_gen_nodes:
    power = P_DC[P_DC['nodes'] == i]
    if max(list(power['Value']))>0:
        contador +=1
        GC = list(power['Value'])
        ax1.plot(x_vals, GC, linestyle='--', linewidth=1.5, label=f'GC en nodo {i}')



ax1.xaxis.set_major_formatter(ticker.FuncFormatter(format_hour))
ax1.set_xticks(range(0, len(time_set), 2))  # Cada 4 horas

# Etiquetas y leyenda
ax1.set_xlabel("Hora")
ax1.set_ylabel("Potencia [kW]")
ax1.legend(
    loc='upper center',
    bbox_to_anchor=(0.5, -0.15),
    ncol=min(contador, 4),                  # Número de columnas (ajústalo según cantidad de series)
    frameon=False
)
ax1.grid(True)
ax1.set_xlim(x_vals[0]-0.1, x_vals[-1]+0.1)
plt.tight_layout()
plt.savefig(path + '/summary_plots/' + f'Power.png', bbox_inches='tight')

plt.close()



for l in Lines_names:
    # Extraer los valores reales de flujo
    flow_real = list(Flow[Flow['lines'] == l]['Value'])  # Asegúrate que 'flow' sea la columna correcta
    
    # Obtener el límite máximo de flujo
    flow_max = crear_grid.get_flow_limit(l)
    
    # Crear lista del mismo tamaño que flow_real con el valor constante flow_max
    flow_max_list = [flow_max] * len(flow_real)
    
    # Crear la figura
    plt.figure()
    plt.plot(flow_real, label='Flow Real')
    plt.plot(flow_max_list, '--', label='Flow Max')
    plt.title(f'Flujo para línea {l}')
    plt.xlabel('Tiempo / Índice')  # Puedes personalizar esto
    plt.ylabel('Flujo')
    plt.legend()
    plt.grid(True)
    
    # Guardar la figura
    plt.savefig(path + '/summary_plots/' +f'flujo_linea_{l}.png')
    plt.close()



# Crear figura y eje
fig, ax1 = plt.subplots(figsize=(10, 5))

# Eje X (tiempo en horas)
x_vals = list(range(len(time_set)))  
Pch_se = np.zeros(len(list(power['Value'])))
Pdisch_se = np.zeros(len(list(power['Value'])))
for i in opt.model.Vb:
    contador+=1
    for name in opt.model.Vb.get(i, []):
        PCharge_truck = Pcharge[Pcharge['truck'] == name] 
        PdisCharge_truck = Pdischarge[Pdischarge['truck'] == name] 

        Pch = np.array(PCharge_truck['Value'])
        Pdisch = np.array(PdisCharge_truck['Value'])    
        Pch_se = Pch_se + Pch
        Pdisch_se = Pdisch_se + Pdisch
PD_gen = np.zeros(len(list(power['Value'])))
for i in C_gen_nodes:
    power = P_DC[P_DC['nodes'] == i]
    if max(list(power['Value']))>0:
        contador +=1
        GC = np.array((power['Value']))
        PD_gen += GC
        

for i in PV_gen_nodes:
    contador+=1
    power = P_PV[P_PV['nodes'] == i]
    PV_gen = np.array(list(power['Value']))
    

consumo_total = []
for t in opt.model.T:
    consumo_t = 0
    for b in opt.model.B:
        consumo_t += crear_Demanda.consume_per_node(b, t)
    consumo_total.append(consumo_t)
consumo_np = np.array(consumo_total)


# Graficar P_grid
#ax1.plot(x_vals, P_grid_values, label='Grid', linewidth=2)
#ax1.plot(x_vals, PD_gen, label='Diesel', linewidth=2)
demanda_neta = consumo_np + Pch_se - Pdisch_se - PV_gen
valores = [
    674.355,
    678.48,
    678.48,
    1058.042971,
    983.99,
    758.5984371,
    678.48,
    778.415,
    1029.904214,
    1167.8,
    1167.8,
    1184.76528,
    1167.8,
    903.1,
    903.1,
    1190.0,
    893.475,
    1149.371046,
    1124.835056,
    1043.940887,
    893.475,
    1100.0,
    989.6381777,
    724.3225
]
valores_neto = np.array(valores)  - PV_gen

Diesel_max = []
for i in x_vals:
    Diesel_max.append(1000)

#demanda_neta_sin_EV = consumo_np - PV_gen
ax1.plot(x_vals, demanda_neta, label='Con Gestión de Demanda', linewidth=2)    
ax1.plot(x_vals, valores, label='Sin Gestión de Demanda', linewidth=2)
ax1.plot(x_vals, Diesel_max, label='Generación máxima', linewidth=2)   
ax1.xaxis.set_major_formatter(ticker.FuncFormatter(format_hour))
ax1.set_xticks(range(0, len(time_set), 2))  # Cada 4 horas
plt.xlabel('Time')  # Puedes personalizar esto
plt.ylabel('Potencia [kW]')
plt.legend()
plt.grid(True)
    
# Guardar la figura
plt.savefig(path + '/summary_plots/' +f'Net_demand.png')
plt.close()

reader.eliminar_parquet()